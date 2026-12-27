"""Qué se muestra de cada dato del Taller: lo que se esconde no tiene que cambiar nada, y lo que
figura «según catálogo» tiene que ser de verdad lo que usa el cálculo."""

import pytest

from flightcase.taller import campos, estilos
from flightcase.taller.aviso_destino import destino
from flightcase.taller.modelo import calcular, catalogo_actual, parametros_por_defecto

D = parametros_por_defecto()
OCULTABLES = sorted(campos._CONDICION)


def _firma(res):
    v = {k: x for k, x in res.valores.items() if isinstance(x, (int, float, str))}
    return repr((res.paneles, res.perfiles, res.herrajes, res.calados, res.marcas, res.extras, sorted(v.items())))


def _otros(nombre, valor):
    """Valores distintos para probar si el dato cambia algo."""
    if nombre in campos.OPCIONES:
        return [o for o in campos.OPCIONES[nombre] if o != valor]
    if isinstance(valor, bool):
        return [not valor]
    if isinstance(valor, (int, float)):
        return [min(campos.limites(nombre)[1], valor + 1), valor + 7]
    if isinstance(valor, list):
        return [[x + 7 for x in valor]] if valor and all(isinstance(x, (int, float)) for x in valor) else []
    return [] if "ref" in nombre else ["otro"]


@pytest.mark.parametrize("estilo", [None] + [e.id for e in estilos.estilos_incluidos()])
def test_los_datos_escondidos_no_cambian_el_case(estilo):
    p = dict(D) if estilo is None else estilos.aplicar(dict(D), estilos.buscar(estilo), D, True)
    base = _firma(calcular(p))
    escondidos = [n for n in OCULTABLES if not campos.se_usa(n, p)]
    assert escondidos
    mal = [n for n in escondidos for v in _otros(n, p[n]) if _firma(calcular(dict(p, **{n: v}))) != base]
    assert not mal


@pytest.mark.parametrize("cambios", [
    dict(encastres=True), dict(pies=4), dict(base_ruedas=[500, 300, 18]), dict(base_suelta=True), dict(ruedas=4, base_suelta=True),
    dict(ruedas=4, cazoletas=True), dict(topes=2, bisagras=2), dict(refuerzos=1), dict(refuerzos=2, rebaje_refuerzos=False),
    dict(sistema="hibrido"), dict(sistema="hibrido", medida_interior="metal"), dict(medida_interior="metal"),
    dict(orientacion="frontal", tapas=2, puertas=True, bisagras=3), dict(orientacion="horizontal"), dict(manijas=False),
    dict(manijas_n=2), dict(cierres_laterales="no"), dict(rack_u=4, orientacion="frontal"), dict(patines=2), dict(patas_mesa=4),
    dict(equipos=[["Consola", 300, 200, 100]]), dict(espumas=[[0, 0, 0]], equipos=[["Consola", 300, 200, 100]]),
    dict(forro=[["todo", "alfombra", 0, ""]]), dict(bandejas=[[500, 300, 100]]),
    dict(forma="funda", orientacion="frontal", int_ancho=490), dict(forma="tabla"), dict(forma="plegable"), dict(forma="slam", tapa_plana="lidmaker"),
    dict(forma="slam", orientacion="frontal", slam_caras="frente", slam_hojas=2), dict(forma="inclinado", int_ancho=490, incl_rieles=False)])
def test_los_datos_escondidos_no_cambian_otras_combinaciones(cambios):
    p = dict(D, **cambios)
    base = _firma(calcular(p))
    mal = {n for n in OCULTABLES if not campos.se_usa(n, p) for v in _otros(n, p[n]) if _firma(calcular(dict(p, **{n: v}))) != base}
    assert not mal


def test_un_baul_comun_muestra_muchos_menos_datos():
    assert sum(not campos.se_usa(n, D) for n in D) > 80


REFS = {"ref_placa": "placa", "ref_angulo": "angulo", "ref_esquinero": "esquinero", "ref_manija": "manija", "ref_rueda": "rueda",
        "ref_rueda_freno": "rueda", "ref_cazoleta": "cazoleta", "ref_plato": "plato", "ref_pie": "pie", "ref_espuma": "espuma"}


