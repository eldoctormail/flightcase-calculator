"""Herrajes de las reglas movidos o eliminados por el usuario (herrajes_auto)."""

import pytest

from flightcase.taller import herrajes_auto as ha
from flightcase.taller import herrajes_manuales as hm
from flightcase.taller.geometria import malla_3d
from flightcase.taller.modelo import calcular
from flightcase.taller.planos import generar as gen
from flightcase.taller.planos import instructivo as ins
from flightcase.taller.produccion import datos, exportar
from flightcase.taller.scad import escribir_proyecto, leer_asignaciones

MANIJA = "08-34082"
CIERRE = "08-17373S"


@pytest.fixture(scope="module")
def qapp():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


def _cant(r, texto):
    return sum(h.cantidad for h in r.herrajes if texto in h.nombre.lower())


def _de(lista, id_):
    return [x for x in lista if x.auto == id_]


def test_cambios_y_poner():
    P = {"herrajes_auto": [["rueda:0", 5, 0, 0], ["rueda:0", 7, 0], "mal", ["pie:1", 0, 0, 0], ["pie:2", 0, 0, 1]]}
    c = ha.cambios(P)
    assert set(c) == {"rueda:0", "pie:2"} and c["rueda:0"].dx == 7 and c["pie:2"].quitar
    filas = ha.poner(P["herrajes_auto"], ha.Cambio("rueda:0"))
    assert not any(f[0] == "rueda:0" for f in filas)
    texto = escribir_proyecto({"herrajes_auto": [["rueda:0", 5.5, 0, 0]]}, {"herrajes_auto": []})
    assert leer_asignaciones(texto) == {"herrajes_auto": [["rueda:0", 5.5, 0, 0]]}


def test_mover_y_eliminar_manija():
    base = calcular()
    r = calcular({"herrajes_auto": [["manija:izq:0", 30, -12, 0], ["manija:der:0", 0, 0, 1]]})
    a, b = _de(base.calados, "manija:izq:0")[0], _de(r.calados, "manija:izq:0")[0]
    assert (b.cx - a.cx, b.cy - a.cy) == (30, -12)
    assert not _de(r.calados, "manija:der:0")
    assert _cant(base, "manija") == 2 and _cant(r, "manija") == 1
    assert _cant(r, "remache") < _cant(base, "remache")
    assert len(malla_3d(r).calados) == len(malla_3d(base).calados) - 1
    # los dos laterales dejan de ser la misma pieza
    ids = [p["ids"] for p in gen.agrupar_piezas(datos(r))]
    assert ["cuerpo_izq", "cuerpo_der"] in [p["ids"] for p in gen.agrupar_piezas(datos(base))]
    assert ["cuerpo_izq"] in ids and ["cuerpo_der"] in ids


def test_girar_manija():
    base = calcular()
    r = calcular({"herrajes_auto": [["manija:izq:0", 0, 0, 0, 1]]})
    a, b = _de(base.calados, "manija:izq:0")[0], _de(r.calados, "manija:izq:0")[0]
    assert (a.ancho, a.alto) == (b.alto, b.ancho) and (a.cx, a.cy) == (b.cx, b.cy)


@pytest.mark.parametrize("orientacion", ["vertical", "horizontal", "frontal"])
@pytest.mark.parametrize("tapas", [1, 2])
def test_cierres_en_cuerpo_y_tapa(orientacion, tapas):
    p = dict(orientacion=orientacion, tapas=tapas, ref_cierre=CIERRE, cierres_laterales="si", int_prof=600)
    base = calcular(p)
    a = base.valores["herrajes_auto"].quedan("cierre")[0]
    r = calcular(dict(p, herrajes_auto=[[a.id, 20, 99, 0]]))         # 99: a lo alto no se corre
    ma, mb = _de(base.marcas, a.id), _de(r.marcas, a.id)
    assert len(ma) == len(mb) == 2
    for x, y in zip(ma, mb):
        assert y.x - x.x == pytest.approx(20) and y.y == x.y
    assert _de(r.calados, a.id)[0].cx - _de(base.calados, a.id)[0].cx == pytest.approx(20)
    q = calcular(dict(p, herrajes_auto=[[a.id, 0, 0, 1]]))
    assert not _de(q.marcas, a.id) and not _de(q.calados, a.id)
    assert _cant(q, "cierre") == _cant(base, "cierre") - 1


