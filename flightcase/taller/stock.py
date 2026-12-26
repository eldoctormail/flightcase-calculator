"""Lo que hay en el taller: retazos de placa, tramos de perfil y herrajes.

Se guarda en la carpeta de datos del usuario (stock.json). La tanda (tanda.py) lo usa antes de pedir
material nuevo, y al dar una tanda por cortada descuenta lo usado y suma lo que sobró."""

from __future__ import annotations

import json
import os
from typing import Any, Dict, List

from ..paths import user_resource

ARCHIVO = "stock.json"
RETAZO_MIN = 150.0      # mm: un retazo con un lado menor no se guarda
BARRA_MIN = 300.0       # mm: un tramo de perfil más corto no se guarda

Stock = Dict[str, List[Dict[str, Any]]]


def vacio() -> Stock:
    return {"retazos": [], "barras": [], "herrajes": []}


def clave(*partes: Any) -> str:
    """Para comparar nombres sin que importen mayúsculas ni espacios de más."""
    return "|".join(" ".join(str(p or "").split()).casefold() for p in partes)


def _numero(v: Any) -> float:
    try:
        x = float(str(v).replace(",", "."))
    except ValueError:
        return 0.0
    return x if 0 < x < 1e6 else 0.0


def limpiar(datos: Any) -> Stock:
    """Sólo las filas completas, con números; las repetidas se juntan."""
    out = vacio()
    datos = datos if isinstance(datos, dict) else {}
    campos = {"retazos": (("material",), ("largo", "ancho")), "barras": (("perfil",), ("largo",)),
              "herrajes": (("nombre", "ref"), ())}
    for tabla, (textos, medidas) in campos.items():
        juntas: Dict[tuple, Dict[str, Any]] = {}
        for f in datos.get(tabla) or []:
            if not isinstance(f, dict):
                continue
            fila: Dict[str, Any] = {t: " ".join(str(f.get(t) or "").split()) for t in textos}
            fila.update({m: round(_numero(f.get(m)), 1) for m in medidas})
            fila["cantidad"] = int(_numero(f.get("cantidad", 1)))
            if not fila[textos[0]] or not fila["cantidad"] or not all(fila[m] for m in medidas):
                continue
            if tabla == "retazos" and fila["ancho"] > fila["largo"]:
                fila["largo"], fila["ancho"] = fila["ancho"], fila["largo"]
            k = tuple(clave(fila[t]) for t in textos) + tuple(fila[m] for m in medidas)
            if k in juntas:
                juntas[k]["cantidad"] += fila["cantidad"]
            else:
                juntas[k] = fila
        out[tabla] = list(juntas.values())
    return out


def cargar() -> Stock:
    try:
        return limpiar(json.loads(user_resource(ARCHIVO).read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return vacio()


def guardar(stock: Stock) -> None:
    ruta = user_resource(ARCHIVO)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    tmp = ruta.with_suffix(".tmp")
    tmp.write_text(json.dumps(limpiar(stock), ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, ruta)


def _restar(filas: List[Dict[str, Any]], iguala, n: int) -> None:
    for f in filas:
        if n <= 0:
            return
        if iguala(f):
            q = min(n, f["cantidad"])
            f["cantidad"] -= q
            n -= q


def despues_de(stock: Stock, tanda) -> Stock:
    """El stock una vez cortada y armada la tanda: sin lo usado y con lo que sobró."""
    from .placas import retazo_mayor
    s = limpiar(stock)
    for pl in tanda.placas:
        if pl.get("retazo"):
            _restar(s["retazos"], lambda f: clave(f["material"]) == clave(pl["material"])
                    and (f["largo"], f["ancho"]) == (pl["L"], pl["A"]), 1)
        r = retazo_mayor(pl, pl.get("kerf", 0.0))
        if min(r[2], r[3]) >= RETAZO_MIN:
            s["retazos"].append(dict(material=pl["material"], largo=int(r[2]), ancho=int(r[3]), cantidad=1))
    for b in tanda.barras:
        if b["retazo"]:
            _restar(s["barras"], lambda f: clave(f["perfil"]) == clave(b["perfil"]) and f["largo"] == b["largo"], 1)
        if b["sobra"] >= BARRA_MIN:
            s["barras"].append(dict(perfil=b["perfil"], largo=int(b["sobra"]), cantidad=1))
    for c in tanda.compras:
        if c["tipo"] == "herraje":
            _restar(s["herrajes"], lambda f: clave(f["nombre"], f["ref"]) == clave(c["material"], c["ref"]), c["hay"])
    s["retazos"] = [f for f in s["retazos"] if f["cantidad"]]
    s["barras"] = [f for f in s["barras"] if f["cantidad"]]
    s["herrajes"] = [f for f in s["herrajes"] if f["cantidad"]]
    return limpiar(s)
