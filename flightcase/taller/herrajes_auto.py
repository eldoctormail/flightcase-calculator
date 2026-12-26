"""Herrajes que ponen las reglas del taller, movidos o eliminados por el usuario.

El parámetro ``herrajes_auto`` es una lista de filas
``[herraje, dx, dy, eliminado, girado]``:

- ``herraje``: el id de un herraje automático. Manijas ``"manija:izq:0"`` (cara y número),
  cierres ``"cierre:c1:frente:0"`` (junta, cara y número), bisagras ``"bisagra:c1:trasera:0"``,
  cierres de la tapa de acceso ``"cierre_acceso:izq:0"``, ruedas ``"rueda:0"``, pies ``"pie:0"``
  y platos de apilado ``"plato:0"``.
- ``dx``, ``dy``: cuánto se corre en mm desde la posición calculada, en los ejes del panel
  (los de los calados y el DXF). Se guarda la diferencia y no la posición: si cambia la medida
  del case, la regla vuelve a ubicarlo y se le suma lo mismo.
- ``eliminado``: 1 = ese herraje no va (ni su calado, ni sus agujeros, ni en la lista).
- ``girado`` (sólo manijas): 1 = un cuarto de vuelta respecto de como la pone la regla.

Los cierres y bisagras sólo se corren a lo largo de su junta. Las filas de un herraje que el
case ya no tiene (por ejemplo, si pasó de tres cierres a dos) se guardan y no hacen nada.

modelo.py pregunta por cada herraje al ubicarlo (:meth:`Automaticos.poner`), así que calados,
marcas, lista, DXF, 3D, planos e instructivo salen de la posición final. OpenSCAD no conoce
``herrajes_auto``: lo guarda en el .scad y lo ignora.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple

NOMBRES = {"manija": "Manija", "cierre": "Cierre", "bisagra": "Bisagra", "cierre_acceso": "Cierre de la tapa de acceso",
           "rueda": "Rueda", "pie": "Pie", "plato": "Plato de apilado"}

Rect = Tuple[float, float, float, float]


@dataclass
class Cambio:
    id: str
    dx: float = 0.0
    dy: float = 0.0
    quitar: bool = False
    girar: bool = False

    @property
    def vacio(self) -> bool:
        return not self.quitar and not self.girar and abs(self.dx) < 0.005 and abs(self.dy) < 0.005

    def fila(self) -> list:
        return [self.id, _limpio(self.dx), _limpio(self.dy), 1 if self.quitar else 0] + ([1] if self.girar else [])


def _limpio(v: float) -> Any:
    v = round(float(v), 2)
    return int(v) if v.is_integer() else v


def _num(v: Any) -> float:
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else 0.0


def cambios(P: Dict[str, Any]) -> Dict[str, Cambio]:
    """Las filas de `herrajes_auto` por id (la última de cada herraje gana)."""
    out: Dict[str, Cambio] = {}
    filas = P.get("herrajes_auto") or []
    for f in filas if isinstance(filas, list) else []:
        if not isinstance(f, list) or not f or not isinstance(f[0], str) or not f[0].strip():
            continue
        f = list(f) + [0] * (5 - len(f))
        c = Cambio(f[0].strip(), _num(f[1]), _num(f[2]), bool(f[3]), bool(f[4]))
        out.pop(c.id, None)
        if not c.vacio:
            out[c.id] = c
    return out


def poner(filas: Sequence[Any], cambio: Cambio) -> List[list]:
    """`herrajes_auto` con ese cambio (reemplaza la fila de ese herraje; sin cambios, la saca)."""
    out = [list(f) for f in filas or [] if not (isinstance(f, list) and f and str(f[0]).strip() == cambio.id)]
    if not cambio.vacio:
        out.append(cambio.fila())
    return out


@dataclass
class Auto:
    """Un herraje de las reglas, ya con el cambio del usuario."""
    id: str
    tipo: str                # clave de NOMBRES
    ref: str                 # artículo del catálogo ("" = el genérico)
    panel: str
    x: float                 # centro en el panel (cierres y bisagras: sobre la línea de cierre)
    y: float
    w: float                 # medida en el panel
    h: float
    eje: str = ""            # "x" o "y": el único sentido en que se corre; "" = libre
    dx: float = 0.0
    dy: float = 0.0
    quitado: bool = False
    girado: bool = False
    detalle: str = ""        # "con freno", "fija"...
    # rectángulo de la base de ruedas en el panel: la rueda se apoya ahí y no en el panel
    base: Optional[Rect] = None
    copiable: bool = True    # se puede convertir en uno puesto a mano (girar, reemplazar, copiar)

    @property
    def movido(self) -> bool:
        return not self.quitado and (self.girado or abs(self.dx) >= 0.005 or abs(self.dy) >= 0.005)

    @property
    def tocado(self) -> bool:
        return self.quitado or self.movido

    @property
    def numero(self) -> int:
        return int(self.id.rsplit(":", 1)[1]) + 1

    @property
    def nombre(self) -> str:
        return f"{NOMBRES[self.tipo]} {self.numero}" + (f" ({self.detalle})" if self.detalle else "")

    @property
    def rect(self) -> Rect:
        return (self.x - self.w / 2, self.y - self.h / 2, self.x + self.w / 2, self.y + self.h / 2)


@dataclass
class Automaticos:
    """Registro de los herrajes de las reglas de un case."""
    cambios: Dict[str, Cambio]
    items: List[Auto] = field(default_factory=list)
    avisos: Dict[str, List[str]] = field(default_factory=dict)      # por herraje movido, los que da `avisos`

    def corrimiento(self, id_: str, eje: str = "") -> Tuple[float, float]:
        c = self.cambios.get(id_)
        if c is None:
            return 0, 0
        return (0 if eje == "y" else c.dx), (0 if eje == "x" else c.dy)

    def quitado(self, id_: str) -> bool:
        c = self.cambios.get(id_)
        return c is not None and c.quitar

    def girado(self, id_: str) -> bool:
        c = self.cambios.get(id_)
        return c is not None and c.girar and id_.startswith("manija:")

    def poner(self, id_: str, ref: str, panel: str, x: float, y: float, w: float, h: float, eje: str = "",
              **kw: Any) -> bool:
        """Anota un herraje con su centro final (el corrimiento ya sumado). False si está eliminado."""
        dx, dy = self.corrimiento(id_, eje)
        self.items.append(Auto(id_, id_.split(":", 1)[0], ref or "", panel, x, y, w, h, eje, dx, dy, self.quitado(id_),
                               self.girado(id_), **kw))
        return not self.quitado(id_)

    def desplazar(self, corr: Dict[str, Tuple[float, float]]) -> None:
        """Los paneles cuya esquina se corrió por el espesor de un vecino (materiales.ajustar)."""
        for a in self.items:
            if a.panel in corr:
                du, dv = corr[a.panel]
                a.x -= du
                a.y -= dv
                if a.base:
                    a.base = (a.base[0] - du, a.base[1] - dv, a.base[2] - du, a.base[3] - dv)

    def item(self, id_: Any) -> Optional[Auto]:
        return next((a for a in self.items if a.id == id_), None)

    def de_tipo(self, tipo: str) -> List[Auto]:
        return [a for a in self.items if a.tipo == tipo]

    def quedan(self, tipo: str) -> List[Auto]:
        return [a for a in self.items if a.tipo == tipo and not a.quitado]

    def intacto(self, tipo: str) -> bool:
        """Ninguno de ese tipo se movió ni se eliminó (valen los avisos de la regla)."""
        return not any(a.tocado for a in self.de_tipo(tipo))

    @property
    def sin_uso(self) -> List[str]:
        ids = {a.id for a in self.items}
        return [i for i in self.cambios if i not in ids]

    def paneles_tocados(self) -> List[str]:
        return sorted({a.panel for a in self.items if a.tocado})


# ---------------------------------------------------------------------------
# En las caras del case
# ---------------------------------------------------------------------------

def cara_de(caras: Sequence[Any], a: Auto):
    """(cara, panel) donde está el herraje, o (None, None)."""
    for c in caras:
        p = c.panel(a.panel)
        if p is not None:
            return c, p
    return None, None


def en_vista(cara: Any, p: Any, a: Auto, calculado: bool = False) -> Tuple[float, float]:
    """Centro en la vista de la cara; `calculado`: donde lo pone la regla."""
    x, y = (a.x - a.dx, a.y - a.dy) if calculado else (a.x, a.y)
    return cara.a_vista(*cara.panel_a_cara(p, x, y))


def cambio_para(cara: Any, p: Any, a: Auto, vx: float, vy: float) -> Cambio:
    """El cambio que deja el herraje con el centro en (vx, vy) de la vista."""
    px, py = cara.cara_a_panel(p, *cara.a_cara(vx, vy))
    dx, dy = px - (a.x - a.dx), py - (a.y - a.dy)
    return Cambio(a.id, 0.0 if a.eje == "y" else round(dx, 2), 0.0 if a.eje == "x" else round(dy, 2),
                  girar=a.girado)


def _de_enfrente(caras: Sequence[Any], a: Auto, items: Sequence[Auto]) -> Optional[Auto]:
    """El herraje del mismo tipo que las reglas pusieron simétrico en la cara opuesta."""
    from .herrajes_manuales import opuesta
    cara, p = cara_de(caras, a)
    if cara is None or a.tipo in ("rueda", "pie", "plato"):
        return None
    x, y = en_vista(cara, p, a, True)
    mejor = None
    for b in items:
        if b.tipo != a.tipo or b.id == a.id:
            continue
        cb, pb = cara_de(caras, b)
        if cb is None or cb.id != opuesta(cara.id):
            continue
        bx, by = en_vista(cb, pb, b, True)
        d = abs(cara.ancho - x - bx) + abs(y - by)
        if d < 1.0 and (mejor is None or d < mejor[0]):
            mejor = (d, b)
    return mejor[1] if mejor else None


def igualar_enfrente(caras: Sequence[Any], a: Auto, items: Sequence[Auto]) -> Optional[Cambio]:
    """El mismo cambio, espejado, para el herraje de la cara de enfrente (None si no tiene par)."""
    b = _de_enfrente(caras, a, items)
    if b is None:
        return None
    if a.quitado:
        return Cambio(b.id, quitar=True)
    cara, p = cara_de(caras, a)
    cb, pb = cara_de(caras, b)
    x, y = en_vista(cara, p, a)
    c = cambio_para(cb, pb, b, cara.ancho - x, y)
    c.girar = a.girado
    return c


# ---------------------------------------------------------------------------
# Avisos
# ---------------------------------------------------------------------------

def avisos(auto: Automaticos, caras: Sequence[Any]) -> List[str]:
    """Controles de los herrajes movidos: que entren en su panel y no pisen el aluminio ni a otro
    herraje de las reglas. Quedan también en `auto.avisos`. (Los calados fuera de la placa los avisa además control.py.)"""
    from .herrajes_manuales import _dentro, _solapa, entra
    out: List[str] = []
    lugar: Dict[str, Tuple[Any, Any]] = {a.id: cara_de(caras, a) for a in auto.items}
    huella = {a.id: _rect_cara(*lugar[a.id], a) for a in auto.items if lugar[a.id][0] is not None and not a.quitado}

    def nombre(a: Auto) -> str:
        return f"{a.nombre}, {lugar[a.id][0].nombre.lower()}"

    def avisar(texto: str, *quienes: Auto) -> None:
        out.append(texto)
        for q in quienes:
            auto.avisos.setdefault(q.id, []).append(texto)
    vistos = set()
    for a in auto.items:
        if not a.movido or a.id not in huella:
            continue
        cara, p = lugar[a.id]
        if a.tipo in ("cierre", "bisagra", "cierre_acceso"):
            if not _en_junta(cara, p, a):
                avisar(f"{nombre(a)} (movido): se sale del panel o cae sobre una esquina u otra junta. Correlo "
                       "hacia el centro.", a)
        elif not (_dentro(a.rect, a.base) if a.base else entra(p, a.rect)):
            avisar(f"{nombre(a)} (movido): se sale {'de la base de ruedas' if a.base else 'del panel'}. Correlo "
                   "hacia adentro.", a)
        elif not a.base and cara.pisa_aluminio(huella[a.id]):
            avisar(f"{nombre(a)} (movido): pisa el aluminio (ángulo, perfil de cierre o esquinero). Correlo "
                   "hacia el centro del panel.", a)
        for b in auto.items:
            par = frozenset((a.id, b.id))
            if b.id == a.id or b.id not in huella or par in vistos or lugar[b.id][0] is not cara:
                continue
            if _solapa(huella[a.id], huella[b.id]):
                vistos.add(par)
                avisar(f"{nombre(a)} (movido): se pisa con {b.nombre.lower()}.", a, b)
    return out


def _rect_cara(cara: Any, p: Any, a: Auto) -> Rect:
    r = a.rect
    q0, q1 = cara.panel_a_cara(p, r[0], r[1]), cara.panel_a_cara(p, r[2], r[3])
    return (min(q0[0], q1[0]), min(q0[1], q1[1]), max(q0[0], q1[0]), max(q0[1], q1[1]))


def _en_junta(cara: Any, p: Any, a: Auto) -> bool:
    """Las dos puntas del cierre caen en paneles a los dos lados de la junta, lejos de los esquineros."""
    fu, fv = cara.panel_a_cara(p, a.x, a.y)
    largo = (a.w if a.eje == "x" else a.h) / 2
    j = next((j for j in cara.juntas if j["horizontal"] == (a.eje == "x")
              and abs((fv - j["fv"]) if j["horizontal"] else (fu - j["fu"])) < 1.0), None)
    if j is None:       # formas especiales: cada panel es su cara y la junta corre por su canto
        x, L = (a.x, p.ancho) if a.eje == "x" else (a.y, p.alto)
        return not p.id == cara.id or (largo <= x <= L - largo)
    for s in (-1, 1):
        lado = []
        for borde in j["banda"]:
            q = (fu + s * largo, borde + (1 if borde == j["banda"][1] else -1)) if a.eje == "x" else \
                (borde + (1 if borde == j["banda"][1] else -1), fv + s * largo)
            lado.append(cara.panel_en(*q))
        if None in lado or (a.eje == "x" and lado[0 if lado[0].grupo == "cuerpo" else 1].id != a.panel):
            return False
    return True
