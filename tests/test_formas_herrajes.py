"""Herrajes a mano, herrajes automáticos movidos y placa por panel en las formas especiales."""

import pytest

from flightcase.taller import herrajes_auto as ha
from flightcase.taller import herrajes_manuales as hm
from flightcase.taller.geometria import malla_3d
from flightcase.taller.modelo import calcular
from flightcase.taller.produccion import datos

FORMAS = ("inclinado", "funda", "plegable", "slam", "tabla")
MANIJA = "08-34082"


def caso(forma, **kw):
    P = dict(forma=forma, int_ancho=900, int_prof=600, int_alto_cuerpo=500, manijas=True, ruedas=4)
    P.update(kw)
    return calcular(P)


def cant(r, texto):
    return sum(h.cantidad for h in r.herrajes if texto in h.nombre.lower())


def principal(r):
    """Un panel lateral grande (la tabla en la base de ruedas)."""
    return next(c for c in hm.caras(r) if c.id in ("cuerpo_izq", "tabla"))


@pytest.mark.parametrize("forma", FORMAS)
def test_cada_panel_es_una_cara_con_su_aluminio(forma):
    r = caso(forma)
    caras = hm.caras(r)
    assert [c.id for c in caras] == [p.id for p in r.paneles]
    for c in caras:
        for a in c.aluminio:
            assert 0 <= a[0] < a[2] <= c.W + 0.01 and 0 <= a[1] < a[3] <= c.H + 0.01
        x, y = c.a_vista(30, 40)
        assert c.a_cara(x, y) == pytest.approx((30, 40))
    if forma in ("inclinado", "slam", "funda"):
        assert principal(r).aluminio


@pytest.mark.parametrize("forma", FORMAS)
def test_herraje_a_mano_en_una_forma(forma):
    base = caso(forma)
    c = principal(base)
    x, y = c.ancho / 2, c.alto / 3
    r = caso(forma, herrajes_manuales=[[MANIJA, c.id, x, y]])
    k = next(k for k in r.calados if k.tipo == "manija a mano")
    assert k.panel == c.id and c.a_vista(*c.panel_a_cara(c.paneles[0], k.cx, k.cy)) == pytest.approx((x, y))
    refs = lambda q: sum(h.cantidad for h in q.herrajes if h.ref == MANIJA)
    assert refs(r) == refs(base) + 1
    assert cant(r, "remache") > cant(base, "remache")
    assert not [a for a in r.avisos if "todavía no" in a and "herrajes" in a.lower()]
    assert len(malla_3d(r).faces) > len(malla_3d(base).faces)
    assert datos(r)["manuales"][c.id]


def test_manija_que_cae_en_el_canto_inclinado_avisa():
    c = principal(caso("inclinado"))
    lejos = lambda x: caso("inclinado", herrajes_manuales=[[MANIJA, c.id, *c.a_vista(x, c.H - 230)]])
    fuera = [any("se sale del panel" in a for a in lejos(x).avisos) for x in (110, c.W - 80)]
    assert sorted(fuera) == [False, True]       # el lado bajo del trapecio no llega a esa altura


@pytest.mark.parametrize("forma", FORMAS)
def test_mover_y_eliminar_automaticos(forma):
    base = caso(forma)
    reg = base.valores["herrajes_auto"]
    assert len(reg.de_tipo("rueda")) == 4
    a = reg.item("rueda:0")
    r = caso(forma, herrajes_auto=[["rueda:0", 12, 7, 0], ["rueda:3", 0, 0, 1]])
    b = r.valores["herrajes_auto"].item("rueda:0")
    assert (b.x, b.y) == pytest.approx((a.x + 12, a.y + 7))
    assert len([m for m in r.marcas if m.tipo == "rueda"]) == 3
    assert len([c for c in r.calados if c.tipo == "agujero"]) == 12
    assert cant(r, "bulón") == 12 and cant(r, "rueda giratoria") == cant(base, "rueda giratoria") - 1
    malla_3d(r)
    if forma != "tabla":
        q = caso(forma, herrajes_auto=[["manija:izq:0", 0, 0, 1]])
        assert cant(q, "manija") == cant(base, "manija") - 1
        g = caso(forma, herrajes_auto=[["manija:izq:0", 0, 0, 0, 1]]).valores["herrajes_auto"].item("manija:izq:0")
        m = reg.item("manija:izq:0")
        assert (g.w, g.h) == (m.h, m.w)


