"""Calado de los cierres embutidos: entero en el cuerpo o partido entre el cuerpo y la tapa.

La regla de siempre (flightcase.scad) corta todo el calado en la pared del cuerpo, 2 mm debajo del
perfil de cierre. Los cierres mariposa de dos mitades (los Penn Elcom L905/915 y parecidos) llevan
la cazoleta partida en la junta: una parte va remachada al cuerpo y la otra a la tapa. En el catálogo
se marca con ``corte_tapa``: cuántos mm del alto del calado quedan del lado de la tapa. Con ese dato
cada panel lleva una muesca abierta en el canto de la junta, y el perfil de cierre se corta a ese ancho.

Una muesca es un ``Calado`` con ``borde`` ("y0" o "y1", el canto del panel donde se abre); su
rectángulo termina justo en ese canto. Los cierres de la junta de la cubierta (o de las tapas de
acceso) van acostados: su muesca se abre en un canto vertical ("x0" o "x1").
"""

from __future__ import annotations

import math
from dataclasses import replace
from typing import Any, Dict, List, Optional, Sequence, Tuple

Punto = Tuple[float, float]


def canto(panel: Any, borde: str, x0: float, x1: float) -> Optional[float]:
    """Altura del canto de la junta entre x0 y x1; None si ahí no es recto y horizontal."""
    cont = getattr(panel, "contorno", None)
    if not cont:
        return panel.alto if borde == "y1" else 0.0
    ys = []
    for i, (ax, ay) in enumerate(cont):
        bx, by = cont[(i + 1) % len(cont)]
        if abs(ay - by) < 0.01 and min(ax, bx) - 0.01 <= x0 and x1 <= max(ax, bx) + 0.01:
            ys.append(ay)
    if len(ys) < 2:         # el canto de arriba y el de abajo; si falta uno, no se sabe cuál es
        return None
    return max(ys) if borde == "y1" else min(ys)


def profundidades(corte: Sequence[float], corte_tapa: float, m_sup: float, h_sup: float) -> Tuple[float, float]:
    """(cuerpo, tapa): cuánto entra la muesca en cada panel, desde su canto."""
    return float(corte[1]) - corte_tapa - m_sup, corte_tapa - h_sup


def mitad(m: Any, panel: Any, corte: Sequence[float], radio: float, hondo: float, tipo: str = "cierre"):
    """La muesca que le toca al panel de la marca `m`, o None si no se puede."""
    from .modelo import Calado
    if hondo <= 0:
        return None
    cuerpo = not panel.grupo.startswith("tapa")
    borde = "y1" if (m.texto == "c1") == cuerpo else "y0"
    w = float(corte[0])
    y = canto(panel, borde, m.x - w / 2, m.x + w / 2)
    if y is None:
        return None
    return Calado(panel.id, tipo, m.x, y - hondo / 2 if borde == "y1" else y + hondo / 2, w, hondo, radio, borde,
                  auto=getattr(m, "auto", ""))


def acostada(c: Any):
    """La misma muesca con los ejes del panel cambiados (x por y): una de canto vertical queda como las demás."""
    return replace(c, cx=c.cy, cy=c.cx, ancho=c.alto, alto=c.ancho, borde="y" + c.borde[1])


def de_acceso(marcas: Sequence[Any], paneles: Dict[str, Any], corte: Sequence[float], radio: float,
              corte_tapa: float, luz: float) -> List[Any]:
    """Las muescas de los cierres de la junta de la cubierta: una parte en el panel fijo y la otra en el que
    sale (el lado de la tapa). `luz`: lo que separa los cantos de los dos paneles."""
    from .modelo import Calado
    out = []
    for m in marcas:
        if m.tipo != "cierre_acceso" or m.panel not in paneles:
            continue
        p = paneles[m.panel]
        hondo = (float(corte[1]) - corte_tapa if m.panel.startswith("cuerpo_") else corte_tapa) - luz / 2
        if hondo <= 0:
            continue
        fin = m.texto == "+"
        out.append(Calado(p.id, "cierre_acceso", p.ancho - hondo / 2 if fin else hondo / 2, m.y, hondo, float(corte[0]),
                          radio, "x1" if fin else "x0", auto=getattr(m, "auto", "")))
    return out