@pytest.mark.parametrize("ref,categoria", list(REFS.items()))
def test_lo_que_pone_el_catalogo_es_lo_que_usa_el_calculo(ref, categoria):
    cat = catalogo_actual()
    completo = dict(D, ruedas=4, cazoletas=True, encastres=True, int_ancho=900, int_prof=700, int_alto_cuerpo=500)
    if ref == "ref_pie":
        completo.update(ruedas=0, cazoletas=False, encastres=False, pies=4)
    for f in [f for f in cat.filas if f["categoria"] == categoria][:6]:
        p = dict(completo, **{ref: f["ref"]})
        puestos = campos.segun_catalogo(p, cat)
        assert all(r == f["ref"] for _, r in puestos.values())
        base = _firma(calcular(p))
        for nombre, (valor, _) in puestos.items():
            assert _firma(calcular(dict(p, **{nombre: _otros(nombre, p[nombre])[0]}))) == base, (f["ref"], nombre)
            assert _firma(calcular(dict(p, **{nombre: valor}))) == base, (f["ref"], nombre)


def test_opciones_y_limites_aceptan_los_valores_por_defecto_y_los_de_los_estilos():
    casos = [dict(D)] + [estilos.aplicar(dict(D), e, D, True) for e in estilos.estilos_incluidos()]
    for p in casos:
        assert campos.opciones_invalidas(p) == []
        for n, v in p.items():
            if n in campos.OPCIONES:
                assert v in campos.OPCIONES[n], n
            elif n in D and isinstance(v, (int, float)) and not isinstance(v, bool):
                bajo, alto = campos.limites(n)
                assert bajo <= v <= alto, (n, v)


def _avisos(**cambios):
    p = dict(D, **cambios)
    res = calcular(p)
    return p, res, [a for a in res.avisos if a.startswith("NO CORTAR") or "no es una opción" in a]


def test_un_cero_de_menos_avisa_y_lleva_a_la_medida():
    assert _avisos()[2] == []
    p, res, avisos = _avisos(int_ancho=60)
    assert "dos esquineros" in avisos[0] and destino(avisos[0], res, p)[1] == "int_ancho"
    p, res, avisos = _avisos(int_prof=0)
    assert "largo interior es de 0" in avisos[0] and destino(avisos[0], res, p)[1] == "int_prof"
    assert _avisos(int_alto_tapa=1)[2]


def test_opcion_mal_escrita_avisa():
    p, res, avisos = _avisos(orientacion="verticla")
    assert avisos and destino(avisos[0], res, p)[1] == "orientacion"


def test_en_un_case_frontal_las_medidas_se_llaman_como_se_ven():
    p = dict(D, orientacion="frontal", int_ancho=515, int_prof=1100, int_alto_cuerpo=720)
    n = campos.nombres_medidas("frontal")
    ancho, fondo, alto = calcular(p).valores["int_mundo"]
    assert (n["ancho"], n["largo"], n["alto"]) == ("Ancho", "Alto", "Fondo")
    assert (ancho, alto, fondo) == (515, 1100, 720 + p["int_alto_tapa"])


def test_buscar_un_dato():
    filas = [("rueda_frenos", "Ruedas con freno", "Ruedas cuántas llevan freno"), ("ref_rueda_freno", "Rueda con freno (catálogo)", ""),
             ("angulo_ala", "Ala del ángulo", "Sistema de armado")]
    assert campos.buscar("freno", filas) == ["rueda_frenos", "ref_rueda_freno"]
    assert campos.buscar("angulo", filas) == ["angulo_ala"]
    assert campos.buscar("  ", filas) == []


def test_configuraciones_de_la_seccion_vieja_del_catalogo_se_siguen_cargando(tmp_path, monkeypatch):
    from flightcase.taller import configuraciones as cf
    monkeypatch.setenv("FLIGHTCASE_DATA_DIR", str(tmp_path))
    cf._escribir([cf.Configuracion("x", "Mis herrajes", cf.SECCION_CATALOGO, {"ref_manija": "08-34082", "placa_esp": 3})])
    c = cf.de_seccion("Esquineros")[0]
    q = cf.aplicar(dict(D), c, D)
    assert q["ref_manija"] == "08-34082" and q["placa_esp"] == D["placa_esp"]
    assert set(cf.PARAMETROS_CATALOGO) <= {k for ks in cf.secciones().values() for k in ks}
