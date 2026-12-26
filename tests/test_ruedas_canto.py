"""Ruedas de canto: un par en una arista de abajo, con sus muescas."""

import pytest

from flightcase.taller import control
from flightcase.taller.geometria import malla_3d
from flightcase.taller.modelo import calcular
from flightcase.taller.produccion import datos, exportar
from flightcase.taller.ruedas_canto import TIPO, pasos_instructivo

W2060 = "W2060"          # muesca 27 x 53


def caso(**kw):
    P = dict(int_ancho=800, int_prof=500, int_alto_cuerpo=450, int_alto_tapa=100, ruedas_canto=[["trasera", W2060, 0]])
    P.update(kw)
    return calcular(P)


def muescas(r):
    return [c for c in r.calados if c.tipo == TIPO]


@pytest.mark.parametrize("lado, pared", [("trasera", "cuerpo_trasera"), ("frente", "cuerpo_frente"),
                                         ("izq", "cuerpo_izq"), ("der", "cuerpo_der")])
def test_muescas_en_los_dos_paneles_de_la_arista(lado, pared):
    r = caso(ruedas_canto=[[lado, W2060, 120]])
    ms = muescas(r)
    assert sorted({c.panel for c in ms}) == sorted([pared, "piso"]) and len(ms) == 4
    paneles = {p.id: p for p in r.paneles}
    t = r.valores["pared"]
    for c in ms:
        p = paneles[c.panel]
        largo, hondo = (c.ancho, c.alto) if c.borde[0] == "y" else (c.alto, c.ancho)
        assert largo == pytest.approx(27) and hondo in (pytest.approx(53), pytest.approx(53 - t))
        orilla = {"y0": c.cy - c.alto / 2, "y1": p.alto - c.cy - c.alto / 2, "x0": c.cx - c.ancho / 2,
                  "x1": p.ancho - c.cx - c.ancho / 2}[c.borde]
        assert orilla == pytest.approx(0)
        assert 0 <= c.cx - c.ancho / 2 and c.cx + c.ancho / 2 <= p.ancho + 0.01
    h = next(h for h in r.herrajes if h.ref == W2060)
    assert h.cantidad == 2 and "120 mm de cada punta" in h.detalle
    assert not [a for a in r.avisos if "muesca cae" in a]


@pytest.mark.parametrize("extra", [dict(orientacion="horizontal", tapas=2), dict(orientacion="frontal", tapas=2),
                                   dict(orientacion="frontal"), dict(forma="slam"), dict(forma="inclinado"),
                                   dict(forma="plegable"), dict(forma="funda"), dict(sistema="hibrido")])
@pytest.mark.parametrize("lado", ["trasera", "izq"])
def test_en_otros_tipos_se_corta_o_se_avisa(extra, lado):
    r = caso(ruedas_canto=[[lado, W2060, 150]], **extra)
    assert len(muescas(r)) + len([a for a in r.avisos if "muesca cae" in a]) == 4
    assert len(r.valores["geo"]["ruedas_canto"]) == 2
    sin = caso(ruedas_canto=[], **extra)
    ruedas = [f for f in malla_3d(r).faces if f.label == "Canto con rueda"]
    assert ruedas and not [f for f in malla_3d(sin).faces if f.label == "Canto con rueda"]
    z = min(v.z for f in ruedas for v in f.vertices)        # queda abajo, no arriba
    zs = [v.z for f in malla_3d(sin).faces for v in f.vertices]
    assert z < min(zs) + (max(zs) - min(zs)) / 4


def test_sin_medida_no_corta_y_avisa():
    r = caso(ruedas_canto=[["trasera", "W2001", 0]])
    assert not muescas(r) and any("no dice qué muesca" in a for a in r.avisos)
    r = caso(ruedas_canto=[["trasera", "08-3780", 0]])      # de superficie: no lleva
    assert not muescas(r) and not any("muesca" in a for a in r.avisos)


def test_avisos():
    assert any("elegí una rueda" in a for a in caso(ruedas_canto=[["trasera", "", 0]]).avisos)
    assert any("pisa el esquinero" in a for a in caso(ruedas_canto=[["trasera", W2060, 20]]).avisos)
    assert any("no entran dos" in a for a in caso(ruedas_canto=[["trasera", W2060, 450]]).avisos)
    assert any("se pisa con una rueda de abajo" in a for a in caso(ruedas=4, rueda_margen=0).avisos)
    pesado = caso(equipos=[["Ampli", 300, 300, 200, 120]])
    assert any("el par aguanta 80 kg" in a for a in pesado.avisos)
    assert not any("el par aguanta" in a for a in caso().avisos)


def test_dxf_e_instructivo(tmp_path):
    r = caso()
    d = datos(r)
    assert any(c["tipo"] == TIPO and c.get("borde") for c in d["calados"]["piso"])
    from flightcase.taller.planos.generar import agrupar_piezas
    paso = pasos_instructivo(r, agrupar_piezas(d))[0]
    assert "P" in paso["texto"][0] and "27 mm" in paso["texto"][0]