def test_ruedas_con_freno_fijas_y_bulones():
    p = {"ruedas": 4, "rueda_frenos": 2, "rueda_fijas": 2}
    base = calcular(p)
    r = calcular(dict(p, herrajes_auto=[["rueda:0", 0, 0, 1], ["rueda:3", -15, 10, 0]]))
    assert _cant(base, "bulón") == 16 and _cant(r, "bulón") == 12
    assert _cant(r, "con freno") == 1 and _cant(r, "fija") == 2
    assert r.valores["geo"]["ruedas_tipos"] == ["freno", "fija", "fija"]
    assert len(r.valores["geo"]["ruedas"]) == 3
    assert len([c for c in r.calados if c.tipo == "agujero"]) == 12
    a, b = _de(base.calados, "rueda:3"), _de(r.calados, "rueda:3")
    assert all((y.cx - x.cx, y.cy - x.cy) == pytest.approx((-15, 10)) for x, y in zip(a, b))
    ninguna = calcular(dict(p, herrajes_auto=[[f"rueda:{i}", 0, 0, 1] for i in range(4)]))
    assert _cant(ninguna, "rueda") == 0 and _cant(ninguna, "bulón") == 0 and ninguna.info["ruedas"][0] == "0"


@pytest.mark.parametrize("extra", [{"base_suelta": True}, {"base_ruedas": [500, 300, 18]}, {"cazoletas": True},
                                   {"orientacion": "frontal", "base_ruedas": [560, 340, 18]}])
def test_ruedas_en_base_y_cazoletas(extra):
    p = dict(ruedas=4, **extra)
    base = calcular(p)
    r = calcular(dict(p, herrajes_auto=[["rueda:1", 6, -4, 0], ["rueda:2", 0, 0, 1]]))
    a, b = _de(base.calados, "rueda:1"), _de(r.calados, "rueda:1")
    assert a and len(a) == len(b)
    assert all((y.cx - x.cx, y.cy - x.cy) == pytest.approx((6, -4)) for x, y in zip(a, b))
    assert not _de(r.calados, "rueda:2") and not _de(r.marcas, "rueda:2")
    it = r.valores["herrajes_auto"].item("rueda:1")
    assert it is not None and not it.copiable
    malla_3d(r)


def test_pies_y_platos():
    p = {"ruedas": 4, "encastres": True, "pies": 4}
    r = calcular(dict(p, herrajes_auto=[["pie:0", 10, 10, 0], ["pie:1", 0, 0, 1], ["plato:2", 0, 0, 1]]))
    assert _cant(r, "pie de goma") == 3 and _cant(r, "plato") == 3
    assert len(r.valores["geo"]["pies"]) == 3
    assert any("platos de apilado" in a and "1 rueda" in a for a in r.avisos)


def test_la_posicion_calculada_se_puede_recuperar_con_material_por_panel():
    """El corrimiento no cambia dónde dice el registro que va el herraje según la regla."""
    p = {"paneles_material": [["cuerpo_frente", "", 18, "Fenólico"]]}
    base = calcular(p).valores["herrajes_auto"].item("manija:der:0")
    a = calcular(dict(p, herrajes_auto=[["manija:der:0", 25, 5, 0]]))
    it = a.valores["herrajes_auto"].item("manija:der:0")
    assert (it.x - it.dx, it.y - it.dy) == pytest.approx((base.x, base.y))
    c = _de(a.calados, "manija:der:0")[0]
    assert (c.cx, c.cy) == pytest.approx((it.x, it.y))


