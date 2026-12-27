"""Qué se muestra de cada dato del Taller: unidad, límites, opciones con nombre, valores que en
el .scad son un código (-1, 0) y cuándo el dato se usa en el case.

No cambia ninguna regla de construcción: `calcular` recibe los mismos parámetros de siempre.
"""

from __future__ import annotations

from typing import Any, Callable, Dict, List, Optional, Tuple

P_ = Dict[str, Any]

# ------------------------------------------------------------------ opciones
# Valor del .scad → lo que se lee en la lista
OPCIONES: Dict[str, Dict[Any, str]] = {
    "tapas": {1: "1 tapa", 2: "2 tapas, una en cada extremo"},
    "orientacion": {"vertical": "Vertical: se abre hacia arriba", "horizontal": "Horizontal: acostado, se abre a los costados",
                    "frontal": "Frontal: parado, se abre de frente"},
    "medida_interior": {"placa": "De placa a placa", "metal": "De metal a metal"},
    "forma": {"caja": "Caja recta", "inclinado": "Rack inclinado para consola", "funda": "Funda de rack", "plegable": "Baúl plegable",
              "slam": "Tapas slam", "tabla": "Base de ruedas suelta"},
    "slam_caras": {"arriba": "Arriba", "frente": "Adelante", "frente_trasera": "Adelante y atrás", "arriba_frente": "Arriba y adelante"},
    "slam_hojas": {1: "1 hoja", 2: "2 hojas (puerta doble)"},
    "tapa_plana": {"slam": "Abisagrada, con cierres slam", "lidmaker": "Suelta, en marco lidmaker"},
    "puerta_lado": {"izq": "A la izquierda", "der": "A la derecha"},
    "patines": {0: "Sin patines", 2: "2 patines", 3: "3 patines"},
    "patin_sentido": {"auto": "Automático (el lado más largo)", "ancho": "De izquierda a derecha", "largo": "De adelante hacia atrás"},
    "patas_mesa": {0: "Sin patas", 4: "4 patas"},
    "patas_en": {"tapa": "En la tapa", "cuerpo": "En el cuerpo"},
    "sistema": {"angulo": "Ángulo de aluminio", "hibrido": "Perfil híbrido"},
    "acceso_tipo": {"paneles": "Cada tapa sale sola", "cubierta": "Cubierta en U que sale entera"},
    "paredes_enteras": {"frente": "Frente y trasera", "laterales": "Laterales"},
    "paredes_enteras_cuerpo": {"": "Igual que las del case", "frente": "Frente y trasera", "laterales": "Laterales"},
    "manijas_en": {"auto": "Automático", "laterales": "Laterales", "frente": "Frente y trasera"},
    "manijas_n": {1: "1 por pared", 2: "2 por pared"},
    "cierres_laterales": {"auto": "Automático (según el largo)", "si": "Sí", "no": "No"},
    "ruedas": {0: "Sin ruedas", 4: "4 ruedas"},
    "pies": {0: "Sin pies", 4: "4 pies"},
    "refuerzos": {0: "Sin refuerzos", 1: "Sólo en el cuerpo", 2: "En el cuerpo y en la tapa"},
}

# ------------------------------------------------------------------ unidades y límites
SIN_UNIDAD = {
    "pleg_cierres_esquina", "acceso_cierres_n", "cantidad_cases", "manija_pos", "cierres_frente_n", "cierres_lateral_n",
    "rueda_frenos", "rueda_fijas", "cazoleta_remaches", "bandeja_soportes", "encastre_remaches", "bisagras", "topes",
    "refuerzo_remaches"}
UNIDADES = {"rack_u": "U", "incl_rack_frente": "U", "espuma_densidad": "kg/m³", "densidad_placa": "kg/m³"}

# Valor que en el .scad es un código → cómo se lee. Es siempre el mínimo del campo.
ESPECIALES: Dict[str, Tuple[float, str]] = {
    "int_alto_tapa2": (-1, "igual que la primera"),
    "acceso_lateral": (0, "sin tapa de acceso"),
    "acceso_junta": (-1, "automática"),
    "cierres_frente_n": (-1, "sin cierres"),
    "cierres_lateral_n": (0, "automático"),
    "manija_sep": (0, "automática"),
    "rueda_agujero_d": (0, "sin perforar"),
    "rueda_fijas": (0, "ninguna"),
    "patin_retiro": (-1, "automático"),
    "pata_retiro": (-1, "automático"),
    "rack_u": (0, "sin rack"),
    "incl_rack_frente": (0, "sin rack adelante"),
    "rack_desde": (-1, "centrados"),
    "rack_dist_traseros": (0, "lo más atrás que entre"),
    "espuma_radio": (0, "esquinas vivas"),
    "espuma_esp": (0, "sin espuma"),
    "bisagras": (0, "tapa suelta"),
    "topes": (0, "sin topes"),
}
# Otros valores con nombre que no son el mínimo: se aclaran en la ayuda del campo
ACLARACIONES = {"cierres_frente_n": "0 = automático según el largo."}

