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
    url, modelo = C.pagina(por_ref["L908/915Z"])
    assert url.startswith("https://www.penn-elcom.com/") and not modelo
    assert C.pagina(por_ref["08-1600"]) == ("", False)


@pytest.mark.parametrize("archivo,esperado", [
    ("L905-915K.STEP", "L905/915K"), ("Penn Elcom L905-915K latch.step", "L905/915K"), ("h7149z.stp", "H7149Z"),
    ("W0990_V6.zip", "W0990-V6"), ("Penn Elcom-L905-915 New.STEP", "L905/915Z"), ("C1374-10.step", "C1374/10"), ("C1374.step", "C1374"),
    ("Penn Elcom-H7165-10-RP.STEP", "H7165-10EZ-RP"), ("Penn Elcom-L904-914.STEP", "L904/914Z"), ("Penn Elcom-H1064.STEP", "H1064Z"),
    ("Penn Elcom-8579.STEP", "8579"), ("8579.step", "8579"), ("Penn Elcom-W8992-B.STEP", "W8992B"), ("Penn Elcom-w0990-80.STEP", "W0990/80"),
])
def test_reconoce_el_codigo(archivo, esperado):
    filas = C.filas_actuales()
    assert filas[modelos3d.reconocer(archivo, filas)[0]]["ref"] == esperado


def test_reconoce_las_otras_terminaciones():
    filas = C.filas_actuales()
    assert {filas[i]["ref"] for i in modelos3d.reconocer("L905-915K.step", filas)} == {"L905/915K", "L905/915Z"}
    assert modelos3d.reconocer("pieza18579b.step", filas) == []     # un código corto, sólo si está separado
    assert modelos3d.reconocer("pieza1.step", filas) == [] and modelos3d.reconocer(".step", filas) == []


def test_detecta_como_va_puesta_la_pieza(tmp_path):
    assert modelos3d.detectar(_malla(tmp_path, CIERRE), True) == ("+Z", 13.0)
    assert modelos3d.detectar(_malla(tmp_path, MANIJA), True) == ("+Z", 14.0)
    # con la mariposa levantada, que sobresale más que la cubeta, el frente es el mismo
    assert modelos3d.detectar(_malla(tmp_path, CIERRE + [(-4, -25, 5, 4, 25, 30)]), True) == ("+Z", 13.0)
    # la rueda cuelga hacia -Z: ese es el lado que mira hacia afuera del case
    assert modelos3d.detectar(_malla(tmp_path, RUEDA), False) == ("-Z", 0.0)
    # la misma manija dibujada con otros ejes
    acostada = _girar(MANIJA, (0, 2, 1), (1, -1, 1))
    assert modelos3d.detectar(_malla(tmp_path, acostada), True) == ("-Y", 14.0)


@pytest.mark.parametrize("bisagra,giro", [((20, 53), None), ((-53, -20), "180")])
def test_la_manija_queda_con_la_bisagra_arriba(tmp_path, bisagra, giro):
    _cargar(tmp_path, H7149Z=MANIJA + [(-80, bisagra[0], 1.2, 80, bisagra[1], 3)])
    assert next(f for f in C.filas_actuales() if f["ref"] == "H7149Z")["datos"].get("modelo_giro") == giro


def test_al_cambiar_el_modelo_se_vuelve_a_acomodar(tmp_path):
    """Lo que había reconocido la app se recalcula con el modelo nuevo; lo que escribió el usuario, no."""
    def datos():
        return next(f for f in C.filas_actuales() if f["ref"] == "H7149Z")["datos"]
    al_reves = _girar(MANIJA + [(-80, 20, 1.2, 80, 53, 3)], (0, 1, 2), (-1, -1, 1))
    _cargar(tmp_path, H7149Z=al_reves)
    assert (datos()["modelo_frente"], datos().get("modelo_giro")) == ("+Z", "180")
    acostada = _girar(MANIJA + [(-80, 20, 1.2, 80, 53, 3)], (0, 2, 1), (1, -1, 1))
    _cargar(tmp_path, H7149Z=acostada)
    assert datos()["modelo_frente"] == "-Y" and datos().get("modelo_giro") != "180"
    filas = C.filas_actuales()
    next(f for f in filas if f["ref"] == "H7149Z")["datos"]["modelo_frente"] = "+X"
    C.guardar(filas)
    _cargar(tmp_path, H7149Z=MANIJA)
    assert datos()["modelo_frente"] == "+X"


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


