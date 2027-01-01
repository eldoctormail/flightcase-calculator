"""Artículos libres y notas en la lista, espejar una cara entera, alinear y medir desde el borde."""
import csv

import pytest

from flightcase.taller import modelo as M
from flightcase.taller import produccion


LIBRES = [["Cinta doble faz", 2.5, 0.2, "para la espuma | alta"], ["Candado", 1, 0, ""]]
NOTAS = [["Pedir la placa negra de los dos lados"], ["Llamar antes de ir"]]


@pytest.fixture(scope="module")
def qapp():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


@pytest.fixture
def w(qapp):
    from flightcase.ui.widgets.taller_widget import TallerWidget
    return TallerWidget()


@pytest.mark.parametrize("P", [{}, {"forma": "inclinado"}])
def test_articulos_libres_y_notas(P):
    antes = M.calcular(P)
    res = M.calcular(dict(P, articulos_libres=LIBRES, notas=NOTAS))
    libres = [h for h in res.herrajes if h.nombre in ("Cinta doble faz", "Candado")]
    assert [(h.cantidad, h.ref) for h in libres] == [(3, ""), (1, "")]
    assert res.avisos == antes.avisos                 # no reclama que no estén en el catálogo
    assert res.valores["notas"] == ["Pedir la placa negra de los dos lados", "Llamar antes de ir"]
    a, b = antes.valores["peso"], res.valores["peso"]
    assert b.total - a.total == pytest.approx(0.6, abs=0.01)
    assert "Candado" in b.sin_dato


def test_salen_en_el_csv(tmp_path):
    res = M.calcular(dict(articulos_libres=LIBRES, notas=NOTAS, cantidad_cases=2))
    produccion.exportar(res, str(tmp_path), pdf=False, instructivo=False, step=False, planos=False, etiquetas=False)
    filas = list(csv.reader((tmp_path / "materiales.csv").open(encoding="utf-8-sig"), delimiter=";"))
    assert ["", "Cinta doble faz", "6", "para la espuma | alta"] in filas
    assert filas[-2:] == [["", "Nota", "", "Pedir la placa negra de los dos lados"], ["", "Nota", "", "Llamar antes de ir"]]


def test_se_cargan_en_la_tabla(w):
    w.set_params({"articulos_libres": LIBRES, "notas": NOTAS})
    assert w.params["articulos_libres"] == LIBRES and w.params["notas"] == NOTAS
    textos = [w.tabla_herrajes.item(r, 0).text() for r in range(w.tabla_herrajes.rowCount())]
    assert "Candado" in textos and textos[-2:] == ["Nota", "Nota"]


PLACA = "08-3481"


def test_espejar_la_cara_entera(w):
    w.set_params({"herrajes_manuales": [[PLACA, "izq", 120, 150], ["Cartel", "izq", 200, 90, 0, 0, 60, 30],
                                        ["Cartel", "der", 50, 50, 0, 0, 60, 30], ["Cartel", "frente", 200, 90, 0, 0, 60, 30]],
                  "herrajes_auto": [["manija:izq:0", 15, 0]]})
    h = w.herrajes
    h.set_cara("izq")
    ancho = h.cara_actual().ancho
    h.btn_espejar_cara.click()
    filas = h.filas
    assert [(f.ref, f.x, f.y) for f in filas if f.cara == "der"] == [(PLACA, ancho - 120, 150), ("Cartel", ancho - 200, 90)]
    assert len([f for f in filas if f.cara == "izq"]) == 2 and len([f for f in filas if f.cara == "frente"]) == 1
    items = {a.id: a for a in w.resultado.valores["herrajes_auto"].items}
    x = lambda i, c: [f["x"] for f in h._automaticos(h.caras[c]) if f["idx"] == i][0]
    assert items["manija:der:0"].movido and x("manija:der:0", "der") == pytest.approx(ancho - x("manija:izq:0", "izq"))
    assert h.cara_actual().id == "der"
    w.deshacer()
    assert len(w.params["herrajes_manuales"]) == 4


