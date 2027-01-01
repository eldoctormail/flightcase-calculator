"""Cómo se ve el case en la vista 3D: tapas abiertas sobre su bisagra, cajones afuera,
piezas ocultas y una sola parte del case (cuerpo o tapas).

Trabaja sobre la malla ya armada por geometria.malla_3d (con las tapas cerradas): cada
sólido de la malla se clasifica una vez (¿es de la tapa 1, de la tapa 2 o del cuerpo?
¿es placa, perfil, herraje, rueda, espuma...?) y después, para cada cuadro de la
animación, sólo se giran o mueven los sólidos que cambian. Así abrir una tapa o sacar un
cajón no recalcula el case.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field, replace
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

from .geometria import Malla3D
from .malla import DimensionCallout3D, Point3D, PolygonFace3D, Segment3D, WireframeMesh3D
from .modelo import ResultadoTaller

# Qué se puede ocultar, en el orden en que aparece en el panel «Vista»
CATEGORIAS: Tuple[Tuple[str, str], ...] = (
    ("paneles", "Placas (paneles)"),
    ("perfiles", "Perfiles de aluminio"),
    ("herrajes", "Herrajes (esquineros, cierres, manijas)"),
    ("ruedas", "Ruedas, pies y patines"),
    ("patas", "Patas de mesa"),
    ("bandejas", "Bandejas"),
    ("equipos", "Equipos y rack"),
    ("espuma", "Espuma"),
    ("cajones", "Cajones"),
)

SECCIONES: Tuple[Tuple[str, str], ...] = (("todo", "Todo"), ("cuerpo", "Solo cuerpo"), ("tapas", "Solo tapas"))

ANGULO_ABIERTA = 100.0        # grados que gira una tapa abierta del todo sobre su bisagra
TOL = 0.5


@dataclass
class EstadoVista:
    """Lo que el usuario eligió en el panel «Vista» (0 = cerrada / adentro, 1 = abierta / afuera)."""
    tapas: List[float] = field(default_factory=lambda: [0.0, 0.0])
    tapas_ocultas: List[bool] = field(default_factory=lambda: [False, False])
    seccion: str = "todo"
    ocultos: Set[str] = field(default_factory=set)
    cajones: Dict[int, float] = field(default_factory=dict)     # índice del cajón (0, 1...) -> 0..1
    piezas_ocultas: Dict[str, str] = field(default_factory=dict)     # id de cada pieza escondida sola -> nombre


@dataclass
class Tapa:
    """Una tapa del case, en coordenadas del mundo de la vista 3D."""
    numero: int          # 1 o 2
    nombre: str          # «Tapa delantera», «Tapa», ...
    eje: int             # eje del mundo sobre el que se separa del cuerpo
    signo: int           # hacia dónde queda la tapa sobre ese eje
    plano: float         # coordenada del plano de cierre sobre `eje`
    bisagra: bool = True  # False: se saca deslizándola (la tapa de abajo de un case parado)
    # plano de cierre inclinado (rack para consola): un punto del borde de adelante y la normal hacia
    # la tapa; `plano` es entonces la altura del cierre atrás, donde están las bisagras
    punto: Optional[Tuple[float, float, float]] = None
    normal: Optional[Tuple[float, float, float]] = None

    # tapas slam: cada tapa u hoja plana con su caja y su bisagra (formas._slam)
    hojas: List[Dict[str, Any]] = field(default_factory=list)

    def distancia(self, c: Sequence[float]) -> float:
        """Cuánto está `c` del lado de la tapa (negativo: del lado del cuerpo)."""
        if self.punto is not None and self.normal is not None:
            return sum((a - b) * n for a, b, n in zip(c, self.punto, self.normal))
        return (c[self.eje] - self.plano) * self.signo


def tapas_del_case(res: ResultadoTaller) -> List[Tapa]:
    """Las tapas del case con su plano de cierre (mismas transformaciones que _ubicador).
    Vacía en los que no tienen tapa (funda de rack, base de ruedas suelta)."""
    v, geo = res.valores, res.valores["geo"]
    if geo.get("forma") and "tapa" not in (geo.get("mover") or {}):
        return []
    inclinado = geo.get("plano")
    if inclinado:
        p0, e2, S = inclinado["p0"], inclinado["e2"], inclinado["S"]
        return [Tapa(1, "Tapa", 2, 1, p0[2] + e2[2] * S, punto=tuple(p0), normal=tuple(inclinado["e3"]))]
    slam = (geo.get("slam") or {}).get("hojas_3d")
    if slam:
        por_tapa: Dict[int, List[Dict[str, Any]]] = {}
        for h in slam:
            por_tapa.setdefault(h["tapa"], []).append(h)
        out = []
        for n, hojas in sorted(por_tapa.items())[:2]:
            eje = next(i for i in range(3) if hojas[0]["fuera"][i])
            signo = 1 if hojas[0]["fuera"][eje] > 0 else -1
            out.append(Tapa(n, hojas[0]["nombre"], eje, signo, hojas[0]["caja"][0 if signo > 0 else 1][eje],
                            bisagra=hojas[0]["bisagra"] is not None, hojas=hojas))
        return out
    Z = v["ext_alto"]
    zc1, zc2 = geo["z_cierre"], geo.get("z_cierre2", 0.0)
    dos = bool(geo.get("dos_tapas"))
    if geo.get("horizontal"):
        t = [Tapa(1, "Tapa izquierda", 0, -1, Z - zc1), Tapa(2, "Tapa derecha", 0, 1, Z - zc2)]
    elif geo.get("frontal"):
        t = [Tapa(1, "Tapa delantera", 1, -1, Z - zc1), Tapa(2, "Tapa trasera", 1, 1, Z - zc2)]
    else:
        t = [Tapa(1, "Tapa", 2, 1, zc1), Tapa(2, "Tapa de abajo", 2, -1, zc2, bisagra=False)]
    return t if dos else t[:1]


def _centro(puntos: Sequence[Point3D]) -> Tuple[float, float, float]:
    n = len(puntos) or 1
    return (sum(p.x for p in puntos) / n, sum(p.y for p in puntos) / n, sum(p.z for p in puntos) / n)


def _hoja_en(pts: Sequence[Point3D], t: Tapa) -> Optional[int]:
    """La hoja de una tapa slam a la que pertenece una pieza entera: la placa y lo que lleva puesto
    (bisagra, cierre, tope). El marco y los esquineros, que asoman del contorno, quedan en el cuerpo."""
    c = _centro(pts)
    for i, h in enumerate(t.hojas):
        (lo, hi), eje = h["caja"], t.eje
        if all(lo[k] - 7 < getattr(p, "xyz"[k]) < hi[k] + 7 for p in pts for k in range(3) if k != eje) and lo[eje] - 10 < c[eje] < hi[eje] + 10 \
                and (c[eje] - t.plano) * t.signo > TOL:
            return i
    return None


def _de_que_tapa(pts: Sequence[Point3D], tapas: Sequence[Tapa]) -> int:
    c = _centro(pts)
    for t in tapas:
        if t.hojas:
            if _hoja_en(pts, t) is not None:
                return t.numero
        elif t.distancia(c) > TOL:
            return t.numero
    return 0


def _categoria(color: str, nombre: str, interior: bool) -> str:
    n = nombre.lower()
    if interior:
        if color == "espuma":
            return "espuma"
        if color == "cajon" or n.startswith("cajón") or "corredera" in n:
            return "cajones"
        return "equipos"
    if n.startswith("pata de mesa") or n.startswith("soporte de pata"):
        return "patas"
    if n == "patín":
        return "ruedas"
    if color in ("base", "lid"):
        return "paneles"
    if color == "wall":
        return "bandejas"
    if color in ("profile", "profile_h", "aluminio") or n.startswith("junta"):
        return "perfiles"
    if color.startswith("rueda") or color in ("freno", "base_ruedas") or n in ("pie", "base de ruedas"):
        return "ruedas"
    return "herrajes"


def _numero_cajon(nombre: str) -> Optional[int]:
    """«Cajón 2 (frente)» -> 1 (índice desde 0)."""
    if not nombre.startswith("Cajón "):
        return None
    resto = nombre[6:].split(" ", 1)[0]
    return int(resto) - 1 if resto.isdigit() else None


@dataclass
class _Grupo:
    desde: int
    hasta: int
    tapa: int
    categoria: str
    cajon: Optional[int] = None
    corredera: bool = False
    hoja: int = 0


class VistaCase:
    """La malla de un case lista para mostrar con distintos estados de vista."""

    def __init__(self, malla: Malla3D, res: ResultadoTaller) -> None:
        self.malla = malla
        self.tapas = tapas_del_case(res)
        interior = res.valores.get("interiores")
        self.recorridos: Dict[int, float] = {}
        if interior is not None:
            for i, c in enumerate(interior.cajones):
                self.recorridos[i] = 0.9 * float(c.get("largo") or 0)
        self.grupos: List[_Grupo] = []
        cubiertas = [False] * len(malla.faces)
        repetidas: Dict[str, int] = {}
        for i, so in enumerate(malla.solidos):
            caras = malla.faces[so.desde:so.hasta]
            if not caras:
                continue
            if not caras[0].pieza:      # perfiles, bandejas, equipos...: se pueden elegir sólo para ocultarlos
                n = repetidas[so.nombre] = repetidas.get(so.nombre, 0) + 1
                caras = malla.faces[so.desde:so.hasta] = [
                    f if f.pieza else replace(f, pieza=f"otra:{so.nombre}:{n}") for f in caras]
            es_int = 0 <= malla.interior_desde <= i
            pts = [p for f in caras for p in f.vertices]
            g = _Grupo(so.desde, so.hasta, _de_que_tapa(pts, self.tapas), _categoria(so.color, so.nombre, es_int))
            if es_int:
                g.cajon = _numero_cajon(so.nombre)
                g.corredera = "corredera" in so.nombre
            self.grupos.append(g)
            for j in range(so.desde, so.hasta):
                cubiertas[j] = True
        for j, f in enumerate(malla.faces):        # caras sueltas (no deberían quedar)
            if not cubiertas[j]:
                self.grupos.append(_Grupo(j, j + 1, _de_que_tapa(f.vertices, self.tapas),
                                          _categoria(f.color_group, f.label, False)))
        self._caja = self.caja_paneles()
        self.tapa_segmento = [_de_que_tapa((s.p1, s.p2), self.tapas) for s in malla.segments]
        # bisagra de cada tapa: arriba (o atrás, en un case parado), en el borde de la propia tapa
        self.bisagras: Dict[int, Tuple[int, float]] = {}
        for t in self.tapas:
            if t.hojas:
                for g in self.grupos:
                    if g.tapa == t.numero:
                        g.hoja = _hoja_en([p for f in malla.faces[g.desde:g.hasta] for p in f.vertices], t) or 0
            b = 1 if t.eje == 2 else 2
            vals = [getattr(p, "xyz"[b]) for g in self.grupos if g.tapa == t.numero
                    for f in malla.faces[g.desde:g.hasta] for p in f.vertices]
            if vals:
                self.bisagras[t.numero] = (b, max(vals))

    def caja_paneles(self) -> Tuple[Point3D, Point3D]:
        """Caja de los paneles del case cerrado (sin ruedas ni herrajes que sobresalen)."""
        pts = [p for g in self.grupos if g.categoria == "paneles"
               for f in self.malla.faces[g.desde:g.hasta] for p in f.vertices] or \
            [self.malla.bounding_box[0], self.malla.bounding_box[1]]
        return (Point3D(min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)),
                Point3D(max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))

    def cotas(self, estado: EstadoVista) -> List[DimensionCallout3D]:
        """Cotas del case: ancho, fondo y alto por fuera (sin ruedas), y el alto de cada tapa
        cerrada, separadas del case para que no tapen nada."""
        a, b = self._caja
        dx, dy, dz = b.x - a.x, b.y - a.y, b.z - a.z
        sep = max(40.0, 0.12 * max(dx, dy, dz))
        P = Point3D
        fmt_ = lambda v: f"{v:.1f}".rstrip("0").rstrip(".").replace(".", ",")
        out = [
            DimensionCallout3D(P(a.x, a.y, a.z), P(b.x, a.y, a.z), f"{fmt_(dx)} mm", dx, (0.0, -sep, 0.0), "length"),
            DimensionCallout3D(P(b.x, a.y, a.z), P(b.x, b.y, a.z), f"{fmt_(dy)} mm", dy, (sep, 0.0, 0.0), "width"),
            DimensionCallout3D(P(b.x, a.y, a.z), P(b.x, a.y, b.z), f"{fmt_(dz)} mm", dz, (sep * 0.7, -sep * 0.7, 0.0),
                               "height"),
        ]
        lo, hi = (a.x, a.y, a.z), (b.x, b.y, b.z)
        for t in self.tapas:
            i = t.numero - 1
            if t.numero not in self.bisagras or estado.tapas[i] > 0 or estado.tapas_ocultas[i] \
                    or estado.seccion == "cuerpo":
                continue
            if t.hojas:                  # una tapa plana no tiene alto
                continue
            k = 0.7 * sep
            if t.punto is not None and t.normal is not None:     # el alto de la tapa va perpendicular al cierre
                h = max((t.distancia((p.x, p.y, p.z)) for g in self.grupos if g.tapa == t.numero and g.categoria == "paneles"
                         for f in self.malla.faces[g.desde:g.hasta] for p in f.vertices), default=0.0)
                q = [c + n * h for c, n in zip(t.punto, t.normal)]
                out.append(DimensionCallout3D(P(*t.punto), P(*q), f"{t.nombre}: {fmt_(h)} mm", h, (-k, -k, 0.0),
                                              "lid_height"))
                continue
            borde = hi[t.eje] if t.signo > 0 else lo[t.eje]
            h = abs(borde - t.plano)
            # sobre una arista que no use la cota del alto total, y corrida hacia afuera
            base, off = {2: ([a.x, a.y, 0.0], (-k, -k, 0.0)),     # case parado: arista de adelante a la izq.
                         1: ([b.x, 0.0, b.z], (k, 0.0, k)),       # frontal: arista de arriba a la der.
                         0: ([0.0, a.y, b.z], (0.0, -k, k))}[t.eje]  # acostado: arista de arriba adelante
            p1, p2 = list(base), list(base)
            p1[t.eje], p2[t.eje] = t.plano, borde
            out.append(DimensionCallout3D(P(*p1), P(*p2), f"{t.nombre}: {fmt_(h)} mm", h, off, "lid_height"))
        return out

    @property
    def nombres_tapas(self) -> List[str]:
        return [t.nombre for t in self.tapas if t.numero in self.bisagras]

    @property
    def cantidad_cajones(self) -> int:
        return len(self.recorridos)

    def ocultas(self, estado: EstadoVista) -> List[str]:
        """Lo que no se ve, para el aviso sobre la vista («Oculta: tapa delantera»)."""
        out = [t.nombre.lower() for t in self.tapas
               if t.numero <= len(estado.tapas_ocultas) and estado.tapas_ocultas[t.numero - 1]]
        if estado.seccion == "cuerpo":
            out.append("tapas")
        elif estado.seccion == "tapas":
            out.append("cuerpo")
        nombres = dict(CATEGORIAS)
        out += [nombres[c].split(" (")[0].lower() for c, _ in CATEGORIAS if c in estado.ocultos]
        out += [n[:1].lower() + n[1:] for n in estado.piezas_ocultas.values()]
        return out

    # ------------------------------------------------------------------ transformación
    @staticmethod
    def _girar_hoja(t: Tapa, hoja: int, f: float):
        """Una puerta o tapa slam gira hacia afuera sobre su propia bisagra."""
        h = t.hojas[hoja]
        punto, k = h["bisagra"]
        lo, hi = h["caja"]
        r = [(a + b) / 2 - q for a, b, q in zip(lo, hi, punto)]

        def cruz(a, b):
            return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])
        sentido = 1 if sum(x * y for x, y in zip(cruz(k, r), h["fuera"])) > 0 else -1
        phi = math.radians(sentido * ANGULO_ABIERTA * f)
        co, si = math.cos(phi), math.sin(phi)

        def girar(q):
            kq, kd = cruz(k, q), sum(x * y for x, y in zip(k, q)) * (1 - co)
            return tuple(q[i] * co + kq[i] * si + k[i] * kd for i in range(3))

        def mover(p: Point3D) -> Point3D:
            q = girar((p.x - punto[0], p.y - punto[1], p.z - punto[2]))
            return Point3D(q[0] + punto[0], q[1] + punto[1], q[2] + punto[2])
        return mover, girar

    def _movimiento(self, tapa: int, estado: EstadoVista, hoja: int = 0):
        """Función punto/normal -> punto/normal para una tapa abierta (o None si está cerrada)."""
        if tapa == 0 or tapa > len(estado.tapas):
            return None
        f = max(0.0, min(1.0, estado.tapas[tapa - 1]))
        if f <= 0 or tapa not in self.bisagras:
            return None
        t = self.tapas[tapa - 1]
        b, hb = self.bisagras[tapa]
        a = t.eje
        if not t.bisagra:          # se desliza hacia afuera
            d = [0.0, 0.0, 0.0]
            d[a] = t.signo * f * 250.0

            def mover(p: Point3D) -> Point3D:
                return Point3D(p.x + d[0], p.y + d[1], p.z + d[2])
            return mover, (lambda n: n)
        if t.hojas:
            return self._girar_hoja(t, hoja, f)
        phi = math.radians(t.signo * ANGULO_ABIERTA * f)
        co, si = math.cos(phi), math.sin(phi)

        def girar_v(q: List[float]) -> List[float]:
            da, db = q[a], q[b]
            q[a], q[b] = da * co - db * si, da * si + db * co
            return q

        def mover(p: Point3D) -> Point3D:
            q = [p.x, p.y, p.z]
            q[a] -= t.plano
            q[b] -= hb
            girar_v(q)
            q[a] += t.plano
            q[b] += hb
            return Point3D(q[0], q[1], q[2])

        def normal(n: Tuple[float, float, float]) -> Tuple[float, float, float]:
            q = girar_v(list(n))
            return (q[0], q[1], q[2])
        return mover, normal

    def aplicar(self, estado: EstadoVista) -> WireframeMesh3D:
        m = self.malla
        movs = {(t.numero, h): self._movimiento(t.numero, estado, h) for t in self.tapas for h in range(len(t.hojas) or 1)}
        ocultas = {t.numero for t in self.tapas
                   if t.numero <= len(estado.tapas_ocultas) and estado.tapas_ocultas[t.numero - 1]}
        caras: List[PolygonFace3D] = []
        origen: List[int] = []
        solas = estado.piezas_ocultas
        for g in self.grupos:
            if g.categoria in estado.ocultos or g.tapa in ocultas:
                continue
            if (estado.seccion == "cuerpo" and g.tapa) or (estado.seccion == "tapas" and not g.tapa):
                continue
            mov = movs.get((g.tapa, g.hoja))
            dy = 0.0
            if g.cajon is not None:
                dy = -self.recorridos.get(g.cajon, 0.0) * max(0.0, min(1.0, estado.cajones.get(g.cajon, 0.0)))
                if g.corredera:
                    dy *= 0.5            # la corredera telescópica sale la mitad
            for i in range(g.desde, g.hasta):
                f = m.faces[i]
                if f.pieza in solas:
                    continue
                if mov is not None:
                    mover, normal = mov
                    f = replace(f, vertices=tuple(mover(p) for p in f.vertices), normal=normal(f.normal))
                elif dy:
                    f = replace(f, vertices=tuple(Point3D(p.x, p.y + dy, p.z) for p in f.vertices))
                caras.append(f)
                origen.append(i)
        segmentos: List[Segment3D] = []
        if "paneles" not in estado.ocultos:
            for s, tapa in zip(m.segments, self.tapa_segmento):
                if s.pieza in solas or tapa in ocultas or (estado.seccion == "cuerpo" and tapa) or \
                        (estado.seccion == "tapas" and not tapa):
                    continue
                hoja = 0
                if tapa and self.tapas[tapa - 1].hojas:
                    hoja = _hoja_en((s.p1, s.p2), self.tapas[tapa - 1]) or 0
                mov = movs.get((tapa, hoja))
                if mov is not None:
                    s = replace(s, p1=mov[0](s.p1), p2=mov[0](s.p2))
                segmentos.append(s)
        # la caja de referencia es la del case cerrado: la cámara no salta al abrir una tapa
        return WireframeMesh3D(faces=caras, segments=segmentos, dimensions=list(m.dimensions) + self.cotas(estado),
                               bounding_box=m.bounding_box, origen=origen)
