"""Plantillas 1:1 en PDF: cada pieza en tamaño real, repartida en hojas A4 que se pegan entre sí.

Las hojas se superponen 10 mm; las cruces de las esquinas caen en el mismo lugar en la hoja vecina. Cada
hoja lleva una regla de 100 mm para comprobar que la impresora no achicó el dibujo."""

from __future__ import annotations

import math
from typing import Any, Dict, List, Sequence, Tuple

HOJA = {"vertical": (210.0, 297.0), "horizontal": (297.0, 210.0)}
MARGEN = 12.0           # mm sin imprimir (y para los textos)
SOLAPE = 10.0
_BORDE = 8.0            # aire alrededor de la pieza


def _util(orientacion: str) -> Tuple[float, float]:
    w, h = HOJA[orientacion]
    return w - 2 * MARGEN, h - 2 * MARGEN


def reparto(w: float, h: float) -> Tuple[str, int, int]:
    """(orientación, columnas, filas) con menos hojas para una pieza de w x h."""
    mejor = None
    for o in ("vertical", "horizontal"):
        uw, uh = _util(o)
        c = max(1, math.ceil((w + 2 * _BORDE - SOLAPE - 1e-6) / (uw - SOLAPE)))
        f = max(1, math.ceil((h + 2 * _BORDE - SOLAPE - 1e-6) / (uh - SOLAPE)))
        if mejor is None or c * f < mejor[1] * mejor[2]:
            mejor = (o, c, f)
    return mejor


def _rect(cx: float, cy: float, w: float, h: float, r: float) -> List[Tuple[float, float]]:
    r = max(min(r or 0.0, w / 2, h / 2), 0.0)
    if r <= 0:
        return [(cx - w / 2, cy - h / 2), (cx + w / 2, cy - h / 2), (cx + w / 2, cy + h / 2), (cx - w / 2, cy + h / 2)]
    pts = []
    for sx, sy, a0 in ((1, -1, -90), (1, 1, 0), (-1, 1, 90), (-1, -1, 180)):
        for i in range(9):
            a = math.radians(a0 + 90 * i / 8)
            pts.append((cx + sx * (w / 2 - r) + r * math.cos(a), cy + sy * (h / 2 - r) + r * math.sin(a)))
    return pts


def _tiene_algo(z: Tuple[float, float, float, float], lineas, circulos) -> bool:
    """Si en esa hoja entra algún trazo (una hoja sólo con placa lisa no se imprime)."""
    x0, y0, x1, y1 = z
    for x, y, d, _ in circulos:
        if x0 - d < x < x1 + d and y0 - d < y < y1 + d:
            return True
    for pts, _, _ in lineas:
        for (ax, ay), (bx, by) in zip(pts, pts[1:]):
            n = max(1, int(math.hypot(bx - ax, by - ay) / 5))
            if any(x0 <= ax + (bx - ax) * i / n <= x1 and y0 <= ay + (by - ay) * i / n <= y1 for i in range(n + 1)):
                return True
    return False