def test_espejar_no_va_donde_no_hay_cara_de_enfrente(w):
    w.set_params({"forma": "inclinado"})
    from flightcase.taller.herrajes_manuales import opuesta
    for c in w.herrajes.caras:
        w.herrajes.set_cara(c)
        assert w.herrajes.btn_espejar_cara.isEnabled() == (opuesta(c) in w.herrajes.caras)


def test_alinear_y_repartir(w):
    w.set_params({"herrajes_manuales": [[PLACA, "frente", 100, 150], [PLACA, "frente", 130, 170], [PLACA, "frente", 400, 190]]})
    h = w.herrajes
    h.elegir("mano:1")
    h._llenar_alinear()
    assert any("los 3 de su clase" in a.text() for a in h.menu_alinear.actions())
    h.repartir("x")
    assert [f.x for f in h.filas] == [100, 250, 400] and [f.y for f in h.filas] == [150, 170, 190]
    h.alinear_con(0, "y")
    assert h.filas[1].y == 150 and h.filas[1].x == 250
    h.centrar("x")
    c = h.cara_actual()
    assert h.filas[1].x == pytest.approx(c.ancho / 2)
    h.centrar("y")
    r = c.rect_a_vista(c.rect_panel(c.panel("cuerpo_frente")))
    assert h.filas[1].y == pytest.approx((r[1] + r[3]) / 2)


def test_medir_desde_el_borde(w):
    w.set_params({"ref_manija": "08-34082"})
    h = w.herrajes
    h.elegir("manija:izq:0")
    f = h.lienzo._item("manija:izq:0")
    cx, cy = f["x"], f["y"]
    assert h.sp_x.value() == pytest.approx(cx, abs=0.06)
    h.cmb_desde.setCurrentIndex(h.cmb_desde.findData("herraje"))
    assert (h.sp_x.value(), h.sp_y.value()) == pytest.approx(f["rect"][:2], abs=0.06)
    h.cmb_desde.setCurrentIndex(h.cmb_desde.findData("calado"))
    k = next(k for k in w.resultado.calados if k.auto == "manija:izq:0")
    medio = (k.alto if h.cara_actual().giro % 2 else k.ancho) / 2
    assert h.sp_x.value() == pytest.approx(cx - medio, abs=0.06)
    h.sp_x.setValue(h.sp_x.value() + 10)              # lo escrito es del borde; se corre el herraje entero
    f = h.lienzo._item("manija:izq:0")
    assert f["x"] == pytest.approx(cx + 10, abs=0.06) and f["y"] == pytest.approx(cy, abs=0.06)


def test_medir_desde_el_borde_no_corre_al_girar(w):
    w.set_params({"herrajes_manuales": [["08-34082", "frente", 200.33, 150.27]]})
    h = w.herrajes
    h.cmb_desde.setCurrentIndex(h.cmb_desde.findData("calado"))
    h.elegir("mano:0")
    h.cmb_giro.setCurrentIndex(1)
    assert (h.filas[0].x, h.filas[0].y, h.filas[0].giro) == (200.33, 150.27, 90)


def test_medir_desde_en_el_cuadro_del_3d(w):
    w.set_params({"herrajes_manuales": [["Cartel", "frente", 200, 150, 0, 0, 60, 30]]})
    w.elegir_pieza("mano:0")
    ph = w.panel_herraje
    ph.cmb_desde.setCurrentIndex(1)
    ph.cmb_desde.activated.emit(1)
    assert (ph.sp_x.value(), ph.sp_y.value()) == (170, 135)
    ph.sp_x.setValue(100)
    assert w.params["herrajes_manuales"][0][2] == 130


def test_hojas_de_materiales(tmp_path):
    """Con muchas filas la lista sigue en otra hoja, y las notas no pisan la tabla."""
    libres = [[f"Artículo {i}", 1, 0, ""] for i in range(40)]
    from flightcase.taller.planos import generar as gen
    d = produccion.datos(M.calcular(dict(articulos_libres=libres, notas=NOTAS)))
    assert len(d["herrajes"]) > 40 and d["notas"] == [n[0] for n in NOTAS]
    assert gen.FILAS_MATERIALES * gen.ALTO_FILA_MATERIALES < 0.78
