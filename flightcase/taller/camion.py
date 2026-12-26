"""Cómo acomodar los cases en la caja de un camión o una camioneta.

Ejes de la caja: x = del fondo (0, contra la cabina) a la puerta, y = de izquierda a derecha mirando hacia
la cabina desde la puerta, z = alto. Reglas:

- los cases van siempre parados; sólo giran 90° sobre el piso;
- el orden de la lista de carga se puede hacer de verdad: cada case entra derecho desde la puerta;
- arriba de otro va sólo si queda apoyado casi entero y lo de abajo aguanta ese peso (`encima`);
- lo que baja primero queda del lado de la puerta, sin nada adelante ni arriba.

Prueba muchos órdenes y se queda con el que carga más cases en menos largo, con el peso más centrado. Es
una buena solución, no la mejor posible demostrada."""

from __future__ import annotations

import json
import os
import random
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

from ..paths import user_resource

ARCHIVO = "vehiculos.json"
HOLGURA = 10.0          # mm entre un case y otro
APOYO = 0.9             # parte de la base que tiene que apoyar en lo de abajo
ENCIMA = 100.0          # kg que se le pueden poner arriba a un case, si no se dice otra cosa
CORRIDO = 0.07          # desde este corrimiento a un costado (parte del ancho) se avisa
VUELTAS = 160


@dataclass
class Vehiculo:
    nombre: str
    largo: float            # mm, por dentro
    ancho: float
    alto: float
    carga: float = 0.0      # kg que puede llevar; 0 = no se controla
    puerta_ancho: float = 0.0       # 0 = como la caja
    puerta_alto: float = 0.0
    # pasarruedas: dos bloques iguales contra los costados (0 = no tiene)
    rueda_desde: float = 0.0        # mm desde la cabina
    rueda_largo: float = 0.0
    rueda_ancho: float = 0.0
    rueda_alto: float = 0.0

    @property
    def bloques(self) -> List[Tuple[float, ...]]:
        a, b, c = self.rueda_largo, self.rueda_ancho, self.rueda_alto
        if min(a, b, c) <= 0:
            return []
        x = self.rueda_desde
        return [(x, 0.0, 0.0, x + a, b, c), (x, self.ancho - b, 0.0, x + a, self.ancho, c)]


@dataclass
class Bulto:
    nombre: str
    ancho: float            # medidas de afuera, parado, con ruedas y herrajes
    prof: float
    alto: float
    peso: float
    encima: float = ENCIMA
    primero: bool = False   # baja primero
    con_ruedas: bool = False
    indice: int = 0         # fila de la lista de la que salió


@dataclass
class Puesto:
    bulto: Bulto
    x: float
    y: float
    z: float
    dx: float
    dy: float
    girado: bool = False
    abajo: List[int] = field(default_factory=list)      # puestos sobre los que apoya

    @property
    def caja(self) -> Tuple[float, ...]:
        return self.x, self.y, self.z, self.x + self.dx, self.y + self.dy, self.z + self.bulto.alto


@dataclass
class Carga:
    vehiculo: Vehiculo
    puestos: List[Puesto] = field(default_factory=list)         # en el orden de carga
    afuera: List[Tuple[Bulto, str]] = field(default_factory=list)       # (bulto, por qué)
    avisos: List[str] = field(default_factory=list)

    @property
    def largo(self) -> float:
        """Metros de caja usados, en mm desde la cabina."""
        return max((p.x + p.dx for p in self.puestos), default=0.0)

    @property
    def peso(self) -> float:
        return sum(p.bulto.peso for p in self.puestos)

    @property
    def centro(self) -> Tuple[float, float, float]:
        m = self.peso
        if m <= 0:
            return self.largo / 2, self.vehiculo.ancho / 2, 0.0
        return tuple(sum(p.bulto.peso * c for p, c in zip(self.puestos, cs)) / m for cs in zip(  # type: ignore
            *((p.x + p.dx / 2, p.y + p.dy / 2, p.z + p.bulto.alto / 2) for p in self.puestos)))


