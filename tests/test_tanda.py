"""Varios cases cortados juntos, y el stock de retazos, barras y herrajes."""

import os

import pytest

from flightcase.taller import placas as P
from flightcase.taller import stock as S
from flightcase.taller import tanda as T
from flightcase.taller.modelo import calcular


@pytest.fixture(autouse=True)
def _sin_stock():
    S.guardar(S.vacio())
    yield
    S.guardar(S.vacio())


@pytest.fixture(scope="module")
def cases():
    return [T.CaseDeTanda("Baúl", calcular({}), 2), T.CaseDeTanda("Rack", calcular({"int_ancho": 482, "ruedas": 4}))]


def _piezas_ok(placas):
    for pl in placas:
        pz = pl["piezas"]
        for i, a in enumerate(pz):
            assert a["x"] >= 0 and a["y"] >= 0 and a["x"] + a["dw"] <= pl["L"] + 1e-6 and a["y"] + a["dh"] <= pl["A"] + 1e-6
            for b in pz[i + 1:]:
                assert (a["x"] + a["dw"] <= b["x"] + 1e-6 or b["x"] + b["dw"] <= a["x"] + 1e-6
                        or a["y"] + a["dh"] <= b["y"] + 1e-6 or b["y"] + b["dh"] <= a["y"] + 1e-6)


def test_junta_todas_las_piezas(cases):
    t = T.armar(cases)
    solas = [T.armar([c]) for c in cases]
    assert sum(len(p["piezas"]) for p in t.placas) == sum(len(p["piezas"]) for s in solas for p in s.placas)
    assert len(t.placas) <= sum(len(s.placas) for s in solas)
    assert sum(len(b["tramos"]) for b in t.barras) == sum(len(b["tramos"]) for s in solas for b in s.barras)
    _piezas_ok(t.placas)
    esq = next(c for c in t.compras if c["material"].startswith("Esquinero"))
    assert esq["necesita"] == esq["comprar"] == 24
    assert len({pz["dxf"] for pz in t.piezas}) == len(t.piezas) == len({pz["num"] for pz in t.piezas})


def test_primero_los_retazos_y_solo_lo_que_falta(cases):
    st = {"retazos": [dict(material="fenólico  9 MM", largo=1500, ancho=1200, cantidad=1), dict(material="Otra", largo=2000, ancho=1000)],
          "barras": [dict(perfil="Ángulo 30x30x1.5", largo=600, cantidad=2)],
          "herrajes": [dict(nombre="Esquinero bola", ref="", cantidad=10)]}
    t = T.armar(cases, st)
    usados = [p for p in t.placas if p.get("retazo")]
    assert [(p["L"], p["A"]) for p in usados] == [(1500, 1200)]
    _piezas_ok(t.placas)
    assert sum(1 for b in t.barras if b["retazo"]) == 2
    for b in t.barras:
        assert sum(x["largo"] for x in b["tramos"]) + b["sobra"] <= b["largo"] + 1e-6
    esq = next(c for c in t.compras if c["material"].startswith("Esquinero"))
    assert (esq["hay"], esq["comprar"]) == (10, 14)
    s2 = S.despues_de(st, t)
    assert not any(f["largo"] == 1500 for f in s2["retazos"]) and any(f["material"] == "Otra" for f in s2["retazos"])
    assert s2["herrajes"] == [] and not any(f["largo"] == 600 for f in s2["barras"])


def test_retazo_chico_no_molesta():
    pls, no = P.optimizar_con_retazos([dict(num=1, w=500, h=400)], 2440, 1220, 4, 10, True, [(300, 300)])
    assert len(pls) == 1 and not pls[0].get("retazo") and not no


def test_tramo_justo_del_stock():
    bs = T._cortar([dict(largo=500.0), dict(largo=497.0)], 6000, 3, [1000.0])
    assert len(bs) == 1 and bs[0]["retazo"] and bs[0]["sobra"] == 0


def test_stock_guarda_limpio():
    S.guardar({"retazos": [dict(material=" MDF ", largo="400", ancho="1000,5", cantidad="2"), dict(material="MDF", largo=1000.5, ancho=400),
                           dict(material="", largo=5, ancho=5)], "barras": "x"})
    assert S.cargar()["retazos"] == [dict(material="MDF", largo=1000.5, ancho=400.0, cantidad=3)]


def test_exportar(cases, tmp_path):
    t = T.armar(cases, {"retazos": [dict(material="Fenólico 9 mm", largo=1500, ancho=1200)]})
    rutas = T.exportar(t, str(tmp_path))
    nombres = {os.path.basename(r) for r in rutas}
    assert {"compras.csv", "placas.csv", "piezas.csv", "barras.csv", "tanda.pdf", "etiquetas.pdf"} <= nombres
    assert len(t.etiquetas) == sum(len(p["piezas"]) for p in t.placas)
    dxf = next((tmp_path / "dxf" / "placas").glob("placa_01*.dxf")).read_text(encoding="utf-8")
    assert "-P" in dxf
    assert "retazo del stock" in (tmp_path / "placas.csv").read_text(encoding="utf-8-sig")
    assert all(os.path.exists(r) for r in rutas)


def test_ventana(cases, tmp_path):
    from flightcase.ui.widgets.tanda_widget import StockDialog, TandaDialog
    (tmp_path / "uno.scad").write_text("int_ancho = 500;\nflightcase();\n", encoding="utf-8")
    dlg = TandaDialog(None, T.CaseDeTanda("abierto", cases[0].res))
    dlg.agregar([str(tmp_path / "uno.scad")])
    assert dlg.tabla.rowCount() == 2 and "aparte" in dlg.lbl.text()
    dlg.tabla.cellWidget(1, 2).setValue(3)
    assert dlg.tanda.cases[1].cantidad == 3
    assert dlg.dar_por_cortada(confirmar=False) and not dlg.dar_por_cortada(confirmar=False)
    assert S.cargar()["retazos"]
    st = StockDialog(None, cases[0].res)
    assert st.tablas["retazos"].rowCount() == len(S.cargar()["retazos"])
    st.agregar("herrajes", dict(nombre="Esquinero bola", cantidad=5))
    st.accept()
    assert S.cargar()["herrajes"] == [dict(nombre="Esquinero bola", ref="", cantidad=5)]