def _sin_modelos():
    filas = [{**f, "datos": {k: v for k, v in f["datos"].items() if k != "modelo"}} for f in C.filas_actuales()]
    C.guardar(filas)


def test_los_modelos_vienen_con_la_app(monkeypatch):
    """Cada modelo del catálogo está incluido, con sus triángulos ya calculados: no hay que leer el STEP."""
    from flightcase.paths import bundled_resource
    con = {f["ref"]: f["datos"] for f in C.incluido() if f["datos"].get("modelo")}
    assert {"L905/915Z", "L944/530MOL3Z", "H1064Z", "H7159K", "C1374", "8579", "W0990-V6", "W8992B", "W0968Z"} <= set(con)
    incluidos = {x.name[:-3] for x in bundled_resource(modelos3d.CARPETA).glob("*.xz")}
    assert incluidos == {d["modelo"] for d in con.values()}
    monkeypatch.setattr(modelos3d.step_leer, "leer", lambda *a, **k: pytest.fail("volvió a leer el STEP"))
    for ref, d in con.items():
        mod = modelos3d.cargar_liviano(d["modelo"])
        assert mod.triangulos > 100 and not mod.malla.avisos, ref
        with open(mod.ruta, encoding="latin-1") as f:
            assert f.read(13) == "ISO-10303-21;", ref


def test_el_modelo_propio_no_cambia_el_de_los_otros(tmp_path):
    """Cargar uno propio para la H7159Z no toca el archivo incluido, que puede usar otro artículo."""
    filas = [dict(f) for f in C.filas_actuales()]
    original = next(f for f in filas if f["ref"] == "H7159Z")["datos"]["modelo"]
    modelos3d.cargar_varios([_step(tmp_path / "H7159Z.step", MANIJA)], filas, C.CON_MODELO)
    nuevo = {f["ref"]: f["datos"]["modelo"] for f in filas if f["ref"].startswith("H7159")}
    assert original not in nuevo.values() and len(set(nuevo.values())) == 1     # las tres terminaciones
    assert modelos3d.cargar(original).triangulos > 1000


def test_sin_modelos_se_dibuja_como_antes():
    _sin_modelos()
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


# ---------------------------------------------------------------- calado partido entre cuerpo y tapa

L905 = {"ref_cierre": "L905/915Z", "int_ancho": 700, "int_prof": 450, "int_alto_cuerpo": 350}


def _de_cierre(res):
    grupo = {p.id: p.grupo for p in res.paneles}
    cals = [c for c in res.calados if c.tipo.startswith("cierre")]
    return [c for c in cals if not grupo[c.panel].startswith("tapa")], [c for c in cals if grupo[c.panel].startswith("tapa")]


def _contorno_dxf(texto):
    """Puntas de las líneas y arcos de la capa 0, para ver que el borde cierra."""
    import math
    v = [x.strip() for x in texto.splitlines()]
    puntas, i = [], 0
    while i < len(v) - 1:
        if v[i] == "0" and v[i + 1] in ("LINE", "ARC"):
            tipo, campos, j = v[i + 1], {}, i + 2
            while v[j] != "0":
                campos[v[j]] = v[j + 1]
                j += 2
            f = {k: float(x) for k, x in campos.items() if k != "8"}
            if tipo == "LINE":
                puntas += [(f["10"], f["20"]), (f["11"], f["21"])]
            else:
                puntas += [(f["10"] + f["40"] * math.cos(math.radians(a)), f["20"] + f["40"] * math.sin(math.radians(a)))
                           for a in (f["50"], f["51"])]
                assert (f["51"] - f["50"]) % 360 == pytest.approx(90)
            i = j
        else:
            i += 1
    return puntas


def _cierra(puntas):
    from collections import Counter
    libres = list(puntas)
    while libres:
        p = libres.pop()
        k = next((i for i, q in enumerate(libres) if abs(p[0] - q[0]) < 0.02 and abs(p[1] - q[1]) < 0.02), None)
        if k is None:
            return False
        libres.pop(k)
    return True