def generar_plantillas(ruta: str, piezas: Sequence[Dict[str, Any]], trazos: Dict[int, List[tuple]],
                       agujeros: Dict[int, List[tuple]], nombre: str = "") -> int:
    """Escribe el PDF con las piezas dadas (las de produccion.piezas_con_extras). Devuelve las hojas."""
    import matplotlib
    matplotlib.use("Agg")
    from matplotlib.backends.backend_pdf import PdfPages
    from matplotlib.figure import Figure

    from .generar import num as fmt
    n_hojas = 0
    with PdfPages(ruta) as pdf:
        for pz in piezas:
            w, h = pz["w"], pz["h"]
            esquinas = list(pz.get("contorno") or [(0, 0), (w, 0), (w, h), (0, h)])
            lineas = [(esquinas + esquinas[:1], "black", 1.0)]
            for c in pz.get("calados") or []:
                rebaje = c["tipo"] == "rebaje"
                for pts in c.get("puntos") or [_rect(c["cx"], c["cy"], c["w"], c["h"], 0 if rebaje else c.get("r", 0))]:
                    lineas.append((list(pts) + [pts[0]], "#1f5fbf" if rebaje else "black", 0.8))
            lineas += [(list(pts), "#c0392b", 0.6) for _, pts in trazos.get(pz["num"], [])]
            circulos = agujeros.get(pz["num"], [])
            circulos = [(x, y, d, capa) for capa, x, y, d in circulos]
            o, cols, filas = reparto(w, h)
            HW, HH = HOJA[o]
            uw, uh = _util(o)
            # la grilla queda centrada en la pieza
            gx = (w - (cols * (uw - SOLAPE) + SOLAPE)) / 2
            gy = (h - (filas * (uh - SOLAPE) + SOLAPE)) / 2
            for f in range(filas):
                for c in range(cols):
                    x0, y0 = gx + c * (uw - SOLAPE), gy + (filas - 1 - f) * (uh - SOLAPE)
                    zona = (x0, y0, x0 + uw, y0 + uh)
                    if not _tiene_algo(zona, lineas, circulos):
                        continue
                    fig = Figure(figsize=(HW / 25.4, HH / 25.4))
                    fondo = fig.add_axes((0, 0, 1, 1))
                    fondo.set_xlim(0, HW)
                    fondo.set_ylim(0, HH)
                    fondo.axis("off")
                    ax = fig.add_axes((MARGEN / HW, MARGEN / HH, uw / HW, uh / HH))
                    ax.set_xlim(zona[0], zona[2])
                    ax.set_ylim(zona[1], zona[3])
                    ax.axis("off")
                    for pts, color, lw in lineas:
                        ax.plot([p[0] for p in pts], [p[1] for p in pts], color=color, lw=lw)
                    for x, y, d, _ in circulos:
                        r = d / 2
                        ang = [math.radians(a) for a in range(0, 361, 15)]
                        ax.plot([x + r * math.cos(a) for a in ang], [y + r * math.sin(a) for a in ang], color="black", lw=0.6)
                        k = r + 2.5
                        ax.plot([x - k, x + k], [y, y], color="#777", lw=0.35)
                        ax.plot([x, x], [y - k, y + k], color="#777", lw=0.35)
                    # cruces en el medio del solape: coinciden con las de la hoja de al lado
                    m = SOLAPE / 2
                    for cx, cy in ((x0 + m, y0 + m), (x0 + uw - m, y0 + m), (x0 + m, y0 + uh - m), (x0 + uw - m, y0 + uh - m)):
                        ax.plot([cx - 4, cx + 4], [cy, cy], color="#2f9e44", lw=0.5)
                        ax.plot([cx, cx], [cy - 4, cy + 4], color="#2f9e44", lw=0.5)
                    fondo.plot([MARGEN, MARGEN + uw, MARGEN + uw, MARGEN, MARGEN],
                               [MARGEN, MARGEN, MARGEN + uh, MARGEN + uh, MARGEN], color="#bbb", lw=0.3, ls=(0, (4, 4)))
                    lado = "vista desde afuera" if not pz.get("extra") else ""
                    titulo = f"P{pz['num']} · {pz['nombre'][:60]} · {fmt(w)} × {fmt(h)} mm" + (f" · {lado}" if lado else "")
                    fondo.text(MARGEN, HH - 8, titulo, fontsize=8, weight="bold", parse_math=False)
                    fondo.text(HW - MARGEN, HH - 8, f"fila {f + 1} de {filas}, columna {c + 1} de {cols}", fontsize=8, ha="right")
                    fondo.plot([MARGEN, MARGEN + 100], [7, 7], color="black", lw=0.8)
                    for k in range(11):
                        fondo.plot([MARGEN + 10 * k] * 2, [7, 9 if k % 5 else 10], color="black", lw=0.6)
                    fondo.text(MARGEN + 103, 6, "Tiene que medir 100 mm: imprimí al 100 %, sin ajustar a la página."
                               + (f"  {nombre}" if nombre else ""), fontsize=6.5, parse_math=False)
                    pdf.savefig(fig)
                    n_hojas += 1
    return n_hojas