@pytest.mark.parametrize("orientacion", ["vertical", "horizontal", "frontal"])
def test_vista_ida_y_vuelta_y_enfrente(orientacion):
    r = calcular({"orientacion": orientacion, "acceso_lateral": 150 if orientacion == "frontal" else 0, "ruedas": 4,
                  "bisagras": 2})
    caras = hm.caras(r)
    reg = r.valores["herrajes_auto"]
    for a in reg.items:
        cara, p = ha.cara_de(caras, a)
        assert cara is not None
        x, y = ha.en_vista(cara, p, a)
        c = ha.cambio_para(cara, p, a, x, y)
        assert c.vacio
        if a.tipo in ("cierre", "bisagra", "cierre_acceso"):      # el centro está sobre la junta
            fu, fv = cara.a_cara(x, y)
            assert min(abs(fv - j["fv"]) if j["horizontal"] else abs(fu - j["fu"]) for j in cara.juntas) < 0.01
    m = reg.quedan("manija")[0]
    P = {"orientacion": orientacion, "herrajes_auto": [[m.id, 11, 7, 0]]}
    r = calcular(P)
    a = r.valores["herrajes_auto"].item(m.id)
    c = ha.igualar_enfrente(hm.caras(r), a, r.valores["herrajes_auto"].items)
    P["herrajes_auto"].append(c.fila())
    r = calcular(P)
    caras = hm.caras(r)
    vistas = [(cara, *ha.en_vista(cara, p, q)) for q in (a, r.valores["herrajes_auto"].item(c.id))
              for cara, p in [ha.cara_de(caras, q)]]
    assert vistas[0][1] == pytest.approx(vistas[0][0].ancho - vistas[1][1]) and vistas[0][2] == pytest.approx(vistas[1][2])


def test_avisos_de_lo_movido():
    assert not any("(movido)" in a for a in calcular({"herrajes_auto": [["manija:izq:0", 5, 0, 0]]}).avisos)
    r = calcular({"herrajes_auto": [["manija:izq:0", -190, 0, 0], ["cierre:c1:frente:0", -200, 0, 0]]})
    assert any("Manija 1" in a and "(movido)" in a for a in r.avisos)
    assert any("Cierre 1" in a and "(movido)" in a for a in r.avisos)
    assert r.valores["herrajes_auto"].avisos["manija:izq:0"]
    assert calcular({"manijas": False, "herrajes_auto": [["manija:izq:0", 5, 0, 0]]}).valores["herrajes_auto"].sin_uso


def test_planos_e_instructivo(tmp_path):
    r = calcular({"ruedas": 4, "encastres": True, "manijas_n": 2, "int_prof": 700, "ref_cierre": CIERRE,
                  "herrajes_auto": [["manija:izq:1", 0, 0, 1], ["rueda:0", 0, 0, 1], ["plato:0", 0, 0, 1],
                                    ["cierre:c1:frente:0", 15, 0, 0]]})
    d = datos(r)
    pasos = " ".join(t for p in ins.armar_pasos(d, gen.agrupar_piezas(d)) for t in p["texto"])
    assert "(12 en total)" in pasos and "insertá los 3 platos" in pasos and "Calados de manija:" in pasos
    paq = exportar(r, str(tmp_path), instructivo=False)
    assert any(a.endswith("planos.pdf") for a in paq.archivos)


def test_todo_eliminado(tmp_path):
    p = {"ruedas": 4, "encastres": True, "pies": 4, "bisagras": 2, "cierres_laterales": "si"}
    todos = [[a.id, 0, 0, 1] for a in calcular(p).valores["herrajes_auto"].items]
    r = calcular(dict(p, herrajes_auto=todos))
    assert not r.calados and not r.marcas
    malla_3d(r)
    d = datos(r)
    assert ins.armar_pasos(d, gen.agrupar_piezas(d))


