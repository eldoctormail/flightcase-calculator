"""Carga por rueda y centro de gravedad del case con lo que lleva adentro.

El peso sale de peso.py y la posición, de la vista 3D: cada parte pesa parejo sobre su superficie dibujada
(placas, aluminio, herrajes, ruedas, espuma) y cada equipo está en el centro de su bulto.

- Carga por rueda: en un piso desparejo apoyan todas las ruedas menos una, así que cada una tiene que
  aguantar el total repartido entre las demás (con 4 ruedas, un tercio). Es como Adam Hall declara sus
  juegos de 4 (450 kg por juego = 150 kg por rueda). Si el peso está corrido, manda la rueda más cargada.
- Vuelco: el ángulo que hay que inclinar el case para que se caiga por el lado más débil. Las ruedas
  giratorias pueden quedar hacia adentro, y eso se descuenta."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

GRADOS_MIN = 10.0        # menos que esto: se cae al inclinarlo un poco
JUSTO = 0.8              # desde este uso de la carga máxima se avisa que queda justo
GIRO = 0.35              # cuánto se corre el apoyo de una giratoria al girar, en diámetros (estimado)


@dataclass
class Equilibrio:
    total: float                          # kg
    centro: Tuple[float, float, float]    # mm, z desde el piso
    ruedas: List[Tuple[float, float]] = field(default_factory=list)
    por_rueda: float = 0.0                # kg que tiene que aguantar cada una
    apoyada: float = 0.0                  # kg de la más cargada, con todas apoyadas
    carga: Optional[float] = None         # kg de la rueda más débil (catálogo)
    sin_carga: List[str] = field(default_factory=list)      # ruedas sin ese dato
    grados: Optional[float] = None        # inclinación que lo vuelca
    sin_peso: List[str] = field(default_factory=list)       # equipos sin peso cargado

    @property
    def admite(self) -> Optional[float]:
        """Peso total que admite el juego de ruedas (kg)."""
        if self.carga is None or not self.por_rueda:
            return None
        return self.carga * self.total / self.por_rueda


def _grupo(f) -> str:
    et, g = f.label or "", f.color_group
    if et.startswith("Rueda") or g.startswith("rueda") or g == "freno":
        return "ruedas"
    if g in ("equipo", "rack_frente"):
        return "equipo:" + et.removesuffix(" (frente)")
    if "espuma" in g:
        return "Espuma"
    if g in ("base", "lid", "wall", "cajon", "resalte"):
        return "Placas"
    if g in ("aluminio", "profile", "profile_h"):
        return "Perfiles"
    return "Herrajes"


def _apoyos(caras: List[np.ndarray]) -> List[Tuple[np.ndarray, float]]:
    """(centro de la placa de montaje, z del piso) de cada rueda: junta las caras que se tocan. Una giratoria se
    dibuja corrida hacia un lado, pero apoya alrededor del centro de su placa."""
    cajas: List[List[Any]] = []         # [mín, máx, [puntos]]
    for p in caras:
        lo, hi, pts = p.min(axis=0) - 5, p.max(axis=0) + 5, [p]
        quedan = []
        for c in cajas:
            if (c[0] <= hi).all() and (c[1] >= lo).all():
                lo, hi, pts = np.minimum(lo, c[0]), np.maximum(hi, c[1]), c[2] + pts
            else:
                quedan.append(c)
        cajas = quedan + [[lo, hi, pts]]
    out = []
    for _, _, pts in cajas:
        todos = np.concatenate(pts)
        z = float(todos[:, 2].min())
        placa = todos[todos[:, 2] > todos[:, 2].max() - 3]
        out.append(((placa.min(axis=0) + placa.max(axis=0)) / 2, z))
    return out


def _distancia_al_borde(p: np.ndarray, pts: np.ndarray) -> float:
    """Distancia de p al borde más cercano de la envolvente convexa de los apoyos (negativa: afuera)."""
    orden = sorted(map(tuple, pts))

    def media(seq):
        h: List[Tuple[float, float]] = []
        for q in seq:
            while len(h) > 1 and ((h[-1][0] - h[-2][0]) * (q[1] - h[-2][1]) - (h[-1][1] - h[-2][1]) * (q[0] - h[-2][0])) <= 1e-9:
                h.pop()
            h.append(q)
        return h[:-1]
    env = media(orden) + media(orden[::-1])
    if len(env) < 3:
        return 0.0
    return min(((b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0])) / math.hypot(b[0] - a[0], b[1] - a[1])
               for a, b in zip(env, env[1:] + env[:1]))


def calcular(res: Any, catalogo: Any = None, malla: Any = None) -> Optional[Equilibrio]:
    """None si no se sabe el peso o es una base suelta (lo que carga encima no está en el proyecto)."""
    from .geometria import malla_3d
    from .modelo import catalogo_actual
    pc = res.valores.get("peso")
    if pc is None or pc.total <= 0 or res.valores.get("forma") == "tabla":
        return None
    cat = catalogo or catalogo_actual()
    malla = malla or malla_3d(res)
    grupos: Dict[str, int] = {}
    tri, de, ruedas = [], [], []        # todas las caras en triángulos, y de qué grupo es cada uno
    for f in malla.faces:
        pts = [(p.x, p.y, p.z) for p in f.vertices]
        g = _grupo(f)
        i = grupos.setdefault(g, len(grupos))
        for k in range(1, len(pts) - 1):
            tri.append((pts[0], pts[k], pts[k + 1]))
            de.append(i)
        if g == "ruedas" and pts:
            ruedas.append(np.array(pts))
    if not tri:
        return None
    T, de_ = np.array(tri), np.array(de)
    areas = np.linalg.norm(np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]), axis=1) / 2
    suma_a = np.bincount(de_, areas, len(grupos))
    momentos = [np.bincount(de_, areas * T[:, :, k].mean(axis=1), len(grupos)) for k in range(3)]
    centros = {g: np.array([m[i] for m in momentos]) / suma_a[i] for g, i in grupos.items() if suma_a[i] > 0}
    medio = centros.get("Placas")
    if medio is None:
        return None
    suma, total = np.zeros(3), 0.0
    for linea in pc.lineas:
        g = linea.parte
        if g == "Equipos":
            g = "equipo:" + linea.nombre
        elif g == "Herrajes" and linea.nombre.lower().startswith("rueda"):
            g = "ruedas"
        suma = suma + centros.get(g, medio) * linea.total
        total += linea.total
    if total <= 0:
        return None
    apoyos = _apoyos(ruedas)
    piso = min((z for _, z in apoyos), default=min(0.0, float(medio[2])))
    apoyos = [p for p, z in apoyos if z < piso + 8]          # sin las ruedas de otras caras
    c = suma / total
    e = Equilibrio(total=total, centro=(float(c[0]), float(c[1]), float(c[2] - piso)))
    interior = res.valores.get("interiores")
    con_peso = {x.nombre for x in pc.lineas if x.parte == "Equipos"}
    if interior is not None:
        nombres = [s.nombre.removesuffix(" (frente)") for s in interior.solidos if s.tipo in ("equipo", "rack")]
        e.sin_peso = [n for n in dict.fromkeys(nombres) if n not in con_peso]
    if len(apoyos) < 3:
        return e
    xy = np.array([p[:2] for p in apoyos])
    e.ruedas = [(float(x), float(y)) for x, y in xy]
    n = len(xy)
    # reparto del peso como un plano: fuerza = a + b·x + c·y
    M = np.column_stack([np.ones(n), xy])
    fuerzas = M @ np.linalg.pinv(M.T @ M) @ np.array([total, total * c[0], total * c[1]])
    e.apoyada = float(fuerzas.max())
    e.por_rueda = max(total / (n - 1), e.apoyada)
    refs = [(h.ref, h.nombre) for h in res.herrajes if h.nombre.lower().startswith("rueda") and h.cantidad > 0
            and not h.libre]
    cargas = []
    for ref, nombre in refs:
        try:
            v = float(cat.dato(ref, "carga", 0) or 0) if cat.existe(ref) else 0.0
        except (TypeError, ValueError):
            v = 0.0
        if v > 0:
            cargas.append(v)
        else:
            e.sin_carga.append(nombre)
    e.carga = min(cargas) if cargas and not e.sin_carga else None
    diam = float(res.valores["geo"].get("rueda_diametro") or 0)
    borde = _distancia_al_borde(c[:2], xy) - GIRO * diam
    e.grados = math.degrees(math.atan2(max(borde, 0.0), e.centro[2]))
    return e


def avisos(e: Optional[Equilibrio]) -> List[str]:
    if e is None or not e.ruedas:
        return []
    kg = _kg
    out = []
    if e.carga is not None and e.por_rueda > e.carga:
        out.append(f"Las ruedas no alcanzan: con {kg(e.total)} kg en total cada una tiene que aguantar {kg(e.por_rueda)} kg "
                   f"y la más débil aguanta {kg(e.carga)}. Elegí ruedas de más carga.")
    elif e.carga is not None and e.por_rueda > e.carga * JUSTO:
        out.append(f"Las ruedas quedan justas: cada una tiene que aguantar {kg(e.por_rueda)} kg y la más débil aguanta {kg(e.carga)}.")
    if e.grados is not None and e.grados < GRADOS_MIN:
        out.append(f"Se puede volcar: con las ruedas y el peso donde están, se cae al inclinarlo unos {round(e.grados)}°. "
                   "Separá más las ruedas, bajá lo pesado o agrandá la base.")
    return out


def _kg(v: float) -> str:
    return f"{v:.0f}" if v >= 20 else f"{v:.1f}".rstrip("0").rstrip(".").replace(".", ",")


def resumen(e: Optional[Equilibrio]) -> str:
    """Un párrafo para la pestaña Peso."""
    if e is None:
        return ""
    x, y, z = (round(v) for v in e.centro)
    partes = [f"Centro de gravedad: a {z} mm del piso, x {x}, y {y}."]
    if e.ruedas:
        partes.append(f"Cada rueda tiene que aguantar {_kg(e.por_rueda)} kg (la más cargada lleva {_kg(e.apoyada)} kg con todas "
                      "apoyadas; se calcula como si una no tocara el piso).")
        if e.carga is not None:
            partes.append(f"Las elegidas aguantan {_kg(e.carga)} kg cada una: el case puede llegar a {_kg(e.admite)} kg en total.")
        else:
            partes.append("Falta cargar en el catálogo la carga máxima de: " + ", ".join(e.sin_carga) + ".")
        partes.append(f"Se vuelca al inclinarlo unos {round(e.grados)}°.")
    if e.sin_peso:
        partes.append("Sin peso cargado, no se cuentan: " + ", ".join(e.sin_peso) + ".")
    return " ".join(partes)