def test_calado_partido_llega_a_los_dos_cantos():
    res = calcular(dict(L905))
    alto = {p.id: p.alto for p in res.paneles}
    cuerpo, tapa = _de_cierre(res)
    assert cuerpo and len(cuerpo) == len(tapa)
    assert all(c.borde == "y1" and c.cy + c.alto / 2 == pytest.approx(alto[c.panel]) for c in cuerpo)
    assert all(c.borde == "y0" and c.cy - c.alto / 2 == pytest.approx(0) for c in tapa)
    # entre las dos muescas y la luz de la junta da el alto del calado
    geo = res.valores["geo"]
    assert cuerpo[0].alto + tapa[0].alto + geo["cierre_m_sup"] + geo["cierre_h_sup"] == pytest.approx(82)
    assert any("cortar 78 mm en cada cierre" in p.descripcion for p in res.perfiles)
    assert not [a for a in res.avisos if "calado" in a and "NO CORTAR" in a]


def test_sin_corte_tapa_sigue_la_regla_de_siempre():
    ref = next(f["ref"] for f in C.incluido() if f["categoria"] == "cierre" and f["datos"].get("tipo") == "embutido"
               and not f["datos"].get("corte_tapa"))
    res = calcular(dict(L905, ref_cierre=ref))
    cuerpo, tapa = _de_cierre(res)
    assert cuerpo and not tapa and not any(c.borde for c in cuerpo)
    assert not any("en cada cierre" in p.descripcion for p in res.perfiles)


def test_dxf_con_muescas_es_un_contorno_cerrado():
    from flightcase.taller import produccion as PR
    from flightcase.taller.planos import generar as gen
    from flightcase.taller import placas
    res = calcular(dict(L905))
    d = PR.datos(res)
    piezas = gen.agrupar_piezas(d)
    con = 0
    for pz in piezas:
        dxf = PR.panel_dxf(pz["w"], pz["h"], pz["calados"], contorno=pz.get("contorno"))
        assert _cierra(_contorno_dxf(dxf)), pz["nombre"]
        n = sum(1 for c in pz["calados"] if c.get("borde"))
        con += n
        if n:     # cada muesca suma sus dos lados: nada cruza la boca
            sin = PR.panel_dxf(pz["w"], pz["h"], [c for c in pz["calados"] if not c.get("borde")])
            h, r = next((c["h"], c["r"]) for c in pz["calados"] if c.get("borde"))
            suma = PR.largo_contornos(dxf) - PR.largo_contornos(sin)
            assert suma == pytest.approx(n * (2 * h - 4 * r + np.pi * r), abs=0.1)
    assert con
    # en la placa, derecha y girada
    pz = next(p for p in piezas if any(c.get("borde") for c in p["calados"]))
    for rot in (False, True):
        w, h = pz["w"], pz["h"]
        pl = dict(L=2440, A=1220, piezas=[dict(num=pz["num"], x=10, y=10, w=w, h=h, rot=rot, dw=h if rot else w, dh=w if rot else h)])
        assert _cierra(_contorno_dxf(placas.placa_dxf(pl, {pz["num"]: pz}, rotulos=False)))


@pytest.mark.parametrize("extra", [
    {}, {"tapas": 2}, {"tapas": 2, "orientacion": "horizontal"}, {"tapas": 2, "orientacion": "frontal"},
    {"extremos_cubren": False}, {"cierre_hibrido": True, "ref_cierre_macho": "08-6203", "cierre_m_sup": 4, "cierre_h_sup": 4},
    {"paneles_material": [["tapa", "", 12, ""]]},
])
def test_partido_en_3d_y_step(extra):
    from flightcase.taller.control import calados_fuera
    res = calcular(dict(L905, **extra))
    cuerpo, tapa = _de_cierre(res)
    assert cuerpo and len(cuerpo) == len(tapa) and all(c.borde for c in cuerpo + tapa)
    assert not calados_fuera(res)
    avisos = []
    malla = malla_3d(res)
    cs = cuerpos(malla, avisos)
    assert not avisos and all(c.cerrado for c in cs)
    # el volumen de cada panel es el de la placa menos sus calados
    from flightcase.taller.peso import _area_calado
    for p in res.paneles:
        c = next((c for c in cs if c.nombre == p.nombre), None)
        muescas = [k for k in res.calados if k.panel == p.id and k.borde]
        if c is None or not muescas:
            continue
        esp = next(q.get("esp", res.valores["geo"]["espesor"]) for q in res.valores["geo"]["colocaciones"] if q["id"] == p.id)
        area = p.ancho * p.alto - sum(_area_calado(k) for k in res.calados if k.panel == p.id)
        assert c.volumen() == pytest.approx(area * esp, rel=2e-3)
    # el perfil no pasa por delante de los cierres: cada aro queda en tramos
    sin = malla_3d(calcular(dict(L905, **extra, ref_cierre="L905/915Z", cierres_laterales="no")))
    n = lambda m: sum(1 for s in m.solidos if s.nombre == "Perfil de cierre")
    assert n(malla) > 8 and n(malla) >= n(sin)