LIMITES: Dict[str, Tuple[float, float]] = {
    "int_ancho": (10, 10000), "int_prof": (10, 10000), "int_alto_cuerpo": (10, 10000), "int_alto_tapa": (1, 10000),
    "descuento_entre": (-20, 50), "hibrido_descuento": (-20, 50), "rueda_margen": (-200, 1000), "esq_descuento": (0, 300),
    "placa_esp": (1, 60), "pleg_base_esp": (1, 60), "tabla_esp": (1, 60), "cajon_esp": (1, 60),
    "angulo_ala": (5, 200), "angulo_esp": (0.1, 20), "esq_pata": (1, 300),
    "cantidad_cases": (1, 500), "pleg_cierres_esquina": (0, 10), "acceso_cierres_n": (0, 10),
    "cierres_frente_n": (-1, 20), "cierres_lateral_n": (0, 20), "manija_pos": (0, 1),
    "rueda_frenos": (0, 4), "rueda_fijas": (0, 4), "bisagras": (0, 10), "topes": (0, 10),
    "rueda_diametro": (10, 500), "rueda_alto": (10, 600), "bandeja_soportes": (0, 40),
    "cazoleta_remaches": (0, 40), "encastre_remaches": (0, 40), "refuerzo_remaches": (0, 40),
    "rack_u": (0, 60), "incl_rack_frente": (0, 60), "espuma_plancha": (1, 500),
    "barra_largo": (500, 20000), "placa_largo": (100, 10000), "placa_ancho": (100, 10000),
    "remache_paso": (5, 2000), "remache_d": (0.5, 20), "pata_soporte": (10, 500),
}
MAXIMO = 10000.0

# Listas de [largo, ancho]: dos números en lugar de «[100, 85]»
PARES = {"rueda_placa": ("largo", "ancho"), "rueda_agujeros": ("largo", "ancho"), "cazoleta_corte": ("largo", "ancho"),
         "forro_alfombra_plancha": ("largo", "ancho"), "forro_espuma_plancha": ("largo", "ancho"),
         "espuma_plancha_medidas": ("largo", "ancho"), "encastre_corte": ("largo", "ancho")}


def unidad(nombre: str) -> str:
    """"mm", "U", "kg/m³" o vacío, para los datos numéricos."""
    return UNIDADES.get(nombre, "" if nombre in SIN_UNIDAD else "mm")


def limites(nombre: str) -> Tuple[float, float]:
    bajo, alto = LIMITES.get(nombre, (0.0, MAXIMO))
    if nombre in ESPECIALES:
        bajo = ESPECIALES[nombre][0]
    return bajo, alto


# ------------------------------------------------------------------ cuándo se usa cada dato
def _lista(nombre: str) -> Callable[[P_], bool]:
    return lambda p: bool(p.get(nombre))


def _mas(nombre: str) -> Callable[[P_], bool]:
    return lambda p: float(p.get(nombre) or 0) > 0


def _es(nombre: str, *valores: Any) -> Callable[[P_], bool]:
    return lambda p: p.get(nombre) in valores


def _con_rieles(p: P_) -> bool:
    return bool(float(p.get("rack_u") or 0) > 0 or p.get("rack_equipos") or p.get("forma") in ("inclinado", "funda")
                or (p.get("forma") == "slam" and p.get("slam_rack")))


def _con_bisagras(p: P_) -> bool:
    return bool(float(p.get("bisagras") or 0) > 0 or p.get("puertas") or p.get("forma") in ("plegable", "slam"))