# ---------------------------------------------------------------------------
# Vehículos guardados
# ---------------------------------------------------------------------------

def cargar_vehiculos() -> List[Vehiculo]:
    try:
        with open(user_resource(ARCHIVO), encoding="utf-8") as f:
            filas = json.load(f)
    except (OSError, ValueError):
        return []
    out = []
    for d in filas if isinstance(filas, list) else []:
        try:
            v = Vehiculo(str(d["nombre"]), **{k: float(x) for k, x in d.items() if k != "nombre"})
        except (TypeError, ValueError, KeyError, AttributeError):
            continue
        if min(v.largo, v.ancho, v.alto) > 0:
            out.append(v)
    return out


def guardar_vehiculos(vs: Sequence[Vehiculo]) -> None:
    ruta = str(user_resource(ARCHIVO))
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    with open(ruta + ".tmp", "w", encoding="utf-8") as f:
        json.dump([v.__dict__ for v in vs], f, ensure_ascii=False, indent=1)
    os.replace(ruta + ".tmp", ruta)


# ---------------------------------------------------------------------------
# Bultos
# ---------------------------------------------------------------------------

def de_resultado(nombre: str, res: Any, encima: float = ENCIMA) -> Bulto:
    """El case cerrado, con todo lo que sobresale (ruedas, esquineros, manijas), y su peso cargado."""
    from .geometria import malla_3d
    a, b = malla_3d(res).bounding_box
    peso = res.valores.get("peso")
    ruedas = bool(res.valores["geo"].get("ruedas_abajo") or [m for m in res.marcas if m.tipo == "rueda"])
    return Bulto(nombre, round(b.x - a.x, 1), round(b.y - a.y, 1), round(b.z - a.z, 1),
                 round(peso.total, 1) if peso else 0.0, encima, con_ruedas=ruedas)


# ---------------------------------------------------------------------------
# Acomodo
# ---------------------------------------------------------------------------

def _no_entra(v: Vehiculo, b: Bulto) -> str:
    pa, ph = v.puerta_ancho or v.ancho, v.puerta_alto or v.alto
    if b.alto > min(ph, v.alto):
        return "es más alto que la puerta" if b.alto <= v.alto else "es más alto que la caja"
    lados = sorted((b.ancho, b.prof))
    if lados[0] > min(pa, v.ancho):
        return "es más ancho que la puerta" if lados[0] <= v.ancho else "es más ancho que la caja"
    if not any(a <= min(pa, v.ancho) and p <= v.largo for a, p in (lados, lados[::-1])):
        return "es más largo que la caja"
    if v.carga > 0 and b.peso > v.carga:
        return "pesa más de lo que carga el vehículo"
    return ""


