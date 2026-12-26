"""Carga por rueda y equilibrio, plantillas 1:1, qué medir y avisos con enlace."""

import copy
from collections import Counter

import pytest

from flightcase.paths import user_resource
from flightcase.taller import catalogo as C
from flightcase.taller import equilibrio as EQ
from flightcase.taller import por_medir as M
from flightcase.taller import produccion as PR
from flightcase.taller.aviso_destino import destino
from flightcase.taller.modelo import calcular, parametros_por_defecto
from flightcase.taller.planos import plantillas as PL


def _con_peso(kg, x="c", y="c", **p):
    return calcular({"ruedas": 4, "ref_rueda": "08-372151", "ref_rueda_freno": "08-372191",
                     "equipos": [["Peso", 100, 100, 100, kg, x, y, 0]], **p})


def test_carga_por_rueda():
    e = EQ.calcular(_con_peso(100))
    assert len(e.ruedas) == 4 and e.carga == 150
    assert e.por_rueda == pytest.approx(e.total / 3)
    assert e.apoyada == pytest.approx(e.total / 4, rel=0.06)        # centrado
    assert e.admite == pytest.approx(450) and EQ.avisos(e) == []
    assert any("no alcanzan" in a for a in EQ.avisos(EQ.calcular(_con_peso(500))))
    assert any("justas" in a for a in EQ.avisos(EQ.calcular(_con_peso(380))))


def test_peso_corrido():
    e = EQ.calcular(_con_peso(100, 0, 0))
    centrado = EQ.calcular(_con_peso(100))
    assert e.centro[0] < centrado.centro[0] and e.apoyada > e.total / 3 and e.por_rueda == e.apoyada
    assert e.grados < centrado.grados and any("volcar" in a for a in EQ.avisos(e))


@pytest.mark.parametrize("p", [{"forma": f, "ruedas": 4} for f in ("inclinado", "funda", "plegable", "slam", "tabla")]
                         + [{"orientacion": o, "tapas": 2, "ruedas": 4} for o in ("horizontal", "frontal")] + [{}])
def test_equilibrio_en_todos_los_tipos(p):
    r = calcular(p)
    e = EQ.calcular(r)
    if p.get("forma") == "tabla":
        assert e is None and EQ.resumen(e) == ""
        return
    v = r.valores
    assert 0 < e.centro[0] < v["ext_ancho"] and 0 < e.centro[2] < v["ext_alto"] + 200 and EQ.resumen(e)


def test_equipo_sin_peso_se_dice():
    e = EQ.calcular(calcular({"ruedas": 4, "equipos": [["Mixer", 100, 100, 100]]}))
    assert e.sin_peso == ["Mixer"] and "Mixer" in EQ.resumen(e)


def test_reparto_de_hojas():
    assert PL.reparto(150, 200)[1:] == (1, 1)
    for w, h in ((618, 253), (1200, 90), (90, 1200)):
        o, c, f = PL.reparto(w, h)
        uw, uh = PL._util(o)
        assert c * (uw - PL.SOLAPE) + PL.SOLAPE >= w and f * (uh - PL.SOLAPE) + PL.SOLAPE >= h


def test_plantillas_en_tamano_real(tmp_path):
    res = calcular({})
    d = PR.datos(res)
    pz = [p for p in PR.piezas_con_extras(res, d) if p["calados"]]
    n = PL.generar_plantillas(str(tmp_path / "p.pdf"), pz, {}, {p["num"]: p["agujeros"] for p in pz}, "case $x")
    datos = (tmp_path / "p.pdf").read_bytes()
    assert n >= 2 and datos.count(b"/Type /Page ") + datos.count(b"/Type /Page\n") in (0, n)
    o = PL.reparto(pz[0]["w"], pz[0]["h"])[0]
    w, h = (v * 72 / 25.4 for v in PL.HOJA[o])
    assert f"{w:.3f}"[:5].encode() in datos and f"{h:.3f}"[:5].encode() in datos


def test_que_medir_y_confirmar():
    usado = next(f["ref"] for f in C.filas_actuales() if not f["verificado"] and f["categoria"] == "esquinero")
    try:
        lista = M.pendientes([Counter({usado: 8})])
        assert lista[0]["fila"]["ref"] == usado and lista[0]["cases"] == 1
        M.confirmar(usado, {"pata": 47.5, "paso": None})
        f = next(x for x in C.filas_actuales() if x["ref"] == usado)
        assert f["verificado"] and f["datos"]["pata"] == 47.5 and "paso" not in f["datos"]
        assert usado not in {x["fila"]["ref"] for x in M.pendientes([])}
    finally:
        user_resource(C.ARCHIVO).unlink(missing_ok=True)


def test_ventana_que_medir(monkeypatch):
    from PySide6.QtWidgets import QMessageBox

    from flightcase.ui.widgets.medir_widget import MedirDialog
    avisos = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *a, **k: avisos.append(a[2]))
    try:
        dlg = MedirDialog(None, calcular({"ref_esquinero": "08-4018"}), [])
        assert dlg.items[0]["fila"]["ref"] == "08-4018" and "abierto" in dlg.lista.item(0).text()
        n = len(dlg.items)
        dlg.campos["pata"][0].setText("mucho")
        assert not dlg.confirmar() and avisos
        dlg.campos["pata"][0].setText("51,5")
        assert dlg.confirmar() and dlg.cambiado and len(dlg.items) == n - 1
    finally:
        user_resource(C.ARCHIVO).unlink(missing_ok=True)


def test_destino_de_un_aviso():
    P = dict(parametros_por_defecto(), ref_rueda="08-372151")
    res = calcular(P)
    assert destino("NO CORTAR así: en Lateral izq. cuerpo el calado de manija se sale 3 mm", res, P) == ("cuerpo_izq", "manijas")
    assert destino("La rueda 08-372151 es fija", res, P)[1] == "ref_rueda"
    assert destino("La placa de rueda pisa el ángulo: aumentá rueda_margen.", res, P)[1] == "rueda_margen"
    assert destino("Hola", res, P) == (None, None)


def test_clic_en_un_aviso(tmp_path):
    from flightcase.ui.widgets.taller_widget import TallerWidget
    w = TallerWidget()
    w.params.update(copy.deepcopy({"ruedas": 4, "int_ancho": 150}))
    w._cargar_en_editores()
    w.recalcular()
    i = next(i for i, a in enumerate(w.resultado.avisos) if "rueda" in a)
    assert f"href='{i}'" in w.lbl_avisos.text()
    w.ir_al_aviso(i)
    assert w.grupo_actual() == "ruedas"
    assert w.exportar_plantillas(str(tmp_path / "x.pdf")) is None or (tmp_path / "x.pdf").exists()