def test_remaches_del_cierre_partido():
    from flightcase.taller.perforaciones import calcular as perforar
    res = calcular(dict(L905))
    ag = perforar(res)
    cuerpo, tapa = _de_cierre(res)
    m = next(c for c in tapa if c.panel == "tapa_frente")
    sup = res.valores["geo"]["cierre_h_sup"]
    pos = {(round(a.x - m.cx, 1), round(a.y + sup, 1)) for a in ag["tapa_frente"] if a.d == 5.2 and abs(a.x - m.cx) < 60}
    assert {(-40.5, 29.0), (40.5, 29.0), (0.0, 34.3)} <= pos
    # los demás cierres de dos mitades reparten sus remaches alrededor de cada muesca
    res = calcular(dict(L905, ref_cierre="L904/914Z"))
    ag = perforar(res)
    for c in [k for g in _de_cierre(res) for k in g]:
        cerca = [a for a in ag[c.panel] if a.origen == "cierre" and abs(a.x - c.cx) < 45]
        assert len(cerca) >= 2


def test_modelo_con_la_junta_en_la_linea_de_cierre(tmp_path):
    _cargar(tmp_path, **{"L905-915Z": CIERRE})
    res = calcular(dict(L905))
    malla = malla_3d(res)
    zc = res.valores["geo"]["z_cierre"]
    nombre = next(f["nombre"] for f in C.filas_actuales() if f["ref"] == "L905/915Z")
    zs = [p.z for f in malla.faces if f.label == nombre for p in f.vertices]
    assert zs and (min(zs) + max(zs)) / 2 == pytest.approx(zc + 28 - 41, abs=0.6)


def test_cierre_partido_puesto_a_mano():
    res = calcular({"int_ancho": 700, "int_prof": 450, "int_alto_cuerpo": 350, "cierres_frente_n": -1,
                    "cierres_laterales": "no", "herrajes_manuales": [["L905/915Z", "frente", 350, 300, 0, 0]]})
    mano = [c for c in res.calados if c.tipo == "cierre a mano"]
    assert {c.borde for c in mano} == {"y0", "y1"} and len(mano) == 2


def test_catalogo_csv_guarda_el_corte_de_la_tapa():
    fila = next(f for f in C.filas_actuales() if f["ref"] == "L905/915Z")
    assert fila["datos"]["corte_tapa"] == 28
    assert "corte_tapa" in [k for k, *_ in C.MEDIDAS["cierre"]]


def test_avisa_si_la_manija_pisa_el_reborde_del_cierre_partido():
    aviso = "se pisan con los del cierre"
    assert any(aviso in a for a in calcular(dict(L905)).avisos)                    # lateral de 450: no hay lugar
    assert not any(aviso in a for a in calcular(dict(L905, manija_centro_desde_arriba=170)).avisos)


@pytest.mark.parametrize("estilo, partido", [("rack_inclinado", True), ("baul_plegable", True), ("tapa_lidmaker", False)])
def test_partido_en_las_otras_formas(estilo, partido):
    import json
    from flightcase.paths import bundled_resource
    from flightcase.taller import estilos
    D = json.loads(bundled_resource("taller_parametros.json").read_text(encoding="utf-8"))
    res = calcular(dict(estilos.aplicar(dict(D), estilos.buscar(estilo), D), ref_cierre="L905/915Z"))
    cuerpo, tapa = _de_cierre(res)
    assert cuerpo and bool(tapa) == partido and all(bool(c.borde) == partido for c in cuerpo)
    assert any("es de dos mitades" in a for a in res.avisos) != partido
    avisos = []
    malla = malla_3d(res)
    cuerpos(malla, avisos)
    assert not any("calado" in a for a in avisos)
    if partido:       # los dos perfiles del frente quedan en tramos
        for cual in ("macho", "hembra"):
            assert sum(1 for s in malla.solidos if s.nombre == f"Perfil de cierre {cual}") > 4


# cuerpo y tapa de la cazoleta por separado, y la mariposa, que cruza la junta (y = 13)
DOS_MITADES = [(-51, -52, 0, 51, 13, 1.2), (-51, 13, 0, 51, 53, 1.2), (-39, -41, -13, 39, 13, 0),
               (-39, 13, -13, 39, 41, 0), (-5, -20, 1.2, 5, 25, 3)]