class _Caja:
    """Lo que ya está cargado, en arreglos para probar muchas posiciones de una vez."""

    def __init__(self, v: Vehiculo) -> None:
        self.v = v
        self.b = np.array(v.bloques, float).reshape(-1, 6)      # cajas ocupadas: primero los pasarruedas
        self.n0 = len(self.b)
        self.puestos: List[Puesto] = []
        self.sobre: List[float] = []        # kg que ya tiene encima cada puesto
        self.peso = 0.0
        self.puntos = {(0.0, 0.0, 0.0), (0.0, v.ancho, 0.0)}
        for q in v.bloques:
            for x in (0.0, q[3]):
                for y in ((0.0, v.ancho) if x else (q[1], q[4])):
                    self.puntos.add((x, y, 0.0))

    def _candidatos(self, dx: float, dy: float) -> np.ndarray:
        p = np.array(sorted(self.puntos), float)
        a, b = p.copy(), p.copy()
        b[:, 1] -= dy           # el mismo punto como esquina derecha
        c = np.concatenate([a, b])
        v = self.v
        ok = (c[:, 0] + dx <= v.largo + 1e-6) & (c[:, 1] >= -1e-6) & (c[:, 1] + dy <= v.ancho + 1e-6)
        return c[ok]

    def mejor(self, bulto: Bulto, giro: Tuple[bool, ...], pref: int) -> Optional[Puesto]:
        v, H, B = self.v, bulto.alto, self.b
        pa = min(v.puerta_ancho or v.ancho, v.ancho)
        e = 1e-6
        mejor = None
        for g in giro:
            dx, dy = (bulto.prof, bulto.ancho) if not g else (bulto.ancho, bulto.prof)
            if dy > pa or dx > v.largo:
                continue
            C = self._candidatos(dx, dy)
            C = C[C[:, 2] + H <= v.alto + e]
            if not len(C):
                continue
            if len(B):
                x, y, z = (C[:, i, None] for i in range(3))
                en_y = (y < B[:, 4] - e) & (y + dy > B[:, 1] + e)
                en_z = (z < B[:, 5] - e) & (z + H > B[:, 2] + e)
                # entra derecho desde la puerta: nada en su paso, desde donde queda hasta el final
                libre = ~(en_y & en_z & (B[:, 3] > x + e)).any(axis=1)
                C = C[libre]
                if not len(C):
                    continue
                # se empuja hasta tocar lo que tiene adelante
                en_y, en_z = en_y[libre], en_z[libre]
                tope = np.where(en_y & en_z & (B[:, 3] <= C[:, 0, None] + e), B[:, 3], 0.0).max(axis=1)
                piso = C[:, 2] < e
                C[piso, 0] = tope[piso]
            orden = {0: (C[:, 1], C[:, 2], C[:, 0] + dx), 1: (C[:, 2], C[:, 1], C[:, 0] + dx),
                     2: (np.abs(C[:, 1] + dy / 2 - v.ancho / 2), C[:, 2], C[:, 0] + dx)}[pref]
            for i in np.lexsort(orden):
                x, y, z = C[i]
                clave = (round(x + dx), *(float(o[i]) for o in orden[-2::-1]))
                if mejor is not None and clave >= mejor[0]:
                    break
                abajo = self._apoya(bulto, x, y, z, dx, dy)
                if abajo is None:
                    continue
                mejor = (clave, Puesto(bulto, float(x), float(y), float(z), dx, dy, g, abajo))
                break
        return mejor[1] if mejor else None

    def _apoya(self, b: Bulto, x: float, y: float, z: float, dx: float, dy: float) -> Optional[List[int]]:
        """Puestos que lo sostienen ([] = el piso); None si no queda bien apoyado."""
        if z < 1e-6:
            return []
        area, abajo = 0.0, []
        for i, p in enumerate(self.puestos):
            q = p.caja
            if abs(q[5] - z) > 3:
                continue
            ax = min(x + dx, q[3]) - max(x, q[0])
            ay = min(y + dy, q[4]) - max(y, q[1])
            if ax > 0 and ay > 0:
                area += ax * ay
                abajo.append(i)
        if area < APOYO * dx * dy:
            return None
        if any(b.primero < self.puestos[i].bulto.primero for i in abajo):
            return None         # taparía algo que baja antes
        return abajo if all(self.sobre[i] + kg <= self.puestos[i].bulto.encima + 1e-6
                            for i, kg in self._reparto(b.peso, abajo).items()) else None

    def _reparto(self, kg: float, abajo: List[int]) -> Dict[int, float]:
        """Cuánto suma en cada uno de los de abajo, hasta el piso."""
        out: Dict[int, float] = {}
        for i in abajo:
            parte = kg / len(abajo)
            out[i] = out.get(i, 0.0) + parte
            for j, k in self._reparto(parte, self.puestos[i].abajo).items():
                out[j] = out.get(j, 0.0) + k
        return out

    def poner(self, p: Puesto) -> None:
        for i, kg in self._reparto(p.bulto.peso, p.abajo).items():
            self.sobre[i] += kg
        self.puestos.append(p)
        self.sobre.append(0.0)
        self.peso += p.bulto.peso
        g = HOLGURA
        x0, y0, z0, x1, y1, z1 = p.caja
        # el aire se guarda en la caja ocupada: el siguiente queda a `g` del que está atrás y al costado
        self.b = np.vstack([self.b, [x0 - g, y0 - g, z0, x1 + g, y1 + g, z1]])
        self.puntos |= {(x1 + g, y0, z0), (x1 + g, y1, z0), (x1 + g, 0.0, 0.0), (x1 + g, self.v.ancho, 0.0),
                        (x0, y1 + g, z0), (x0, y0 - g, z0), (x0, y0, z1), (x0, y1, z1)}


