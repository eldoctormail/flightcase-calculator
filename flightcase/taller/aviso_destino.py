"""A qué parte del case se refiere un aviso: el panel que nombra y el dato que hay que tocar.

Los avisos son texto; acá se busca en ese orden: un parámetro escrito tal cual (ref_rueda_fija), una
referencia del catálogo que usa el case, y la pieza de la que habla (manija, cierre, rueda…)."""

from __future__ import annotations

import re
from typing import Any, Dict, Optional, Tuple

from .campos import nombres_medidas
from .control import NO_CORTAR

# Palabra del aviso -> parámetro donde se arregla. Gana la primera que aparece en esta lista.
PALABRAS: Tuple[Tuple[str, str], ...] = (
    (r"fórmula", "formulas"), (r"perfil híbrido|hibrido", "hibrido_descuento"), (r"herrajes? a mano|a mano", "herrajes_manuales"),
    (r"bandeja", "bandejas"), (r"cazoleta", "cazoletas"), (r"plato", "encastres"), (r"base de ruedas", "base_ruedas"),
    (r"[Tt]iras? de madera", "tiras"), (r"base suelta", "base_suelta"), (r"volcar|rueda", "ruedas"), (r"patín|patines", "patines"), (r"patas? de mesa", "patas_mesa"),
    (r"manija", "manijas"), (r"bisagra|puerta", "bisagras"), (r"tapa de acceso|cubierta", "acceso_lateral"),
    (r"refuerzo", "refuerzos"), (r"cierre", "cierre_margen"), (r"esquinero|cantonera", "ref_esquinero"),
    (r"cajón|cajones|corredera", "cajones"), (r"rack|riel", "rack_equipos"), (r"espuma", "espumas"), (r"forro", "forro"),
    (r"equipo|no entra de fondo|se sale del interior", "equipos"), (r"remache", "remache_d"),
    (r"barra", "barra_largo"), (r"placa|panel", "placa_material"), (r"tapa", "int_alto_tapa"), (r"pies", "pies"),
)


def destino(aviso: str, res: Any, params: Dict[str, Any]) -> Tuple[Optional[str], Optional[str]]:
    """(id del panel nombrado o None, parámetro para corregirlo o None)."""
    panel, largo = None, 0
    for p in res.paneles:
        if len(p.nombre) > largo and re.search(r"(?<!\w)" + re.escape(p.nombre) + r"(?!\w)", aviso):
            panel, largo = p.id, len(p.nombre)
    m = re.search(r"no es una opción de (\w+)", aviso)
    if m and m.group(1) in params:
        return panel, m.group(1)
    if aviso.startswith(NO_CORTAR + "el "):          # medidas del case (control.avisos_medidas)
        por_nombre = {n.lower(): c for c, n in nombres_medidas(params.get("orientacion")).items()}
        medida = {"ancho": "int_ancho", "largo": "int_prof", "alto": "int_alto_cuerpo", "cuerpo": "int_alto_cuerpo", "tapa": "int_alto_tapa"}
        for n in sorted(por_nombre, key=len, reverse=True):
            if aviso[len(NO_CORTAR + "el "):].startswith(n):
                return None, medida[por_nombre[n]]
    for m in re.finditer(r"\b[a-z0-9]+(?:_[a-z0-9]+)+\b", aviso):
        if m.group() in params:
            return panel, m.group()
    for k, v in params.items():
        if k.startswith("ref_") and isinstance(v, str) and v and re.search(r"(?<![\w-])" + re.escape(v) + r"(?![\w-])", aviso):
            return panel, k
    bajo = aviso.lower()
    for patron, parametro in PALABRAS:
        if re.search(r"(?<!\w)(?:" + patron + ")", bajo):
            return panel, parametro
    equipos = [("equipos", e) for e in params.get("equipos") or []] + [("rack_equipos", e) for e in params.get("rack_equipos") or []]
    for k, e in equipos:
        if isinstance(e, (list, tuple)) and e and str(e[0]).strip() and str(e[0]) in aviso:
            return panel, k
    return panel, None