@pytest.mark.parametrize("a_mano", [False, True])
def test_el_cierre_tapa_el_perfil_y_se_abre_con_la_tapa(tmp_path, a_mano):
    _cargar(tmp_path, **{"L905-915Z": DOS_MITADES})
    P = dict(L905, manijas=False)
    if a_mano:
        P.update(cierres_frente_n=-1, cierres_laterales="no", ref_cierre="",
                 herrajes_manuales=[["L905/915Z", "frente", 350, 300, 0, 0]])
    res = calcular(P)
    nombre = next(f["nombre"] for f in C.filas_actuales() if f["ref"] == "L905/915Z")
    s, zc = res.valores["geo"]["cierre_saliente"], res.valores["geo"]["z_cierre"]

    def caras(malla):
        return np.array([[(p.x, p.y, p.z) for p in f.vertices] for f in malla.faces if f.label == nombre])
    cerrado = malla_3d(res)
    # el reborde empieza donde termina el perfil: lo tapa (el frente mira hacia -y)
    assert caras(cerrado)[:, :, 1].min() == pytest.approx(-s - 3, abs=0.1)
    assert cerrado.modelos
    abierto = malla_3d(res, Opciones3D(abrir_tapa=200))
    q, r = caras(cerrado), caras(abierto)
    assert len(q) == len(r) and not abierto.modelos
    sube = r[:, :, 2].min(axis=1) > zc + 199           # lo que se fue con la tapa: la mitad de arriba
    n = len(DOS_MITADES)
    assert sube.sum() * n == len(r) * 2
    assert r[~sube][:, :, 2].max() < zc + 30


def test_el_cierre_tapa_el_perfil_en_todos_los_sistemas(tmp_path):
    """En los estilos híbridos la placa va más adentro que el perfil: el cierre apoya igual sobre el perfil."""
    import json
    from flightcase.paths import bundled_resource
    from flightcase.taller import estilos
    _cargar(tmp_path, **{"L905-915Z": DOS_MITADES})
    D = json.loads(bundled_resource("taller_parametros.json").read_text(encoding="utf-8"))
    nombre = next(f["nombre"] for f in C.filas_actuales() if f["ref"] == "L905/915Z")
    for estilo in ("hibrido_liviano", "baul_tapa_suelta", "anvil_absen", "rack_inclinado"):
        res = calcular(dict(estilos.aplicar(dict(D), estilos.buscar(estilo), D), ref_cierre="L905/915Z"))
        for op in (Opciones3D(), Opciones3D(abrir_tapa=200)):
            malla = malla_3d(res, op)
            y = {q: min(p.y for f in malla.faces if f.label.startswith(q) for p in f.vertices)
                 for q in (nombre, "Perfil de cierre")}
            assert y[nombre] <= y["Perfil de cierre"] - 2.5, (estilo, y)


@pytest.mark.parametrize("estilo", [{}, {"forma": "slam"}])
@pytest.mark.parametrize("ref,color", [("H1064Z", "zinc"), ("H1064K", "negro")])
def test_la_terminacion_da_el_color(tmp_path, estilo, ref, color):
    """La zincada y la negra comparten el modelo 3D, pero cada una se dibuja de su color."""
    base = dict({"int_ancho": 700, "int_prof": 450, "int_alto_cuerpo": 350, "ref_manija": ref}, **estilo)
    assert color in {f.color_group for f in malla_3d(calcular(base)).faces}     # simplificada
    _cargar(tmp_path, H1064=MANIJA)
    nombre = next(f["nombre"] for f in C.filas_actuales() if f["ref"] == ref)
    m = malla_3d(calcular(base))
    assert {f.color_group for f in m.faces if f.label == nombre} == {color}
    if estilo:      # los tipos con otra forma no llevan herrajes a mano
        return
    a_mano = dict(base, ref_manija="", herrajes_manuales=[[ref, "frente", 350, 170, 0, 0]])
    assert color in {f.color_group for f in malla_3d(calcular(a_mano)).faces}


# ---------------------------------------------------------------- cierres de la junta de la cubierta (rack de audio)

def _rack_de_audio(**extra):
    from flightcase.taller import estilos
    from flightcase.taller.modelo import parametros_por_defecto
    D = parametros_por_defecto()
    return dict(estilos.aplicar(dict(D), estilos.buscar("rack_audio"), D, con_medidas=True), ref_cierre="L905/915Z", **extra)