def entero(m: Any, corte: Sequence[float], radio: float, tipo: str = "cierre"):
    """El calado de siempre: todo en el cuerpo, 2 mm debajo del perfil."""
    from .modelo import Calado
    lejos = 2 + corte[1] / 2
    return Calado(m.panel, tipo, m.x, m.y - lejos if m.texto == "c1" else m.y + lejos, corte[0], corte[1], radio,
                  auto=getattr(m, "auto", ""))


def calados(marcas: Sequence[Any], paneles: Dict[str, Any], corte: Sequence[float], radio: float,
            corte_tapa: float, m_sup: float, h_sup: float, tipo: str = "cierre") -> Tuple[List[Any], bool]:
    """Los calados de esas marcas de cierre y si quedaron partidos (con `corte_tapa` y todos los
    cantos rectos; si no, van enteros en el cuerpo)."""
    ms = [m for m in marcas if m.tipo.replace(" a mano", "") == "cierre" and m.panel in paneles]
    es_cuerpo = lambda m: not paneles[m.panel].grupo.startswith("tapa")
    if corte_tapa and corte_tapa > 0:
        hc, ht = profundidades(corte, corte_tapa, m_sup, h_sup)
        partidos = [mitad(m, paneles[m.panel], corte, radio, hc if es_cuerpo(m) else ht, tipo) for m in ms]
        if any(not es_cuerpo(m) for m in ms) and all(partidos):
            return partidos, True
    return [entero(m, corte, radio, tipo) for m in ms if es_cuerpo(m)], False


def de_marca(calados_panel: Sequence[Any], m: Any):
    """La muesca que corresponde a una marca de cierre, o None si su calado va entero."""
    if m.tipo == "cierre_acceso":
        return next((c for c in calados_panel if c.panel == m.panel and c.tipo == "cierre_acceso"
                     and abs(c.cy - m.y) < 0.5), None)
    cerca = [c for c in calados_panel if c.panel == m.panel and getattr(c, "borde", "") in ("y0", "y1")
             and c.tipo.startswith("cierre") and abs(c.cx - m.x) < 0.5]
    if len(cerca) > 1:      # cuerpo con dos tapas: una muesca en cada canto
        cerca = [c for c in cerca if (c.borde == "y1") == (m.texto == "c1")]
    return cerca[0] if cerca else None


REBORDES = 24.0      # reborde del cierre más el de la manija, unos 12 mm cada uno (a menos de 10 mm ya avisa el modelo)


def aviso_manija(cals: Sequence[Any], paneles: Dict[str, Any]) -> List[str]:
    """La cazoleta partida queda más arriba que el calado de siempre: puede pisar a la manija."""
    peor: Optional[Tuple[float, str]] = None
    for c in cals:
        for m in cals:
            if not c.borde or m.panel != c.panel or m.tipo != "manija":
                continue
            luz = max(abs(c.cx - m.cx) - (c.ancho + m.ancho) / 2, abs(c.cy - m.cy) - (c.alto + m.alto) / 2)
            if 10 <= luz < REBORDES and (peor is None or luz < peor[0]):
                peor = (luz, paneles[c.panel].nombre)
    if peor is None:
        return []
    from .modelo import s
    return [s("En ", peor[1], " la manija queda a ", round(peor[0], 1), " mm del calado del cierre: sus rebordes "
              "se pisan con los del cierre. Bajá la manija (manija_centro_desde_arriba) o poné menos cierres laterales.")]


def adentro(c: Any, x: float, y: float, aire: float = 0.0) -> bool:
    """True si el punto cae en la muesca o a menos de `aire` de ella (con las esquinas redondeadas)."""
    if c.borde[0] == "x":
        c, x, y = acostada(c), y, x
    dx = max(abs(x - c.cx) - c.ancho / 2, 0.0)
    fondo = c.cy - c.alto / 2 if c.borde == "y1" else c.cy + c.alto / 2
    afuera = fondo - y if c.borde == "y1" else y - fondo            # > 0: más allá del fondo de la muesca
    r = max(0.0, min(c.radio or 0.0, c.ancho / 2, c.alto))
    qx, qy = abs(x - c.cx) - (c.ancho / 2 - r), afuera + r
    if qx > 0 and qy > 0:
        return math.hypot(qx, qy) < r + aire
    return math.hypot(dx, max(afuera, 0.0)) < aire or (dx == 0 and afuera <= 0)


