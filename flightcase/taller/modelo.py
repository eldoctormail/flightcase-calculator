"""Reglas de construcción del taller: traducción a Python de flightcase_gen/flightcase.scad.

Calcula, a partir de los parámetros de un proyecto, lo mismo que la parte "datos" del
generador de OpenSCAD: paneles, calados, marcas, perfiles, herrajes y avisos. Los
nombres de variables siguen a los del .scad para poder compararlos línea a línea.
Las medidas están en milímetros. Ejes: X = ancho (frente), Y = profundidad, Z = alto.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from ..paths import bundled_resource
from . import materiales as _mat
from . import herrajes_auto as _hauto
from . import piezas as _piezas

DESPUNTE_BARRA = 20.0  # lo que se descarta de cada barra para emparejar las puntas (cortar_barras)
TRAMO_MINIMO = 30.0  # tramos de perfil más cortos se omiten (el esquinero llega al cierre)


# ---------------------------------------------------------------------------
# Formato de números y textos igual que str() de OpenSCAD
# ---------------------------------------------------------------------------

def fmt(x: Any) -> str:
    if isinstance(x, bool):
        return "true" if x else "false"
    if isinstance(x, (int, float)):
        if isinstance(x, float) and (math.isinf(x) or math.isnan(x)):
            return "inf" if x > 0 else ("-inf" if x < 0 else "nan")
        if float(x) == int(round(float(x))) and abs(x) < 1e15:
            return str(int(round(float(x))))
        s = f"{float(x):.6g}"
        return s
    if isinstance(x, list):
        return "[" + ", ".join(fmt(v) if not isinstance(v, str) else f'"{v}"' for v in x) + "]"
    if x is None:
        return "undef"
    return str(x)


def s(*partes: Any) -> str:
    return "".join(fmt(p) for p in partes)


def round_os(x: float) -> float:
    """round() de OpenSCAD: mitades lejos del cero."""
    return math.floor(x + 0.5) if x >= 0 else -math.floor(-x + 0.5)


# ---------------------------------------------------------------------------
# Catálogo de herrajes
# ---------------------------------------------------------------------------

class CatalogoTaller:
    """Catálogo de herrajes, perfiles y placas. Sin `filas`: el de la app con los cambios
    del usuario encima (ver catalogo.py)."""

    def __init__(self, filas: Optional[List[Dict[str, Any]]] = None) -> None:
        if filas is None:
            from . import catalogo as _catalogo
            filas = _catalogo.filas_actuales()
        self.filas = filas
        self._por_ref = {}
        for f in filas:
            self._por_ref.setdefault(f["ref"], f)

    def fila(self, ref: str):
        return self._por_ref.get(ref) if ref else None

    def existe(self, ref: str) -> bool:
        return bool(ref) and ref in self._por_ref

    def nombre(self, ref: str) -> str:
        return self._por_ref[ref]["nombre"] if self.existe(ref) else ref

    def categoria(self, ref: str) -> str:
        return self._por_ref[ref]["categoria"] if self.existe(ref) else ""

    def verificado(self, ref: str) -> bool:
        return self._por_ref[ref]["verificado"] if self.existe(ref) else True

    def propio(self, ref: str) -> bool:
        """Cargado o cambiado por el usuario (no tal como viene con la app)."""
        return self.existe(ref) and self._por_ref[ref].get("origen") in ("propio", "modificado")

    def dato(self, ref: str, clave: str, defecto: Any) -> Any:
        if not self.existe(ref):
            return defecto
        return self._por_ref[ref]["datos"].get(clave, defecto)


_actual: Dict[str, Any] = {"filas": None, "cat": None}


def catalogo_actual() -> CatalogoTaller:
    """El catálogo en uso (se vuelve a armar sólo si el usuario lo cambió)."""
    from . import catalogo as _catalogo
    filas = _catalogo.filas_actuales()
    if _actual["filas"] is not filas:
        _actual["filas"], _actual["cat"] = filas, CatalogoTaller(filas)
    return _actual["cat"]


def parametros_por_defecto() -> Dict[str, Any]:
    return json.loads(bundled_resource("taller_parametros.json").read_text(encoding="utf-8"))


# ---------------------------------------------------------------------------
# Resultado
# ---------------------------------------------------------------------------

@dataclass
class Panel:
    id: str
    nombre: str
    grupo: str
    ancho: float
    alto: float
    # contorno del panel cuando no es un rectángulo (vista desde afuera, dentro de 0..ancho x 0..alto):
    # lados de un case inclinado; no está en flightcase.scad
    contorno: Optional[List[Tuple[float, float]]] = None


@dataclass
class Calado:
    panel: str
    tipo: str
    cx: float
    cy: float
    ancho: float
    alto: float
    radio: float
    # muesca abierta en un canto del panel ("y0" o "y1", ver calado_partido.py); vacío = calado cerrado
    borde: str = ""
    auto: str = ""      # id del herraje de las reglas al que pertenece (herrajes_auto.py)


@dataclass
class Marca:
    panel: str
    tipo: str
    x: float
    y: float
    ancho: float
    alto: float
    texto: str
    auto: str = ""      # id del herraje de las reglas al que pertenece (herrajes_auto.py)


@dataclass
class Perfil:
    nombre: str
    descripcion: str
    largo: float
    cantidad: int
    corte: str
    ref: str


@dataclass
class Herraje:
    nombre: str
    cantidad: int
    detalle: str
    ref: str
    peso: Optional[float] = None    # kg de cada uno, si se cargó a mano (artículos libres)
    libre: bool = False             # no es del case calculado: lo agregó el usuario a la lista


@dataclass
class ResultadoTaller:
    info: Dict[str, List[str]]
    paneles: List[Panel]
    calados: List[Calado]
    marcas: List[Marca]
    perfiles: List[Perfil]
    extras: List[list]
    herrajes: List[Herraje]
    panelmat: List[list]
    bandejas: List[list]
    avisos: List[str]
    valores: Dict[str, Any] = field(default_factory=dict)

    def panel(self, pid: str) -> Optional[Panel]:
        return next((p for p in self.paneles if p.id == pid), None)


# ---------------------------------------------------------------------------
# Cálculo
# ---------------------------------------------------------------------------

def _pos_n(L: float, n: int, margen: float) -> List[float]:
    if n == 1:
        return [L / 2]
    return [margen + i * (L - 2 * margen) / (n - 1) for i in range(n)]


def tornillos_marco(L: float) -> List[float]:
    """Posiciones de los tornillos en un tramo del marco de la base suelta: cada 150 mm, a 20 de las puntas."""
    if L < TRAMO_MINIMO:
        return []
    if L < 80:
        return [L / 2]
    n = math.floor(L / 150) + 2
    return [20 + (L - 40) * i / (n - 1) for i in range(n)]


# parámetros que son cantidades (van sin decimales)
ENTEROS = {"tapas", "pleg_cierres_esquina", "acceso_cierres_n", "cantidad_cases", "manijas_n", "cierres_frente_n",
           "cierres_lateral_n", "ruedas", "rueda_frenos", "rueda_fijas", "cazoleta_remaches", "bandeja_soportes", "encastre_remaches",
           "pies", "bisagras", "topes", "refuerzos", "refuerzo_remaches", "slam_hojas", "incl_rack_frente"}


def calcular(params: Optional[Dict[str, Any]] = None, catalogo: Optional[CatalogoTaller] = None) -> ResultadoTaller:
    P = parametros_por_defecto()
    if params:
        P.update(params)
    _revisar_filas(P)
    # ---- fórmulas (formulas.py): medidas calculadas a partir de otras; no está en flightcase.scad ----
    from . import formulas as _formulas
    _fx = _formulas.aplicar(P, parametros_por_defecto(), ENTEROS)
    cat = catalogo or catalogo_actual()
    # ---- piezas sueltas (piezas.py): la placa de un panel elegido en el 3D va como material por panel ----
    _pan_pz = [[c.pieza, c.ref, 0, ""] for c in _piezas.cambios(P).values()
               if _piezas.tipo_de(c.pieza) == "panel" and c.ref]
    if _pan_pz:
        P["paneles_material"] = list(P.get("paneles_material") or []) + _pan_pz
    # ---- ruedas de canto o de esquina (ruedas_canto.py): las elegidas como ruedas del case y las que van en la punta ----
    from . import ruedas_canto as _rcanto
    _av_canto = _rcanto.preparar(P, cat)
    # ---- medida interior de metal a metal (medida_interior.py); no está en flightcase.scad ----
    from . import medida_interior as _mi
    pedido = {k: P[k] for k in ("int_ancho", "int_prof", "int_alto_cuerpo", "int_alto_tapa")}
    _aj = _mi.ajustar(P, cat)
    res = _calcular(P, cat)
    res.valores["notas"] = notas(P)
    res.valores["formulas"] = _fx
    res.valores["medida_interior"] = dict(_aj, pedido=pedido) if _aj else None
    res.valores["dxf_capas"] = list(P.get("dxf_capas") or [])
    res.avisos[:0] = _fx.avisos + _av_canto
    res.avisos += _mi.avisos_paso(P, cat)
    from .control import avisos_control, avisos_medidas, solape_hibrido
    res.avisos[:0] = avisos_medidas(P, res)
    res.avisos += avisos_control(res)
    solape = solape_hibrido(P, res)
    if solape > 0.05:
        res.avisos.append(s("No cortes todavía con el sistema de perfil híbrido: con hibrido_descuento en ",
                            P["hibrido_descuento"], " mm las dos placas de cada arista se pisan ", round(solape, 2),
                            " mm. Medí hasta dónde entra la placa en tu perfil y corregí ese descuento."))
    return res


def articulos_libres(P: Dict[str, Any]) -> List[Herraje]:
    """Lo que se compra para el case y no está en el catálogo: [[artículo, cantidad, kg de cada uno, detalle], …]."""
    out = []
    for f in P.get("articulos_libres") or []:
        f = list(f) if isinstance(f, (list, tuple)) else [f]
        nombre = str(f[0]).strip() if f else ""
        cant = f[1] if len(f) > 1 and isinstance(f[1], (int, float)) else 1
        kg = f[2] if len(f) > 2 and isinstance(f[2], (int, float)) else 0
        if nombre and cant > 0:
            out.append(Herraje(nombre, math.ceil(cant), str(f[3]).strip() if len(f) > 3 and f[3] else "", "", kg or None, True))
    return out


def notas(P: Dict[str, Any]) -> List[str]:
    """Las notas del case, para la lista de materiales."""
    filas = [f[0] if isinstance(f, (list, tuple)) and f else f for f in P.get("notas") or []]
    return [t for t in (str(f).strip() for f in filas if f) if t]


# listas que se cargan por filas: (nombre para el aviso, datos obligatorios, columnas que son números)
_FILAS = {"piezas_extra": ("Piezas extra", ("nombre", "ancho", "alto", "espesor"), (1, 2, 3, 4)),
          "bandejas": ("Bandejas", ("ancho", "fondo", "altura"), (0, 1, 2, 3))}


def _revisar_filas(P: Dict[str, Any]) -> None:
    """Una fila incompleta dice cuál es y qué le falta (si no, daba «list index out of range»)."""
    for clave, (titulo, datos, _) in _FILAS.items():
        if not isinstance(P.get(clave) or [], (list, tuple)):
            raise ValueError(f"{titulo}: tiene que ser una lista de filas, cada una con {', '.join(datos)} («{P[clave]}»).")
    for clave, (titulo, datos, numeros) in _FILAS.items():
        for i, f in enumerate(P.get(clave) or [], 1):
            if not isinstance(f, (list, tuple)) or len(f) < len(datos):
                falta = ", ".join(datos[len(f):] if isinstance(f, (list, tuple)) else datos)
                raise ValueError(f"{titulo}, fila {i}: falta {falta} (cada fila lleva {', '.join(datos)}).")
            for k in numeros:
                if k < len(f) and (isinstance(f[k], bool) or not isinstance(f[k], (int, float))):
                    dato = datos[k] if k < len(datos) else ("cantidad" if clave == "piezas_extra" else "espesor")
                    raise ValueError(f"{titulo}, fila {i}: {dato} tiene que ser un número («{f[k]}»).")


def _calcular(P: Dict[str, Any], cat: CatalogoTaller) -> ResultadoTaller:
    g = P.get
    from . import formas as _formas
    if _formas.es_forma(P):     # rack inclinado, funda de rack, baúl plegable (formas.py)
        res = _formas.calcular(P, cat)
        res.valores["geo"]["colores_paneles"] = {k_: c_.hex for k_, c_ in _piezas.cambios(P).items()
                                                 if _piezas.tipo_de(k_) == "panel" and c_.hex}
        if any(_piezas.tipo_de(k) != "panel" for k in _piezas.cambios(P)):
            res.avisos.append("En este tipo de case todavía no se cambian esquineros ni ángulos sueltos: "
                              "esos cambios no se aplican.")
        return res

    int_ancho = g("int_ancho"); int_prof = g("int_prof")
    int_alto_cuerpo = g("int_alto_cuerpo"); int_alto_tapa = g("int_alto_tapa")
    tapas = g("tapas"); int_alto_tapa2 = g("int_alto_tapa2"); orientacion = g("orientacion")
    descuento_entre = g("descuento_entre")
    acceso_lateral = g("acceso_lateral"); acceso_junta = g("acceso_junta")
    acceso_cierres_n = g("acceso_cierres_n"); acceso_tipo = g("acceso_tipo")
    paredes_enteras = g("paredes_enteras"); paredes_enteras_cuerpo = g("paredes_enteras_cuerpo")
    cantidad_cases = g("cantidad_cases"); extremos_cubren = g("extremos_cubren")
    manijas_en = g("manijas_en"); piezas_extra = g("piezas_extra")
    placa_esp = g("placa_esp"); placa_material = g("placa_material")
    sistema = g("sistema"); angulo_ala = g("angulo_ala"); angulo_esp = g("angulo_esp")
    hibrido_descuento = g("hibrido_descuento"); hibrido_pared = g("hibrido_pared")
    esq_pata = g("esq_pata"); esq_descuento = g("esq_descuento")
    cierre_m_alto = g("cierre_m_alto"); cierre_m_sup = g("cierre_m_sup")
    cierre_h_alto = g("cierre_h_alto"); cierre_h_sup = g("cierre_h_sup")
    cierre_saliente = g("cierre_saliente"); cierre_hibrido = g("cierre_hibrido")
    manijas = g("manijas"); manija_corte_ancho = g("manija_corte_ancho"); manija_corte_alto = g("manija_corte_alto")
    manija_corte_radio = g("manija_corte_radio"); manija_centro_desde_arriba = g("manija_centro_desde_arriba")
    manijas_n = g("manijas_n"); manija_sep = g("manija_sep"); manija_pos = g("manija_pos")
    cierre_margen = g("cierre_margen"); cierres_laterales = g("cierres_laterales")
    cierres_frente_n = g("cierres_frente_n"); cierres_lateral_n = g("cierres_lateral_n")
    ruedas = g("ruedas"); rueda_diametro = g("rueda_diametro"); rueda_alto = g("rueda_alto")
    rueda_frenos = g("rueda_frenos"); rueda_placa = g("rueda_placa"); rueda_agujeros = g("rueda_agujeros")
    rueda_agujero_d = g("rueda_agujero_d"); rueda_margen = g("rueda_margen")
    base_ruedas = g("base_ruedas"); base_material = g("base_material"); base_pasantes = g("base_pasantes")
    # tipos de rueda, cazoletas y base suelta: no están en flightcase.scad (por defecto no cambian nada)
    rueda_fijas = int(g("rueda_fijas", 0) or 0); ref_rueda_fija = g("ref_rueda_fija", "") or ""
    cazoletas = bool(g("cazoletas", False)); ref_cazoleta = g("ref_cazoleta", "") or ""
    base_suelta = bool(g("base_suelta", False)); base_holgura = g("base_holgura", 4)
    bandejas = g("bandejas"); bandeja_soportes = g("bandeja_soportes"); ref_escuadra = g("ref_escuadra")
    encastres = g("encastres"); encastre_corte = g("encastre_corte"); encastre_radio = g("encastre_radio")
    encastre_ala = g("encastre_ala"); encastre_profundidad = g("encastre_profundidad")
    encastre_remaches = g("encastre_remaches")
    barra_largo = g("barra_largo"); sierra_kerf = g("sierra_kerf")
    placa_largo = g("placa_largo"); placa_ancho = g("placa_ancho"); placa_kerf = g("placa_kerf")
    placa_margen = g("placa_margen"); remache_paso = g("remache_paso"); remache_d = g("remache_d")
    ref_placa = g("ref_placa"); ref_angulo = g("ref_angulo"); ref_hibrido = g("ref_hibrido")
    ref_cierre_macho = g("ref_cierre_macho"); ref_cierre_hembra = g("ref_cierre_hembra")
    ref_esquinero = g("ref_esquinero"); ref_cierre = g("ref_cierre"); ref_manija = g("ref_manija")
    ref_rueda = g("ref_rueda"); ref_rueda_freno = g("ref_rueda_freno"); ref_plato = g("ref_plato")
    ref_remache = g("ref_remache"); usar_catalogo_remaches = g("usar_catalogo_remaches")
    pies = g("pies"); ref_pie = g("ref_pie"); pie_diametro = g("pie_diametro"); pie_alto = g("pie_alto")
    bisagras = g("bisagras"); ref_bisagra = g("ref_bisagra"); topes = g("topes")
    refuerzos = g("refuerzos"); refuerzo_nombre = g("refuerzo_nombre"); refuerzo_ala = g("refuerzo_ala")
    refuerzo_alto = g("refuerzo_alto"); refuerzo_remaches = g("refuerzo_remaches"); refuerzo_esp = g("refuerzo_esp")
    rebaje_refuerzos = g("rebaje_refuerzos"); rebaje_holgura = g("rebaje_holgura")
    ref_tope = g("ref_tope"); espuma_esp = g("espuma_esp"); ref_espuma = g("ref_espuma"); extras = g("extras")
    color_placa = g("color_placa"); color_tapa = g("color_tapa")
    # puertas: las tapas de un rack abren girando sobre bisagras en un costado (no está en flightcase.scad)
    puertas = bool(g("puertas", False)); puerta_lado = "der" if g("puerta_lado", "izq") == "der" else "izq"
    cd = cat.dato; ce = cat.existe
    # herrajes de las reglas que el usuario movió o eliminó: no está en flightcase.scad
    _auto = _hauto.Automaticos(_hauto.cambios(P))

    # ---- valores efectivos según catálogo ----
    E_placa_esp = cd(ref_placa, "esp", placa_esp)
    E_placa_material = cat.nombre(ref_placa) if ce(ref_placa) else placa_material
    E_placa_largo = cd(ref_placa, "largo", placa_largo)
    E_placa_ancho = cd(ref_placa, "ancho", placa_ancho)
    E_angulo_ala = cd(ref_angulo, "ala", angulo_ala)
    E_angulo_esp = cd(ref_angulo, "esp", angulo_esp)
    E_esq_pata = cd(ref_esquinero, "pata", esq_pata)
    _esq_paso = cd(ref_esquinero, "paso", 0)
    E_esq_descuento = esq_descuento if not ce(ref_esquinero) else (15 if _esq_paso > 0 else E_esq_pata + 2)
    _esq_remaches = cd(ref_esquinero, "remaches", 3)

    _man_cat = ce(ref_manija)
    _man_emb = cd(ref_manija, "tipo", "embutida") == "embutida"
    _corte_def = [manija_corte_ancho, manija_corte_alto]
    E_manija_corte_ancho = cd(ref_manija, "corte", _corte_def)[0] if _man_cat else manija_corte_ancho
    E_manija_corte_alto = cd(ref_manija, "corte", _corte_def)[1] if _man_cat else manija_corte_alto
    E_manija_corte_radio = cd(ref_manija, "radio", manija_corte_radio)
    _man_remaches = cd(ref_manija, "remaches", 6)

    _cie_tipo = cd(ref_cierre, "tipo", "superficie")
    _cie_emb = _cie_tipo == "embutido"
    _cie_corte = cd(ref_cierre, "corte", [0, 0])
    _cie_radio = cd(ref_cierre, "radio", 8)
    _cie_tapa = float(cd(ref_cierre, "corte_tapa", 0) or 0) if _cie_emb else 0.0   # calado partido en la junta
    _cie_remaches = cd(ref_cierre, "remaches", 6)

    _rueda_ref_geo = ref_rueda_freno if ref_rueda_freno != "" else ref_rueda
    E_rueda_diametro = cd(_rueda_ref_geo, "diametro", rueda_diametro)
    E_rueda_alto = cd(_rueda_ref_geo, "alto", rueda_alto)
    E_rueda_placa = cd(_rueda_ref_geo, "placa", rueda_placa)
    E_rueda_agujeros = cd(_rueda_ref_geo, "agujeros", rueda_agujeros)
    E_rueda_agujero_d = 0 if rueda_agujero_d == 0 else cd(_rueda_ref_geo, "agujero_d", rueda_agujero_d)

    # cuáles de las 4 ruedas son fijas (las últimas, del lado opuesto a las de freno)
    _fijas_pedidas = max(0, min(4, rueda_fijas)) if ruedas == 4 else 0
    _n_fijas = min(_fijas_pedidas, 4 - max(0, min(4, rueda_frenos)))

    def _tipo_rueda(i):
        return "fija" if i >= 4 - _n_fijas else ("freno" if i < rueda_frenos else "giratoria")

    def _ref_tipo(tipo):
        if tipo == "fija":
            return ref_rueda_fija if ref_rueda_fija != "" else ref_rueda
        return (ref_rueda_freno if ref_rueda_freno != "" else ref_rueda) if tipo == "freno" else ref_rueda

    _rueda_dims = {t_: [cd(_ref_tipo(t_), "diametro", E_rueda_diametro), cd(_ref_tipo(t_), "alto", E_rueda_alto)]
                   for t_ in ("giratoria", "freno", "fija")}

    # cazoletas: la rueda va metida en una cubeta embutida en el piso
    _caz_pedida = cazoletas and ruedas == 4
    _caz = _caz_pedida and not (len(base_ruedas) >= 2 or base_suelta)
    E_caz_corte = cd(ref_cazoleta, "corte", g("cazoleta_corte", [170, 160]))
    E_caz_ala = ((cd(ref_cazoleta, "exterior", E_caz_corte)[0] - E_caz_corte[0]) / 2) if ce(ref_cazoleta) \
        else g("cazoleta_ala", 12)
    E_caz_prof = cd(ref_cazoleta, "prof", g("cazoleta_prof", 35))
    E_caz_radio = cd(ref_cazoleta, "radio", g("cazoleta_radio", 10))
    E_caz_remaches = cd(ref_cazoleta, "remaches", g("cazoleta_remaches", 8))
    _caz_ext = [E_caz_corte[0] + 2 * E_caz_ala, E_caz_corte[1] + 2 * E_caz_ala] if _caz else [0, 0]

    _pla_cat = ce(ref_plato)
    E_encastre_corte = cd(ref_plato, "corte", encastre_corte)
    E_encastre_radio = cd(ref_plato, "radio", encastre_radio)
    E_encastre_ala = ((cd(ref_plato, "exterior", E_encastre_corte)[1] - E_encastre_corte[1]) / 2) if _pla_cat else encastre_ala
    E_encastre_profundidad = cd(ref_plato, "prof", encastre_profundidad)
    E_encastre_remaches = cd(ref_plato, "remaches", encastre_remaches)

    _espuma = cd(ref_espuma, "esp", 0) if ce(ref_espuma) else espuma_esp

    # remache: el elegido o el más corto del catálogo que alcance
    _hib = sistema == "hibrido"
    _general = _mat.MaterialPanel(E_placa_material, E_placa_esp, E_placa_largo, E_placa_ancho, ref_placa if ce(ref_placa) else "")
    _rem_l_min = _mat.espesor_maximo(P, cat, _general) + (hibrido_pared if _hib else E_angulo_esp) + 3
    remaches_cat = [f["ref"] for f in cat.filas if f["categoria"] == "remache"]
    _rem_cands_d = [r for r in remaches_cat if cd(r, "d", 0) == remache_d and cd(r, "l", 0) >= _rem_l_min]
    _rem_cands = _rem_cands_d if _rem_cands_d else [r for r in remaches_cat if cd(r, "l", 0) >= _rem_l_min]
    _rem_l_best = min([cd(r, "l", 999) for r in _rem_cands] + [999])
    if ref_remache != "":
        E_remache_ref = ref_remache
    elif usar_catalogo_remaches:
        cands = [r for r in _rem_cands if cd(r, "l", 0) == _rem_l_best]
        E_remache_ref = cands[0] if cands else None
    else:
        E_remache_ref = None
    E_remache_d = cd(E_remache_ref or "", "d", remache_d)

    # ---- forro interior por cara (forro.py, no está en flightcase.scad) ----
    from . import forro as _fo
    _forro = _fo.resolver(P, cat, tapas == 2, _espuma, ref_espuma if ce(ref_espuma) else "") \
        if _fo.hay_forro(P) else None
    _e_t2 = _espuma

    # ---- medidas interiores (con espuma crece el case) ----
    if _forro is None:
        E_int_ancho = int_ancho + 2 * _espuma
        E_int_prof = int_prof + 2 * _espuma
        E_int_alto_cuerpo = int_alto_cuerpo + _espuma
        E_int_alto_tapa = int_alto_tapa + _espuma
    else:   # cada cara crece lo que mide su forro; las paredes de la tapa no cambian el exterior
        _fe_ = _forro.esp
        E_int_ancho = int_ancho + _fe_("izq") + _fe_("der")
        E_int_prof = int_prof + _fe_("frente") + _fe_("trasera")
        E_int_alto_cuerpo = int_alto_cuerpo + (0 if tapas == 2 else _fe_("piso"))
        E_int_alto_tapa = int_alto_tapa + _fe_("techo")
        _espuma, _e_t2 = 0, _fe_("base2")

    _t = E_placa_esp
    _d = hibrido_descuento if _hib else 0
    _hp = hibrido_pared if _hib else 0
    pared = _t + _hp

    _2t = tapas == 2
    _hz = orientacion == "horizontal"
    _fr = orientacion == "frontal"
    _door = puertas and _fr
    _lado_c = "izq" if puerta_lado == "der" else "der"     # donde cierran las puertas
    _acost = _hz or _fr
    _fe = paredes_enteras != "laterales"
    _fec = (paredes_enteras if paredes_enteras_cuerpo == "" else paredes_enteras_cuerpo) != "laterales"
    _ce = _t if (extremos_cubren and not _hib) else 0
    E_int_alto_tapa2 = (int_alto_tapa if int_alto_tapa2 < 0 else int_alto_tapa2) + _e_t2

    ext_ancho = E_int_ancho + 2 * pared
    ext_prof = E_int_prof + 2 * pared
    ext_alto_tapa2 = E_int_alto_tapa2 + pared if _2t else 0
    ext_alto_cuerpo = E_int_alto_cuerpo if _2t else E_int_alto_cuerpo + pared
    ext_alto_tapa = E_int_alto_tapa + pared
    ext_alto = ext_alto_tapa2 + ext_alto_cuerpo + ext_alto_tapa
    z_cierre2 = ext_alto_tapa2
    z_cierre = ext_alto_tapa2 + ext_alto_cuerpo
    mundo_largo = ext_alto if _hz else ext_ancho
    mundo_prof = ext_alto if _fr else ext_prof
    mundo_alto = ext_ancho if _hz else (ext_prof if _fr else ext_alto)

    h_pared_cuerpo = ext_alto_cuerpo - 2 * cierre_m_sup if _2t else ext_alto_cuerpo - cierre_m_sup - _d - _ce
    h_pared_tapa = ext_alto_tapa - cierre_h_sup - _d - _ce
    h_pared_tapa2 = ext_alto_tapa2 - cierre_h_sup - _d - _ce
    z0_cuerpo = z_cierre2 + cierre_m_sup if _2t else _d + _ce

    _de = descuento_entre
    w_frente = ext_ancho - 2 * _d if _hib else (ext_ancho if _fe else ext_ancho - 2 * _t - _de)
    w_lateral = ext_prof - 2 * _d if _hib else (ext_prof - 2 * _t - _de if _fe else ext_prof)
    w_piso = ext_ancho - 2 * _d if _hib else (ext_ancho if _ce > 0 else ext_ancho - 2 * _t - _de)
    d_piso = ext_prof - 2 * _d if _hib else (ext_prof if _ce > 0 else ext_prof - 2 * _t - _de)

    off_frente = _d if _hib else (0 if _fe else _t + _de / 2)
    off_lateral = _d if _hib else (_t + _de / 2 if _fe else 0)
    wfc = w_frente if _hib else (ext_ancho if _fec else ext_ancho - 2 * _t - _de)
    wlc = w_lateral if _hib else (ext_prof - 2 * _t - _de if _fec else ext_prof)
    ofc = _d if _hib else (0 if _fec else _t + _de / 2)
    olc = _d if _hib else (_t + _de / 2 if _fec else 0)
    _ala_arista = 15 if _hib else E_angulo_ala

    # ---- tapa de acceso lateral ----
    junta_inglete = True
    _acc = acceso_lateral > 0 and not _hz
    _cub = _acc and acceso_tipo == "cubierta" and _fr
    _ing_junta = _cub and cierre_hibrido and junta_inglete
    _a_acc = acceso_lateral
    _j_acc = cierre_m_sup + cierre_h_sup if acceso_junta < 0 else acceso_junta
    _w_low = wlc - _a_acc - _j_acc

    def lat_pieza(cara, x):
        if not _acc:
            return [f"cuerpo_{cara}", x]
        if cara == "izq":
            return ["acceso_izq", x] if x < _a_acc else ["cuerpo_izq", x - _a_acc - _j_acc]
        return ["cuerpo_der", x] if x < _w_low else ["acceso_der", x - _w_low - _j_acc]

    def _band_esp(b):
        return b[3] if len(b) > 3 else E_placa_esp

    def _band_mat(b):
        return b[4] if len(b) > 4 else (s("Placa ", b[3], " mm") if len(b) > 3 else E_placa_material)

    # ---- nombres ----
    _t1 = " tapa del." if _fr else ((" tapa izq." if _hz else " tapa sup.") if _2t else " tapa")
    _t2 = " tapa tras." if _fr else (" tapa der." if _hz else " tapa inf.")

    def nombre_panel(pid):
        if pid == "piso":
            return "Piso (cuerpo)"
        if pid == "techo":
            return "Cara tapa delantera" if _fr else (("Cara tapa izq." if _2t else "Cara de la tapa") if _hz else ("Techo (tapa sup.)" if _2t else "Techo (tapa)"))
        if pid == "base2":
            return "Cara tapa trasera" if _fr else ("Cara tapa der." if _hz else "Fondo (tapa inf.)")
        if pid == "cuerpo_frente":
            return "Piso cuerpo" if _fr else "Frente cuerpo"
        if pid == "cuerpo_trasera":
            return ("Techo cuerpo (cubierta)" if _cub else "Techo cuerpo") if _fr else "Trasera cuerpo"
        if pid == "cuerpo_izq":
            return "Piso cuerpo" if _hz else "Lateral izq. cuerpo" + (" (parte fija)" if _acc else "")
        if pid == "cuerpo_der":
            return "Techo cuerpo" if _hz else "Lateral der. cuerpo" + (" (parte fija)" if _acc else "")
        if pid == "base_ruedas":
            return "Base de ruedas"
        if pid.startswith("bandeja"):
            return s("Bandeja interna ", int(pid[7:]) + 1) if len(bandejas) > 1 else "Bandeja interna"
        if pid == "acceso_izq":
            return "Lateral izq. de la cubierta" if _cub else "Tapa de acceso izq."
        if pid == "acceso_der":
            return "Lateral der. de la cubierta" if _cub else "Tapa de acceso der."
        for pre, suf in (("tapa_", _t1), ("tapa2_", _t2)):
            if pid.startswith(pre):
                cara = pid[len(pre):]
                if cara == "frente":
                    return ("Piso" if _fr else "Frente") + suf
                if cara == "trasera":
                    return ("Techo" if _fr else "Trasera") + suf
                if cara == "izq":
                    return ("Piso" if _hz else "Lateral izq.") + suf
                if cara == "der":
                    return ("Techo" if _hz else "Lateral der.") + suf
        return pid

    # ---- paneles ----
    filas_p = []
    if not _2t:
        filas_p.append(["piso", "cuerpo", w_piso, d_piso])
    filas_p += [["cuerpo_frente", "cuerpo", wfc, h_pared_cuerpo],
                ["cuerpo_trasera", "cuerpo", wfc, h_pared_cuerpo],
                ["cuerpo_izq", "cuerpo", _w_low if _acc else wlc, h_pared_cuerpo],
                ["cuerpo_der", "cuerpo", _w_low if _acc else wlc, h_pared_cuerpo]]
    if _acc:
        filas_p += [["acceso_izq", "cuerpo", _a_acc, h_pared_cuerpo], ["acceso_der", "cuerpo", _a_acc, h_pared_cuerpo]]
    filas_p += [["techo", "tapa", w_piso, d_piso],
                ["tapa_frente", "tapa", w_frente, h_pared_tapa],
                ["tapa_trasera", "tapa", w_frente, h_pared_tapa],
                ["tapa_izq", "tapa", w_lateral, h_pared_tapa],
                ["tapa_der", "tapa", w_lateral, h_pared_tapa]]
    if _2t:
        filas_p += [["base2", "tapa2", w_piso, d_piso],
                    ["tapa2_frente", "tapa2", w_frente, h_pared_tapa2],
                    ["tapa2_trasera", "tapa2", w_frente, h_pared_tapa2],
                    ["tapa2_izq", "tapa2", w_lateral, h_pared_tapa2],
                    ["tapa2_der", "tapa2", w_lateral, h_pared_tapa2]]
    if base_suelta and not _acost:
        _g_s = 2 * (base_holgura + E_angulo_esp)
        filas_p.append(["base_ruedas", "cuerpo", ext_ancho + _g_s, ext_prof + _g_s])
    elif len(base_ruedas) >= 2:
        filas_p.append(["base_ruedas", "cuerpo", base_ruedas[0], base_ruedas[1]])
    for i, b in enumerate(bandejas):
        filas_p.append([f"bandeja{i}", "cuerpo", b[0], b[1]])
    paneles = [Panel(p[0], nombre_panel(p[0]), p[1], p[2], p[3]) for p in filas_p]
    por_id = {p.id: p for p in paneles}
    # material y espesor propios de algunos paneles (materiales.py): no está en flightcase.scad
    _mat_pan = _mat.asignar(P, cat, paneles, _general)

    def _esp_de(pid):
        return _mat_pan[pid].esp if pid in _mat_pan else _t
    _panel_base = "cuerpo_izq" if _hz else ("cuerpo_frente" if _fr else ("base2" if _2t else "piso"))

    # ---- manijas ----
    _man_lugar = ("frente" if _hz else "laterales") if manijas_en == "auto" else manijas_en
    _man_paneles = ["cuerpo_frente", "cuerpo_trasera"] if _man_lugar == "frente" else ["cuerpo_izq", "cuerpo_der"]
    _man_w_panel = wfc if _man_lugar == "frente" else (_w_low if _acc else wlc)
    _man_wl = E_manija_corte_alto if _acost else E_manija_corte_ancho
    _man_hl = E_manija_corte_ancho if _acost else E_manija_corte_alto
    _man_cy = h_pared_cuerpo / 2 if (_2t or _acost) else h_pared_cuerpo - manija_centro_desde_arriba
    _man_cx0 = _man_w_panel / 2
    _man_n = max(1, min(2, manijas_n))
    _man_largo = _man_hl if _acost else _man_wl      # lo que ocupa cada manija a lo largo de la fila
    if manija_sep > 0:
        _man_sep = manija_sep
    else:
        _man_sep = max((h_pared_cuerpo if _acost else _man_w_panel) / 3, _man_largo + 60)
    _man_aviso = ""
    # pared muy baja: la manija no entra a lo alto pero sí girada 90°
    if manijas and _man_hl > h_pared_cuerpo - 20 and _man_wl <= h_pared_cuerpo - 20 \
            and _man_hl <= _man_w_panel - 20:
        _man_wl, _man_hl = _man_hl, _man_wl
        _man_cy = h_pared_cuerpo / 2
        if _acost:
            _man_n = 1
        _man_aviso = "La manija va girada 90°: en la otra posición no entra en la placa."
    elif manijas and _man_hl <= h_pared_cuerpo - 20 and not (_2t or _acost) \
            and (_man_cy - _man_hl / 2 < 0 or _man_cy + _man_hl / 2 > h_pared_cuerpo):
        # manija_centro_desde_arriba la deja afuera pero entra: va al medio de lo que queda libre
        _man_cy = (_ala_arista + h_pared_cuerpo - (cierre_m_alto - cierre_m_sup)) / 2
        _man_aviso = s("La manija se corrió para que entre en la placa: su centro queda a ", h_pared_cuerpo - _man_cy,
                       " mm del borde de arriba (manija_centro_desde_arriba pide ", manija_centro_desde_arriba, ").")
    # dos manijas que con la separación automática se salen de la placa o quedan debajo del aluminio:
    # se juntan lo que haga falta y, si ni así entran, va una sola (flightcase.scad las deja afuera)
    if manijas and _man_n == 2:
        _man_fila = h_pared_cuerpo if _acost else _man_w_panel
        _man_alu = cierre_m_alto - cierre_m_sup if _2t and _acost else _ala_arista
        # lo que tapa el aluminio en cada punta de la placa (que puede ir metida entre las otras paredes)
        _man_ext_fila = ext_ancho if _man_lugar == "frente" else ext_prof
        _man_tapa = _man_alu if _acost or _acc else max(_man_alu - (_man_ext_fila - _man_fila) / 2, 0)
        _man_libre = _man_fila - 2 * _man_tapa
        if manija_sep > 0:
            if _man_libre < _man_sep + _man_largo <= _man_fila:
                _man_aviso += (" " if _man_aviso else "") + s("Con las dos manijas a ", manija_sep, " mm entre centros (manija_sep) el calado queda "
                               "debajo del aluminio: juntalas a ", max(_man_libre - _man_largo, 0), " mm o menos, o poné una sola.")
        elif _man_sep + _man_largo > _man_libre:
            _man_borde = _man_alu + 10
            _man_max = _man_fila - 2 * _man_borde - _man_largo
            if _man_max >= _man_largo + 20:
                _man_sep = _man_max
                _man_aviso += (" " if _man_aviso else "") + s("Las dos manijas de cada lado se juntaron a ", _man_sep, " mm entre centros para que entren en la placa sin quedar debajo del aluminio.")
            else:
                _man_n = 1
                _man_aviso += (" " if _man_aviso else "") + s("Dos manijas por lado no entran en la placa (", _man_fila, " mm) sin quedar debajo del aluminio: se pone una sola en cada lado. "
                               "Para llevar dos hace falta un cuerpo más grande o manijas más chicas.")

    def _man_pos(p):
        if _fr and _man_lugar == "laterales":
            fx = _man_w_panel * (1 - manija_pos) if p == "cuerpo_izq" else _man_w_panel * manija_pos
        else:
            fx = _man_cx0
        out = []
        for i in range(_man_n):
            o = 0 if _man_n == 1 else (-1 if i == 0 else 1) * _man_sep / 2
            out.append([fx, _man_cy + o] if _acost else [_man_cx0 + o, _man_cy])
        return out

    _manijas_pos = []       # [panel, x, y, ancho, alto, id] de las que quedan
    if manijas:
        _man_ext = cd(ref_manija, "exterior", None) or [_man_wl, _man_hl]
        if (_man_ext[0] > _man_ext[1]) != (_man_wl > _man_hl):
            _man_ext = [_man_ext[1], _man_ext[0]]
        for p in _man_paneles:
            for i, q in enumerate(_man_pos(p)):
                _id = f"manija:{p[7:]}:{i}"
                dx, dy = _auto.corrimiento(_id)
                w, h = max(_man_wl, _man_ext[0]), max(_man_hl, _man_ext[1])
                gira = _auto.girado(_id)
                if _auto.poner(_id, ref_manija, p, q[0] + dx, q[1] + dy, *((h, w) if gira else (w, h))):
                    _manijas_pos.append([p, q[0] + dx, q[1] + dy, *((_man_hl, _man_wl) if gira else (_man_wl, _man_hl)), _id])

    # ---- ruedas, base, platos y pies ----
    _rueda_m = E_esq_pata + rueda_margen
    _piso_ox = (ext_ancho - w_piso) / 2
    _piso_oy = (ext_prof - d_piso) / 2
    _pb = por_id.get(_panel_base)
    # base suelta (wheel board): tabla con marco de ángulo en la que se apoya el case parado
    _suelta = base_suelta and not _acost
    _marco_ala, _marco_esp = E_angulo_ala, E_angulo_esp
    _marco_g = base_holgura + _marco_esp          # del canto de la base a la cara del case
    _base = len(base_ruedas) >= 2 or _suelta
    _bx = (ext_ancho + 2 * _marco_g) if _suelta else (base_ruedas[0] if _base else 0)
    _by = (ext_prof + 2 * _marco_g) if _suelta else (base_ruedas[1] if _base else 0)
    _bt = (base_ruedas[2] if len(base_ruedas) > 2 else 18) if _base else 0
    _bgap = hibrido_pared if _hib else E_angulo_esp
    _bo = [_pb.ancho / 2 - _bx / 2, _pb.alto / 2 - _by / 2] if _base else [0, 0]
    _bm = rueda_margen + 10
    _bl_offx = (olc if _hz else ofc) if _acost else _piso_ox
    _bl_x = max(_ala_arista, refuerzo_ala + rebaje_holgura if (_acost and refuerzos > 0) else 0) - _bl_offx + 10
    _bl_ylo = (((cierre_m_alto - cierre_m_sup) if _2t else _ala_arista - z0_cuerpo) + 10) if _acost else _ala_arista - _piso_oy + 10
    _bl_yhi = (cierre_m_alto - cierre_m_sup) + 10 if _acost else _ala_arista - _piso_oy + 10
    _bh = [E_rueda_agujeros[0] / 2 + E_rueda_agujero_d / 2, E_rueda_agujeros[1] / 2 + E_rueda_agujero_d / 2]
    _bp = _base and base_pasantes and not _suelta
    _mf = [_marco_ala + 5 + _bh[0], _marco_ala + 5 + _bh[1]] if _suelta else [-1e9, -1e9]   # bulones fuera del marco
    _rx0 = max(_bo[0] + _bm + E_rueda_placa[0] / 2, _bl_x + _bh[0] if _bp else -1e9, _bo[0] + _mf[0])
    _rx1 = min(_bo[0] + _bx - _bm - E_rueda_placa[0] / 2, _pb.ancho - _bl_x - _bh[0] if _bp else 1e9, _bo[0] + _bx - _mf[0])
    _ry0 = max(_bo[1] + _bm + E_rueda_placa[1] / 2, _bl_ylo + _bh[1] if _bp else -1e9, _bo[1] + _mf[1])
    _ry1 = min(_bo[1] + _by - _bm - E_rueda_placa[1] / 2, _pb.alto - _bl_yhi - _bh[1] if _bp else 1e9, _bo[1] + _by - _mf[1])
    ruedas_en_base = ([[(_rx0 if sx == 0 else _rx1) - _bo[0], (_ry0 if sy == 0 else _ry1) - _bo[1]]
                       for sx in (0, 1) for sy in (0, 1)] if (_base and ruedas == 4) else [])
    _enc_ext = [E_encastre_corte[0] + 2 * E_encastre_ala, E_encastre_corte[1] + 2 * E_encastre_ala]
    _enc_m = max(E_esq_pata, _ala_arista) + rueda_margen
    _off_rx = max(_rueda_m + E_rueda_placa[0] / 2, _enc_m + _enc_ext[0] / 2 if encastres else 0,
                  _enc_m + _caz_ext[0] / 2 if _caz else 0)
    _off_ry = max(_rueda_m + E_rueda_placa[1] / 2, _enc_m + _enc_ext[1] / 2 if encastres else 0,
                  _enc_m + _caz_ext[1] / 2 if _caz else 0)
    if _base and not _acost and ruedas == 4:
        pos_ruedas = [[c[0] + _bo[0] + _piso_ox, c[1] + _bo[1] + _piso_oy] for c in ruedas_en_base]
    else:
        pos_ruedas = [[_off_rx if sx == 0 else ext_ancho - _off_rx, _off_ry if sy == 0 else ext_prof - _off_ry]
                      for sx in (0, 1) for sy in (0, 1)]
    _dr = [_auto.corrimiento(f"rueda:{i}") for i in range(4)]
    _vivas = [i for i in range(4) if ruedas == 4 and not _auto.quitado(f"rueda:{i}")]     # las que no se eliminaron
    _n_ruedas = len(_vivas)
    ruedas_centros = [[pos_ruedas[i][0] + _dr[i][0], pos_ruedas[i][1] + _dr[i][1]] for i in _vivas] if not _acost else []
    encastres_centros, _encastres_ids = [], []
    if encastres and not _acost:
        for i, c in enumerate(pos_ruedas):
            _id = f"plato:{i}"
            dx, dy = _auto.corrimiento(_id)
            if _auto.poner(_id, ref_plato, "techo", c[0] + dx - _piso_ox, c[1] + dy - _piso_oy, *_enc_ext):
                encastres_centros.append([c[0] + dx, c[1] + dy])
                _encastres_ids.append(_id)

    _pb_offx = olc if _hz else ofc
    _pb_ylo = (cierre_m_alto - cierre_m_sup) if _2t else max(E_esq_pata, _ala_arista) - z0_cuerpo
    _pb_yhi = cierre_m_alto - cierre_m_sup

    def _base_pos(w, h):
        if not _acost:
            return []
        m = max(E_esq_pata, _ala_arista) + rueda_margen - _pb_offx
        return [[m + w / 2 if sx == 0 else _pb.ancho - m - w / 2,
                 _pb_ylo + rueda_margen + h / 2 if sy == 0 else _pb.alto - _pb_yhi - rueda_margen - h / 2]
                for sx in (0, 1) for sy in (0, 1)]

    if ruedas != 4:
        ruedas_base = []
    elif _base:
        ruedas_base = [[c[0] + _bo[0], c[1] + _bo[1]] for c in ruedas_en_base]
    elif _acost:
        ruedas_base = _base_pos(max(E_rueda_placa[0], _caz_ext[0]), max(E_rueda_placa[1], _caz_ext[1]))
    else:
        ruedas_base = [[c[0] - _piso_ox, c[1] - _piso_oy] for c in pos_ruedas]
    for i, c in enumerate(ruedas_base):
        _id = f"rueda:{i}"
        _auto.poner(_id, _ref_tipo(_tipo_rueda(i)), _panel_base, c[0] + _dr[i][0], c[1] + _dr[i][1],
                    max(E_rueda_placa[0], _caz_ext[0]), max(E_rueda_placa[1], _caz_ext[1]),
                    detalle={"freno": "con freno", "fija": "fija"}.get(_tipo_rueda(i), ""), copiable=not (_base or _caz),
                    base=(_bo[0], _bo[1], _bo[0] + _bx, _bo[1] + _by) if _base else None)
    if ruedas == 4:
        ruedas_base = [[ruedas_base[i][0] + _dr[i][0], ruedas_base[i][1] + _dr[i][1]] for i in _vivas]
        if _base:
            ruedas_en_base = [[ruedas_en_base[i][0] + _dr[i][0], ruedas_en_base[i][1] + _dr[i][1]] for i in _vivas]

    _pie_d = cd(ref_pie, "diametro", pie_diametro)
    _pie_h = cd(ref_pie, "alto", pie_alto)
    _pie_o = max(E_esq_pata, _ala_arista) + rueda_margen + _pie_d / 2
    pies_centros = ([[_pie_o if sx == 0 else ext_ancho - _pie_o, _pie_o if sy == 0 else ext_prof - _pie_o]
                     for sx in (0, 1) for sy in (0, 1)] if (pies == 4 and not _acost) else [])
    _pies_base, _pies_ids = [], []      # en el panel de abajo, los que quedan
    if pies == 4:
        for i, c in enumerate(_base_pos(_pie_d, _pie_d) if _acost else [[q[0] - _piso_ox, q[1] - _piso_oy] for q in pies_centros]):
            _id = f"pie:{i}"
            dx, dy = _auto.corrimiento(_id)
            if _auto.poner(_id, ref_pie, _panel_base, c[0] + dx, c[1] + dy, _pie_d, _pie_d):
                _pies_base.append([c[0] + dx, c[1] + dy])
                _pies_ids.append(_id)
        if not _acost:
            pies_centros = [[c[0] + _piso_ox, c[1] + _piso_oy] for c in _pies_base]
    _n_pies = len(_pies_ids)

    # ---- cierres y bisagras ----
    def n_cierres(L):
        return 1 if L <= 450 else (2 if L <= 1000 else 3)

    def pos_cierres(L):
        return _pos_n(L, n_cierres(L), cierre_margen)

    def _pos_c(L, n):
        return _pos_n(L, n, cierre_margen) if n > 0 else pos_cierres(L)

    _lat_cierres = True if cierres_laterales == "si" else (False if cierres_laterales == "no" else ext_prof > 450)
    _caras_lat = (["der"] if _hz else ["izq", "der"]) if _lat_cierres else []
    _piano = ce(ref_bisagra) and cd(ref_bisagra, "largo", 0) > 0
    _con_bisagras = bisagras > 0
    _y_cierre_cuerpo = h_pared_cuerpo - (cierre_m_alto - cierre_m_sup)
    _y_cierre_tapa = cierre_h_alto - cierre_h_sup
    _y_cierre2_cuerpo = cierre_m_alto - cierre_m_sup
    _y_cierre2_tapa = h_pared_tapa2 - (cierre_h_alto - cierre_h_sup)
    _sin_frente = cierres_frente_n < 0
    _caras_c1 = ([] if (_fr or _sin_frente) else ["frente"]) + ([] if (_con_bisagras or _sin_frente) else ["trasera"]) + _caras_lat
    _caras_c2 = (([] if (_fr or _sin_frente) else ["frente"]) + ([] if _sin_frente else ["trasera"]) + _caras_lat) if _2t else []
    if _door:   # las puertas cierran sólo del costado opuesto a las bisagras
        _caras_c1 = [_lado_c]
        _caras_c2 = [_lado_c] if _2t else []

    def _xs_cara(c, of=off_frente, ol=off_lateral):
        if c in ("frente", "trasera"):
            return [x - of for x in _pos_c(ext_ancho, cierres_frente_n)]
        return [x - ol for x in _pos_c(ext_prof, cierres_lateral_n)]

    marcas: List[Marca] = []
    _medida_cie = [max(float(a_), float(b_)) for a_, b_ in zip(_cie_corte if _cie_emb else [0, 0], (50, 70))]

    def _en_junta(tipo, ref, plano, c, k, xc, x, medida):
        """Marcas de un cierre o bisagra: `xc` es su lugar en la pared del cuerpo y `x` en la de la tapa."""
        id_ = f"{tipo}:{plano}:{c}:{k}"
        dx, _ = _auto.corrimiento(id_, "x")
        c1 = plano == "c1"
        lp = lat_pieza(c, xc + dx) if c in ("izq", "der") else [f"cuerpo_{c}", xc + dx]
        if _auto.poner(id_, ref, lp[0], lp[1], _y_cierre_cuerpo + cierre_m_alto if c1 else _y_cierre2_cuerpo - cierre_m_alto,
                       medida[0], medida[1], "x"):
            marcas.append(Marca(lp[0], tipo, lp[1], _y_cierre_cuerpo if c1 else _y_cierre2_cuerpo, 0, 0, plano, id_))
            marcas.append(Marca(f"{'tapa_' if c1 else 'tapa2_'}{c}", tipo, x + dx, _y_cierre_tapa if c1 else _y_cierre2_tapa,
                                0, 0, plano, id_))

    for plano, caras in (("c1", _caras_c1), ("c2", _caras_c2)):
        for c in caras:
            for k, (x, xc) in enumerate(zip(_xs_cara(c), _xs_cara(c, ofc, olc))):
                _en_junta("cierre", ref_cierre, plano, c, k, xc, x, _medida_cie)
    if _con_bisagras and not _piano:
        if _door:
            for k, x in enumerate(_pos_n(ext_prof, bisagras, cierre_margen)):
                for plano in ("c1", "c2") if _2t else ("c1",):
                    _en_junta("bisagra", ref_bisagra, plano, puerta_lado, k, x - olc, x - off_lateral, (60, 60))
        else:
            for k, x in enumerate(_pos_n(ext_ancho, bisagras, cierre_margen)):
                _en_junta("bisagra", ref_bisagra, "c1", "trasera", k, x - ofc, x - off_frente, (60, 60))
    for i, n_r in enumerate(_vivas):
        txt = "fija" if _tipo_rueda(n_r) == "fija" else ("freno" if n_r < rueda_frenos else "placa rueda")
        if _base:
            marcas.append(Marca("base_ruedas", "rueda", ruedas_en_base[i][0], ruedas_en_base[i][1], E_rueda_placa[0], E_rueda_placa[1], txt, f"rueda:{n_r}"))
        else:
            marcas.append(Marca(_panel_base, "rueda", ruedas_base[i][0], ruedas_base[i][1], E_rueda_placa[0], E_rueda_placa[1], txt, f"rueda:{n_r}"))
    if pies == 4:
        for c, _id in zip(_pies_base, _pies_ids):
            marcas.append(Marca(_panel_base, "pie", c[0], c[1], _pie_d, _pie_d, "pie", _id))
    if _acc:
        for cara in ("izq", "der"):
            for k, y in enumerate(_pos_n(h_pared_cuerpo, acceso_cierres_n, cierre_margen)):
                _id = f"cierre_acceso:{cara}:{k}"
                y += _auto.corrimiento(_id, "y")[1]
                if not _auto.poner(_id, ref_cierre, f"cuerpo_{cara}", -_j_acc / 2 if cara == "izq" else _w_low + _j_acc / 2, y,
                                   70, 50, "y", copiable=False):
                    continue
                marcas.append(Marca(f"cuerpo_{cara}", "cierre_acceso",
                                    cierre_m_alto - cierre_m_sup if cara == "izq" else _w_low - (cierre_m_alto - cierre_m_sup),
                                    y, 0, 0, "-" if cara == "izq" else "+", _id))
                marcas.append(Marca(f"acceso_{cara}", "cierre_acceso",
                                    _a_acc - (cierre_h_alto - cierre_h_sup) if cara == "izq" else cierre_h_alto - cierre_h_sup,
                                    y, 0, 0, "+" if cara == "izq" else "-", _id))
    if manijas and not _man_emb:
        for p, x, y, w, h, _id in _manijas_pos:
            marcas.append(Marca(p, "manija_sup", x, y, w, h, "asa de superficie", _id))

    # ---- rebajes en la base de ruedas ----
    _rb_x1 = refuerzo_ala - _pb_offx - _bo[0] + rebaje_holgura
    _rb_y0 = max(0, _pb_yhi - _bo[1] - rebaje_holgura)
    _rb_y1 = min(_by / 2, _pb_yhi + refuerzo_alto - _bo[1] + rebaje_holgura)
    _rebajes = []
    if _base and _acost and refuerzos > 0 and rebaje_refuerzos and _rb_x1 > 0 and _rb_y1 > _rb_y0:
        for sx in (0, 1):
            for sy in (0, 1):
                _rebajes.append(Calado("base_ruedas", "rebaje", _rb_x1 / 2 if sx == 0 else _bx - _rb_x1 / 2,
                                       (_rb_y0 + _rb_y1) / 2 if sy == 0 else _by - (_rb_y0 + _rb_y1) / 2,
                                       _rb_x1, _rb_y1 - _rb_y0, 0))

    # ---- calados ----
    from . import calado_partido as _cp
    calados: List[Calado] = []
    _cie_partido = False
    _cal_acc: List[Calado] = []
    if manijas and _man_emb:
        for p, x, y, w, h, _id in _manijas_pos:
            calados.append(Calado(p, "manija", x, y, w, h, E_manija_corte_radio, auto=_id))
    if _cie_emb:
        _cal_cie, _cie_partido = _cp.calados(marcas, por_id, _cie_corte, _cie_radio, _cie_tapa, cierre_m_sup, cierre_h_sup)
        calados += _cal_cie
        if _acc and _cie_tapa > 0:      # los de la junta de la cubierta (o de las tapas de acceso)
            _cal_acc = _cp.de_acceso(marcas, por_id, _cie_corte, _cie_radio, _cie_tapa, _j_acc)
            calados += _cal_acc
    if E_rueda_agujero_d > 0 and (not _base or _bp) and not _caz:
        for n_r, c in zip(_vivas, ruedas_base):
            for ax in (-1, 1):
                for ay in (-1, 1):
                    calados.append(Calado(_panel_base, "agujero", c[0] + ax * E_rueda_agujeros[0] / 2,
                                          c[1] + ay * E_rueda_agujeros[1] / 2, E_rueda_agujero_d, E_rueda_agujero_d, E_rueda_agujero_d / 2,
                                          auto=f"rueda:{n_r}"))
    if E_rueda_agujero_d > 0 and _base:
        for n_r, c in zip(_vivas, ruedas_en_base):
            for ax in (-1, 1):
                for ay in (-1, 1):
                    calados.append(Calado("base_ruedas", "agujero", c[0] + ax * E_rueda_agujeros[0] / 2,
                                          c[1] + ay * E_rueda_agujeros[1] / 2, E_rueda_agujero_d, E_rueda_agujero_d, E_rueda_agujero_d / 2,
                                          auto=f"rueda:{n_r}"))
    if _caz:
        for n_r, c in zip(_vivas, ruedas_base):
            calados.append(Calado(_panel_base, "cazoleta", c[0], c[1], E_caz_corte[0], E_caz_corte[1], E_caz_radio, auto=f"rueda:{n_r}"))
    calados += _rebajes
    for c, _id in zip(encastres_centros, _encastres_ids):
        calados.append(Calado("techo", "encastre", c[0] - _piso_ox, c[1] - _piso_oy, E_encastre_corte[0], E_encastre_corte[1],
                              E_encastre_radio, auto=_id))

    # ---- perfiles ----
    _L_x = ext_ancho - 2 * E_esq_descuento
    _L_y = ext_prof - 2 * E_esq_descuento
    _L_zc = ext_alto_cuerpo - 2 * cierre_m_alto if _2t else ext_alto_cuerpo - cierre_m_alto - E_esq_descuento
    _L_zt = ext_alto_tapa - cierre_h_alto - E_esq_descuento
    _L_zt2 = ext_alto_tapa2 - cierre_h_alto - E_esq_descuento
    _n_ax = "Aristas horizontales de las caras" if _fr else ("Aristas verticales de las caras" if _hz else ("Aristas a lo ancho (extremos)" if _2t else "Aristas a lo ancho (piso y techo)"))
    _n_ay = "Aristas verticales de las caras" if _fr else ("Aristas a lo profundo de las caras" if _hz else ("Aristas a lo profundo (extremos)" if _2t else "Aristas a lo profundo (piso y techo)"))
    _n_vz = "Aristas a lo profundo" if _fr else ("Largueros" if _hz else "Verticales")
    _n_rings = 4 if _2t else 2
    _j_cub = olc + _a_acc + _j_acc / 2
    _ref_arista = ref_hibrido if _hib else ref_angulo
    _perfil_arista = cat.nombre(_ref_arista) if ce(_ref_arista) else ("Perfil híbrido" if _hib else s("Ángulo ", E_angulo_ala, "x", E_angulo_ala, "x", E_angulo_esp))
    _perfil_macho = "Perfil híbrido" if cierre_hibrido else (cat.nombre(ref_cierre_macho) if ce(ref_cierre_macho) else "Cierre macho")
    _perfil_hembra = _perfil_macho if cierre_hibrido else (cat.nombre(ref_cierre_hembra) if ce(ref_cierre_hembra) else "Cierre hembra")
    _ref_cm = "" if cierre_hibrido else ref_cierre_macho
    _ref_ch = "" if cierre_hibrido else ref_cierre_hembra
    _lados_a = "Lados verticales (punta larga)" if _hz else ("Lados horizontales (punta larga)" if _fr else "Frente y trasera (punta larga)")
    _lados_b = "Lados horizontales (punta larga)" if _hz else ("Lados verticales (punta larga)" if _fr else "Laterales (punta larga)")
    candidatos = [
        [_perfil_arista, _n_ax, _L_x, 4, "recto", _ref_arista],
        [_perfil_arista, _n_ay, _L_y, 4, "recto", _ref_arista],
        [_perfil_arista, _n_vz + " cuerpo", _L_zc, 4, "recto", _ref_arista],
        [_perfil_arista, _n_vz + _t1, _L_zt, 4, "recto", _ref_arista],
        [_perfil_arista, _n_vz + _t2, _L_zt2 if _2t else 0, 4, "recto", _ref_arista],
        [_perfil_macho, _lados_a, ext_ancho + 2 * cierre_saliente, _n_rings, "45/45", _ref_cm],
        [_perfil_macho, _lados_b, 0 if _cub else ext_prof + 2 * cierre_saliente, _n_rings, "45/45", _ref_cm],
        [_perfil_macho, "Lados verticales, tramo de la cubierta", cierre_saliente + _j_cub if _cub else 0, _n_rings, "45/45L" if _ing_junta else "45/recto", _ref_cm],
        [_perfil_macho, "Lados verticales, tramo fijo", cierre_saliente + ext_prof - _j_cub if _cub else 0, _n_rings, "45/45L" if _ing_junta else "45/recto", _ref_cm],
        [_perfil_hembra, _lados_a, ext_ancho + 2 * cierre_saliente, _n_rings, "45/45", _ref_ch],
        [_perfil_hembra, _lados_b, ext_prof + 2 * cierre_saliente, _n_rings, "45/45", _ref_ch],
        [_perfil_macho, "Junta tapa de acceso lateral", _L_zc + (2 * cierre_m_alto if _ing_junta else 0) if _acc else 0, 2, "45L/45L" if _ing_junta else "recto", _ref_cm],
        [_perfil_hembra, "Junta tapa de acceso lateral", _L_zc + (2 * cierre_h_alto if _ing_junta else 0) if _acc else 0, 2, "45L/45L" if _ing_junta else "recto", _ref_ch],
    ]
    # ---- piezas sueltas (piezas.py): cada esquinero y cada ángulo, con lo que le cambie el usuario ----
    _pz_geo = dict(horizontal=_hz, frontal=_fr, dos_tapas=_2t, z_cierre=z_cierre, z_cierre2=z_cierre2,
                   cierre_m_alto=cierre_m_alto, cierre_h_alto=cierre_h_alto, L_zc=_L_zc, L_zt=_L_zt, L_zt2=_L_zt2,
                   colocaciones=[dict(id=p_.id) for p_ in paneles])
    _pz_gen = _piezas.General(
        ref_esq=ref_esquinero, nombre_esq=cat.nombre(ref_esquinero) if ce(ref_esquinero) else "Esquinero bola", pata=E_esq_pata,
        remaches_esq=_esq_remaches, descuento=E_esq_descuento, ref_ar=_ref_arista, nombre_ar=_perfil_arista,
        ala=15 if _hib else E_angulo_ala, esp=hibrido_pared if _hib else E_angulo_esp, hibrido=_hib)
    _pz_esq, _pz_ar, _pz_avisos = _piezas.armar(
        _pz_geo, ext_ancho, ext_prof, ext_alto, _pz_gen, P, cat,
        {"x": _n_ax, "y": _n_ay, "zc": _n_vz + " cuerpo", "zt": _n_vz + _t1, "zt2": _n_vz + _t2})
    candidatos[:5] = _piezas.filas_perfiles(_pz_ar)
    perfiles = [Perfil(*p) for p in candidatos if p[2] >= TRAMO_MINIMO]
    if _cie_partido:
        _cp.anotar_perfiles(perfiles, (_perfil_macho, _perfil_hembra), _cie_corte[0])
    if _cal_acc:
        _cp.anotar_perfiles(perfiles, (_perfil_macho, _perfil_hembra), _cie_corte[0], juntas=True)

    # ---- herrajes ----
    _n_cierres = len([m for m in marcas if (m.tipo == "cierre" and por_id[m.panel].grupo == "cuerpo")
                      or (m.tipo == "cierre_acceso" and m.panel in ("cuerpo_izq", "cuerpo_der"))])
    _n_bisagras = ((2 if (_door and _2t) else 1) if _piano else len(_auto.quedan("bisagra"))) if _con_bisagras else 0
    # sin platos en un case acostado o frontal: la lista los sigue contando (y lo avisa)
    _n_platos = (len(encastres_centros) if not _acost else 4) if encastres else 0
    _por_tipo = [_tipo_rueda(i) for i in _vivas]
    _n_freno, _n_fija_q = _por_tipo.count("freno"), _por_tipo.count("fija")
    _largo_piano = (ext_prof if _door else ext_ancho) - 2 * (E_esq_pata + 10)
    _bis_rem = 2 * (math.floor(_largo_piano / 50) + 1) * _n_bisagras if _piano else cd(ref_bisagra, "remaches", 6) * _n_bisagras
    _tope_rem = cd(ref_tope, "remaches", 8) * topes
    _n_refuerzos = refuerzos * 4 * (2 if _2t else 1)
    _ref_rem = refuerzo_remaches * _n_refuerzos

    def remaches_tramo(L):
        return math.floor(max(L - 40, 0) / remache_paso) + 1

    _rem_aristas = sum(2 * remaches_tramo(p.largo) * p.cantidad for p in perfiles if p.corte == "recto")
    _rem_cierre = sum(remaches_tramo(p.largo) * p.cantidad for p in perfiles if p.corte != "recto")
    _rem_total = (_rem_aristas + _rem_cierre + _piezas.remaches_esquineros(_pz_esq) + _n_cierres * _cie_remaches
                  + len(_manijas_pos) * _man_remaches + _n_platos * E_encastre_remaches
                  + _bis_rem + _tope_rem + _ref_rem + (_n_ruedas * E_caz_remaches if _caz else 0))

    # marco de la base suelta: 4 tramos de ángulo, uno por lado, que dejan libres las esquinas
    # (ahí van las cantoneras del case); se atornillan a la base, sin remaches
    _marco = []
    if _suelta:
        _mlx = ext_ancho - 2 * (E_esq_pata + 10)
        _mly = ext_prof - 2 * (E_esq_pata + 10)
        _mx0, _my0 = _marco_g + E_esq_pata + 10, _marco_g + E_esq_pata + 10
        _marco = [dict(x0=_mx0, x1=_mx0 + _mlx, y0=0, y1=_marco_ala, borde="y0"),
                  dict(x0=_mx0, x1=_mx0 + _mlx, y0=_by - _marco_ala, y1=_by, borde="y1"),
                  dict(x0=0, x1=_marco_ala, y0=_my0, y1=_my0 + _mly, borde="x0"),
                  dict(x0=_bx - _marco_ala, x1=_bx, y0=_my0, y1=_my0 + _mly, borde="x1")]
        _perfil_marco = cat.nombre(ref_angulo) if ce(ref_angulo) else s("Ángulo ", _marco_ala, "x", _marco_ala, "x", _marco_esp)
        _marco = [tr for tr in _marco if (_mlx if tr["borde"] in ("y0", "y1") else _mly) >= TRAMO_MINIMO]
        for _txt, _ml in (("a lo ancho", _mlx), ("a lo profundo", _mly)):
            if _ml >= TRAMO_MINIMO:
                perfiles.append(Perfil(_perfil_marco, "Marco de la base suelta, " + _txt, _ml, 2, "recto", ref_angulo))
        _marco_tornillos = 2 * len(tornillos_marco(_mlx)) + 2 * len(tornillos_marco(_mly))
    _espuma_area = 2 * (E_int_ancho * E_int_prof + E_int_ancho * (E_int_alto_cuerpo + E_int_alto_tapa)
                        + E_int_prof * (E_int_alto_cuerpo + E_int_alto_tapa)) / 1e6
    _espuma_planchas = math.ceil(_espuma_area * 1.2 / 2)

    def nom(ref, defecto):
        return cat.nombre(ref) if ce(ref) else defecto

    if _door:
        cara_txt = s("lateral ", _lado_c, " (cierran las puertas)")
    elif _sin_frente:
        cara_txt = "laterales"
    elif _lat_cierres:
        cara_txt = "frente y laterales" if _con_bisagras else "frente, trasera y laterales"
    else:
        cara_txt = "frente" if _con_bisagras else "frente y trasera"
    _cie_detalle = cara_txt + (s(", embutido: calado ", _cie_corte[0], "x", _cie_corte[1],
                                 " partido entre cuerpo y tapa" if _cie_partido else "") if _cie_emb else "")

    H = []
    H.extend(_piezas.filas_esquineros(_pz_esq))
    if _n_cierres > 0:
        H.append([nom(ref_cierre, "Cierre mariposa"), _n_cierres, _cie_detalle, ref_cierre])
    if _manijas_pos:
        H.append([nom(ref_manija, "Manija embutida"), len(_manijas_pos),
                  s("calado ", E_manija_corte_ancho, "x", E_manija_corte_alto) if _man_emb else "de superficie", ref_manija])
    if _n_freno > 0:
        H.append([nom(ref_rueda_freno, s("Rueda giratoria Ø", E_rueda_diametro, " con freno")), _n_freno,
                  s("agujeros ", E_rueda_agujeros[0], "x", E_rueda_agujeros[1]), ref_rueda_freno])
    if _n_ruedas - _n_freno - _n_fija_q > 0:
        H.append([nom(ref_rueda, s("Rueda giratoria Ø", E_rueda_diametro, " sin freno")), _n_ruedas - _n_freno - _n_fija_q,
                  s("agujeros ", E_rueda_agujeros[0], "x", E_rueda_agujeros[1]), ref_rueda])
    if _n_fija_q > 0:
        H.append([nom(ref_rueda_fija, s("Rueda fija Ø", _rueda_dims["fija"][0], " (sin giro)")), _n_fija_q,
                  s("agujeros ", E_rueda_agujeros[0], "x", E_rueda_agujeros[1], ", del lado opuesto a las de freno"),
                  ref_rueda_fija])
    if _caz and _n_ruedas:
        H.append([nom(ref_cazoleta, "Cazoleta de acero para rueda"), _n_ruedas,
                  s("calado ", E_caz_corte[0], "x", E_caz_corte[1], ", prof. ", E_caz_prof, ", remachada por el reborde"),
                  ref_cazoleta])
    if _n_ruedas and _suelta:
        H.append([s("Bulón M", math.floor(E_rueda_agujero_d - 0.5), " cabeza fresada + arandela + tuerca autofrenante"), 4 * _n_ruedas,
                  s("para agujero Ø", E_rueda_agujero_d, " avellanado por arriba de la base, largo ≥ ", _bt + 15, " mm"), ""])
    elif _n_ruedas:
        largo_bulon = 20 if _caz else (_bt + (E_placa_esp + _bgap if base_pasantes else 0) if _base else E_placa_esp) + 15
        H.append([s("Bulón M", math.floor(E_rueda_agujero_d - 0.5), " + arandela + tuerca autofrenante"), 4 * _n_ruedas,
                  s("para agujero Ø", E_rueda_agujero_d, ", largo ≥ ", largo_bulon, " mm")
                  + (" (en la cazoleta)" if _caz else ""), ""])
    if _suelta:
        H.append(["Tornillo para madera (marco de la base suelta)", _marco_tornillos,
                  s("cada 150 mm, que no atraviesen la base de ", _bt, " mm"), ""])
    if _base and not base_pasantes and not _suelta:
        H.append(["Tornillo para fijar la base al piso", 8, "o tuerca de clavar + bulón", ""])
    if bandejas:
        H.append([nom(ref_escuadra, "Escuadra para bandeja"), len(bandejas) * bandeja_soportes,
                  "2 por costado, atornilladas a costado y bandeja", ref_escuadra])
        H.append(["Tornillo para madera (escuadras de bandeja)", len(bandejas) * bandeja_soportes * 4,
                  s("4 por escuadra, que no atraviesen la placa de ", E_placa_esp, " mm"), ""])
    if _n_platos:
        H.append([nom(ref_plato, "Plato de apilado (encastre de rueda)"), _n_platos,
                  s("calado ", E_encastre_corte[0], "x", E_encastre_corte[1], ", prof. ", E_encastre_profundidad), ref_plato])
    if _n_pies:
        H.append([nom(ref_pie, "Pie de goma"), _n_pies, s("Ø", _pie_d, " x ", _pie_h, " mm"), ref_pie])
    if _n_bisagras > 0:
        _bis_det = s("en el lateral ", puerta_lado, ", ", (_n_bisagras // (2 if _2t else 1)), " por puerta") if _door and _auto.intacto("bisagra") else s("en el lateral ", puerta_lado) if _door else "en la trasera"
        H.append([nom(ref_bisagra, "Bisagra"), _n_bisagras,
                  s("cortar a ", _largo_piano, " mm", ", una por puerta" if _door and _2t else "") if _piano else _bis_det,
                  ref_bisagra])
    if topes > 0:
        H.append([nom(ref_tope, "Tope de tapa"), topes, "sostiene la tapa abierta", ref_tope])
    if _n_refuerzos > 0:
        H.append([refuerzo_nombre, _n_refuerzos, "esquinas de la junta de cierre" + (" (cuerpo y tapa)" if refuerzos == 2 else " (cuerpo)"), ""])
    if _espuma > 0:
        H.append([nom(ref_espuma, s("Espuma ", _espuma, " mm")), _espuma_planchas,
                  s("planchas 2x1 m para ", round_os(_espuma_area * 100) / 100, " m² (+20%)"), ref_espuma])
    for e in extras:
        H.append([nom(e[0], e[0]), e[1], "extra", e[0]])
    H.append([cat.nombre(E_remache_ref) if E_remache_ref is not None else s("Remache pop Ø", remache_d),
              math.ceil(_rem_total * 1.1), s("estimado: paso ", remache_paso, " mm, +10%"),
              E_remache_ref if E_remache_ref is not None else ""])
    herrajes = [Herraje(*h) for h in H]
    _i_remache = len(herrajes) - 1

    # ---- avisos ----
    _man_top = _man_cy + _man_hl / 2
    _man_lim = _y_cierre_cuerpo - 10
    _man_inf = _y_cierre2_cuerpo + 10 if _2t else _ala_arista + 10
    bordes = []
    for c in encastres_centros:
        bordes += [c[0] - _enc_ext[0] / 2, c[1] - _enc_ext[1] / 2, ext_ancho - c[0] - _enc_ext[0] / 2, ext_prof - c[1] - _enc_ext[1] / 2]
    _enc_borde = min(bordes + [9999])
    _refs_usadas = [
        [ref_placa, "placa"], [ref_angulo, "angulo"], [ref_hibrido, "hibrido"],
        [ref_cierre_macho, "hibrido" if cierre_hibrido else "tapa_m"], [ref_cierre_hembra, "hibrido" if cierre_hibrido else "tapa_h"],
        [ref_esquinero, "esquinero"], [ref_cierre, "cierre"], [ref_manija, "manija"], [ref_rueda, "rueda"],
        [ref_rueda_freno, "rueda"], [ref_rueda_fija, "rueda"], [ref_cazoleta, "cazoleta"], [ref_plato, "plato"], [ref_pie, "pie"], [ref_bisagra, "bisagra"], [ref_tope, "tope"],
        [ref_espuma, "espuma"], [ref_remache, "remache"]]
    _int_mx = ext_alto_cuerpo if _hz else E_int_ancho
    _int_my = ext_alto_cuerpo - 2 * (cierre_m_alto - cierre_m_sup) if _fr else E_int_prof
    _int_mz = E_int_ancho if _hz else (E_int_prof if _fr else ext_alto - 2 * pared)

    # los avisos de una regla valen para sus posiciones; lo movido a mano lo controla herrajes_auto.avisos
    _man_ok, _platos_ok, _ruedas_ok = _auto.intacto("manija"), _auto.intacto("plato"), _auto.intacto("rueda")

    A: List[str] = []
    if refuerzos == 2 and ext_alto_tapa - cierre_h_alto - E_esq_pata < refuerzo_alto:
        A.append(s("El refuerzo de esquina (", refuerzo_alto, " mm) no entra en la tapa: entre el perfil de cierre y el esquinero quedan ",
                   ext_alto_tapa - cierre_h_alto - E_esq_pata, " mm. Poné refuerzos = 1 (solo en el cuerpo) o un refuerzo más corto."))
    if refuerzos > 0 and ext_alto_cuerpo - (2 * cierre_m_alto if _2t else cierre_m_alto + E_esq_pata) < (2 if _2t else 1) * refuerzo_alto:
        A.append(s("Los refuerzos de esquina del cuerpo (", refuerzo_alto, " mm) no entran entre el perfil de cierre y el esquinero."))
    if acceso_tipo == "cubierta" and _acc and not _fr:
        A.append('acceso_tipo = "cubierta" solo está resuelto para cases frontales (racks); se toman paneles sueltos.')
    for b in bandejas:
        if b[0] > _int_mx or b[1] > _int_my:
            A.append(s("La bandeja de ", b[0], " x ", b[1], " no entra en el interior (", _int_mx, " x ", _int_my, ")."))
    for b in bandejas:
        if b[2] > _int_mz or b[2] < _band_esp(b):
            A.append(s("La altura de la bandeja (", b[2], " mm) queda fuera del interior (0 a ", _int_mz, " mm)."))
    if _base and ruedas != 4:
        A.append("Hay base de ruedas pero ruedas = 0: la base va igual a la lista, sin ruedas.")
    fx = ext_prof if _hz else ext_ancho
    fy = ext_alto if _acost else ext_prof
    if _base and not _suelta and (_bx > fx or _by > fy):
        A.append(s("La base de ruedas (", _bx, " x ", _by, ") es más grande que la planta del case (", fx, " x ", fy,
                   "): revisá base_ruedas (orden: ancho y alto del plano del piso)."))
    if _base and ruedas == 4 and (_rx1 - _rx0 < E_rueda_placa[0] + 10 or _ry1 - _ry0 < E_rueda_placa[1] + 10):
        A.append("Las ruedas no entran en la base sin pisarse o sin que los bulones choquen con ángulos o perfiles de cierre.")
    if _base and _acost and _by > ext_alto_cuerpo + 2:
        A.append(s("La base de ruedas asoma ", (_by - ext_alto_cuerpo) / 2, " mm bajo cada tapa: las tapas se apoyan en ella al cerrar."))
    if _base and not _suelta and (fx - _bx) / 2 < E_esq_pata and (fy - _by) / 2 < E_esq_pata:
        A.append("Con base de ruedas, revisá las cantoneras de abajo: una cantonera de bola choca con la base en las esquinas. Usá cantoneras planas abajo o recortá las esquinas de la base.")
    if _acc and _a_acc >= wlc - _j_acc - 60:
        A.append("La tapa de acceso es casi tan alta como el lateral: revisá acceso_lateral.")
    if _acc:
        for c in ("izq", "der"):
            for x in [x_ for k_, x_ in enumerate(_xs_cara(c))
                      if all(a_.id != f"cierre:{pl_}:{c}:{k_}" or not a_.tocado for a_ in _auto.items for pl_ in ("c1", "c2"))]:
                if _lat_cierres and ((c == "izq" and _a_acc - 30 <= x <= _a_acc + _j_acc + 30)
                                     or (c == "der" and _w_low - 30 <= x <= _w_low + _j_acc + 30)):
                    A.append(s("Un cierre del lateral ", c, " cae sobre la junta de la tapa de acceso: cambiá cierres_lateral_n o cierre_margen."))
    for r in _refs_usadas:
        if r[0] != "" and not ce(r[0]):
            A.append(s("La referencia ", r[0], " no está en el catálogo: revisá el número."))
    for r in _refs_usadas:
        if ce(r[0]) and cat.categoria(r[0]) != r[1]:
            A.append(s("La referencia ", r[0], " (", cat.nombre(r[0]), ") no es del tipo esperado (", r[1], ")."))
    est = [r[0] for r in _refs_usadas if ce(r[0]) and not cat.verificado(r[0])
           and r[1] in ("angulo", "esquinero", "cierre", "manija", "rueda", "plato", "cazoleta")]
    _prop = [r for r in est if cat.propio(r)]
    _gen = [r for r in est if r.startswith("LBD-") and r not in _prop]
    est = [r for r in est if not r.startswith("LBD-") and r not in _prop]
    if _prop:
        A.append("Medidas sin confirmar (están marcadas así en tu catálogo) para " + ", ".join(_prop)
                 + ": medí el herraje antes de cortar o calar.")
    if _gen:
        A.append("Medidas genéricas para " + ", ".join(_gen)
                 + ": confirmalas con el herraje que compres antes de cortar o calar.")
    if est:
        A.append("Medidas estimadas (no figuran en el catálogo) para " + ", ".join(est)
                 + ": confirmalas con el herraje real o con su plano 2D en adamhall.com antes de cortar o calar.")
    if usar_catalogo_remaches and ref_remache == "" and not _rem_cands_d and _rem_cands:
        A.append(s("No hay remache de Ø", remache_d, " con largo suficiente (≥ ", _rem_l_min, " mm): se eligió ",
                   cat.nombre(E_remache_ref), ". Perforá con la mecha de ese diámetro."))
    from .control import avisos_se_pisan
    A += avisos_se_pisan(calados, {p.id: p.nombre for p in paneles},
                         "Mové la manija (manija_centro_desde_arriba), los cierres (cierre_margen) o elegí herrajes más chicos.")
    for e in extras:
        if not ce(e[0]):
            A.append(s("El extra ", e[0], " no está en el catálogo."))
    if not _hib and _esq_paso > 0 and abs(_esq_paso - E_angulo_ala) > 2:
        A.append(s("El esquinero ", ref_esquinero, " tiene paso de perfil de ", _esq_paso, " mm y el ángulo es de ",
                   E_angulo_ala, " mm: no calzan. Elegí un esquinero o un ángulo que coincidan."))
    if _hib and ce(ref_hibrido) and abs(cd(ref_hibrido, "placa", _t) - _t) > 0.3:
        A.append(s("El perfil híbrido ", ref_hibrido, " es para placa de ", cd(ref_hibrido, "placa", 0), " mm y la placa es de ", _t, " mm."))
    for r in (ref_cierre_macho, ref_cierre_hembra):
        if ce(r) and abs(cd(r, "placa", _t) - _t) > 0.3:
            A.append(s("El perfil ", r, " es para placa de ", cd(r, "placa", 0), " mm y la placa es de ", _t, " mm."))
    if cat.categoria(_rueda_ref_geo) == "rueda_otra":
        A.append(s("La rueda ", _rueda_ref_geo, " se monta en la esquina o en ángulo: el generador no la ubica; queda solo en la lista."))
    if usar_catalogo_remaches and ref_remache == "" and not _rem_cands:
        A.append(s("No hay remache de Ø", remache_d, " con largo ≥ ", _rem_l_min, " mm en el catálogo."))
    # ---- tipos de rueda, cazoletas y base suelta ----
    if _fijas_pedidas > _n_fijas:
        A.append(s("Con ", rueda_frenos, " ruedas con freno sólo pueden ser fijas ", _n_fijas, " de las 4."))
    if ruedas == 4 and cd(ref_rueda, "tipo", "giratoria") == "fija":
        A.append(s("La rueda ", ref_rueda, " es fija: elegila en ref_rueda_fija y poné una giratoria en ref_rueda."))
    if _n_fijas > 0 and cd(ref_rueda_fija, "tipo", "fija") != "fija":
        A.append(s("La rueda ", ref_rueda_fija, " elegida como fija es giratoria."))
    _tipos_usados = {_tipo_rueda(i) for i in range(4)} if ruedas == 4 else set()
    _altos = [_rueda_dims[t_][1] for t_ in _tipos_usados]
    if _altos and max(_altos) - min(_altos) > 3:
        A.append(s("Las ruedas elegidas tienen distinto alto (", min(_altos), " y ", max(_altos),
                   " mm): el case queda inclinado. Usá ruedas de la misma serie."))
    if _caz_pedida and not _caz:
        A.append("Con base de ruedas no se usan cazoletas: las ruedas van en la base y se ignoran las cazoletas.")
    if _caz:
        _pmax = cd(ref_cazoleta, "placa_max", [E_caz_corte[0] - 6, E_caz_corte[1] - 6])
        if E_rueda_placa[0] > _pmax[0] or E_rueda_placa[1] > _pmax[1]:
            A.append(s("La placa de la rueda (", E_rueda_placa[0], " x ", E_rueda_placa[1], ") no entra en la cazoleta (hasta ",
                       _pmax[0], " x ", _pmax[1], "): usá una cazoleta más grande."))
        for t_ in sorted(_tipos_usados - {"fija"}):
            d_, a_ = _rueda_dims[t_]
            if E_caz_prof > a_ - d_ and 2 * (0.35 * d_ / 2 + d_ / 2) + 6 > min(E_caz_corte):
                A.append(s("La rueda de Ø", d_, " entra ", E_caz_prof - (a_ - d_), " mm en la cazoleta y al girar choca con "
                           "sus paredes: usá una cazoleta más grande o menos profunda."))
                break
        _intr = E_caz_prof + 1.5 - E_placa_esp
        if _intr > 0:
            A.append(s("Las cazoletas entran ", _intr, " mm dentro del case en las 4 esquinas del ",
                       "piso" if not _acost else "lado de abajo", ": dejá ese lugar libre en la espuma o el interior."))
    if base_suelta and _acost:
        A.append(s("La base suelta sólo se calcula para cases parados (orientación vertical): en orientación ",
                   orientacion, " se usa la base atornillada de base_ruedas", "." if len(base_ruedas) >= 2 else " (está vacía)."))
    if _n_ruedas and _n_pies:
        A.append("Elegiste ruedas y pies a la vez: van los dos en el piso, verificá que no se crucen.")
    if _cie_partido:
        A += _cp.aviso_manija(calados, por_id)
        _hc, _ht = _cp.profundidades(_cie_corte, _cie_tapa, cierre_m_sup, cierre_h_sup)
        if h_pared_cuerpo - _hc < (_hc + 10 if _2t else _ala_arista + 10):
            A.append("El calado del cierre no entra en la pared del cuerpo: el cuerpo es muy bajo para ese cierre.")
        if min([h_pared_tapa] + ([h_pared_tapa2] if _2t else [])) - _ht < _ala_arista + 10:
            A.append(s("La parte del calado del cierre que va en la tapa (", _ht, " mm) no entra en su pared: "
                       "subí int_alto_tapa o usá un cierre más chico."))
    elif _cie_emb and _cie_tapa > 0 and _n_cierres > 0:
        A.append(_cp.aviso_entero(nom(ref_cierre, "Cierre")))
    if _cie_emb and not _cie_partido and _y_cierre_cuerpo - 2 - _cie_corte[1] < (_y_cierre2_cuerpo + 2 + _cie_corte[1] + 10 if _2t else _ala_arista + 10):
        A.append("El calado del cierre embutido no entra en la pared del cuerpo: el cuerpo es muy bajo para ese cierre.")
    if _cie_emb and not _cal_acc and any(m.tipo == "cierre_acceso" for m in marcas):
        A.append(s("Los cierres de la junta de ", "la cubierta" if _cub else "las tapas de acceso", " son embutidos y su calado "
                   "no está en los planos ni en los DXF: marcalo con la pieza o usá un cierre de dos mitades."))
    if encastres and E_encastre_profundidad > int_alto_tapa - 5:
        A.append(s("El plato de apilado (", E_encastre_profundidad, " mm) no entra en la tapa: el interior de la tapa tiene ",
                   int_alto_tapa, " mm. Subí int_alto_tapa o usá un plato más bajo."))
    if encastres and _platos_ok and _enc_borde < _ala_arista + 2:
        A.append(s("El reborde del plato de apilado pisa el ", "perfil" if _hib else "ángulo",
                   " del techo (queda a ", _enc_borde, " mm del borde). Aumentá rueda_margen."))
    if encastres and _platos_ok and (ext_ancho - 2 * _off_rx < _enc_ext[0] + 10 or ext_prof - 2 * _off_ry < _enc_ext[1] + 10):
        A.append("Los platos de apilado quedan pegados o superpuestos: el case es chico para esos platos (usá platos más chicos).")
    if encastres_centros and ruedas_centros:
        _sin_plato = [i for i, c in zip(_vivas, ruedas_centros)
                      if not any(abs(c[0] - q[0]) < 1 and abs(c[1] - q[1]) < 1 for q in encastres_centros)]
        if _sin_plato and not (_ruedas_ok and _platos_ok):
            A.append(s("La posición de ", len(_sin_plato), " rueda" if len(_sin_plato) == 1 else " ruedas",
                       " no coincide con la de los platos de apilado: dos cases iguales no van a encastrar. Corré la rueda y "
                       "su plato lo mismo, o dejalos en la posición calculada."))
    if encastres and ruedas == 4 and E_encastre_corte[1] < E_rueda_diametro * 0.45:
        A.append("El plato es angosto para esa rueda: verificá que la rueda de otro case entre girada.")
    if ruedas == 4 and _ruedas_ok and not _acost and (2 * _off_rx + E_rueda_placa[0] > ext_ancho or 2 * _off_ry + E_rueda_placa[1] > ext_prof):
        A.append("Las placas de rueda se superponen: el case es muy chico para 4 ruedas de esa placa.")
    if ruedas == 4 and _ruedas_ok and not _hib and _rueda_m < E_angulo_ala + 2:
        A.append("La placa de rueda pisa el ángulo del piso: aumentá rueda_margen.")
    if manijas and _man_ok and _man_emb and _man_top > _man_lim:
        A.append(s("La manija invade el perfil de cierre: borde superior del calado a ", _man_top,
                   " mm, el límite es ", _man_lim, " mm. Aumentá manija_centro_desde_arriba o el alto del cuerpo."))
    if manijas and _man_ok and _man_emb and _man_cy - _man_hl / 2 < _man_inf:
        A.append("La manija queda muy cerca del borde inferior del panel (ángulo o perfil de cierre).")
    if manijas and _man_emb and _man_wl > _man_w_panel - 2 * (_ala_arista + 10):
        A.append("El calado de la manija es más ancho que el espacio libre del panel.")
    if _acost and encastres:
        A.append(s("En orientación ", orientacion, " no se ubican platos de apilado: quedan fuera del diseño."))
    if _acost and ruedas == 4 and _ruedas_ok and (len(ruedas_base) < 4
                                   or ruedas_base[0][0] + E_rueda_placa[0] / 2 > ruedas_base[2][0] - E_rueda_placa[0] / 2
                                   or ruedas_base[0][1] + E_rueda_placa[1] / 2 > ruedas_base[1][1] - E_rueda_placa[1] / 2):
        A.append("Las placas de rueda no entran en el piso del cuerpo: usá ruedas con placa más chica o un cuerpo más grande.")
    if _man_aviso and _man_ok:
        A.append(_man_aviso)
    if manijas and _man_ok and _man_n == 2 and _man_sep < _man_largo + 20:
        A.append("Las dos manijas quedan muy juntas: aumentá manija_sep.")
    if _hib and extremos_cubren:
        A.append("Con perfil híbrido los extremos no pueden tapar las paredes: se ignora extremos_cubren.")
    if _2t and _L_zt2 < TRAMO_MINIMO:
        A.append(s("Las verticales de la", _t2, " darían ", _L_zt2, " mm: se omiten."))
    if puertas and not _fr:
        A.append("Las puertas con bisagras al costado se resuelven en racks (orientación frontal): se toma la tapa común.")
    if _door and not _con_bisagras:
        A.append("Las puertas no tienen bisagras: poné bisagras (2 o 3 por puerta) o una bisagra de piano.")
    if _door and _acc:
        A.append("Con puertas y tapas de acceso laterales, revisá que las bisagras no caigan sobre la junta de la tapa de acceso.")
    if _2t and _con_bisagras and not _door:
        A.append(s("Con dos tapas, las bisagras van solo en la", _t1, "; la otra cierra con cierres."))
    if _L_zt < TRAMO_MINIMO:
        A.append(s("Las verticales de la tapa darían ", _L_zt, " mm: se omiten, el esquinero llega directo al perfil de cierre. Verificá que la pata del esquinero no pise el cierre."))
    if _L_zc < TRAMO_MINIMO:
        A.append(s("Las verticales del cuerpo darían ", _L_zc, " mm: se omiten."))
    L_pl = E_placa_largo - 2 * placa_margen
    A_pl = E_placa_ancho - 2 * placa_margen
    for p in paneles:
        _m = _mat_pan.get(p.id, _general)
        L_pl, A_pl = _m.largo - 2 * placa_margen, _m.ancho - 2 * placa_margen
        if not ((p.ancho <= L_pl and p.alto <= A_pl) or (p.alto <= L_pl and p.ancho <= A_pl)):
            A.append(s("El panel ", p.nombre, " no entra en una placa de ", _m.largo, "x", _m.ancho, "."))
    A += _pz_avisos
    A += _mat.lista_avisos(_mat_pan, paneles, _t, _hib, cat, [ref_hibrido] if _hib else [ref_cierre_macho, ref_cierre_hembra], _general)
    for _k in _mat.claves_desconocidas(P, paneles):
        A.append(s("Material por panel: \"", _k, "\" no es un panel de este case; esa fila no se usa."))
    for p in perfiles:
        if p.largo > barra_largo - max(2 * sierra_kerf, DESPUNTE_BARRA):
            A.append(s("El tramo ", p.nombre, " de ", p.largo, " mm supera la barra")
                     + ("." if p.largo > barra_largo - 2 * sierra_kerf else
                        s(": entra justo, sin los ", DESPUNTE_BARRA, " mm para emparejar las puntas.")))

    # ---- info (igual que @@INFO del .scad) ----
    info = {
        "sistema": [sistema],
        "material": [E_placa_material],
        "espesor": [fmt(E_placa_esp)],
        "color": [color_placa, color_placa if color_tapa == "" else color_tapa],
        "interior": [fmt(v) for v in (int_ancho, int_prof, int_alto_cuerpo, int_alto_tapa)],
        "exterior": [fmt(v) for v in (ext_ancho, ext_prof, ext_alto_cuerpo, ext_alto_tapa)],
        "espuma": [fmt(_espuma)],
        "tapa_abatible": [fmt(1 if (_con_bisagras and not _2t and orientacion == "vertical") else 0), fmt(topes)],
        "tipo": [fmt(tapas), orientacion, fmt(ext_alto_tapa2), fmt(ext_alto_cuerpo), fmt(ext_alto_tapa)],
        "mundo": [fmt(mundo_largo), fmt(mundo_prof), fmt(mundo_alto)],
        "barra": [fmt(barra_largo), fmt(sierra_kerf)],
        "montaje": [fmt(v) for v in (remache_paso, E_remache_d, E_esq_descuento, 1 if _manijas_pos else 0, _n_freno if ruedas == 4 else rueda_frenos,
                                     1 if _lat_cierres else 0, _n_cierres, 1 if _cie_emb else 0, _n_bisagras,
                                     1 if _n_pies else 0, 1 if _man_emb else 0)],
        "encastres": [fmt(1 if _n_platos else 0), fmt(E_encastre_profundidad)],
        "ruedas": [fmt(ruedas if _n_ruedas else 0), fmt((E_rueda_alto - (E_caz_prof if _caz else 0) if _n_ruedas else (_pie_h if _n_pies else 0))
                                    + (_bt + _bgap + (_marco_esp if _suelta else 0) if _base else 0)),
                   fmt(E_rueda_agujero_d), fmt(E_rueda_agujeros[0]), fmt(E_rueda_agujeros[1])],
        "placa": [fmt(E_placa_largo), fmt(E_placa_ancho), fmt(placa_kerf), fmt(placa_margen), ref_placa],
        "cantidad": [fmt(cantidad_cases)],
        "cierre": [fmt(1 if cierre_hibrido else 0), ref_cierre_macho, fmt(cierre_m_alto), fmt(cierre_h_alto),
                   fmt(cierre_m_sup), fmt(cierre_h_sup), fmt(cierre_saliente), fmt(cd(ref_cierre_macho, "canal", 0)), fmt(E_placa_esp)],
        "descuento": [fmt(0 if _hib else descuento_entre)],
    }
    if _door:
        info["puertas"] = [puerta_lado, fmt(max(1, _n_bisagras // (2 if _2t else 1)) if _n_bisagras else 0), fmt(1 if _piano else 0)]
    if _rebajes:
        info["rebaje"] = [fmt(refuerzo_esp), fmt(rebaje_holgura)]
    if _n_fija_q:
        info["ruedas_fijas"] = [fmt(_n_fija_q)]
    if _caz and _n_ruedas:
        info["cazoletas"] = [fmt(E_caz_prof), fmt(E_caz_ala), fmt(E_caz_remaches), fmt(E_caz_corte[0]), fmt(E_caz_corte[1])]
    if _suelta:
        info["base_suelta"] = [fmt(base_holgura), fmt(_marco_ala), fmt(_marco_esp)]

    extras_p = [[e[0], e[1], e[2], e[3], e[4] if len(e) > 4 else 1, e[5] if len(e) > 5 else s("Placa ", e[3], " mm")]
                for e in piezas_extra]
    panelmat = [["base_ruedas", base_material, _bt]] if _base else []
    bandejas_out = []
    for i, b in enumerate(bandejas):
        if len(b) > 3:
            panelmat.append([f"bandeja{i}", _band_mat(b), _band_esp(b)])
        bandejas_out.append([f"bandeja{i}", b[2], bandeja_soportes])
    panelmat += [[pid, m.material, m.esp, m.largo, m.ancho, m.ref] for pid, m in _mat_pan.items()]

    # ---- forro interior: piezas, planchas y adhesivo ----
    def _nombre_pieza_forro(pid):
        # en un case acostado o frontal el "piso" del cuerpo es el fondo, opuesto a la tapa
        return ("Fondo del cuerpo" if pid == "piso" and _acost else nombre_panel(pid)).replace(" (parte fija)", "")

    _forro_caras: Dict[str, float] = {}
    if _forro is not None:
        def _nombre_cara(c):
            return _nombre_forro(c, _2t, _nombre_pieza_forro)
        _fo.calcular_piezas(_forro, dict(X=ext_ancho, Y=ext_prof, pared=pared, z_cierre=z_cierre, z_cierre2=z_cierre2,
                                         ext_alto=ext_alto, dos_tapas=_2t), _nombre_pieza_forro)
        _fo.chequear(_forro, P, _acc)
        if _caras_f := _fo.resumen_caras(_forro, _nombre_cara):
            info["forro"] = _caras_f
        _forro_caras = {c: _forro.esp(c) for c in _fo.CARAS}

    # ---- interiores (equipos, espuma, cajones, rack 19"): no están en flightcase.scad ----
    interior = None
    from . import interiores as _int
    if _int.hay_interiores(P):
        interior = _int.calcular(P, dict(
            horizontal=_hz, frontal=_fr, dos_tapas=_2t, ext_ancho=ext_ancho, ext_prof=ext_prof, ext_alto=ext_alto,
            pared=pared, espuma=_espuma, z_cierre=z_cierre, z_cierre2=z_cierre2, bandejas=bandejas,
            band_esp=_band_esp, forro=_forro_caras or None), cat)
        extras_p += interior.extras
        herrajes += [Herraje(*h) for h in interior.herrajes]
        A += interior.avisos

    # Ubicación 3D de cada panel (como colocar()/paredes() de flightcase.scad, case cerrado):
    # o = esquina local (0,0), u = dirección del ancho, v = del alto, n = normal hacia adentro.
    z0_tapa = z_cierre + cierre_h_sup
    z0_tapa2 = _d + _ce
    X, Y = ext_ancho, ext_prof
    colocaciones = []

    def _col(pid, o, u, v, n, grupo):
        if any(p.id == pid for p in paneles):
            colocaciones.append(dict(id=pid, o=o, u=u, v=v, n=n, grupo=grupo))

    def _paredes(pre, z0, grupo):
        of_ = ofc if pre == "cuerpo" else off_frente
        ol_ = olc if pre == "cuerpo" else off_lateral
        _col(f"{pre}_frente", (of_, _hp, z0), (1, 0, 0), (0, 0, 1), (0, 1, 0), grupo)
        _col(f"{pre}_trasera", (X - of_, Y - _hp, z0), (-1, 0, 0), (0, 0, 1), (0, -1, 0), grupo)
        if pre == "cuerpo" and _acc:
            _col("acceso_izq", (_hp, Y - ol_, z0), (0, -1, 0), (0, 0, 1), (1, 0, 0), grupo)
            _col("cuerpo_izq", (_hp, Y - ol_ - _a_acc - _j_acc, z0), (0, -1, 0), (0, 0, 1), (1, 0, 0), grupo)
            _col("cuerpo_der", (X - _hp, ol_, z0), (0, 1, 0), (0, 0, 1), (-1, 0, 0), grupo)
            _col("acceso_der", (X - _hp, ol_ + _w_low + _j_acc, z0), (0, 1, 0), (0, 0, 1), (-1, 0, 0), grupo)
        else:
            _col(f"{pre}_izq", (_hp, Y - ol_, z0), (0, -1, 0), (0, 0, 1), (1, 0, 0), grupo)
            _col(f"{pre}_der", (X - _hp, ol_, z0), (0, 1, 0), (0, 0, 1), (-1, 0, 0), grupo)

    _ox, _oy = (ext_ancho - w_piso) / 2, (ext_prof - d_piso) / 2
    if not _2t:
        _col("piso", (_ox, _oy, _hp), (1, 0, 0), (0, 1, 0), (0, 0, 1), "cuerpo")
    _paredes("cuerpo", z0_cuerpo, "cuerpo")
    _col("techo", (_ox, _oy, ext_alto - _hp), (1, 0, 0), (0, 1, 0), (0, 0, -1), "tapa")
    _paredes("tapa", z0_tapa, "tapa")
    if _2t:
        _col("base2", (_ox, _oy, _hp), (1, 0, 0), (0, 1, 0), (0, 0, 1), "tapa2")
        _paredes("tapa2", z0_tapa2, "tapa2")
    _desplaz = _mat.ajustar(paneles, colocaciones, calados, marcas, _esp_de, _t, dict(
        hibrido=_hib, fe=_fe, fec=_fec, ce=_ce, dos_tapas=_2t, acceso=_acc)) if _mat_pan else {}
    if _base and _panel_base in _desplaz:
        _bo = [_bo[0] - _desplaz[_panel_base][0], _bo[1] - _desplaz[_panel_base][1]]
    _auto.desplazar(_desplaz)
    _bc = (z_cierre2 + z_cierre) / 2
    geo = dict(
        colocaciones=colocaciones, espesor=_t, horizontal=_hz, frontal=_fr, dos_tapas=_2t,
        z_cierre=z_cierre, z_cierre2=z_cierre2, cierre_m_alto=cierre_m_alto, cierre_h_alto=cierre_h_alto,
        cierre_saliente=cierre_saliente, ala_arista=_ala_arista, hibrido=_hib,
        base=dict(panel=_panel_base, x=_bo[0], y=_bo[1], ancho=_bx, alto=_by, esp=_bt,
                  separacion=_bgap + (_marco_esp if _suelta else 0), suelta=_suelta, marco=_marco,
                  marco_ala=_marco_ala, marco_esp=_marco_esp)
        if _base else None,
        ruedas_tipos=_por_tipo, rueda_dims=_rueda_dims,
        cazoleta=dict(prof=E_caz_prof, ala=E_caz_ala) if _caz else None,
        ruedas=[list(c) for c in ruedas_centros], rueda_alto=E_rueda_alto if _n_ruedas else 0,
        esquineros_case=_pz_esq, aristas_case=_pz_ar,
        colores_paneles={k_: c_.hex for k_, c_ in _piezas.cambios(P).items()
                         if _piezas.tipo_de(k_) == "panel" and c_.hex},
        esq_descuento=E_esq_descuento, esq_pata=E_esq_pata, L_x=_L_x, L_y=_L_y, L_zc=_L_zc, L_zt=_L_zt,
        L_zt2=_L_zt2, arista_esp=hibrido_pared if _hib else E_angulo_esp, ala=15 if _hib else E_angulo_ala,
        puertas=dict(lado=puerta_lado) if _door else None,
        cubierta=_cub, acceso=_acc, j_cub=_j_cub, pared=pared, olc=olc, a_acc=_a_acc, j_acc=_j_acc,
        w_low=_w_low, cierre_m_sup=cierre_m_sup, cierre_h_sup=cierre_h_sup, ext_alto_cuerpo=ext_alto_cuerpo,
        ruedas_en_base=[list(c) for c in ruedas_en_base], rueda_placa=list(E_rueda_placa),
        rueda_diametro=E_rueda_diametro, rueda_frenos=rueda_frenos,
        pies=[list(c) for c in pies_centros], pie_d=_pie_d, pie_h=_pie_h, encastre_ala=E_encastre_ala, encastre_prof=E_encastre_profundidad,
        # en un case frontal el eje de las tapas queda en -Y (ubicar): el centro del cuerpo está en
        # ext_alto - _bc (flightcase.scad usa _bc, que sólo coincide con dos tapas iguales)
        bandejas=[dict(cx=(ext_alto - _bc) if _hz else ext_ancho / 2, cy=(ext_alto - _bc) if _fr else ext_prof / 2,
                       z=pared + b[2] - _band_esp(b), ancho=b[0], fondo=b[1], esp=_band_esp(b))
                  for b in bandejas],
        interior=interior,
        forro=[],
    )

    # ---- modelos 3D (STEP) de los herrajes elegidos: sólo cambian el dibujo ----
    from . import modelos3d as _m3
    geo["cierre_datos"] = cat.fila(ref_cierre)["datos"] if cat.existe(ref_cierre) else {}
    refs_reglas = {
        "cierre": ref_cierre, "manija": ref_manija, "bisagra": "" if _piano else ref_bisagra, "plato": ref_plato,
        "cazoleta": ref_cazoleta, "pie": g("ref_pie", "") or "",
        **{f"rueda:{t_}": _ref_tipo(t_) for t_ in ("giratoria", "freno", "fija")},
        **{f"esquinero:{e_['ref']}": e_["ref"] for e_ in _pz_esq if e_["ref"]}}
    geo["modelos"] = _m3.de_las_reglas(cat, refs_reglas)
    geo["acabados"] = _m3.acabados(cat, refs_reglas)
    A += _m3.problemas(geo["modelos"])

    # ---- herrajes puestos a mano (herrajes_manuales.py): no están en flightcase.scad ----
    from . import herrajes_manuales as _hm
    if any(a_.movido for a_ in _auto.items):
        A += _hauto.avisos(_auto, _hm.caras_desde(geo, paneles, ext_ancho, ext_prof, ext_alto))
    manuales = None
    if P.get("herrajes_manuales"):
        manuales = _hm.aplicar(P, geo, paneles, ext_ancho, ext_prof, ext_alto, calados, cat, marcas)
        calados += manuales.calados
        marcas += manuales.marcas
        if manuales.remaches:
            h_rem = herrajes[_i_remache]
            h_rem.cantidad = math.ceil((_rem_total + manuales.remaches) * 1.1)
            h_rem.detalle = s(h_rem.detalle, " (incluye herrajes a mano)")
        _hm.unir_herrajes(herrajes, manuales.herrajes, Herraje)
        A += manuales.avisos

    # ---- patines y patas de mesa (apoyos.py): no están en flightcase.scad ----
    from . import apoyos as _ap
    _apo = _ap.calcular(P, ext_ancho, ext_prof, ext_alto, vertical=not (_hz or _fr), panel_base=_panel_base,
                        panel_techo="techo" if any(p.id == "techo" for p in paneles) else None,
                        ox=_piso_ox, oy=_piso_oy, margen=max(E_esq_pata, _ala_arista) + rueda_margen,
                        placa_esp=_t, hay_ruedas=_n_ruedas > 0, hay_pies=_n_pies > 0, hay_base=_base,
                        ruedas=[] if _base else [(c[0], c[1]) for c in ruedas_centros], rueda_placa=E_rueda_placa)
    calados += _apo.calados
    marcas += _apo.marcas
    herrajes += [Herraje(*h) for h in _apo.herrajes]
    extras_p += _apo.extras
    info.update(_apo.info)
    A += _apo.avisos
    if _apo.remaches:
        h_rem = herrajes[_i_remache]
        h_rem.cantidad += math.ceil(_apo.remaches * 1.1)
        h_rem.detalle = s(h_rem.detalle, " (incluye soportes de patas)")
    geo["apoyos"] = _apo.geo or None

    # ---- tiras de madera (tiras.py): no están en flightcase.scad ----
    from . import tiras as _ti
    _ti.aplicar(P, geo, paneles, (ext_ancho, ext_prof, ext_alto), _auto, manuales, E_placa_esp, E_placa_material,
                calados=calados, marcas=marcas, herrajes=herrajes, extras=extras_p, info=info, avisos=A)

    # ---- ruedas de canto (ruedas_canto.py): no están en flightcase.scad ----
    from . import ruedas_canto as _rc
    _canto = _rc.aplicar(P, cat, geo, paneles, ext_ancho, ext_prof, ext_alto, calados, marcas, herrajes, A,
                         herrajes[_i_remache])

    def _datos_ref(ref):
        return dict(cat.fila(ref)["datos"]) if ce(ref) else {}

    # ---- datos para la capa de perforaciones de los DXF (perforaciones.py) ----
    perforacion = dict(
        remache_d=E_remache_d, paso=remache_paso, esq_remaches=_esq_remaches,
        cierre=dict(_datos_ref(ref_cierre), remaches=_cie_remaches, tipo=_cie_tipo, corte=list(_cie_corte)),
        bisagra=dict(_datos_ref(ref_bisagra), remaches=cd(ref_bisagra, "remaches", 6)),
        piano=_largo_piano if (_con_bisagras and _piano) else 0,
        manija=dict(_datos_ref(ref_manija), remaches=_man_remaches),
        cazoleta=dict(_datos_ref(ref_cazoleta), remaches=E_caz_remaches, ala=E_caz_ala),
        plato=dict(_datos_ref(ref_plato), remaches=E_encastre_remaches, ala=E_encastre_ala),
        marco_ala=_marco_ala,
        # perfil híbrido: el remache va en el medio del ala que cubre el panel metido en el canal
        hibrido_ala=cd(ref_hibrido, "ala_corta", 20) if _hib else 0, hibrido_descuento=_d,
    )

    # ---- forro interior: huecos de los herrajes embutidos, piezas de corte, planchas y adhesivo ----
    if _forro is not None:
        _fo.agregar_huecos(_forro, calados, colocaciones, pared)
        geo["forro"] = [dict(nombre=pz.nombre, tipo=pz.tipo, grupo=pz.grupo, caja=pz.caja,
                             celdas=_fo.celdas(pz.caja, pz.huecos_3d)) for pz in _forro.piezas]
        extras_p += _fo.extras(_forro)
        panelmat += _fo.panelmat(_forro)
        if _forro.piezas:
            herrajes.append(Herraje("Adhesivo de contacto para el forro", 1,
                                    s("para pegar ", round_os(_fo.superficie(_forro) * 100) / 100,
                                      " m² de forro (a las dos caras: forro y placa)"), ""))
        A += _forro.avisos

    # interior como queda parado el case (ancho, profundidad, alto), con las tapas incluidas
    int_cierre = int_alto_cuerpo + int_alto_tapa
    if _2t:
        int_cierre += int_alto_tapa if int_alto_tapa2 < 0 else int_alto_tapa2
    int_mundo = ((int_ancho, int_cierre, int_prof) if _fr else (int_cierre, int_prof, int_ancho) if _hz else
                 (int_ancho, int_prof, int_cierre))
    res = ResultadoTaller(
        info=info, paneles=paneles, calados=calados, marcas=marcas, perfiles=perfiles, extras=extras_p,
        herrajes=herrajes, panelmat=panelmat, bandejas=bandejas_out, avisos=A,
        valores={"ext_ancho": ext_ancho, "ext_prof": ext_prof, "ext_alto": ext_alto, "pared": pared,
                 "int_mundo": int_mundo, "placa_largo": E_placa_largo, "placa_ancho": E_placa_ancho, "placa_esp": E_placa_esp,
                 "placa_material": E_placa_material, "placa_kerf": placa_kerf, "placa_margen": placa_margen,
                 "barra_largo": barra_largo, "sierra_kerf": sierra_kerf, "cantidad_cases": cantidad_cases,
                 "remache_ref": E_remache_ref, "materiales_paneles": _mat_pan, "geo": geo, "interiores": interior, "manuales": manuales,
                 "herrajes_auto": _auto, "ruedas_canto": _canto,
                 "perforacion": perforacion,
                 "forro": _forro,
                 "forro_opciones": _fo.opciones(_2t, lambda c: _nombre_forro(c, _2t, _nombre_pieza_forro))},
    )
    # ---- peso real (peso.py): no está en flightcase.scad ----
    from . import peso as _peso
    res.herrajes += articulos_libres(P)
    res.valores["peso"] = _peso.calcular(res, P, cat)
    res.avisos += _rc.avisos_carga(res)
    return res


def _nombre_forro(cara: str, dos_tapas: bool, nombre_panel) -> str:
    """Nombre de una cara del forro, con los nombres de los paneles de este case."""
    if cara == "tapa_paredes":
        return "Paredes de la tapa" + (" 1" if dos_tapas else "")
    if cara == "tapa2_paredes":
        return "Paredes de la tapa 2"
    pid = cara if cara in ("piso", "techo", "base2") else f"cuerpo_{cara}"
    return nombre_panel(pid)


def interior_para_exterior(params: Optional[Dict[str, Any]], ancho: float, prof: float, alto: float,
                           catalogo: Optional[CatalogoTaller] = None) -> Dict[str, float]:
    """Medidas interiores (int_ancho, int_prof, int_alto_cuerpo) para que el case quede con
    estas medidas exteriores, sin ruedas. Las tapas conservan su alto y el cuerpo toma el resto.

    Las paredes, la espuma y el aluminio dependen de la construcción elegida, así que se
    calcula con el modelo y se corrige la diferencia (es lineal: alcanza con una o dos vueltas)."""
    P = dict(params or {})
    cat = catalogo or catalogo_actual()
    for _ in range(4):
        v = calcular(P, cat).valores
        d = (ancho - v["ext_ancho"], prof - v["ext_prof"], alto - v["ext_alto"])
        if max(abs(x) for x in d) < 0.05:
            break
        base = parametros_por_defecto()
        for clave, dif in zip(("int_ancho", "int_prof", "int_alto_cuerpo"), d):
            P[clave] = round(float(P.get(clave, base[clave])) + dif, 1)
    if min(P.get("int_ancho", 1), P.get("int_prof", 1), P.get("int_alto_cuerpo", 1)) <= 0:
        raise ValueError("Las medidas exteriores no alcanzan para las paredes y las tapas de este case.")
    return {k: P[k] for k in ("int_ancho", "int_prof", "int_alto_cuerpo") if k in P}
