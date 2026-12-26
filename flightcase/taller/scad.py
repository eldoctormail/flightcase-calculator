"""Lectura de proyectos de OpenSCAD hechos con flightcase_gen (asignaciones literales).

Un proyecto es una lista de ``nombre = valor;`` con números, textos, booleanos y
listas, más ``include <...>`` y ``flightcase();``. Se leen sólo las asignaciones.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, Iterator, Optional, Union

_IDENT = re.compile(r"^\s*([A-Za-z_$][A-Za-z0-9_]*)\s*=\s*(.+?)\s*$", re.S)


def _sin_comentarios(texto: str) -> str:
    out, i, n = [], 0, len(texto)
    en_texto = False
    while i < n:
        c = texto[i]
        if en_texto:
            out.append(c)
            if c == "\\" and i + 1 < n:
                out.append(texto[i + 1])
                i += 2
                continue
            if c == '"':
                en_texto = False
            i += 1
            continue
        if c == '"':
            en_texto = True
            out.append(c)
            i += 1
        elif texto.startswith("//", i):
            j = texto.find("\n", i)
            i = n if j < 0 else j
        elif texto.startswith("/*", i):
            j = texto.find("*/", i + 2)
            i = n if j < 0 else j + 2
        else:
            out.append(c)
            i += 1
    return "".join(out)


def _sentencias(texto: str) -> Iterator[str]:
    """Separa por ';' de primer nivel (fuera de textos, corchetes y llaves)."""
    nivel, en_texto, actual = 0, False, []
    i = 0
    while i < len(texto):
        c = texto[i]
        actual.append(c)
        if en_texto:
            if c == "\\" and i + 1 < len(texto):
                actual.append(texto[i + 1])
                i += 2
                continue
            if c == '"':
                en_texto = False
        elif c == '"':
            en_texto = True
        elif c in "[({":
            nivel += 1
        elif c in "])}":
            nivel -= 1
        elif c == ";" and nivel == 0:
            yield "".join(actual[:-1])
            actual = []
        i += 1
    resto = "".join(actual).strip()
    if resto:
        yield resto


def valor_literal(texto: str) -> Any:
    """Convierte un literal de OpenSCAD (número, texto, bool, lista) a Python."""
    t = texto.strip()
    t = re.sub(r",\s*\]", "]", t)
    return json.loads(t)


def leer_asignaciones(texto: str) -> Dict[str, Any]:
    """Devuelve las asignaciones literales de un archivo .scad (la última gana)."""
    valores: Dict[str, Any] = {}
    for sent in _sentencias(_sin_comentarios(texto)):
        s = sent.strip()
        if not s or s.startswith(("include", "use", "module", "function", "if", "for")):
            # una línea 'include <...>' no termina en ';': puede venir pegada a la siguiente asignación
            s = re.sub(r"^\s*(include|use)\s*<[^>]*>\s*", "", s)
            if not s:
                continue
        s = re.sub(r"^\s*(include|use)\s*<[^>]*>\s*", "", s)
        m = _IDENT.match(s)
        if not m:
            continue
        nombre, crudo = m.group(1), m.group(2)
        try:
            valores[nombre] = valor_literal(crudo)
        except ValueError:
            continue  # expresión: no se puede leer sin evaluar OpenSCAD
    return valores


def leer_proyecto(ruta: Union[str, Path]) -> Dict[str, Any]:
    """Los parámetros de un case. ValueError si el archivo no es un case (vacío, dañado o de otra cosa):
    si no, se abriría un case con las medidas por defecto y al guardarlo se perdería el archivo."""
    try:
        texto = Path(ruta).read_text(encoding="utf-8-sig")
    except UnicodeDecodeError:
        raise ValueError("el archivo está dañado o no es un case.") from None
    valores = leer_asignaciones(texto)
    if "flightcase" not in _sin_comentarios(texto):
        from .modelo import parametros_por_defecto
        if not set(valores) & set(parametros_por_defecto()):
            raise ValueError("el archivo está vacío, dañado o no es un case.")
    return valores


def _decimal(v: float) -> str:
    """Hasta 6 decimales, sin ceros de más (con 6 cifras en total, 1234.567 quedaba 1234.57)."""
    t = f"{v:.6f}".rstrip("0").rstrip(".")
    return t if t not in ("0", "-0") else f"{v:.6g}"


def literal(valor: Any) -> str:
    """Escribe un valor de Python como literal de OpenSCAD."""
    if isinstance(valor, bool):
        return "true" if valor else "false"
    if isinstance(valor, (int, float)):
        if isinstance(valor, float) and valor.is_integer():
            valor = int(valor)
        return repr(valor) if isinstance(valor, int) else _decimal(valor)
    if isinstance(valor, str):
        return json.dumps(valor, ensure_ascii=False)
    if isinstance(valor, (list, tuple)):
        return "[" + ", ".join(literal(v) for v in valor) + "]"
    raise TypeError(f"No se puede escribir {valor!r} en OpenSCAD")


def escribir_proyecto(params: Dict[str, Any], por_defecto: Optional[Dict[str, Any]] = None,
                      titulo: str = "") -> str:
    """Texto de un proyecto .scad del generador del taller con los parámetros que
    cambian respecto de los valores por defecto (todos si no se pasan)."""
    lineas = []
    if titulo:
        lineas.append(f"// {titulo}")
    lineas += ["// Proyecto guardado desde LBD Flightcase Maker.", "",
               "include <flightcase_gen/flightcase.scad>", ""]
    cambios = {k: v for k, v in params.items()
               if not k.startswith("_") and (por_defecto is None or k not in por_defecto or por_defecto[k] != v)}
    ancho = max((len(k) for k in cambios), default=0)
    for k, v in cambios.items():
        lineas.append(f"{k.ljust(ancho)} = {literal(v)};")
    lineas += ["", "flightcase();", ""]
    return "\n".join(lineas)