def test_pestana_mueve_elimina_y_restaura(qapp):
    from flightcase.ui.widgets import TallerWidget
    w = TallerWidget()
    h = w.herrajes
    h.set_cara("izq")
    f = next(q for q in h.lienzo.autos if q["idx"] == "manija:izq:0")
    assert h.lienzo._en(f["x"], f["y"]) == "manija:izq:0"
    h.lienzo.seleccionado.emit("manija:izq:0")
    h.lienzo.movido.emit("manija:izq:0", f["x"] + 40, f["y"] - 10)
    assert w.params["herrajes_auto"] == [["manija:izq:0", 40, -10, 0]]
    assert h.sel == "manija:izq:0" and h.sp_x.value() == pytest.approx(f["x"] + 40)
    h.sp_x.setValue(f["x"] + 20)
    assert w.params["herrajes_auto"] == [["manija:izq:0", 20, -10, 0]]
    h.espejar()
    assert sorted(w.params["herrajes_auto"]) == [["manija:der:0", -20, -10, 0], ["manija:izq:0", 20, -10, 0]]
    h.girar()
    assert ["manija:izq:0", 20, -10, 0, 1] in w.params["herrajes_auto"]
    h.quitar()
    assert ["manija:izq:0", 0, 0, 1] in w.params["herrajes_auto"] and h.botones["restaurar"].isEnabled()
    assert not h.botones["quitar"].isEnabled()
    h.restaurar()
    assert w.params["herrajes_auto"] == [["manija:der:0", -20, -10, 0]]
    h.restaurar_todos()
    assert w.params["herrajes_auto"] == [] and not h.botones["restaurar_todos"].isEnabled()
    # reemplazar: sale el automático y queda uno a mano en su lugar, en un solo paso
    h.cmb_ref.setCurrentIndex(h.cmb_ref.findData(MANIJA))
    pasos = len(w._deshacer)
    h.reemplazar()
    assert w.params["herrajes_auto"] == [["manija:izq:0", 0, 0, 1]]
    assert w.params["herrajes_manuales"][0][:4] == [MANIJA, "izq", round(f["x"], 2), round(f["y"], 2)]
    assert len(w._deshacer) == pasos + 1
    w.deshacer()
    assert w.params["herrajes_auto"] == [] and w.params["herrajes_manuales"] == []


def test_arrastrar_un_cierre_solo_a_lo_largo(qapp):
    from PySide6.QtCore import QEvent, QPointF, Qt
    from PySide6.QtGui import QMouseEvent
    from flightcase.ui.widgets import TallerWidget
    w = TallerWidget()
    h = w.herrajes
    h.set_cara("frente")
    L = h.lienzo
    L.resize(800, 500)
    L.iman = False
    f = next(q for q in L.autos if q["idx"] == "cierre:c1:frente:0")

    def ev(tipo, p, boton=Qt.LeftButton):
        return QMouseEvent(tipo, p, p, boton, Qt.LeftButton, Qt.NoModifier)
    L.mousePressEvent(ev(QEvent.MouseButtonPress, L.a_pantalla(f["x"], f["y"])))
    L.mouseMoveEvent(ev(QEvent.MouseMove, L.a_pantalla(f["x"] + 30, f["y"] - 80)))
    L.grab()
    L.mouseReleaseEvent(ev(QEvent.MouseButtonRelease, QPointF()))
    fila = w.params["herrajes_auto"][0]
    assert fila[0] == "cierre:c1:frente:0" and fila[1] == pytest.approx(30, abs=0.1) and fila[2:] == [0, 0]
    # soltarlo donde estaba lo deja como lo calcula la app
    L.movido.emit("cierre:c1:frente:0", f["x"], f["y"])
    assert w.params["herrajes_auto"] == []
    h.quitar()
    L.grab()