_REGLAS: Tuple[Tuple[Callable[[P_], bool], Tuple[str, ...]], ...] = (
    (_es("tapas", 2), ("int_alto_tapa2",)),
    (_es("orientacion", "frontal"), ("puertas",)),
    (lambda p: p.get("forma") == "slam" or (bool(p.get("puertas")) and p.get("orientacion") == "frontal"), ("puerta_lado",)),
    (_es("forma", "inclinado"), ("incl_alto_frente", "incl_rieles", "incl_rack_frente")),
    (_es("forma", "plegable"), ("pleg_base_esp", "pleg_base_material", "pleg_cierres_esquina")),
    (_mas("acceso_lateral"), ("acceso_junta", "acceso_cierres_n", "acceso_tipo")),
    (_es("forma", "slam"), ("slam_caras", "slam_hojas", "slam_borde", "slam_ala", "slam_perfil_ref", "ref_slam", "slam_rack",
                            "tapa_plana", "basemaker")),
    (lambda p: p.get("forma") == "slam" and p.get("tapa_plana") == "lidmaker", ("lidmaker_ref",)),
    (lambda p: p.get("forma") == "slam" and bool(p.get("basemaker")), ("basemaker_ref",)),
    (_es("forma", "tabla"), ("tabla_esp", "tabla_borde", "tabla_material")),
    (_es("sistema", "hibrido"), ("ref_hibrido", "hibrido_descuento", "hibrido_pared")),
    (lambda p: p.get("sistema") == "hibrido" and p.get("medida_interior") == "metal", ("hibrido_pata_int",)),
    (_es("medida_interior", "metal"), ("cierre_pata_int",)),
    (_lista("manijas"), ("ref_manija", "manija_corte_ancho", "manija_corte_alto", "manija_corte_radio", "manija_centro_desde_arriba",
                         "manijas_n", "manija_pos", "manijas_en")),
    (lambda p: bool(p.get("manijas")) and p.get("manijas_n") == 2, ("manija_sep",)),
    (lambda p: p.get("cierres_laterales") != "no", ("cierres_lateral_n",)),
    (lambda p: any(p.get(n) for n in ("ruedas", "pies", "encastres", "patines", "patas_mesa")), ("rueda_margen",)),
    (lambda p: any(p.get(n) for n in ("ruedas", "base_ruedas", "base_suelta")), ("base_pasantes",)),
    (_mas("ruedas"), ("ref_rueda", "ref_rueda_freno", "ref_rueda_fija", "rueda_diametro", "rueda_alto", "rueda_frenos", "rueda_placa",
                      "rueda_agujeros", "rueda_agujero_d", "rueda_fijas", "cazoletas")),
    (lambda p: float(p.get("ruedas") or 0) > 0 and bool(p.get("cazoletas")),
     ("ref_cazoleta", "cazoleta_corte", "cazoleta_ala", "cazoleta_prof", "cazoleta_radio", "cazoleta_remaches")),
    (lambda p: bool(p.get("base_ruedas") or p.get("base_suelta")), ("base_material",)),
    (_lista("base_suelta"), ("base_holgura",)),
    (_mas("patines"), ("patin_ancho", "patin_alto", "patin_material", "patin_sentido", "patin_retiro")),
    (_mas("patas_mesa"), ("patas_en", "pata_largo", "pata_lado", "pata_soporte", "pata_retiro")),
    (_lista("bandejas"), ("bandeja_soportes", "ref_escuadra")),
    (_lista("forro"), ("forro_alfombra_esp", "forro_alfombra_plancha", "forro_espuma_plancha")),
    (_lista("espumas"), ("espuma_plancha", "espuma_holgura", "espuma_pared_min", "espuma_fondo_min", "espuma_radio",
                         "espuma_dedo_ancho", "espuma_dedo_largo", "espuma_densidad", "espuma_material", "espuma_plancha_medidas",
                         "ref_espuma_bloques")),
    (_lista("cajones"), ("cajon_esp", "cajon_material", "cajon_holgura", "cajon_desc_alto", "cajon_retiro", "corredera_esp",
                         "corredera_largos", "ref_corredera", "densidad_placa")),
    (_con_rieles, ("rack_desde", "rack_retiro", "rack_cables", "rack_traseros", "riel_ala", "riel_fondo", "riel_esp", "ref_riel")),
    (lambda p: _con_rieles(p) and bool(p.get("rack_traseros")), ("rack_dist_traseros",)),
    (_lista("encastres"), ("ref_plato", "encastre_corte", "encastre_radio", "encastre_ala", "encastre_profundidad", "encastre_remaches")),
    (_mas("pies"), ("ref_pie", "pie_diametro", "pie_alto")),
    (_con_bisagras, ("ref_bisagra",)),
    (_mas("topes"), ("ref_tope",)),
    (_mas("refuerzos"), ("refuerzo_nombre", "refuerzo_ala", "refuerzo_alto", "refuerzo_remaches", "refuerzo_esp", "rebaje_refuerzos")),
    (lambda p: float(p.get("refuerzos") or 0) > 0 and bool(p.get("rebaje_refuerzos")), ("rebaje_holgura",)),
)
_CONDICION: Dict[str, Callable[[P_], bool]] = {n: regla for regla, nombres in _REGLAS for n in nombres}


def se_usa(nombre: str, params: P_) -> bool:
    """False si el dato no cambia nada en este case (por ejemplo, la cazoleta en un case sin ruedas)."""
    regla = _CONDICION.get(nombre)
    return True if regla is None else regla(params)