@pytest.mark.parametrize("forma", ("inclinado", "plegable", "slam"))
def test_cierres_se_corren_por_su_junta(forma):
    base = caso(forma)
    a = next(x for x in base.valores["herrajes_auto"].items if x.tipo == "cierre")
    dx, dy = (15, 0) if a.eje == "x" else (0, 15)
    r = caso(forma, herrajes_auto=[[a.id, dx, dy, 0]])
    b = r.valores["herrajes_auto"].item(a.id)
    assert (b.x if a.eje == "x" else b.y) == pytest.approx((a.x if a.eje == "x" else a.y) + 15)
    de = lambda q: [m for m in q.marcas if m.auto == a.id]
    assert len(de(r)) == len(de(base)) >= 1
    if len(de(base)) == 2:          # la contraparte de la tapa se corre lo mismo
        d = [abs(n.x - m.x) for m, n in zip(de(base), de(r))]
        assert d == pytest.approx([15, 15])
    sin = caso(forma, herrajes_auto=[[a.id, 0, 0, 1]])
    assert not de(sin) and cant(sin, "cierre") == cant(base, "cierre") - 1


def test_avisa_lo_movido_afuera():
    r = caso("slam", herrajes_auto=[["manija:izq:0", 900, 0, 0]])
    assert any("se sale del panel" in a for a in r.avisos)


@pytest.mark.parametrize("forma", ("inclinado", "funda", "plegable", "slam"))
def test_placa_por_panel(forma):
    base = caso(forma)
    t = base.valores["pared"]
    medidas = {p.id: (p.ancho, p.alto) for p in base.paneles}
    # mismo espesor, otro material: no cambia ningún corte
    r = caso(forma, paneles_material=[["cuerpo_izq", "", 0, "Fenólico negro"]])
    assert {p.id: (p.ancho, p.alto) for p in r.paneles} == medidas
    assert r.valores["materiales_paneles"]["cuerpo_izq"].material == "Fenólico negro"
    assert datos(r)["paneles"]["cuerpo_izq"]
    # más gruesa: lo que apoya contra ella se acorta esa diferencia
    r = caso(forma, paneles_material=[["cuerpo_izq", "", t + 3, ""]])
    cambio = {p.id: (round(medidas[p.id][0] - p.ancho, 2), round(medidas[p.id][1] - p.alto, 2)) for p in r.paneles
              if (p.ancho, p.alto) != medidas[p.id]}
    assert all(sorted(v) == [0, 3] for v in cambio.values())
    assert "tapa_izq" not in cambio


def test_slam_piso_grueso_sube_las_paredes():
    base = caso("slam")
    t = base.valores["pared"]
    r = caso("slam", paneles_material=[["piso", "", t + 6, ""]])
    a, b = ({p.id: p for p in q.paneles} for q in (base, r))
    for pid in ("cuerpo_izq", "cuerpo_der", "cuerpo_trasera", "cuerpo_frente"):
        assert b[pid].alto == a[pid].alto - 6 and b[pid].ancho == a[pid].ancho
    # la manija queda en el mismo lugar del case
    ma, mb = (next(k for k in q.calados if k.tipo == "manija" and k.panel == "cuerpo_izq") for q in (base, r))
    assert mb.cy == ma.cy - 6


def test_editor_muestra_los_paneles(_aplicacion_qt):
    from flightcase.ui.widgets.herrajes_2d_widget import HerrajesManualesWidget
    r = caso("slam")
    w = HerrajesManualesWidget()
    w.set_resultado(r, [], "", [])
    assert w.cmb_cara.count() == len(r.paneles)
    w.set_cara("cuerpo_izq")
    a = r.valores["herrajes_auto"].item("manija:izq:0")
    assert ha.igualar_enfrente(list(w.caras.values()), a, r.valores["herrajes_auto"].items) is not None
    assert [d["idx"] for d in w._automaticos(w.cara_actual())] == ["manija:izq:0"]
    cambios = []
    w.cambiado.connect(lambda f, au: cambios.append((f, au)))
    w._movido("manija:izq:0", 300, 250)
    assert cambios[-1][1][0][0] == "manija:izq:0"