def test_los_cierres_de_la_cubierta_llevan_su_calado():
    from flightcase.taller import produccion as PR
    from flightcase.taller.control import calados_fuera
    from flightcase.taller.perforaciones import calcular as perforar
    from flightcase.taller.planos import generar as gen
    from flightcase.taller.peso import _area_calado
    res = calcular(_rack_de_audio())
    ancho = {p.id: p.ancho for p in res.paneles}
    acc = [c for c in res.calados if c.tipo == "cierre_acceso"]
    assert {c.panel: c.borde for c in acc} == {"cuerpo_izq": "x0", "acceso_izq": "x1", "cuerpo_der": "x1", "acceso_der": "x0"}
    assert len(acc) == 8 and {(c.ancho, c.alto) for c in acc} == {(50, 78), (24, 78)}       # con los 8 de la junta, 82
    assert all(c.cx + c.ancho / 2 == ancho[c.panel] if c.borde == "x1" else c.cx == c.ancho / 2 for c in acc)
    assert not calados_fuera(res)
    assert all("cortar 78 mm" in p.descripcion for p in res.perfiles if p.descripcion.startswith("Junta"))
    # el borde del DXF cierra y sigue todas las muescas
    d = PR.datos(res)
    piezas = gen.agrupar_piezas(d)
    assert next(p["cant"] for p in piezas if "acceso_izq" in p["ids"]) == 2
    for pz in piezas:
        cals = pz["calados"]
        dxf = PR.panel_dxf(pz["w"], pz["h"], cals)
        assert _cierra(_contorno_dxf(dxf)), pz["nombre"]
        prof = [c["w"] if c["borde"][0] == "x" else c["h"] for c in cals if c.get("borde")]
        sin = PR.panel_dxf(pz["w"], pz["h"], [c for c in cals if not c.get("borde")])
        assert PR.largo_contornos(dxf) - PR.largo_contornos(sin) == pytest.approx(sum(2 * h - 32 + 8 * np.pi for h in prof), abs=0.1)
    # ningún remache cae en la muesca y cada mitad tiene los suyos
    ag = perforar(res)
    for c in acc:
        dentro = [a for a in ag[c.panel] if abs(a.x - c.cx) < c.ancho / 2 and abs(a.y - c.cy) < c.alto / 2]
        cerca = [a for a in ag[c.panel] if a.d == 5.2 and abs(a.x - c.cx) < 50 and abs(a.y - c.cy) < 50]
        assert not dentro and len(cerca) >= 3
    # 3D y STEP: paneles cerrados, con el volumen de la placa menos los calados, y la junta en tramos
    avisos = []
    malla = malla_3d(res)
    cs = cuerpos(malla, avisos)
    assert not avisos and all(c.cerrado for c in cs)
    for p in res.paneles:
        if p.id in {c.panel for c in acc}:
            area = p.ancho * p.alto - sum(_area_calado(k) for k in res.calados if k.panel == p.id)
            assert next(c for c in cs if c.nombre == p.nombre).volumen() == pytest.approx(area * 10, rel=2e-3)
    assert sum(1 for s in malla.solidos if s.nombre == "Junta de acceso") == 12


def test_modelo_del_cierre_de_la_cubierta_centrado_en_su_calado(tmp_path):
    _cargar(tmp_path, **{"L905-915Z": PARTIDO})
    res = calcular(_rack_de_audio())
    nombre = next(f["nombre"] for f in C.filas_actuales() if f["ref"] == "L905/915Z")
    geo = res.valores["geo"]
    junta = 1120 - geo["olc"] - geo["a_acc"] - geo["j_acc"] / 2
    centros = [m.matriz[2][3] for m in malla_3d(res).modelos if m.nombre == nombre]
    assert sum(1 for z in centros if z == pytest.approx(junta + 28 - 41, abs=0.6)) == 4
    # con la cubierta levantada cada mitad va con su parte
    abierta = malla_3d(res, Opciones3D(cubierta_abierta=250))
    assert not [m for m in abierta.modelos if m.nombre == nombre]


def test_avisa_si_el_cierre_de_la_cubierta_no_tiene_calado():
    ref = next(f["ref"] for f in C.incluido() if f["categoria"] == "cierre" and f["datos"].get("tipo") == "embutido"
               and not f["datos"].get("corte_tapa"))
    aviso = lambda r: any("Los cierres de la junta de la cubierta son embutidos" in a for a in calcular(dict(_rack_de_audio(), ref_cierre=r)).avisos)
    assert aviso(ref) and not aviso("L905/915Z") and not aviso("")