def aviso_entero(nombre: str) -> str:
    return (f"El cierre «{nombre}» es de dos mitades, pero en este case la junta no tiene paredes rectas de los "
            "dos lados: el calado va entero en el cuerpo. Revisalo con la pieza antes de cortar.")


def anotar_perfiles(perfiles: Sequence[Any], aros: Sequence[str], ancho: float, juntas: bool = False) -> None:
    """En la lista de cortes, los tramos del aro de cierre (o, con `juntas`, los de la junta de las tapas de
    acceso) dicen que se cortan en cada cierre."""
    from .modelo import s
    for p in perfiles:
        if p.nombre in aros and p.descripcion.startswith("Junta") == juntas:
            p.descripcion += s(" (cortar ", ancho, " mm en cada cierre)")


def segmentos_junta(cals: Sequence[Any], colocaciones: Sequence[Dict[str, Any]]) -> List[Tuple[tuple, tuple]]:
    """Las bocas de las muescas en el espacio (de punta a punta, sobre la cara de afuera del panel):
    ahí se corta el perfil de cierre."""
    col = {c["id"]: c for c in colocaciones}
    out = []
    for c in cals:
        cl = col.get(c.panel)
        if not c.borde or not c.tipo.startswith("cierre") or cl is None:
            continue
        u, v = cl["u"], cl["v"]
        if c.borde[0] == "x":
            c, u, v = acostada(c), v, u
        y = c.cy + c.alto / 2 * (1 if c.borde == "y1" else -1)
        P = lambda x: tuple(cl["o"][i] + u[i] * x + v[i] * y for i in range(3))
        out.append((P(c.cx - c.ancho / 2), P(c.cx + c.ancho / 2)))
    return out


def tramos_perfil(o, u, v, n, a: float, b: float, c: float, bocas: Sequence[Tuple[tuple, tuple]]):
    """Un tramo de perfil (caja o + a·u + b·v + c·n) cortado en las bocas de las muescas que lo cruzan:
    lista de (o, a, b, c)."""
    ejes, med = (u, v, n), (a, b, c)
    largo = max(range(3), key=lambda i: med[i])
    L = lambda p: [sum((p[i] - o[i]) * e[i] for i in range(3)) for e in ejes]
    cortes = []
    for p, q in bocas:
        lp, lq = L(p), L(q)
        # con holgura: en un case inclinado el canto del panel no queda justo dentro del perfil
        if any(abs(lp[i] - lq[i]) > 0.1 or not -5 <= lp[i] <= med[i] + 5 for i in range(3) if i != largo):
            continue
        d0, d1 = max(min(lp[largo], lq[largo]), 0.0), min(max(lp[largo], lq[largo]), med[largo])
        if d1 > d0:
            cortes.append((d0, d1))
    out, desde = [], 0.0
    for d0, d1 in sorted(cortes) + [(med[largo], med[largo])]:
        if d0 - desde > 0.01:
            m = list(med)
            m[largo] = d0 - desde
            out.append((tuple(o[i] + ejes[largo][i] * desde for i in range(3)), *m))
        desde = max(desde, d1)
    return out


# ---------------------------------------------------------------- contorno del panel con las muescas

def _arco(c: Punto, desde: Punto, hasta: Punto, r: float) -> tuple:
    return ("A", c, desde, hasta, r)


def tramos_muesca(a: Punto, b: Punto, adentro: Punto, hondo: float, radio: float) -> List[tuple]:
    """Recorrido de una muesca que entra por `a` y sale por `b` (sobre el canto), hacia `adentro`:
    ("L", p, q) y ("A", centro, desde, hasta, radio). Sólo las esquinas de adentro van redondeadas."""
    w = math.hypot(b[0] - a[0], b[1] - a[1])
    e = ((b[0] - a[0]) / w, (b[1] - a[1]) / w)
    P = lambda s, t: (a[0] + e[0] * s + adentro[0] * t, a[1] + e[1] * s + adentro[1] * t)
    r = max(0.0, min(radio or 0.0, w / 2 - 0.01, hondo - 0.01))
    if r <= 0:
        return [("L", a, P(0, hondo)), ("L", P(0, hondo), P(w, hondo)), ("L", P(w, hondo), b)]
    return [("L", a, P(0, hondo - r)), _arco(P(r, hondo - r), P(0, hondo - r), P(r, hondo), r),
            ("L", P(r, hondo), P(w - r, hondo)), _arco(P(w - r, hondo - r), P(w - r, hondo), P(w, hondo - r), r),
            ("L", P(w, hondo - r), b)]


