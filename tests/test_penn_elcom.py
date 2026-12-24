"""Herrajes de Penn Elcom: catálogo, selector por marca, carga de muchos modelos 3D y dibujo del
modelo en los herrajes que ponen las reglas.

Las piezas de prueba son cajas escritas en STEP acá mismo, con la forma general de cada herraje.
"""

import zipfile

import numpy as np
import pytest

from flightcase.taller import catalogo as C
from flightcase.taller import modelos3d
from flightcase.taller.geometria import Malla3D, Opciones3D, _Constructor, malla_3d
from flightcase.taller.malla import Point3D
from flightcase.taller.modelo import calcular
from flightcase.taller.step import cuerpos, exportar_step, texto_step


@pytest.fixture(autouse=True)
def carpeta(tmp_path, monkeypatch):
    monkeypatch.setenv("FLIGHTCASE_DATA_DIR", str(tmp_path / "datos"))
    (tmp_path / "datos").mkdir()
    modelos3d._memoria.clear()
    C._cache["firma"] = None


CIERRE = [(-51, -52, 0, 51, 52, 1.2), (-39, -41, -13, 39, 41, 0), (-20, -10, 1.2, 20, 10, 5)]
MANIJA = [(-80, -53, 0, 80, 53, 1.2), (-68, -41, -14, 68, 41, 0)]
# placa arriba (z = 0) y rueda corrida hacia +x, colgando hacia -z
RUEDA = [(-50, -42, -4, 50, 42, 0), (-10, -15, -125, 70, 15, -4)]
# esquina en (+x, +y, +z) con la pata de z más larga y la bola que sobresale
ESQUINERO = [(-1.5, -40, -80, 0, 0, 0), (-40, -1.5, -80, 0, 0, 0), (-40, -40, -1.5, 0, 0, 0), (-6, -6, -6, 3, 3, 3)]


def _girar(cajas, orden, signos):
    """Las mismas cajas con otros ejes, como las dibujaría otro proveedor (sin espejar)."""
    out = []
    for c in cajas:
        p, q = np.array(c[:3], float)[list(orden)] * signos, np.array(c[3:], float)[list(orden)] * signos
        out.append(tuple(np.minimum(p, q)) + tuple(np.maximum(p, q)))
    return out


def _step(ruta, cajas):
    k = _Constructor(lambda p: p, lambda n: n, Opciones3D())
    for i, (x0, y0, z0, x1, y1, z1) in enumerate(cajas):
        k.bloque(x0, x1, y0, y1, z0, z1, "herraje", 0, f"c{i}")
    o = Point3D(0, 0, 0)
    malla = Malla3D(faces=k.caras, segments=[], bounding_box=(o, o), solidos=k.solidos)
    ruta.write_text(texto_step(cuerpos(malla)), encoding="ascii")
    return str(ruta)


def _malla(tmp_path, cajas):
    from flightcase.taller import step_leer
    return step_leer.leer(_step(tmp_path / "pieza.step", cajas)).malla()


def _puntos(malla, nombre):
    P = [(p.x, p.y, p.z) for f in malla.faces if f.label == nombre and not f.contorno for p in f.vertices]
    return np.array(P).reshape(-1, 3)


def _cargar(tmp_path, **piezas):
    """Carga {archivo: cajas} en el catálogo como lo hace la ventana."""
    filas = [dict(f) for f in C.filas_actuales()]
    r = modelos3d.cargar_varios([_step(tmp_path / f"{n}.step", c) for n, c in piezas.items()], filas, C.CON_MODELO)
    assert not r.errores and not r.sin_articulo
    C.guardar(filas)
    return r


def test_catalogo_penn_elcom():
    penn = [f for f in C.filas_actuales() if C.es_de_marca(f, "penn elcom")]
    assert len(penn) >= 50 and {"cierre", "manija", "esquinero", "rueda", "plato"} <= {f["categoria"] for f in penn}
    refs = [f["ref"] for f in C.incluido()]
    assert all(refs.count(f["ref"]) == 1 for f in penn)
    assert "Penn Elcom" in C.marcas(C.filas_actuales())
    # lo que no está confirmado lo dice: sólo los ángulos van como verificados
    assert all(not f["verificado"] or f["categoria"] == "angulo" for f in penn)
    assert all(f.get("nota") for f in penn if f["datos"].get("corte"))


