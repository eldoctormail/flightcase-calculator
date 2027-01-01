"""Hoja de cortes de los perfiles: cada tramo dibujado con sus dos puntas, en dos vistas.

La vista «de frente» mira el plano del marco (ahí se ve el inglete de las esquinas de un aro) y la
vista «de costado», el plano girado 90° (ahí se ve el de la junta de la cubierta y las puntas a otro
ángulo de los cases inclinados). Un tramo con las dos puntas distintas tiene mano: el de un lado del
case es el espejo del otro.
"""

from __future__ import annotations

import re
import textwrap
from typing import Any, Dict, List, Tuple

# corte -> ((frente, costado) de la punta izquierda, (frente, costado) de la derecha), en grados respecto
# del corte recto
_PUNTAS = {
    "recto": ((0, 0), (0, 0)),
    "45/45": ((45, 0), (45, 0)),
    "45/recto": ((45, 0), (0, 0)),
    "45/45L": ((45, 0), (0, 45)),
    "45L/45L": ((0, 45), (0, 45)),
}
_TEXTOS = {
    "recto": "Recto en las dos puntas",
    "45/45": "Inglete 45° en las dos puntas",
    "45/recto": "45° en la esquina del aro, recto en la junta",
    "45/45L": "45° en la esquina del aro y 45° en la junta, girado 90°",
    "45L/45L": "45° en las dos puntas, en el plano del lateral",
}
_PUNTA_A = re.compile(r"punta de arriba a (-?\d+(?:[.,]\d+)?)°")
POR_HOJA = 10


def puntas(p: Dict[str, Any]) -> Tuple[Tuple[float, float], Tuple[float, float]]:
    """((frente, costado), (frente, costado)) en grados, de la punta izquierda y la derecha."""
    a, b = _PUNTAS.get(p["corte"], _PUNTAS["recto"])
    m = _PUNTA_A.search(p.get("desc", ""))
    if m and p["corte"] == "recto":
        b = (0, abs(float(m.group(1).replace(",", "."))))
    return a, b


def texto_corte(corte: str, desc: str = "") -> str:
    """El corte dicho con palabras, para las tablas."""
    m = _PUNTA_A.search(desc)
    if m and corte == "recto":
        return f"Recto abajo y a {m.group(1).lstrip('-')}° arriba"
    return _TEXTOS.get(corte, corte)


def con_mano(p: Dict[str, Any]) -> bool:
    """True si el tramo de un lado del case es el espejo del otro (las puntas son distintas)."""
    a, b = puntas(p)
    return a != b


def _clave(p: Dict[str, Any]) -> tuple:
    return p["perfil"], p["desc"], p["largo"], p["corte"]


def numeros(perfiles: List[Dict[str, Any]]) -> Dict[tuple, str]:
    """{clave del tramo: "T1"...}, en el orden de la lista."""
    return {_clave(p): f"T{i}" for i, p in enumerate(perfiles, 1)}


def numero(nums: Dict[tuple, str], p: Dict[str, Any]) -> str:
    return nums.get(_clave(p), "")


def contorno(largo: float, alto: float, izq: float, der: float) -> List[Tuple[float, float]]:
    """El tramo en una vista: la punta larga arriba, las puntas inclinadas `izq` y `der` grados."""
    from math import radians, tan
    i, d = (min(alto * tan(radians(min(abs(g), 80))), largo * 0.45) for g in (izq, der))
    return [(0, alto), (largo, alto), (largo - d, 0), (i, 0)]


def hojas(pdf, d: Dict[str, Any], tam, pie, fmt, pag: int, cantidad: int) -> int:
    """Agrega las hojas de tramos al PDF. Devuelve el número de la hoja que sigue."""
    import matplotlib.pyplot as plt
    from matplotlib import patches

    filas = d["perfiles"]
    nums = numeros(filas)
    largo_max = max((p["largo"] for p in filas), default=1)
    paginas = [filas[i:i + POR_HOJA] for i in range(0, len(filas), POR_HOJA)] or [[]]
    for n, hoja in enumerate(paginas, 1):
        fig = plt.figure(figsize=tam)
        pie(fig, "Perfiles: lista de cortes" + (f" ({n} de {len(paginas)})" if len(paginas) > 1 else ""), pag)
        ax = fig.add_axes((0, 0, 1, 1))
        ax.set_xlim(0, 297)
        ax.set_ylim(0, 210)
        ax.axis("off")

        def texto(x, y, t, tam_=9, **k):
            ax.text(x, y, t, fontsize=tam_, parse_math=False, **{"va": "center", **k})

        y0 = 190
        for x, t in ((9, "N.º"), (20, "Perfil y dónde va"), (96, "De frente"), (160, "De costado"),
                     (219, "Cant." if cantidad == 1 else f"C/U (x{cantidad})"), (238, "Corte")):
            texto(x, y0, t, 8.5, weight="bold", color="#444")
        ax.plot([9, 288], [y0 - 4, y0 - 4], color="#444", lw=0.8)
        paso = 16.8
        for i, p in enumerate(hoja):
            y = y0 - 4 - paso * (i + 0.5)
            texto(9, y, numero(nums, p), 13, weight="bold")
            texto(20, y + 5, textwrap.shorten(p["perfil"], 42, placeholder="…"), 9, weight="bold")
            texto(20, y - 2.5, "\n".join(textwrap.wrap(p["desc"], 46)[:3]), 8, color="#333", linespacing=1.15)
            a, b = puntas(p)
            # el largo va en proporción, con un mínimo para que se vean las dos puntas
            w = 22 + 32 * (p["largo"] / largo_max)
            for x, k in ((96, 0), (160, 1)):
                alto = 5.5
                pts = contorno(w, alto, a[k], b[k])
                ax.add_patch(patches.Polygon([(x + q, y - 4 + r) for q, r in pts], fc="#d5dee9", ec="black", lw=0.8))
                for lado, g in ((0, a[k]), (1, b[k])):
                    if g:
                        texto(x + (w - 1 if lado else 1), y - 6.4, f"{fmt(g)}°", 7.5, color="#c0392b",
                              ha="right" if lado else "left", weight="bold")
            ax.annotate("", xy=(96, y + 4), xytext=(96 + w, y + 4),
                        arrowprops=dict(arrowstyle="<|-|>", color="#1f4e9c", lw=0.8, shrinkA=0, shrinkB=0,
                                        mutation_scale=7))
            texto(96 + w / 2, y + 6.6, fmt(p["largo"]), 9.5, ha="center", color="#1f4e9c", weight="bold")
            texto(219, y, str(p["cant"]) if cantidad == 1 else f"{p['cant']} ({p['cant'] * cantidad})", 11, weight="bold")
            corte = "\n".join(textwrap.wrap(texto_corte(p["corte"], p["desc"]), 30))
            total = p["cant"] * cantidad
            if con_mano(p) and total % 2 == 0:
                texto(238, y + 3, corte, 8, linespacing=1.1)
                texto(238, y - 5.5, f"{total // 2} como el dibujo y {total // 2} en espejo", 8, color="#c0392b",
                      weight="bold")
            else:
                texto(238, y, corte, 8, linespacing=1.1)
            ax.plot([9, 288], [y - paso / 2, y - paso / 2], color="#bbb", lw=0.4)
        texto(9, 13, "El largo es de punta a punta: en los ingletes, la punta larga, que va en la cara de afuera. "
                     "«De costado» es el mismo tramo girado 90°. El ancho del dibujo no está a escala.", 8, color="#333")
        pdf.savefig(fig, dpi=220)
        plt.close(fig)
        pag += 1
    return pag