def puntos(cx: float, cy: float, w: float, h: float, radio: float, borde: str, por_esquina: int = 8) -> List[Punto]:
    """La muesca como polígono: del canto al canto, sin repetir el primer punto (se cierra por el canto)."""
    if borde[0] == "x":
        return [(x, y) for y, x in reversed(puntos(cy, cx, h, w, radio, "y" + borde[1], por_esquina))]
    y = cy + h / 2 if borde == "y1" else cy - h / 2
    a, b = (cx - w / 2, y), (cx + w / 2, y)
    out: List[Punto] = [a]
    for t in tramos_muesca(a, b, (0.0, -1.0 if borde == "y1" else 1.0), h, radio):
        if t[0] == "L":
            out.append(t[2])
            continue
        _, c, desde, hasta, r = t
        a0 = math.atan2(desde[1] - c[1], desde[0] - c[0])
        giro = (math.atan2(hasta[1] - c[1], hasta[0] - c[0]) - a0 + math.pi) % (2 * math.pi) - math.pi
        out += [(c[0] + r * math.cos(a0 + giro * i / por_esquina), c[1] + r * math.sin(a0 + giro * i / por_esquina))
                for i in range(1, por_esquina + 1)]
    return out


def contorno_con_muescas(esquinas: Sequence[Punto], cals: Sequence[Dict[str, Any]]) -> Tuple[List[tuple], set]:
    """Borde de la pieza con las muescas incorporadas: [(capa, tramo)], y los índices de los calados
    (dicts de produccion.datos) que quedaron en el borde."""
    abiertos = [(i, c) for i, c in enumerate(cals) if c.get("borde")]
    out: List[tuple] = []
    puestos: set = set()
    n = len(esquinas)
    for k in range(n):
        p, q = esquinas[k], esquinas[(k + 1) % n]
        en_lado = []
        # `a` corre a lo largo del lado y `b` lo cruza: x e y en un lado horizontal, al revés en uno vertical
        a_, b_ = (0, 1) if abs(p[1] - q[1]) < 0.01 else (1, 0)
        if abs(p[b_] - q[b_]) < 0.01:
            for i, c in abiertos:
                if (c["borde"][0] == "y") != (b_ == 1):
                    continue
                centro, largo, hondo = (c["cx"], c["cy"]), (c["w"], c["h"])[a_], (c["w"], c["h"])[b_]
                canto_c = centro[b_] + hondo / 2 * (1 if c["borde"][1] == "1" else -1)
                x0, x1 = centro[a_] - largo / 2, centro[a_] + largo / 2
                if i not in puestos and abs(canto_c - p[b_]) < 0.02 and min(p[a_], q[a_]) < x0 and x1 < max(p[a_], q[a_]):
                    en_lado.append((x0, x1, i, c))
        sentido = 1 if q[a_] >= p[a_] else -1
        en_lado.sort(key=lambda t: t[0] * sentido)
        actual = p
        for x0, x1, i, c in en_lado:
            punto = (lambda t: (t, p[1])) if a_ == 0 else (lambda t: (p[0], t))
            a, b = (punto(x0), punto(x1)) if sentido > 0 else (punto(x1), punto(x0))
            if (a[a_] - actual[a_]) * sentido < 0:
                continue        # pisa a la muesca anterior: va como calado suelto (control.py avisa)
            out.append(("0", ("L", actual, a)))
            hacia = -1.0 if c["borde"][1] == "1" else 1.0
            adentro = (0.0, hacia) if a_ == 0 else (hacia, 0.0)
            out += [(c.get("capa") or "0", t)
                    for t in tramos_muesca(a, b, adentro, c["h"] if a_ == 0 else c["w"], c.get("r", 0.0))]
            puestos.add(i)
            actual = b
        out.append(("0", ("L", actual, q)))
    return out, puestos