def test_pagina_del_fabricante():
    por_ref = {f["ref"]: f for f in C.filas_actuales()}
    assert C.pagina(por_ref["L905/915K"])[1] and "3dcontentcentral" in C.pagina(por_ref["L905/915K"])[0]
    url, modelo = C.pagina(por_ref["C1374"])
    assert url.startswith("https://www.penn-elcom.com/") and not modelo
    assert C.pagina(por_ref["08-1600"]) == ("", False)


@pytest.mark.parametrize("archivo,esperado", [
    ("L905-915K.STEP", "L905/915K"), ("Penn Elcom L905-915K latch.step", "L905/915K"), ("h7149z.stp", "H7149Z"),
    ("W0990_V6.zip", "W0990-V6"), ("Penn Elcom-L905-915 New.STEP", "L905/915Z"), ("C1374-10.step", "C1374/10"), ("C1374.step", "C1374"),
])
def test_reconoce_el_codigo(archivo, esperado):
    filas = C.filas_actuales()
    assert filas[modelos3d.reconocer(archivo, filas)[0]]["ref"] == esperado


def test_reconoce_las_otras_terminaciones():
    filas = C.filas_actuales()
    assert {filas[i]["ref"] for i in modelos3d.reconocer("L905-915K.step", filas)} == {"L905/915K", "L905/915Z"}
    assert modelos3d.reconocer("pieza1.step", filas) == [] and modelos3d.reconocer(".step", filas) == []


def test_detecta_como_va_puesta_la_pieza(tmp_path):
    assert modelos3d.detectar(_malla(tmp_path, CIERRE), True) == ("+Z", 13.0)
    assert modelos3d.detectar(_malla(tmp_path, MANIJA), True) == ("+Z", 14.0)
    # la rueda cuelga hacia -Z: ese es el lado que mira hacia afuera del case
    assert modelos3d.detectar(_malla(tmp_path, RUEDA), False) == ("-Z", 0.0)
    # la misma manija dibujada con otros ejes
    acostada = _girar(MANIJA, (0, 2, 1), (1, -1, 1))
    assert modelos3d.detectar(_malla(tmp_path, acostada), True) == ("-Y", 14.0)


@pytest.mark.parametrize("orden,signos", [((0, 1, 2), (1, 1, 1)), ((2, 0, 1), (1, 1, 1)), ((0, 1, 2), (-1, -1, 1)),
                                          ((1, 0, 2), (1, 1, -1))])
def test_esquinero_busca_la_punta(tmp_path, orden, signos):
    m = _malla(tmp_path, _girar(ESQUINERO, orden, signos))
    M = modelos3d.colocar_esquinero(m, (100, 0, 50), ((1, 0, 0), (0, -1, 0), (0, 0, 1)))
    assert np.linalg.det(M[:3, :3]) == pytest.approx(1)
    q = m.vertices @ M[:3, :3].T + M[:3, 3]
    # las tres caras de afuera en la esquina (la bola sobresale 3 mm) y la pata larga en vertical
    assert q.max(axis=0) == pytest.approx((103, 40, 53), abs=0.2)
    assert q.min(axis=0) == pytest.approx((60, -3, -30), abs=0.2)


REFS = {"ref_cierre": "L905/915K", "ref_manija": "H7149Z", "ref_esquinero": "C1374", "ref_rueda": "W0990-V6",
        "ref_rueda_freno": "W0985-V6", "ruedas": 4, "rueda_frenos": 2, "manijas": True}


@pytest.fixture
def cargadas(tmp_path):
    return _cargar(tmp_path, **{"L905-915K": CIERRE, "H7149Z": MANIJA, "C1374": ESQUINERO, "W0990-V6": RUEDA,
                                "W0985-V6": RUEDA})


