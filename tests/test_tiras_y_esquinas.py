"""Tiras de madera por fuera de una cara y ruedas de esquina en lugar del esquinero."""
import pytest

from flightcase.taller import modelo as M
from flightcase.taller.geometria import malla_3d

BASE = dict(int_ancho=800, int_prof=500, int_alto_cuerpo=450, int_alto_tapa=100)
ESQUINA = "W8375Z"      # de superficie
EMBUTIDA = "08-374505"


def caso(**P):
    return M.calcular(dict(BASE, **P))


def marcas(r):
    return [m for m in r.marcas if m.tipo == "tira"]


def extra(r):
    return [e for e in r.extras if e[0] == "Tira de madera"]


def zmin(r):
    return min(p.z for f in malla_3d(r).faces for p in f.vertices)


def nuevos(r, sin):
    return [a for a in r.avisos if a not in sin.avisos]


@pytest.mark.parametrize("P", [{}, {"orientacion": "frontal", "tapas": 2}, {"orientacion": "horizontal", "tapas": 2},
                               {"forma": "inclinado"}])
def test_tiras_debajo_de_las_ruedas(P):
    sin = caso(ruedas=4, **P)
    r = caso(ruedas=4, tiras=[["abajo", 2, 0, 18]], **P)
    assert nuevos(r, sin) == []
    assert len(marcas(r)) == 2 and sum(e[4] for e in extra(r)) == 2
    reg = r.valores["herrajes_auto"]
    ruedas = reg.de_tipo("rueda")
    assert set(r.valores["geo"]["rueda_tira"]) == {a.id for a in ruedas}
    for a in ruedas:        # cada rueda, entera sobre una tira
        assert any(m.panel == a.panel and abs(a.x - m.x) + a.w / 2 <= m.ancho / 2 + 0.5
                   and abs(a.y - m.y) + a.h / 2 <= m.alto / 2 + 0.5 for m in marcas(r))
    assert float(r.info["ruedas"][1]) == pytest.approx(float(sin.info["ruedas"][1]) + 18)
    assert zmin(r) == pytest.approx(zmin(sin) - 18, abs=0.5)
    assert len([f for f in malla_3d(r).faces if f.label == "Tira de madera"]) == 12
    b, b0 = ([h.detalle for h in x.herrajes if h.nombre.lower().startswith("bulón")] for x in (r, sin))
    assert b != b0 and "con la tira de madera" in b[0]
    assert any("tiras de madera" in h.detalle for h in r.herrajes)
    n = len([c for c in r.calados if c.tipo.startswith("agujero")]) - len([c for c in sin.calados if c.tipo.startswith("agujero")])
    assert n == next(h.cantidad for h in r.herrajes if "tiras de madera" in h.detalle) > 0


def test_no_pisan_el_aluminio_ni_se_salen():
    from flightcase.taller import herrajes_manuales as hm
    r = caso(tiras=[[c, 3, 60, 12, s] for c, s in (("abajo", "largo"), ("trasera", "corto"), ("izq", "largo"), ("arriba", "corto"))])
    assert len(marcas(r)) == 12
    for c in hm.caras(r):
        for m in marcas(r):
            p = c.panel(m.panel)
            if p is None:
                continue
            a = c.panel_a_cara(p, m.x - m.ancho / 2, m.y - m.alto / 2)
            b = c.panel_a_cara(p, m.x + m.ancho / 2, m.y + m.alto / 2)
            t = (min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]), max(a[1], b[1]))
            assert not c.pisa_aluminio(t) and hm._dentro(t, c.rect_panel(p))


def test_avisos_de_las_tiras():
    r = caso(tiras=[["abajo", 5, 60, 18], ["abajo", 1], ["techo", 1], ["izq", 3, 200, 18, "corto"]])
    texto = " | ".join(r.avisos)
    assert "van hasta 3 por cara" in texto and "dos veces" in texto and "«techo» no existe" in texto
    assert "no entran 3 tiras" in texto
    angosta = caso(ruedas=4, tiras=[["abajo", 2, 50, 18]])
    assert any("a medias sobre una tira" in a for a in angosta.avisos) and not angosta.valores["geo"]["rueda_tira"]
    con_base = caso(ruedas=4, base_ruedas=[700, 400, 18], tiras=[["abajo", 2]])
    assert any("base de ruedas: las tiras" in a for a in con_base.avisos) and not marcas(con_base)


