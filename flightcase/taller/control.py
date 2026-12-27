"""Control final del case antes de cortar: calados que se salen de su placa y cierres encimados.

Mira el resultado ya calculado, sea cual sea el tipo de case, así que también agarra lo que se
escape de los avisos propios de cada regla. No está en flightcase.scad.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Dict, List, Sequence, Tuple

TOLERANCIA = 0.5        # mm: menos que esto es redondeo
ANCHO_CIERRE = 50.0     # lo que ocupa un cierre o una bisagra a lo largo de la junta (mm)
NOMBRES = {"manija": "manija", "cierre": "cierre", "cierre_acceso": "cierre", "agujero": "bulón o tornillo", "cazoleta": "cazoleta de rueda",
           "encastre": "plato de apilado", "conector": "panel de conexiones"}


@dataclass
class CaladoFuera:
    panel: str          # id
    nombre: str         # nombre del panel
    tipo: str
    sale: float         # mm que se sale de la placa


def _sale(panel: Any, x0: float, y0: float, x1: float, y1: float) -> float:
    """Cuánto se sale un rectángulo del contorno (convexo) del panel. Negativo o 0: entra."""
    pts = panel.contorno or [(0.0, 0.0), (panel.ancho, 0.0), (panel.ancho, panel.alto), (0.0, panel.alto)]
    n = len(pts)
    area = sum(pts[i][0] * pts[(i + 1) % n][1] - pts[(i + 1) % n][0] * pts[i][1] for i in range(n))
    sentido = 1 if area > 0 else -1
    peor = -math.inf
    for i in range(n):
        (ax, ay), (bx, by) = pts[i], pts[(i + 1) % n]
        largo = math.hypot(bx - ax, by - ay)
        if largo < 1e-9:
            continue
        for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1)):
            peor = max(peor, -sentido * ((bx - ax) * (y - ay) - (by - ay) * (x - ax)) / largo)
    return peor


def calados_fuera(res: Any) -> List[CaladoFuera]:
    """Los calados pasantes que se salen de su placa (los rebajes llegan al canto a propósito)."""
    paneles = {p.id: p for p in res.paneles}
    out = []
    for c in res.calados:
        p = paneles.get(c.panel)
        if p is None or "rebaje" in c.tipo:
            continue
        sale = _sale(p, c.cx - c.ancho / 2, c.cy - c.alto / 2, c.cx + c.ancho / 2, c.cy + c.alto / 2)
        if sale > TOLERANCIA:
            out.append(CaladoFuera(p.id, p.nombre, c.tipo, sale))
    return out


def cierres_encimados(res: Any) -> List[Tuple[str, str, float]]:
    """(nombre del panel, "cierres" o "bisagras", mm entre centros) donde no hay lugar para todos."""
    paneles = {p.id: p for p in res.paneles}
    filas: Dict[Tuple[str, str, str], List[Tuple[float, float]]] = {}
    for m in res.marcas:
        if m.tipo in ("cierre", "bisagra", "cierre_acceso") and m.panel in paneles and paneles[m.panel].grupo == "cuerpo":
            filas.setdefault((m.panel, "bisagras" if m.tipo == "bisagra" else "cierres", m.tipo + m.texto), []).append((m.x, m.y))
    out: Dict[Tuple[str, str], float] = {}
    for (pid, que, _), pts in filas.items():
        for i, a in enumerate(pts):
            for b in pts[i + 1:]:
                d = math.hypot(a[0] - b[0], a[1] - b[1])
                if d < ANCHO_CIERRE:
                    k = (paneles[pid].nombre, que)
                    out[k] = min(d, out.get(k, math.inf))
    return [(nombre, que, d) for (nombre, que), d in out.items()]


def avisos_se_pisan(calados: Sequence[Any], nombres: Dict[str, str], consejo: str) -> List[str]:
    """Calados de una misma placa a menos de 10 mm uno del otro (sin contar bulones y tornillos)."""
    from .modelo import s
    out = []
    for i, a in enumerate(calados):
        for b in calados[i + 1:]:
            if (a.panel == b.panel and a.tipo != "agujero" and b.tipo != "agujero"
                    and abs(a.cx - b.cx) < (a.ancho + b.ancho) / 2 + 10 and abs(a.cy - b.cy) < (a.alto + b.alto) / 2 + 10):
                out.append(s("En ", nombres[a.panel], " el calado de ", a.tipo.replace("_acceso", ""),
                             " queda a menos de 10 mm del de ", b.tipo.replace("_acceso", ""),
                             ": se pisan. ", consejo))
    return out


def solape_hibrido(P: Dict[str, Any], res: Any) -> float:
    """Con el sistema de perfil híbrido, cuánto se meten una en la otra las dos placas de cada arista (mm)."""
    if not res.valores["geo"].get("hibrido"):
        return 0.0
    return res.valores["placa_esp"] + float(P["hibrido_pared"]) - float(P["hibrido_descuento"])


NO_CORTAR = "NO CORTAR así: "
LADO_MINIMO = 15.0      # mm: un panel más angosto que esto no se puede armar


def avisos_medidas(P: Dict[str, Any], res: Any) -> List[str]:
    """Medidas con las que el case no se puede armar (un cero de menos, por ejemplo) y opciones que no existen."""
    from . import campos
    from .modelo import fmt
    out: List[str] = []
    for nombre, valor in campos.opciones_invalidas(P):
        out.append(f"«{valor}» no es una opción de {nombre}: elegí una de la lista.")
    nombres = campos.nombres_medidas(P.get("orientacion"))
    malas = [(nombres[c].lower(), P[k]) for c, k in (("ancho", "int_ancho"), ("largo", "int_prof"), ("cuerpo", "int_alto_cuerpo"),
                                                     ("tapa", "int_alto_tapa")) if float(P[k]) <= 0
             and not (c == "tapa" and P.get("forma") == "slam")]          # la tapa slam es plana
    # la base de ruedas suelta no tiene interior ni tapa
    if malas and P.get("forma") != "tabla":
        return out + [f"{NO_CORTAR}el {n} interior es de {fmt(v)} mm." for n, v in malas]
    pata = 0.0 if P.get("forma", "caja") != "caja" else float((res.valores["geo"].get("esq_pata") or 0))
    for c, k in (("ancho", "ext_ancho"), ("largo", "ext_prof"), ("alto", "ext_alto")):
        if pata and res.valores[k] < 2 * pata:
            out.append(f"{NO_CORTAR}el {nombres[c].lower()} por fuera es de {fmt(res.valores[k])} mm y ahí van dos "
                       f"esquineros de {fmt(pata)} mm. Revisá si falta un cero en las medidas.")
    for p in res.paneles:
        if min(p.ancho, p.alto) < LADO_MINIMO:
            out.append(f"{NO_CORTAR}{p.nombre} queda de {fmt(p.ancho)} × {fmt(p.alto)} mm. Revisá las medidas del case.")
    return out


def avisos_control(res: Any) -> List[str]:
    from .modelo import fmt
    out: List[str] = []
    peor: Dict[Tuple[str, str], float] = {}
    for f in calados_fuera(res):
        k = (f.nombre, f.tipo.replace(" a mano", ""))
        peor[k] = max(peor.get(k, 0.0), f.sale)
    for (nombre, tipo), sale in peor.items():
        out.append(f"{NO_CORTAR}en {nombre} el calado de {NOMBRES.get(tipo, tipo)} se sale "
                   f"{fmt(round(sale, 1))} mm de la placa. Cambiá el herraje, su posición o la medida del case.")
    for nombre, que, d in cierres_encimados(res):
        out.append(f"En {nombre} los {que} quedan encimados (a {fmt(round(d, 1))} mm entre centros): poné menos."
                   if que == "cierres" else
                   f"En {nombre} las {que} quedan encimadas (a {fmt(round(d, 1))} mm entre centros): poné menos.")
    return out
