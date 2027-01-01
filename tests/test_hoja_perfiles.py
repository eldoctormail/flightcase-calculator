"""Hoja de cortes de perfiles: las puntas de cada tramo y su dibujo."""
import pytest

from flightcase.taller import modelo as M
from flightcase.taller import produccion as PR
from flightcase.taller.planos import perfiles as pf


def tramo(corte, desc="Lados", largo=500.0, cant=4):
    return dict(perfil="Perfil", desc=desc, largo=largo, corte=corte, cant=cant)


@pytest.mark.parametrize("corte, puntas, mano", [
    ("recto", ((0, 0), (0, 0)), False),
    ("45/45", ((45, 0), (45, 0)), False),
    ("45/recto", ((45, 0), (0, 0)), True),
    ("45/45L", ((45, 0), (0, 45)), True),
    ("45L/45L", ((0, 45), (0, 45)), False),
])
def test_puntas_y_mano(corte, puntas, mano):
    p = tramo(corte)
    assert pf.puntas(p) == puntas
    assert pf.con_mano(p) is mano


def test_punta_a_otro_angulo():
    p = tramo("recto", "Verticales del frente (punta de arriba a -13.5°)")
    assert pf.puntas(p) == ((0, 0), (0, 13.5))
    assert pf.con_mano(p)
    assert pf.texto_corte(p["corte"], p["desc"]) == "Recto abajo y a 13.5° arriba"


def test_la_punta_larga_va_arriba():
    pts = pf.contorno(100, 10, 45, 0)
    assert pts[:2] == [(0, 10), (100, 10)]
    assert pts[2] == (100, 0) and pts[3][0] == pytest.approx(10)


def test_cada_tramo_de_barra_tiene_numero_en_la_lista():
    from flightcase.taller.planos import generar as gen
    d = PR.datos(M.calcular({"cierre_hibrido": 1}))
    nums = pf.numeros(d["perfiles"])
    assert len(nums) == len(d["perfiles"])
    # con varios cases las barras llevan copias de los tramos: el número es el mismo
    barras = gen.cortar_barras([dict(p, cant=p["cant"] * 3) for p in d["perfiles"]], 4000, 3)
    assert all(pf.numero(nums, t) for bs in barras.values() for b in bs for t in b["tramos"])


def test_planos_con_muchos_tramos(tmp_path):
    from matplotlib.backends.backend_pdf import PdfPages
    d = dict(perfiles=[tramo("45/recto", f"Tramo {i}") for i in range(pf.POR_HOJA + 1)])
    with PdfPages(str(tmp_path / "p.pdf")) as pdf:
        assert pf.hojas(pdf, d, (11.69, 8.27), lambda *a: None, str, 3, 2) == 5      # dos hojas: 3 y 4


def test_todos_los_cortes_del_modelo_tienen_texto():
    for P in ({}, {"cierre_hibrido": 1, "tapas": 2, "acceso_lateral": 1}, {"forma": "inclinado"}, {"forma": "slam"}):
        for p in M.calcular(P).perfiles:
            assert p.corte in pf._PUNTAS, p