# ------------------------------------------------------------------ medidas que pone el catálogo
def segun_catalogo(params: P_, cat: Any) -> Dict[str, Tuple[Any, str]]:
    """Datos que salen del artículo elegido: {parámetro: (valor que se usa, referencia)}. Lo escrito a
    mano en esos campos no se usa mientras el artículo esté elegido (ver «valores efectivos» en modelo.py)."""
    out: Dict[str, Tuple[Any, str]] = {}

    def poner(ref: Any, **claves: str) -> None:
        if cat.existe(ref or ""):
            for nombre, clave in claves.items():
                v = cat.dato(ref, clave, None)
                if v is not None:
                    out[nombre] = (v, ref)
    g = params.get
    placa = g("ref_placa") or ""
    poner(placa, placa_esp="esp", placa_largo="largo", placa_ancho="ancho")
    if cat.existe(placa):
        out["placa_material"] = (cat.nombre(placa), placa)
    poner(g("ref_angulo"), angulo_ala="ala", angulo_esp="esp")
    esq = g("ref_esquinero") or ""
    poner(esq, esq_pata="pata")
    if cat.existe(esq):
        pata = cat.dato(esq, "pata", g("esq_pata"))
        out["esq_descuento"] = (15 if cat.dato(esq, "paso", 0) > 0 else pata + 2, esq)
    manija = g("ref_manija") or ""
    corte = cat.dato(manija, "corte", None)
    if corte:
        out["manija_corte_ancho"], out["manija_corte_alto"] = (corte[0], manija), (corte[1], manija)
    poner(manija, manija_corte_radio="radio")
    rueda = g("ref_rueda_freno") or g("ref_rueda") or ""
    poner(rueda, rueda_diametro="diametro", rueda_alto="alto", rueda_placa="placa", rueda_agujeros="agujeros")
    if g("rueda_agujero_d"):
        poner(rueda, rueda_agujero_d="agujero_d")
    for ref, pre, prof, lado in ((g("ref_cazoleta") or "", "cazoleta", "cazoleta_prof", 0),
                                 (g("ref_plato") or "", "encastre", "encastre_profundidad", 1)):
        poner(ref, **{f"{pre}_corte": "corte", f"{pre}_radio": "radio", prof: "prof", f"{pre}_remaches": "remaches"})
        if cat.existe(ref):
            c = cat.dato(ref, "corte", g(f"{pre}_corte"))
            out[f"{pre}_ala"] = ((cat.dato(ref, "exterior", c)[lado] - c[lado]) / 2, ref)
    poner(g("ref_pie"), pie_diametro="diametro", pie_alto="alto")
    espuma = g("ref_espuma") or ""
    if cat.existe(espuma):
        out["espuma_esp"] = (cat.dato(espuma, "esp", 0), espuma)
    return out


# ------------------------------------------------------------------ nombres de las medidas y de los ejes
def nombres_medidas(orientacion: str) -> Dict[str, str]:
    """Cómo se llama cada medida con el case parado como se usa. En el .scad int_prof es el alto
    en un case frontal, e int_ancho en uno acostado."""
    if orientacion == "frontal":
        return {"ancho": "Ancho", "largo": "Alto", "alto": "Fondo", "cuerpo": "Fondo de cuerpo", "tapa": "Fondo de tapa"}
    if orientacion == "horizontal":
        return {"ancho": "Alto", "largo": "Fondo", "alto": "Ancho", "cuerpo": "Ancho de cuerpo", "tapa": "Ancho de tapa"}
    return {"ancho": "Ancho", "largo": "Largo", "alto": "Alto", "cuerpo": "Alto de cuerpo", "tapa": "Alto de tapa"}


# ------------------------------------------------------------------ valores que no existen
def opciones_invalidas(params: P_) -> List[Tuple[str, Any]]:
    """(parámetro, valor) de las opciones escritas en el .scad que la app no conoce."""
    return [(n, params[n]) for n, op in OPCIONES.items()
            if n in params and params[n] not in op and n != "slam_caras" and se_usa(n, params)]


def buscar(texto: str, filas: List[Tuple[str, str, str]]) -> List[str]:
    """Nombres de los datos que coinciden con lo escrito. `filas`: (nombre, etiqueta, resto del texto:
    sección y ayuda). Primero los que lo tienen en la etiqueta."""
    palabras = _plano(texto).split()
    if not palabras:
        return []
    puntos = []
    for i, (nombre, etiqueta, resto) in enumerate(filas):
        e, todo = _plano(etiqueta), _plano(f"{etiqueta} {resto} {nombre}")
        if all(p in todo for p in palabras):
            en_etiqueta = all(p in e for p in palabras)
            puntos.append((0 if en_etiqueta and e.startswith(palabras[0]) else 1 if en_etiqueta else 2, i, nombre))
    return [n for _, _, n in sorted(puntos)]


def _plano(t: str) -> str:
    import unicodedata
    return "".join(c for c in unicodedata.normalize("NFD", t.lower()) if unicodedata.category(c) != "Mn")


def etiqueta_opcion(nombre: str, valor: Any) -> Optional[str]:
    return OPCIONES.get(nombre, {}).get(valor)