def test_rueda_a_mano_sobre_una_tira():
    from flightcase.taller.modelo import catalogo_actual
    ref = next(f["ref"] for f in catalogo_actual().filas if f["categoria"] == "rueda")
    P = dict(herrajes_manuales=[[ref, "trasera", 400, 200]])
    r = caso(tiras=[["trasera", 1, 200, 18, "largo", 0]], **P)
    c = r.valores["manuales"].colocados[0]
    m = marcas(r)[0]
    if abs(c.py - m.y) + c.ph / 2 <= m.alto / 2:
        assert r.valores["geo"]["rueda_tira"] == {"mano:0": 18}
    ymax = lambda x: max(p.y for f in malla_3d(x).faces for p in f.vertices)
    assert ymax(r) - ymax(caso(**P)) == pytest.approx(18, abs=0.5)


@pytest.mark.parametrize("lado, prueba", [("trasera", lambda p, t: p.y > t[1] / 2), ("izq", lambda p, t: p.x < t[0] / 2)])
@pytest.mark.parametrize("extra_", [{}, {"orientacion": "frontal", "tapas": 2}, {"orientacion": "horizontal", "tapas": 2}])
def test_rueda_en_lugar_del_esquinero(lado, prueba, extra_):
    sin = caso(**extra_)
    r = caso(ruedas_canto=[[lado, ESQUINA, 0, 1]], **extra_)
    cant = lambda x: sum(h.cantidad for h in x.herrajes if h.nombre.startswith("Esquinero"))
    assert cant(sin) - cant(r) == 2
    assert nuevos(r, sin) == []
    faces = malla_3d(sin).faces
    t = [max(getattr(p, e) for f in faces for p in f.vertices) for e in "xyz"]
    ids = lambda x: {f.pieza for f in malla_3d(x).faces if f.pieza.startswith("esq_")}
    fuera = ids(sin) - ids(r)
    assert len(fuera) == 2
    pts = [p for f in faces if f.pieza in fuera for p in f.vertices]
    assert all(prueba(p, t) and p.z < t[2] / 2 for p in pts)
    assert any("en lugar del esquinero" in h.detalle and h.cantidad == 2 for h in r.herrajes)


def test_rueda_de_esquina_embutida_no_se_corta_sola():
    r = caso(ruedas_canto=[["trasera", EMBUTIDA, 0, 1]])
    assert not [c for c in r.calados if c.tipo == "rueda de canto"]
    assert any("marcá el recorte con la rueda en la mano" in a for a in r.avisos)


def test_rueda_de_esquina_elegida_como_rueda_del_case():
    """Antes quedaba sólo en la lista, sin ubicar."""
    r = caso(ruedas=4, ref_rueda=ESQUINA)
    assert len(r.valores["geo"]["ruedas_canto"]) == 4
    assert sum(h.cantidad for h in r.herrajes if h.ref == ESQUINA) == 4
    assert not any("queda solo en la lista" in a for a in r.avisos)
    canto = caso(ruedas=4, ref_rueda="W2060")         # de canto: al lado del esquinero, con sus muescas
    assert len([c for c in canto.calados if c.tipo == "rueda de canto"]) == 8
    base = caso(ruedas=4, ref_rueda=ESQUINA, base_ruedas=[700, 400, 18])
    assert any("no en una base de ruedas" in a for a in base.avisos)


def test_en_una_forma_especial_queda_el_esquinero():
    r = M.calcular({"forma": "inclinado", "ruedas_canto": [["trasera", ESQUINA, 0, 1]]})
    assert any("no reemplazan al esquinero" in a for a in r.avisos)
    assert len(r.valores["geo"]["ruedas_canto"]) == 2


def test_tabla_de_la_app():
    from flightcase.ui.widgets.taller_widget import TallerWidget
    w = TallerWidget()
    w.set_params({"ruedas": 4, "tiras": [["abajo", 3]]})
    assert w.params["tiras"] == [["abajo", 3, 0, 18, "largo", 0, ""]]
    assert any(f.pieza.startswith("otra:Tira de madera") for f in w.vista_3d.mesh.faces)