@pytest.mark.parametrize("orientacion", ["vertical", "horizontal", "frontal"])
def test_los_herrajes_de_las_reglas_llevan_el_modelo(cargadas, orientacion, tmp_path):
    r = calcular({**REFS, "orientacion": orientacion})
    m = malla_3d(r)
    etiquetas = {f.label for f in m.faces}
    # ya no se dibujan los simplificados
    assert not {"Esquinero", "Rueda", "Manija", "Cierre"} & etiquetas
    cantidad = {}
    for p in m.modelos:
        cantidad[p.nombre] = cantidad.get(p.nombre, 0) + 1
    nombre = {f["ref"]: f["nombre"] for f in C.filas_actuales()}
    hay = {h.ref: h.cantidad for h in r.herrajes if h.ref in REFS.values()}
    assert set(hay) >= {"L905/915K", "H7149Z", "C1374", "W0990-V6", "W0985-V6"}
    assert cantidad == {nombre[ref]: n for ref, n in hay.items()}     # uno por cada pieza de la lista
    # el STEP del case los lleva enteros
    res = exportar_step(r, str(tmp_path / "case.step"))
    assert not [a for a in res.avisos if "modelo" in a]


def test_cada_modelo_queda_en_su_lugar(cargadas):
    r = calcular({**REFS, "orientacion": "vertical"})
    m = malla_3d(r)
    nombre = {f["ref"]: f["nombre"] for f in C.filas_actuales()}
    X, Y, Z = (r.valores[k] for k in ("ext_ancho", "ext_prof", "ext_alto"))
    # esquineros: abrazan las ocho puntas, apenas por fuera
    P = _puntos(m, nombre["C1374"])
    assert P.min(axis=0) == pytest.approx((-6, -6, -6), abs=3)
    assert P.max(axis=0) == pytest.approx((X + 6, Y + 6, Z + 6), abs=3)
    # manijas: en el centro de su calado, con el ala por fuera y la cubeta para adentro
    k = [c for c in r.calados if c.tipo == "manija" and c.panel == "cuerpo_izq"]
    caras = [mp for mp in m.modelos if mp.nombre == nombre["H7149Z"]]
    assert k and len(caras) == 2
    izq = [f for f in m.faces if f.label == nombre["H7149Z"] and max(p.x for p in f.vertices) < X / 2]
    Q = np.array([(p.x, p.y, p.z) for f in izq for p in f.vertices])
    assert Q[:, 0].min() == pytest.approx(-1.2, abs=0.05) and Q[:, 0].max() == pytest.approx(14, abs=0.05)
    assert (Q.max(axis=0) - Q.min(axis=0))[1:] == pytest.approx((160, 106), abs=0.1)
    # ruedas: debajo del case, con la placa centrada en sus agujeros (y no la pieza entera)
    for (cx, cy), mp in zip(r.valores["geo"]["ruedas"],
                            [x for x in m.modelos if x.nombre in (nombre["W0990-V6"], nombre["W0985-V6"])]):
        assert mp.matriz[:3, 3] == pytest.approx((cx, cy, 0), abs=0.1)
    R = _puntos(m, nombre["W0990-V6"])
    assert R[:, 2].min() == pytest.approx(-125, abs=0.1) and R[:, 2].max() == pytest.approx(0, abs=0.1)


@pytest.mark.parametrize("estilo", ["funda", "inclinado", "slam", "plegable"])
def test_tambien_en_las_otras_formas(cargadas, estilo):
    r = calcular({**REFS, "forma": estilo})
    m = malla_3d(r)
    nombre = {f["ref"]: f["nombre"] for f in C.filas_actuales()}
    assert nombre["C1374"] in {p.nombre for p in m.modelos}
    assert not {"Esquinero", "Rueda", "Manija"} & {f.label for f in m.faces}


def test_sin_modelos_se_dibuja_como_antes():
    r = calcular(REFS)
    m = malla_3d(r)
    assert not m.modelos and {"Esquinero", "Rueda", "Manija", "Cierre"} <= {f.label for f in m.faces}


def test_falta_el_archivo_avisa(cargadas):
    import os
    fila = next(f for f in C.filas_actuales() if f["ref"] == "C1374")
    os.remove(modelos3d.ruta(fila["datos"]["modelo"]))
    modelos3d._memoria.clear()
    r = calcular(REFS)
    assert sum("modelo 3D" in a for a in r.avisos) == 1
    assert "Esquinero" in {f.label for f in malla_3d(r).faces}


