"""Contorno de un equipo desde una foto sobre una hoja blanca."""

import math

import numpy as np
import pytest

from flightcase.taller import contorno_foto as F
from flightcase.taller import formas_espuma, vectores

ESQ = [(210.0, 150.0), (1300.0, 230.0), (1230.0, 1010.0), (150.0, 900.0)]     # hoja en perspectiva


def foto(dibujar, ancho=297.0, alto=210.0, esq=ESQ, ruido=4.0, sombra=25.0, papel=225.0, tam=(1200, 1500)):
    """Foto sintética: `dibujar(x, y)` dice qué hay en ese punto de la hoja (mm), con color RGB o nan."""
    H = F._homografia(esq, [(0, 0), (ancho, 0), (ancho, alto), (0, alto)])
    y, x = np.mgrid[0:tam[0], 0:tam[1]] + 0.5
    q = H[:, 0, None, None] * x + H[:, 1, None, None] * y + H[:, 2, None, None]
    u, v = q[0] / q[2], q[1] / q[2]
    im = np.empty((*tam, 3), np.float32)
    im[:] = (120, 85, 60)                       # mesa de madera
    hoja = (u >= 0) & (u <= ancho) & (v >= 0) & (v <= alto)
    im[hoja] = papel
    for m, color in dibujar(u, v):
        im[m & hoja] = color
    im -= (x / tam[1])[..., None] * sombra      # luz de costado
    im += np.random.default_rng(1).normal(0, ruido, im.shape)
    return np.clip(im, 0, 255).astype(np.uint8)


def rect(x0, y0, w, h, color=(40, 40, 45)):
    return lambda u, v: [((u > x0) & (u < x0 + w) & (v > y0) & (v < y0 + h), color)]


def sacar(im, w=297.0, h=210.0, **kw):
    esq = F.buscar_hoja(im)
    return F.trazar(F.separar(F.enderezar(im, esq, w, h), **kw)), esq


def test_encuentra_la_hoja_y_mide_un_rectangulo():
    c, esq = sacar(foto(rect(60, 50, 150, 80)))
    assert max(math.dist(a, b) for a, b in zip(esq, ESQ)) < 3
    assert c.medida == pytest.approx((150, 80), abs=0.8)
    assert abs(formas_espuma.area(c.poligonos) - 150 * 80) < 150 * 80 * 0.02
    assert len(c.poligonos) == 1 and len(c.poligonos[0]) < 40


@pytest.mark.parametrize("color", [(200, 60, 50), (120, 125, 130), (30, 90, 40)])
def test_colores_y_forma_curva(color):
    def d(u, v):
        return [(((u - 130) / 70) ** 2 + ((v - 100) / 45) ** 2 < 1, color)]
    c, _ = sacar(foto(d))
    assert c.medida == pytest.approx((140, 90), abs=1.5)
    assert formas_espuma.area(c.poligonos) == pytest.approx(math.pi * 70 * 45, rel=0.02)


def test_reflejos_adentro_y_pelusa_afuera():
    def d(u, v):
        return [((u > 60) & (u < 200) & (v > 50) & (v < 130), (30, 30, 30)),
                ((u > 90) & (u < 98) & (v > 70) & (v < 78), (250, 250, 250)),       # reflejo
                ((u > 230) & (u < 233) & (v > 40) & (v < 43), (30, 30, 30))]        # mancha en el papel
    im = foto(d)
    c, _ = sacar(im)
    assert len(c.poligonos) == 1 and c.medida == pytest.approx((140, 80), abs=1.5)
    c, _ = sacar(im, agujeros=True)
    assert len(c.poligonos) == 1                # 8 x 8 mm no es un agujero de verdad


def test_agujero_grande():
    def d(u, v):
        r = np.hypot(u - 140, v - 100)
        return [((r < 60) & (r > 25), (50, 50, 60))]
    c, _ = sacar(foto(d), agujeros=True)
    assert len(c.poligonos) == 2
    assert formas_espuma.area(c.poligonos) == pytest.approx(math.pi * (60**2 - 25**2), rel=0.03)


