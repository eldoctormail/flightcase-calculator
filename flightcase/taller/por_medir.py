"""Qué medir: los herrajes, perfiles y placas con medidas sin confirmar, ordenados por lo que más se usa."""

from __future__ import annotations

import copy
from collections import Counter
from typing import Any, Dict, Iterable, List

from . import catalogo as C

# Medidas de las que sale un corte, un calado o un agujero; el peso y la carga suman pero no apuran
_NO_SE_MIDEN = {"modelo", "modelo_frente", "modelo_adentro", "modelo_giro", "modelo_color", "forma_corte", "corte_dibujo", "capa_calado",
                "capa_agujeros", "acabado", "tipo"}


def refs_de(res: Any) -> Counter:
    """Cuántas veces aparece cada artículo del catálogo en un case (placas y perfiles cuentan una)."""
    out: Counter = Counter()
    for h in res.herrajes:
        if h.ref:
            out[h.ref] += max(int(h.cantidad or 0), 1)
    for ref in {p.ref for p in res.perfiles if p.ref}:
        out[ref] += 1
    placa = res.info.get("placa") or []
    refs = {str(m[5]) for m in res.panelmat if len(m) > 5 and m[5]} | ({str(placa[4])} if len(placa) > 4 and placa[4] else set())
    for ref in refs:
        out[ref] += 1
    return out


def pendientes(usos: Iterable[Counter]) -> List[Dict[str, Any]]:
    """[{fila, cases, unidades}] de los artículos sin confirmar. Primero los que usan más cases; al final los que
    no usa ninguno. Los que no tienen medidas que tomar no aparecen."""
    usos = list(usos)
    out = []
    for f in C.filas_actuales():
        if f.get("verificado", True) or not campos(f):
            continue
        out.append(dict(fila=f, cases=sum(1 for u in usos if u.get(f["ref"])), unidades=sum(u.get(f["ref"], 0) for u in usos)))
    return sorted(out, key=lambda x: (-x["cases"], -x["unidades"], list(C.NOMBRES).index(x["fila"]["categoria"])
                                      if x["fila"]["categoria"] in C.NOMBRES else 99, x["fila"]["ref"]))


def campos(fila: Dict[str, Any]) -> List[tuple]:
    """(clave, título, tipo, ayuda) de lo que hay que medir en ese artículo."""
    return [m for m in C.MEDIDAS.get(fila["categoria"], []) if m[0] not in _NO_SE_MIDEN]


def confirmar(ref: str, medidas: Dict[str, Any]) -> None:
    """Guarda las medidas tomadas (None = quitar) y marca el artículo como confirmado en el catálogo propio."""
    filas = copy.deepcopy(C.filas_actuales())
    f = next(x for x in filas if x["ref"] == ref)
    for k, v in medidas.items():
        if v is None or v == "":
            f["datos"].pop(k, None)
        else:
            f["datos"][k] = v
    f["verificado"] = True
    C.guardar(filas)