def test_carga_un_zip_y_dice_lo_que_no_reconoce(tmp_path):
    _step(tmp_path / "a.step", MANIJA)
    z = tmp_path / "H7149Z.zip"
    with zipfile.ZipFile(z, "w") as f:
        f.write(tmp_path / "a.step", "../part_123.step")
    raro = _step(tmp_path / "cosa.step", MANIJA)
    roto = tmp_path / "C1374.step"
    roto.write_text("nada")
    vacio = tmp_path / "vacio.zip"
    with zipfile.ZipFile(vacio, "w") as f:
        f.writestr("leeme.txt", "hola")
    filas = [dict(f) for f in C.filas_actuales()]
    r = modelos3d.cargar_varios([str(z), raro, str(roto), str(vacio)], filas, C.CON_MODELO)
    assert ("a.step" not in str(r.cargados)) and "H7149Z" in [ref for _a, ref in r.cargados]
    assert r.sin_articulo == ["cosa.step"] and len(r.errores) == 2
    fila = next(f for f in filas if f["ref"] == "H7149Z")
    assert fila["datos"]["modelo_frente"] == "+Z" and fila["datos"]["modelo_adentro"] == 14


def test_ventana_del_catalogo_y_selector(tmp_path, monkeypatch):
    from PySide6.QtWidgets import QApplication, QMessageBox
    QApplication.instance() or QApplication([])
    from flightcase.ui.widgets.catalogo_widget import CatalogoDialog
    monkeypatch.setattr(QMessageBox, "information", lambda *a, **k: None)
    d = CatalogoDialog(categoria="cierre")
    d.cmb_marca.setCurrentIndex(d.cmb_marca.findData("Penn Elcom"))
    visibles = [d.filas[i]["ref"] for r, i in enumerate(d._indices) if not d.tabla.isRowHidden(r)]
    assert "L905/915K" in visibles and "08-1600" not in visibles
    r = d.modelos_3d([_step(tmp_path / "L905-915K.step", CIERRE)])
    assert {ref for _a, ref in r.cargados} == {"L905/915K", "L905/915Z"}
    assert d.cmb_marca.currentData() == "Penn Elcom"      # sigue el filtro
    d.close()

    from flightcase.ui.widgets.taller_widget import TallerWidget
    w = TallerWidget()
    antes = w.editores["ref_cierre"].valor()
    w.cmb_marca.setCurrentIndex(w.cmb_marca.findData("Penn Elcom"))
    combo = w.editores["ref_cierre"].widget
    refs = [combo.itemData(i) for i in range(combo.count())]
    assert "L905/915K" in refs and set(refs) - {"", antes} <= {
        f["ref"] for f in C.filas_actuales() if f.get("proveedor") == "Penn Elcom"}
    assert w.editores["ref_cierre"].valor() == antes      # filtrar no cambia lo elegido
    # la marca no tiene bisagras: esa lista queda completa
    assert w.editores["ref_bisagra"].widget.findData("08-2602") >= 0
    h = w.herrajes
    h.cmb_marca.setCurrentIndex(h.cmb_marca.findData("Penn Elcom"))
    refs = [h.cmb_ref.itemData(i) for i in range(h.cmb_ref.count())]
    assert "H7149Z" in refs and "08-3412" not in refs
    w.close()


# cazoleta en dos mitades que se tocan en la junta: la del cuerpo (65 mm) lleva la mariposa
PARTIDO = [(-51, -52, 0, 51, 13, 1.2), (-39, -41, -13, 39, 13, 0), (-51, 13, 0, 51, 52, 1.2), (-39, 13, -13, 39, 41, 0)]


@pytest.mark.parametrize("orden,signos", [((0, 1, 2), (1, 1, 1)), ((0, 1, 2), (-1, -1, 1)), ((1, 0, 2), (1, -1, 1)),
                                          ((1, 0, 2), (-1, 1, 1)), ((2, 0, 1), (1, 1, 1))])
def test_el_cierre_va_con_la_tapa_arriba(tmp_path, orden, signos):
    m = _malla(tmp_path, _girar(PARTIDO, orden, signos))
    f = {"ref": "X", "categoria": "cierre", "datos": {"tipo": "embutido"}}
    modelos3d.poner_modelo(f, "x.step", m)
    d = f["datos"]
    assert d["modelo_adentro"] == 13
    M = modelos3d.orientacion(m, d["modelo_frente"], 13, float(d.get("modelo_giro", 0)))
    q = m.vertices @ M[:3, :3].T + M[:3, 3]
    # la junta queda 13 mm arriba del centro: la mitad más chica, la de la tapa, va hacia arriba
    assert np.isclose(q[:, 1], 13, atol=0.01).any() and not np.isclose(q[:, 1], -13, atol=0.01).any()