def test_hoja_parada_y_girada():
    esq = [(500.0, 60.0), (1180.0, 260.0), (900.0, 1150.0), (230.0, 960.0)]
    im = foto(rect(40, 60, 90, 170), ancho=210, alto=297, esq=esq)
    e = F.buscar_hoja(im)
    assert not F.hoja_acostada(e)
    c, _ = sacar(im, 210, 297)
    assert c.medida == pytest.approx((90, 170), abs=2)


def test_errores():
    with pytest.raises(F.ErrorContorno, match="ningún equipo"):
        sacar(foto(lambda u, v: []))
    assert F.buscar_hoja(np.zeros((300, 400, 3), np.uint8)) is None
    m = np.zeros((100, 100), bool)
    m[40:60, 0:50] = True
    assert F.toca_el_borde(m)


@pytest.mark.parametrize("ext", ["svg", "dxf"])
def test_el_archivo_sirve_para_la_espuma(tmp_path, ext):
    c, _ = sacar(foto(rect(60, 50, 150, 80)))
    c = c.escalado(145)
    assert max(c.medida) == pytest.approx(145)
    ruta = str(tmp_path / f"eq.{ext}")
    F.guardar(c, ruta)
    p = np.array(vectores.leer(ruta)[0])
    assert np.ptp(p[:, 0]) == pytest.approx(c.medida[0], abs=0.05)
    w, h = c.medida
    polis, avisos = formas_espuma.contorno(10, 10 + w, 10, 10 + h, formas_espuma.Forma("contorno", ruta), 300, 200)
    assert polis and not avisos


def test_abre_un_jpg(tmp_path, _aplicacion_qt):
    from PySide6.QtGui import QImage
    im = foto(rect(60, 50, 150, 80))
    ruta = str(tmp_path / "foto.jpg")
    QImage(im.tobytes(), im.shape[1], im.shape[0], im.shape[1] * 3, QImage.Format.Format_RGB888).save(ruta, quality=90)
    c, _ = sacar(F.abrir(ruta))
    assert c.medida == pytest.approx((150, 80), abs=1.5)
    (tmp_path / "x.jpg").write_text("no es una foto")
    with pytest.raises(F.ErrorContorno):
        F.abrir(str(tmp_path / "x.jpg"))


def test_ventana(tmp_path, _aplicacion_qt):
    from PySide6.QtCore import QPointF
    from PySide6.QtGui import QImage
    from flightcase.taller.modelo import calcular
    from flightcase.ui.widgets.contorno_widget import ContornoDialog
    im = foto(rect(60, 50, 150, 80))
    ruta = str(tmp_path / "Consola X.png")
    QImage(im.tobytes(), im.shape[1], im.shape[0], im.shape[1] * 3, QImage.Format.Format_RGB888).save(ruta)
    filas = []
    dlg = ContornoDialog(agregar=filas.append)
    assert not dlg.btn_agregar.isEnabled()
    dlg.elegir(ruta)
    assert dlg.final().medida == pytest.approx((150, 80), abs=1) and dlg.v_hoja.camino is not None
    dlg.sp_real.setValue(145)
    assert max(dlg.final().medida) == pytest.approx(145) and "corregido -3" in dlg.lbl.text()
    dlg.agregar_equipo()
    fila = filas[0]
    assert fila[0] == "Consola X" and fila[1] == 145
    r = calcular(dict(int_ancho=500, int_prof=400, equipos=[fila], espuma_calados=True))
    assert not [a for a in r.avisos if "contorno" in a.lower()]
    # otra hoja: cambia la escala
    dlg.sp_real.setValue(0)
    dlg.cmb_hoja.setCurrentText("A3")
    dlg.calcular()
    assert dlg.final().medida[0] == pytest.approx(150 * 420 / 297, abs=2)
    dlg.v_foto.esquinas = [QPointF(0, 0), QPointF(5, 0), QPointF(5, 5), QPointF(0, 5)]      # cualquier cosa
    dlg.calcular()
    assert dlg.final() is None and dlg.lbl.text() and not dlg.btn_guardar.isEnabled()
