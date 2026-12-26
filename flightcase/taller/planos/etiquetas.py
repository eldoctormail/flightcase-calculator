"""Etiquetas para pegar en las piezas cortadas: una por pieza, con el número, el case, la medida,
un dibujo visto desde afuera y el canto que va contra el cierre. Diez por hoja A4, con guías de corte."""

from __future__ import annotations

import textwrap
from typing import Any, Dict, List, Optional

COLUMNAS, FILAS = 2, 5
ANCHO, ALTO = 95.0, 55.0             # mm de cada etiqueta
_ML, _MB = (210 - COLUMNAS * ANCHO) / 2, (297 - FILAS * ALTO) / 2
_CERCA = 60.0                        # mm: un cierre a esa distancia del canto es de ese canto


def _cantos_de_un_panel(d: Dict[str, Any], pid: str) -> set:
    p = d["paneles"][pid]
    cantos = set()
    puntos = [(m["x"], m["y"]) for m in d["marcas"].get(pid, []) if m["tipo"].startswith("cierre")]
    puntos += [(c["cx"], c["cy"]) for c in d["calados"].get(pid, []) if c["tipo"].startswith("cierre")]
    for x, y in puntos:
        dist, canto = min((p["h"] - y, "arriba"), (y, "abajo"), (x, "izquierda"), (p["w"] - x, "derecha"))
        if dist <= _CERCA:
            cantos.add(canto)
    return cantos


def cantos_de_cierre(d: Dict[str, Any], pid: str) -> List[str]:
    """Cantos (del dibujo visto desde afuera) que van contra un perfil de cierre. Salen de dónde están
    los cierres; una pared sin cierres toma el de las otras paredes de su mismo tramo."""
    cantos = _cantos_de_un_panel(d, pid)
    if not cantos and "_" in pid:
        tramo, alto = pid.split("_")[0], d["paneles"][pid]["h"]
        for otro, p in d["paneles"].items():
            if otro != pid and otro.split("_")[0] == tramo and "_" in otro and abs(p["h"] - alto) < 0.05:
                cantos |= _cantos_de_un_panel(d, otro) & {"arriba", "abajo"}
    return [c for c in ("arriba", "abajo", "izquierda", "derecha") if c in cantos]


def armar_etiquetas(d: Dict[str, Any], piezas: List[Dict[str, Any]], nombre: str,
                    cantidad: int = 1) -> List[Dict[str, Any]]:
    """Una etiqueta por pieza física, en el orden de los números de pieza."""
    out = []
    general = d["info"]["material"]
    for pz in piezas:
        ids: List[Optional[str]] = [None] * pz["cant"] if pz.get("extra") else list(pz["ids"])
        for pid in ids:
            for n in range(cantidad):
                out.append(dict(
                    num=pz["num"], w=pz["w"], h=pz["h"], case=nombre + (f" · {n + 1} de {cantidad}" if cantidad > 1 else ""),
                    nombre=d["paneles"][pid]["nombre"] if pid else pz["nombre"],
                    material=pz.get("material") or general, dxf=pz.get("dxf", ""),
                    contorno=(d["paneles"][pid].get("contorno") if pid else None),
                    calados=d["calados"].get(pid, []) if pid else pz.get("calados", []),
                    afuera=pid is not None, cierre=cantos_de_cierre(d, pid) if pid else []))
    return out


def generar_etiquetas(ruta: str, etiquetas: List[Dict[str, Any]]) -> int:
    """Escribe el PDF. Devuelve la cantidad de hojas."""
    import matplotlib
    matplotlib.use("Agg")
    from matplotlib import patches
    from matplotlib.backends.backend_pdf import PdfPages
    from matplotlib.figure import Figure

    from .generar import num as fmt
    por_hoja = COLUMNAS * FILAS
    hojas = [etiquetas[i:i + por_hoja] for i in range(0, len(etiquetas), por_hoja)]
    with PdfPages(ruta) as pdf:
        for hoja in hojas:
            fig = Figure(figsize=(210 / 25.4, 297 / 25.4))
            ax = fig.add_axes((0, 0, 1, 1))
            ax.set_xlim(0, 210)
            ax.set_ylim(0, 297)
            ax.axis("off")
            for i, e in enumerate(hoja):
                x0, y0 = _ML + (i % COLUMNAS) * ANCHO, 297 - _MB - (i // COLUMNAS + 1) * ALTO
                ax.add_patch(patches.Rectangle((x0, y0), ANCHO, ALTO, fill=False, ec="#999", lw=0.4, ls=(0, (4, 3))))
                _dibujar(ax, patches, e, x0, y0, fmt)
            pdf.savefig(fig)
    return len(hojas)


def _dibujar(ax, patches, e: Dict[str, Any], x0: float, y0: float, fmt) -> None:
    def texto(x, y, t, tam, **k):
        ax.text(x0 + x, y0 + y, t, fontsize=tam, va="top", parse_math=False, **k)

    texto(4, 51.5, f"P{e['num']}", 30, weight="bold")
    texto(4, 38, f"{fmt(e['w'])} × {fmt(e['h'])} mm", 11.5, weight="bold")
    texto(4, 32, "\n".join(textwrap.wrap(e["nombre"], 25)[:2]), 9)
    texto(4, 23, "\n".join(textwrap.wrap(e["material"], 32)[:2]), 7, color="#444")
    texto(4, 15.5, textwrap.shorten(e["case"], 34, placeholder="…"), 7, color="#444")
    if e["dxf"]:
        texto(4, 11.5, textwrap.shorten(e["dxf"], 38, placeholder="…"), 6, color="#777")
    # dibujo de la pieza a la derecha
    W, H, X, Y = 37.0, 32.0, 53.0, 14.0
    k = min(W / e["w"], H / e["h"])
    ox, oy = x0 + X + (W - e["w"] * k) / 2, y0 + Y + (H - e["h"] * k) / 2
    cont = e["contorno"] or [(0, 0), (e["w"], 0), (e["w"], e["h"]), (0, e["h"])]
    ax.add_patch(patches.Polygon([(ox + x * k, oy + y * k) for x, y in cont], fc="#f4ecd8", ec="black", lw=0.8))
    for c in e["calados"]:
        if c.get("puntos"):
            for pts in c["puntos"]:
                ax.add_patch(patches.Polygon([(ox + x * k, oy + y * k) for x, y in pts], fc="white", ec="black", lw=0.5))
        else:
            ax.add_patch(patches.Rectangle((ox + (c["cx"] - c["w"] / 2) * k, oy + (c["cy"] - c["h"] / 2) * k),
                                           c["w"] * k, c["h"] * k, fc="white", ec="black", lw=0.5))
    lados = {"arriba": ((0, e["h"]), (e["w"], e["h"])), "abajo": ((0, 0), (e["w"], 0)),
             "izquierda": ((0, 0), (0, e["h"])), "derecha": ((e["w"], 0), (e["w"], e["h"]))}
    for c in e["cierre"]:
        (ax0, ay0), (ax1, ay1) = lados[c]
        ax.plot([ox + ax0 * k, ox + ax1 * k], [oy + ay0 * k, oy + ay1 * k], color="#c0392b", lw=2.6,
                solid_capstyle="butt")
    if e["afuera"]:
        texto(X, 11.5, "Cara de AFUERA a la vista", 7, weight="bold")
    if e["cierre"]:
        texto(X, 7.5, "Rojo: canto del cierre", 7, color="#c0392b")