def _probar(v: Vehiculo, orden: Sequence[Bulto], pref: int, giro: Dict[int, Tuple[bool, ...]]) -> Carga:
    c = _Caja(v)
    out = Carga(v)
    for b in orden:
        if v.carga > 0 and c.peso + b.peso > v.carga + 1e-6:
            out.afuera.append((b, "se pasa del peso que carga el vehículo"))
            continue
        p = c.mejor(b, giro.get(id(b), (False, True)), pref)
        if p is None:
            out.afuera.append((b, "no queda lugar"))
        else:
            c.poner(p)
    out.puestos = c.puestos
    return out


def _puntaje(c: Carga) -> tuple:
    vol = lambda b: b.ancho * b.prof * b.alto
    corrido = abs(c.centro[1] - c.vehiculo.ancho / 2) / c.vehiculo.ancho
    return (len(c.afuera), sum(vol(b) for b, _ in c.afuera), round(c.largo / 50), round(corrido, 2),
            round(c.centro[2] / 20), c.largo)


def acomodar(v: Vehiculo, bultos: Sequence[Bulto], vueltas: int = VUELTAS) -> Carga:
    """La mejor carga encontrada. Siempre da lo mismo para los mismos datos."""
    no = [(b, _no_entra(v, b)) for b in bultos]
    entran = [b for b, m in no if not m]
    rnd = random.Random(7)
    base = lambda b: b.ancho * b.prof
    claves = [lambda b: -base(b) * b.alto, lambda b: -base(b), lambda b: -b.alto, lambda b: -b.peso,
              lambda b: (-b.encima, -base(b)), lambda b: (-max(b.ancho, b.prof), -b.alto)]
    mejor: Optional[Carga] = None
    mejor_orden: List[Bulto] = list(entran)
    pref_m, giro_m = 0, {}
    n = max(1, len(entran))
    vueltas = max(len(claves) * 3, min(vueltas, int(6000 / n)))
    for k in range(vueltas if entran else 0):
        if k < len(claves) * 3:
            orden, pref, giro = sorted(entran, key=claves[k // 3]), k % 3, {}
        else:               # se cambia un poco el mejor
            orden, pref, giro = list(mejor_orden), rnd.choice((pref_m, pref_m, rnd.randrange(3))), dict(giro_m)
            for _ in range(rnd.randint(1, 3)):
                i, j = rnd.randrange(n), rnd.randrange(n)
                if rnd.random() < 0.5:
                    orden[i], orden[j] = orden[j], orden[i]
                else:
                    orden.insert(j, orden.pop(i))
            if rnd.random() < 0.5:
                b = rnd.choice(orden)
                giro[id(b)] = rnd.choice(((False,), (True,), (False, True)))
        orden.sort(key=lambda b: b.primero)         # lo que baja primero se carga último
        c = _probar(v, orden, pref, giro)
        if mejor is None or _puntaje(c) <= _puntaje(mejor):
            mejor, mejor_orden, pref_m, giro_m = c, orden, pref, giro
    out = mejor or Carga(v)
    out.afuera += [(b, m) for b, m in no if m]
    out.avisos = _avisos(out)
    return out


def _avisos(c: Carga) -> List[str]:
    v, out = c.vehiculo, []
    if not c.puestos:
        return out
    if v.carga > 0 and c.peso > 0.95 * v.carga:
        out.append(f"La carga pesa {c.peso:.0f} kg y el vehículo lleva {v.carga:.0f}: queda al límite.")
    d = c.centro[1] - v.ancho / 2
    if abs(d) > CORRIDO * v.ancho:
        out.append(f"El peso queda {abs(d):.0f} mm hacia la {'derecha' if d > 0 else 'izquierda'} (mirando hacia la "
                   "cabina). Repartilo mejor si podés.")
    rodando = [i + 1 for i, p in enumerate(c.puestos) if p.z > 0 and p.bulto.con_ruedas]
    if rodando:
        out.append("Van con ruedas arriba de otro case y pueden rodar si el de abajo no tiene platos de apilado: "
                   + ", ".join(f"n.º {i}" for i in rodando) + ". Trabalos o atalos.")
    sin = sorted({p.bulto.nombre for p in c.puestos if p.bulto.peso <= 0})
    if sin:
        out.append("Sin peso cargado: " + ", ".join(sin) + ". El reparto no los tiene en cuenta.")
    return out


# ---------------------------------------------------------------------------
# Dibujo y PDF
# ---------------------------------------------------------------------------

COLORES = ("#4c78a8", "#f2a541", "#59a14f", "#b07aa1", "#76b7b2", "#e15759", "#9c755f", "#8c8c8c", "#d4b106", "#6b8fd6")


def dibujar(p: Any, r: Any, c: Carga, hasta: Optional[int] = None) -> None:
    """Dos vistas en el rectángulo `r`: desde arriba y de costado, con la cabina a la izquierda. `hasta` dibuja sólo
    los primeros cases en el orden de carga."""
    from PySide6.QtCore import QPointF, QRectF, Qt
    from PySide6.QtGui import QColor, QPen
    v = c.vehiculo
    alto_t = p.fontMetrics().height()
    sep = alto_t * 2.2
    k = min(r.width() / v.largo, (r.height() - 2 * sep) / (v.ancho + v.alto))
    x0 = r.x() + (r.width() - v.largo * k) / 2
    ya = r.y() + sep * 0.8
    yb = ya + v.ancho * k + sep
    tinta = p.pen().color()
    puestos = list(enumerate(c.puestos[:hasta], 1))

    def vista(y0: float, h: float, caja, titulo: str, orden, bloques) -> None:
        p.setPen(tinta)
        p.drawText(QPointF(x0, y0 - alto_t * 0.35), titulo)
        p.setPen(QPen(tinta, 1.5))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRect(QRectF(x0, y0, v.largo * k, h * k))
        p.setPen(QPen(tinta, 0.7))
        p.setBrush(QColor(128, 128, 128, 90))
        for q in bloques:
            p.drawRect(QRectF(*q))
        for n, u in orden:
            col = QColor(COLORES[u.bulto.indice % len(COLORES)])
            p.setBrush(col)
            p.setPen(QPen(QColor("#1d1f22"), 1))
            q = QRectF(*caja(u))
            p.drawRect(q)
            p.setPen(QColor("#ffffff") if col.lightness() < 140 else QColor("#1d1f22"))
            texto = f"{n}. {u.bulto.nombre}"
            fm = p.fontMetrics()
            if q.width() > fm.horizontalAdvance(texto) + 6 and q.height() > alto_t:
                p.drawText(q, Qt.AlignmentFlag.AlignCenter, texto)
            else:
                p.drawText(q, Qt.AlignmentFlag.AlignCenter, str(n))
    # y crece hacia la derecha mirando a la cabina: con la cabina a la izquierda del dibujo, y = 0 queda abajo
    vista(ya, v.ancho, lambda u: (x0 + u.x * k, ya + (v.ancho - u.y - u.dy) * k, u.dx * k, u.dy * k),
          "Desde arriba (cabina a la izquierda, puerta a la derecha)", sorted(puestos, key=lambda t: t[1].z + t[1].bulto.alto),
          [(x0 + q[0] * k, ya + (v.ancho - q[4]) * k, (q[3] - q[0]) * k, (q[4] - q[1]) * k) for q in v.bloques])
    vista(yb, v.alto, lambda u: (x0 + u.x * k, yb + (v.alto - u.z - u.bulto.alto) * k, u.dx * k, u.bulto.alto * k),
          "De costado, visto desde la izquierda", sorted(puestos, key=lambda t: -t[1].y),
          [(x0 + q[0] * k, yb + (v.alto - q[5]) * k, (q[3] - q[0]) * k, q[5] * k) for q in v.bloques[:1]])


def lugar(c: Carga, i: int) -> str:
    """Dónde va el puesto i, en palabras."""
    p = c.puestos[i]
    cy, tercio = p.y + p.dy / 2, c.vehiculo.ancho / 3
    lado = "a la izquierda" if cy < tercio else "a la derecha" if cy > 2 * tercio else "al medio"
    t = f"a {p.x / 1000:.2f} m de la cabina, {lado}".replace(".", ",") if p.x > 30 else f"contra la cabina, {lado}"
    if p.abajo:
        t += ", arriba de " + " y ".join(f"n.º {j + 1}" for j in p.abajo)
    return t


def exportar_pdf(ruta: str, c: Carga) -> None:
    """Una hoja A4 acostada con las vistas y, después, la lista en orden de carga."""
    from PySide6.QtCore import QMarginsF, QRectF
    from PySide6.QtGui import QFont, QPageLayout, QPageSize, QPainter, QPdfWriter
    w = QPdfWriter(ruta)
    w.setResolution(150)
    w.setTitle("Carga: " + c.vehiculo.nombre)
    w.setPageLayout(QPageLayout(QPageSize(QPageSize.PageSizeId.A4), QPageLayout.Orientation.Landscape,
                                QMarginsF(12, 12, 12, 12), QPageLayout.Unit.Millimeter))
    p = QPainter(w)
    if not p.isActive():
        raise OSError(f"no se pudo escribir {ruta}")
    try:
        W, H = w.width(), w.height()
        grande, normal = QFont(p.font()), QFont(p.font())
        grande.setPointSizeF(14)
        normal.setPointSizeF(8.5)
        p.setFont(grande)
        p.drawText(0, p.fontMetrics().ascent(), f"Carga: {c.vehiculo.nombre}")
        y = p.fontMetrics().height() * 1.1
        p.setFont(normal)
        alto = p.fontMetrics().height() * 1.25
        for t in [resumen(c)] + ["Atención: " + a for a in c.avisos]:
            r = p.boundingRect(QRectF(0, y, W, H), 0x1000, t)
            p.drawText(r, 0x1000, t)
            y = r.bottom() + alto * 0.15
        dibujar(p, QRectF(0, y + alto * 0.5, W, H - y - alto), c)
        w.newPage()
        cols = (0.0, 0.05, 0.36, 0.52, 0.60)
        y = 0.0

        def fila(textos, negrita=False) -> None:
            nonlocal y
            if y + alto > H:
                w.newPage()
                y = 0.0
            f = QFont(normal)
            f.setBold(negrita)
            p.setFont(f)
            for x, t in zip(cols, textos):
                p.drawText(int(x * W), int(y + alto * 0.8), t)
            y += alto
        fila(("N.º", "Case (en orden de carga)", "Ancho x fondo x alto", "Peso", "Lugar"), True)
        for i, u in enumerate(c.puestos):
            b = u.bulto
            fila((str(i + 1), b.nombre, f"{b.ancho:.0f} x {b.prof:.0f} x {b.alto:.0f} mm", f"{b.peso:.0f} kg",
                  lugar(c, i) + (", con su ancho a lo largo de la caja" if u.girado else "") + (" · baja primero" if b.primero else "")))
        if c.afuera:
            y += alto
            fila(("", "No entran"), True)
            for b, motivo in c.afuera:
                fila(("", b.nombre, f"{b.ancho:.0f} x {b.prof:.0f} x {b.alto:.0f} mm", f"{b.peso:.0f} kg", motivo))
    finally:
        p.end()


def resumen(c: Carga) -> str:
    n = len(c.puestos)
    t = (f"{'Entra' if n == 1 else 'Entran'} {n} de {n + len(c.afuera)} cases, {c.peso:.0f} kg, en "
         f"{c.largo / 1000:.2f} m de los {c.vehiculo.largo / 1000:.2f} de la caja.")
    return t.replace(".", ",").removesuffix(",") + "."
