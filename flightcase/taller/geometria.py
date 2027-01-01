"""Modelo 3D de un case del taller, para la vista 3D de la app y las láminas del instructivo.

Los paneles se ubican exactamente como en flightcase.scad (colocar/paredes/ubicar), con
sus calados dibujados sobre la cara exterior. El aluminio (aros de cierre y ángulos),
los esquineros, cierres, manijas, la base de ruedas, las ruedas y las bandejas se
muestran simplificados (cajas), para dar idea del conjunto; las medidas de corte salen
siempre del modelo, no de esta vista.

Igual que el modelo de OpenSCAD, admite los parámetros de las láminas del instructivo:
`paso` (muestra hasta ese paso y resalta lo que se agrega), `explotar`, `abrir_tapa`,
`resaltar_que`, `resaltar_cubierta` y `vista_parte`.
"""

from __future__ import annotations

import math

from dataclasses import dataclass, field, replace
from typing import Callable, Dict, Iterable, Iterator, List, Optional, Sequence, Tuple

from . import calado_partido
from .catalogo import ACABADOS
from .malla import ComponentLayer, PolygonFace3D, Point3D, Segment3D, WireframeMesh3D
from .modelo import ResultadoTaller

Vec = Tuple[float, float, float]

# Pasos del instructivo (los mismos números que flightcase.scad)
P_AROS, P_CUERPO, P_TAPA, P_ARISTAS, P_ESQ, P_CIERRES, P_MANIJAS, P_RUEDAS = 2, 3, 4, 5, 6, 7, 8, 9

# Colores de cada grupo (los de flightcase.scad), para las láminas y el STEP
COLORES: Dict[str, str] = {
    "base": "#deb887",        # BurlyWood: color_placa por defecto de flightcase.scad
    "lid": "#deb887",         # color_tapa vacío = igual que la placa
    "profile": "#b0c4de",     # LightSteelBlue: aro macho
    "profile_h": "#708090",   # SlateGray: aro hembra
    "aluminio": "#c0c0c0",    # Silver: ángulos de arista
    "herraje": "#696969",     # DimGray: esquineros, manijas
    "cierre": "#dcdcdc",      # Gainsboro: cierres y bisagras
    "zinc": "#d3d7dc",        # herrajes con acabado zincado
    "negro": "#4a4a4c",       # herrajes con acabado negro
    "rueda": "#222222",
    "rueda_placa": "#444444",
    "rueda_horq": "#777777",
    "freno": "#ff0000",
    "rueda_freno": "#222222",
    "base_ruedas": "#5a3d22",
    "plato": "#3a3a3a",
    "wall": "#deb887",        # bandejas (color de la placa)
    "equipo": "#3d4b5c",      # equipos dentro del case
    "rack_frente": "#2f2f2f",
    "espuma": "#3a3a3a",      # espuma gris oscura
    "forro_alfombra": "#2c2c34",  # forro interior de alfombra
    "forro_espuma": "#474747",    # forro interior de espuma
    "cajon": "#c9a26b",
    "resalte": "#ffa500",     # Orange: lo que se agrega en el paso
    "rotulo": "#ffffff",
    "remache": "#b4b4b4",
}

_GRUPO_COLOR = {"cuerpo": "base", "tapa": "lid", "tapa2": "lid"}
_GRUPO_CAPA = {"cuerpo": ComponentLayer.OUTER_BASE_WALLS, "tapa": ComponentLayer.LID_WALLS,
               "tapa2": ComponentLayer.LID_WALLS}


@dataclass
class Opciones3D:
    paso: int = 99
    explotar: float = 0.0
    abrir_tapa: float = 0.0
    resaltar_que: str = ""          # "perfiles", "aro", "junta" o "bandeja"
    resaltar_cubierta: bool = False
    vista_parte: str = ""           # "fija" o "cubierta"
    cubierta_abierta: float = 0.0
    etiquetas: Dict[str, str] = field(default_factory=dict)   # id de panel -> "P3"
    interior: bool = True           # equipos, espuma, cajones y rack (sólo con paso = 99)
    resaltar_interior: str = ""     # tipos del interior en naranja, separados por coma ("espuma,equipo")
    resaltar_manuales: bool = False  # herrajes puestos a mano en naranja

    @classmethod
    def desde_defs(cls, defs: dict) -> "Opciones3D":
        """Toma los mismos parámetros que instructivo.py le pasa a OpenSCAD."""
        et = defs.get("etiquetas", {})
        if isinstance(et, str):    # '[["piso","P1"],...]'
            import json
            et = {a: b for a, b in json.loads(et)}
        return cls(paso=int(defs.get("paso", 99)), explotar=float(defs.get("explotar", 0)),
                   abrir_tapa=float(defs.get("abrir_tapa", 0)), resaltar_que=str(defs.get("resaltar_que", "")),
                   resaltar_cubierta=bool(defs.get("resaltar_cubierta", False)),
                   vista_parte=str(defs.get("vista_parte", "")),
                   cubierta_abierta=float(defs.get("cubierta_abierta", 0)), etiquetas=dict(et),
                   resaltar_interior=str(defs.get("resaltar_interior", "")),
                   resaltar_manuales=bool(defs.get("resaltar_manuales", False)))


@dataclass
class Rotulo:
    """Etiqueta de un panel para dibujar sobre la lámina."""
    texto: str
    centro: Point3D
    normal: Vec          # hacia donde mira la cara del panel
    tam: float = 30.0    # alto de letra en mm (como rotulo() de flightcase.scad)
    der: Vec = (1.0, 0.0, 0.0)     # dirección de lectura sobre la cara (mundo)
    arriba: Vec = (0.0, 0.0, 1.0)  # hacia arriba del texto (mundo)


def _ejes_rotulo(normal: Vec) -> Tuple[Vec, Vec]:
    """(der, arriba) para que el rótulo se lea derecho mirando la cara desde `normal`:
    arriba es la vertical del mundo proyectada en la cara (o el fondo, si la cara es horizontal)."""
    for ref in ((0.0, 0.0, 1.0), (0.0, 1.0, 0.0)):
        d = sum(a * b for a, b in zip(ref, normal))
        up = tuple(r - d * nn for r, nn in zip(ref, normal))
        l = math.sqrt(sum(c * c for c in up))
        if l > 0.3:
            up = tuple(c / l for c in up)
            der = (up[1] * normal[2] - up[2] * normal[1], up[2] * normal[0] - up[0] * normal[2],
                   up[0] * normal[1] - up[1] * normal[0])
            return der, up  # type: ignore[return-value]
    return (1.0, 0.0, 0.0), (0.0, 1.0, 0.0)


@dataclass
class Solido3D:
    """Un cuerpo cerrado de la malla: las caras faces[desde:hasta] (para exportar a STEP).
    `agujeros` son los calados pasantes de un panel, sobre una de sus caras."""
    nombre: str
    color: str
    desde: int
    hasta: int
    agujeros: List[List[Point3D]] = field(default_factory=list)
    pieza: str = ""          # id de la pieza (piezas.py), si se puede elegir con un clic
    color_hex: str = ""      # color que pidió el usuario para esa pieza ("#rrggbb")


@dataclass
class Malla3D(WireframeMesh3D):
    rotulos: List[Rotulo] = field(default_factory=list)
    # calados pasantes: (nombre del panel, contorno en el mundo sobre la cara exterior)
    calados: List[Tuple[str, List[Point3D]]] = field(default_factory=list)
    solidos: List[Solido3D] = field(default_factory=list)
    interior_desde: int = -1     # índice en `solidos` donde empieza el interior (-1: no hay)
    modelos: List["ModeloPuesto"] = field(default_factory=list)   # herrajes con modelo STEP


@dataclass
class ModeloPuesto:
    """Un modelo STEP de herraje puesto en el case (para copiarlo entero al STEP del case).
    `matriz` (4x4) lleva las coordenadas del modelo en mm a las del case armado."""
    nombre: str
    ruta: str
    matriz: object
    color: str = "herraje"
    colores: bool = False    # con los colores del archivo; `color` queda para lo que no tenga


def _sum(*vs: Sequence[float]) -> Vec:
    return tuple(sum(c) for c in zip(*vs))  # type: ignore[return-value]


def _mul(v: Sequence[float], k: float) -> Vec:
    return (v[0] * k, v[1] * k, v[2] * k)


def _ubicador(geo: dict, ext_alto: float) -> Callable[[Vec], Vec]:
    """Transformación de ubicar(): el case acostado u orientado al frente."""
    if geo["horizontal"]:
        return lambda p: (ext_alto - p[2], p[1], p[0])
    if geo["frontal"]:
        return lambda p: (p[0], ext_alto - p[2], p[1])
    return lambda p: p


def _girar(geo: dict) -> Callable[[Vec], Vec]:
    """La misma transformación sin traslación, para las normales."""
    if geo["horizontal"]:
        return lambda n: (-n[2], n[1], n[0])
    if geo["frontal"]:
        return lambda n: (n[0], -n[2], n[1])
    return lambda n: n


class _Constructor:
    def __init__(self, ubicar: Callable[[Vec], Vec], girar: Callable[[Vec], Vec], op: Opciones3D) -> None:
        self.ubicar, self._girar0, self.op = ubicar, girar, op
        # giro rígido (centro, eje unitario, ángulo) en coordenadas locales antes de ubicar():
        # las puertas de un rack abren girando sobre sus bisagras
        self.giro: Optional[Tuple[Vec, Vec, float]] = None
        self.caras: List[PolygonFace3D] = []
        self.segmentos: List[Segment3D] = []
        self.rotulos: List[Rotulo] = []
        self.calados: List[Tuple[str, List[Point3D]]] = []
        self.solidos: List[Solido3D] = []
        self.modelos: List[ModeloPuesto] = []

    def rigida(self) -> "object":
        """Matriz 4x4 de las coordenadas locales del case a las del mundo (ubicar() y el giro de
        la tapa, que son movimientos rígidos)."""
        import numpy as np
        o = self._p((0.0, 0.0, 0.0), False)
        M = np.eye(4)
        M[:3, 3] = (o.x, o.y, o.z)
        for i, e in enumerate(((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))):
            q = self._p(e, False)
            M[:3, i] = (q.x - o.x, q.y - o.y, q.z - o.z)
        return M

    def modelo(self, mod, orient, local, color: str, capa: int, etiqueta: str, parte: str = "",
               colores: bool = False) -> None:
        """Dibuja un modelo STEP: `orient` lo pone derecho sobre la cara y `local` (4x4) lo
        lleva a las coordenadas locales del case. `parte` ("cuerpo" o "tapa") dibuja sólo esa mitad
        de un cierre de dos mitades: con el case abierto cada una queda en su lugar. Con `colores` cada
        cara va con el que trae el archivo (salvo que la pieza esté resaltada)."""
        import numpy as np
        M = self.rigida() @ local @ orient
        m = mod.malla
        V = m.vertices @ M[:3, :3].T + M[:3, 3]
        espejo = float(np.linalg.det(M[:3, :3])) < 0
        pts = [Point3D(float(x), float(y), float(z)) for x, y, z in V]
        T, aristas = m.triangulos, m.aristas
        colores = colores and color != "resalte" and m.colores is not None and bool((m.colores >= 0).any())
        cols = m.colores if colores else np.full(len(T), -1)
        if parte:
            from . import modelos3d
            tapa = modelos3d.mitad_de_tapa(m, orient)
            if tapa is None:            # no se sabe partirlo: va entero con el cuerpo
                if parte == "tapa":
                    return
                parte = ""
            else:
                va = tapa if parte == "tapa" else ~tapa
                cols = cols[va[T[:, 0]]]
                T = T[va[T[:, 0]]]
                redondo = lambda q: tuple(np.round(q, 2).tolist())
                de_tapa = {redondo(q) for q in m.vertices[tapa]}
                aristas = [a for a in aristas if (redondo(a[0]) in de_tapa and redondo(a[-1]) in de_tapa) == (parte == "tapa")]
        T = T[:, ::-1] if espejo else T
        a, b, c = V[T[:, 0]], V[T[:, 1]], V[T[:, 2]]
        nn = np.cross(b - a, c - a)
        largo = np.linalg.norm(nn, axis=1)
        desde = len(self.caras)
        hexa = {c_: f"#{c_:06x}" if c_ >= 0 else "" for c_ in set(cols.tolist())}
        for (i, j, k_), n_, l, c_ in zip(T.tolist(), nn.tolist(), largo.tolist(), cols.tolist()):
            if l <= 1e-12:
                continue
            self.caras.append(PolygonFace3D(vertices=(pts[i], pts[j], pts[k_]), normal=(n_[0] / l, n_[1] / l, n_[2] / l),
                                            color_group=color, label=etiqueta, layer_order=capa, contorno=False,
                                            color=hexa[c_]))
        for ar in aristas:
            q = ar @ M[:3, :3].T + M[:3, 3]
            for p0, p1 in zip(q[:-1].tolist(), q[1:].tolist()):
                self.segmentos.append(Segment3D(Point3D(*p0), Point3D(*p1), "arista", color, etiqueta))
        if espejo or parte:     # un espejo o una mitad no se pueden ubicar en un STEP: van como superficies
            # un cuerpo de superficies lleva un color solo: el que ocupa más lugar
            con = cols >= 0
            vals, donde = np.unique(cols[con], return_inverse=True)
            hex_ = hexa[int(vals[np.argmax(np.bincount(donde, weights=largo[con]))])] if len(vals) else ""
            self.solidos.append(Solido3D(etiqueta, color, desde, len(self.caras), color_hex=hex_))
        else:
            self.modelos.append(ModeloPuesto(etiqueta, mod.ruta, M, color, colores))

    def cerrar(self, desde: int, color: str, etiqueta: str) -> None:
        """Las caras agregadas desde `desde` forman un cuerpo cerrado."""
        if len(self.caras) > desde:
            self.solidos.append(Solido3D(etiqueta, color, desde, len(self.caras)))

    def aqui(self) -> Tuple[int, int, int]:
        """Hasta dónde va el dibujo, para marcar() después lo que se agregue."""
        return len(self.caras), len(self.solidos), len(self.segmentos)

    def marcar(self, desde: Tuple[int, int, int], pieza: str, color: str = "",
               grupos: Optional[Sequence[str]] = None) -> None:
        """Las caras, sólidos y líneas agregados desde ahí son de esa pieza (para elegirla con un clic),
        salvo los que ya son de otra. `color` ("#rrggbb") pinta las de esos grupos de color (no los remaches)."""
        for i in range(desde[0], len(self.caras)):
            f = self.caras[i]
            pinta = bool(color) and (grupos is None or f.color_group in grupos)
            self.caras[i] = replace(f, pieza=f.pieza or pieza, color=color if pinta else f.color)
        for i in range(desde[2], len(self.segmentos)):
            if not self.segmentos[i].pieza:
                self.segmentos[i] = replace(self.segmentos[i], pieza=pieza)
        for so in self.solidos[desde[1]:]:
            so.pieza = so.pieza or pieza
            if color and (grupos is None or so.color in grupos):
                so.color_hex = color

    def por_pieza(self, objetos: Iterable, id_de: Callable[[object], str]) -> Iterator:
        """Recorre calados o marcas y deja lo que se dibuja con cada uno marcado con el id de su herraje."""
        for x in objetos:
            desde = self.aqui()
            yield x
            pieza = id_de(x)
            if pieza:
                self.marcar(desde, pieza)

    def visible(self, paso: int) -> bool:
        return self.op.paso >= paso

    def color(self, paso: int, color: str) -> str:
        """cc(): resalta lo que se agrega en el paso (salvo en láminas con otro resaltado)."""
        op = self.op
        if op.paso < 99 and op.paso == paso and not op.resaltar_cubierta and not op.resaltar_que:
            return "resalte"
        return color

    def color_perfil(self, paso: int, color: str) -> str:
        """_col_perf(): en las láminas de perfiles o de aro, los aros van resaltados."""
        return "resalte" if self.op.resaltar_que in ("perfiles", "aro") else self.color(paso, color)

    def bloque(self, x0: float, x1: float, y0: float, y1: float, z0: float, z1: float, color: str,
               capa: int, etiqueta: str = "") -> None:
        """Caja alineada a los ejes locales del case."""
        if x1 - x0 > 0.01 and y1 - y0 > 0.01 and z1 - z0 > 0.01:
            self.caja((x0, y0, z0), (1, 0, 0), (0, 1, 0), (0, 0, 1), x1 - x0, y1 - y0, z1 - z0, color, capa, etiqueta)

    def _rot(self, v: Vec, trasladar: bool) -> Vec:
        if self.giro is None:
            return v
        c, e, a = self.giro
        p = _sum(v, _mul(c, -1)) if trasladar else v
        ca, sa = math.cos(a), math.sin(a)
        d = sum(p[i] * e[i] for i in range(3))
        cr = (e[1] * p[2] - e[2] * p[1], e[2] * p[0] - e[0] * p[2], e[0] * p[1] - e[1] * p[0])
        r = tuple(p[i] * ca + cr[i] * sa + e[i] * d * (1 - ca) for i in range(3))   # Rodrigues
        return _sum(r, c) if trasladar else r  # type: ignore[return-value]

    def girar(self, n: Vec) -> Vec:
        return self._girar0(self._rot(n, False))

    def _p(self, v: Vec, mundo: bool) -> Point3D:
        x, y, z = v if mundo else self.ubicar(self._rot(v, True))
        return Point3D(x, y, z)

    def prisma(self, o: Vec, u: Vec, v: Vec, n: Vec, contorno: Sequence[Tuple[float, float]], c: float,
               color: str, capa: int, etiqueta: str = "") -> None:
        """Panel con contorno (convexo) en el plano o + a·u + b·v, de espesor c hacia n."""
        P = lambda a, b, h: self._p(_sum(o, _mul(u, a), _mul(v, b), _mul(n, h)), False)
        desde = len(self.caras)
        abajo = [P(a, b, 0) for a, b in contorno]
        arriba = [P(a, b, c) for a, b in contorno]
        self.caras.append(PolygonFace3D(vertices=tuple(reversed(abajo)), normal=self.girar(_mul(n, -1)),
                                        color_group=color, label=etiqueta, layer_order=capa))
        self.caras.append(PolygonFace3D(vertices=tuple(arriba), normal=self.girar(n), color_group=color,
                                        label=etiqueta, layer_order=capa))
        m = len(contorno)
        ca_, cb_ = sum(a for a, _ in contorno) / m, sum(b for _, b in contorno) / m
        for i in range(m):
            j = (i + 1) % m
            (a0, b0), (a1, b1) = contorno[i], contorno[j]
            lado = _sum(_mul(u, a1 - a0), _mul(v, b1 - b0))
            nrm = (lado[1] * n[2] - lado[2] * n[1], lado[2] * n[0] - lado[0] * n[2], lado[0] * n[1] - lado[1] * n[0])
            l = math.sqrt(sum(x * x for x in nrm)) or 1.0
            medio = _sum(_mul(u, (a0 + a1) / 2 - ca_), _mul(v, (b0 + b1) / 2 - cb_))
            if sum(medio[q] * nrm[q] for q in range(3)) < 0:
                nrm = _mul(nrm, -1)
            self.caras.append(PolygonFace3D(vertices=(abajo[i], abajo[j], arriba[j], arriba[i]),
                                            normal=self.girar(_mul(nrm, 1 / l)), color_group=color, label=etiqueta,
                                            is_endgrain=color in ("base", "lid"), layer_order=capa))
        self.cerrar(desde, color, etiqueta)

    def caja(self, o: Vec, u: Vec, v: Vec, n: Vec, a: float, b: float, c: float, color: str,
             capa: int, etiqueta: str = "", mundo: bool = False) -> None:
        """Prisma o + [0,a]·u + [0,b]·v + [0,c]·n (u, v, n unitarios y perpendiculares)."""
        def P(i: float, j: float, k: float) -> Point3D:
            return self._p(_sum(o, _mul(u, i), _mul(v, j), _mul(n, k)), mundo)

        def N(vec: Vec) -> Vec:
            return vec if mundo else self.girar(vec)

        menos = lambda w: _mul(w, -1)
        desde = len(self.caras)
        caras = [
            ((P(0, 0, 0), P(a, 0, 0), P(a, b, 0), P(0, b, 0)), N(menos(n)), False),
            ((P(0, 0, c), P(0, b, c), P(a, b, c), P(a, 0, c)), N(n), False),
            ((P(0, 0, 0), P(0, 0, c), P(a, 0, c), P(a, 0, 0)), N(menos(v)), True),
            ((P(0, b, 0), P(a, b, 0), P(a, b, c), P(0, b, c)), N(v), True),
            ((P(0, 0, 0), P(0, b, 0), P(0, b, c), P(0, 0, c)), N(menos(u)), True),
            ((P(a, 0, 0), P(a, 0, c), P(a, b, c), P(a, b, 0)), N(u), True),
        ]
        for verts, normal, canto in caras:
            self.caras.append(PolygonFace3D(vertices=verts, normal=normal, color_group=color, label=etiqueta,
                                            is_endgrain=canto and color in ("base", "lid"), layer_order=capa))
        self.cerrar(desde, color, etiqueta)

    def hexaedro(self, v8: Sequence[Vec], color: str, capa: int, etiqueta: str = "") -> None:
        """Hexaedro convexo: v8 = 4 vértices de abajo y 4 de arriba, en el mismo orden (coords locales)."""
        P = [self._p(q, False) for q in v8]
        cen = _mul(_sum(*v8), 1 / 8)
        desde = len(self.caras)
        for idx in ((0, 1, 2, 3), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)):
            a, b, c = (v8[i] for i in idx[:3])
            e1, e2 = _sum(b, _mul(a, -1)), _sum(c, _mul(a, -1))
            nrm = (e1[1] * e2[2] - e1[2] * e2[1], e1[2] * e2[0] - e1[0] * e2[2], e1[0] * e2[1] - e1[1] * e2[0])
            l = math.sqrt(sum(x * x for x in nrm))
            if l < 1e-9:
                continue
            nrm = _mul(nrm, 1 / l)
            fc = _mul(_sum(*(v8[i] for i in idx)), 0.25)
            if sum((fc[i] - cen[i]) * nrm[i] for i in range(3)) < 0:
                nrm = _mul(nrm, -1)
            self.caras.append(PolygonFace3D(vertices=tuple(P[i] for i in idx), normal=self.girar(nrm),
                                            color_group=color, label=etiqueta, layer_order=capa))
        self.cerrar(desde, color, etiqueta)

    def esfera(self, centro: Vec, r: float, color: str, capa: int, etiqueta: str = "",
               lados: int = 16, pisos: int = 8) -> None:
        """Esfera en coordenadas locales (como sphere() con $fn bajo)."""
        def pt(i: int, j: int) -> Vec:
            th, ph = 2 * math.pi * i / lados, math.pi * j / pisos
            return (math.sin(ph) * math.cos(th), math.sin(ph) * math.sin(th), math.cos(ph))
        desde = len(self.caras)
        for j in range(pisos):
            for i in range(lados):
                dirs = [pt(i, j), pt(i + 1, j), pt(i + 1, j + 1), pt(i, j + 1)]
                verts = [self._p(_sum(centro, _mul(d, r)), False) for d in dirs]
                if j == 0:
                    verts = [verts[0], verts[2], verts[3]]
                elif j == pisos - 1:
                    verts = verts[:3]
                nrm = _mul(_sum(*dirs), 0.25)
                l = math.sqrt(sum(x * x for x in nrm)) or 1.0
                self.caras.append(PolygonFace3D(vertices=tuple(verts), normal=self.girar(_mul(nrm, 1 / l)),
                                                color_group=color, label=etiqueta, layer_order=capa))
        self.cerrar(desde, color, etiqueta)

    def cilindro(self, centro: Vec, eje: Vec, a: Vec, b: Vec, r: float, largo: float, color: str,
                 capa: int, etiqueta: str = "", lados: int = 20) -> None:
        """Cilindro de radio r centrado en `centro`, con el eje (unitario) perpendicular a a y b."""
        ang = [2 * math.pi * i / lados for i in range(lados)]
        rad = [_sum(_mul(a, math.cos(t)), _mul(b, math.sin(t))) for t in ang]
        abajo = [_sum(centro, _mul(eje, -largo / 2), _mul(d, r)) for d in rad]
        arriba = [_sum(centro, _mul(eje, largo / 2), _mul(d, r)) for d in rad]
        P = lambda q: self._p(q, False)
        desde = len(self.caras)
        self.caras.append(PolygonFace3D(vertices=tuple(P(q) for q in reversed(abajo)), normal=self.girar(_mul(eje, -1)),
                                        color_group=color, label=etiqueta, layer_order=capa))
        self.caras.append(PolygonFace3D(vertices=tuple(P(q) for q in arriba), normal=self.girar(eje),
                                        color_group=color, label=etiqueta, layer_order=capa))
        for i in range(lados):
            j = (i + 1) % lados
            normal = self.girar(_mul(_sum(rad[i], rad[j]), 0.5))
            self.caras.append(PolygonFace3D(vertices=(P(abajo[i]), P(abajo[j]), P(arriba[j]), P(arriba[i])),
                                            normal=normal, color_group=color, label=etiqueta, layer_order=capa))
        self.cerrar(desde, color, etiqueta)

    def contorno(self, puntos: Iterable[Vec], color: str, etiqueta: str = "", pieza: str = "") -> None:
        pts = [self._p(p, False) for p in puntos]
        for i in range(len(pts)):
            self.segmentos.append(Segment3D(pts[i], pts[(i + 1) % len(pts)], "solid", color, etiqueta, pieza=pieza))


def malla_3d(res: ResultadoTaller, op: Optional[Opciones3D] = None) -> Malla3D:
    """Malla para Schema3DCanvas (y para las láminas) a partir del resultado del taller."""
    op = op or Opciones3D()
    geo = res.valores["geo"]
    if geo.get("forma"):     # rack inclinado, funda de rack, baúl plegable
        from .geometria_formas import malla_formas
        return malla_formas(res, op)
    v = res.valores
    X, Y, Z = v["ext_ancho"], v["ext_prof"], v["ext_alto"]
    k = _Constructor(_ubicador(geo, Z), _girar(geo), op)
    t = geo["espesor"]
    ex = op.explotar
    lift = op.abrir_tapa + (ex * 2.2 if ex > 0 else 0)
    # puertas de rack: no se levantan, abren girando sobre la línea de las bisagras
    puertas = geo.get("puertas")
    giros: Dict[str, Tuple[Vec, Vec, float]] = {}
    if puertas:
        lift = ex * 2.2 if ex > 0 else 0.0
        if op.abrir_tapa > 0:
            izq = puertas["lado"] == "izq"
            xe = -geo["cierre_saliente"] if izq else X + geo["cierre_saliente"]
            sy = -1.0 if izq else 1.0
            ang = math.radians(100)
            giros["tapa"] = ((xe, 0.0, geo["z_cierre"] + lift), (0.0, sy, 0.0), ang)
            if geo["dos_tapas"]:
                giros["tapa2"] = ((xe, 0.0, geo["z_cierre2"] - lift), (0.0, -sy, 0.0), ang)
    desplaz = {"cuerpo": 0.0, "tapa": lift, "tapa2": -lift}
    paneles = {p.id: p for p in res.paneles}
    calados: Dict[str, list] = {}
    for c in res.calados:
        calados.setdefault(c.panel, []).append(c)
    marcas: Dict[str, list] = {}
    for m in res.marcas:
        marcas.setdefault(m.panel, []).append(m)
    hib = geo["hibrido"]
    s = geo["cierre_saliente"]
    abierto = op.abrir_tapa > 0 or ex > 0 or op.cubierta_abierta > 0
    manuales = v.get("manuales")
    man_panel: Dict[str, list] = {}
    en_mitades: Dict[str, list] = {}
    man_ids = set()
    datos_man: Dict[int, dict] = {}        # medidas del artículo de cada calado o marca puesto a mano
    con_modelo: set = set()
    if manuales is not None:
        for c in manuales.colocados:
            if c.panel:
                man_panel.setdefault(c.panel, []).append(c)
            if abierto and c.modelo:            # cierre de dos mitades: cada una en su panel
                for q in c.calados:
                    if q.borde:
                        en_mitades.setdefault(q.panel, []).append((c, q))
        man_ids = {id(x) for x in manuales.calados + manuales.marcas}
        datos_man = {id(x): c.datos for c in manuales.colocados for x in c.calados + c.marcas}
        # lo que dibuja el modelo STEP de un herraje no se dibuja además simplificado
        con_modelo = {id(x) for c in manuales.colocados if c.modelo and c.panel for x in c.calados + c.marcas}
    res_man = op.resaltar_manuales
    # el herraje de cada calado y marca: el id de los de las reglas o "mano:<fila>" de los puestos a mano
    id_man = {id(x): f"mano:{c.indice}" for c in (manuales.colocados if manuales is not None else [])
              for x in c.calados + c.marcas}
    id_de = lambda x: id_man.get(id(x)) or x.auto

    def col_m(obj, paso: int, color: str) -> str:
        return "resalte" if (res_man and id(obj) in man_ids) else k.color(paso, color)

    def tono_de(obj, uso: str) -> str:      # el acabado de su artículo, si está puesto a mano
        if id(obj) in datos_man:
            return tono(datos_man[id(obj)], "cierre" if uso == "cierre" else "herraje")
        return _tono(geo, uso)

    colores_pz = geo.get("colores_paneles") or {}
    cub_ids = {"cuerpo_trasera", "acceso_izq", "acceso_der"} if geo["cubierta"] else set()
    ver_fija, ver_cub = op.vista_parte != "cubierta", op.vista_parte != "fija"
    cl = op.cubierta_abierta

    # Paneles, con sus calados, manijas y cierres sobre la cara exterior (colocar/herrajes_panel)
    for col in geo["colocaciones"]:
        p = paneles[col["id"]]
        grupo = col["grupo"]
        k.giro = giros.get(grupo)
        paso_p = P_CUERPO if grupo == "cuerpo" else P_TAPA
        if not k.visible(paso_p):
            continue
        cub = col["id"] in cub_ids
        if (cub and not ver_cub) or (grupo == "cuerpo" and not cub and col["id"] != "piso" and not ver_fija):
            continue
        u, vv, n = col["u"], col["v"], col["n"]
        o = _sum(col["o"], (0, 0, desplaz.get(grupo, 0.0)), _mul(n, -ex), (0, cl if cub else 0, 0))
        color = "resalte" if (cub and op.resaltar_cubierta) else k.color(paso_p, _GRUPO_COLOR.get(grupo, "base"))
        tp = col.get("esp", t)
        desde = k.aqui()
        k.caja(o, u, vv, n, p.ancho, p.alto, tp, color, _GRUPO_CAPA.get(grupo, 30), p.nombre)
        _abrir_cantos(k, o, u, vv, [c for c in calados.get(p.id, []) if c.borde])
        k.marcar(desde, p.id, colores_pz.get(p.id, "") if color != "resalte" else "")
        sol_panel = k.solidos[-1]
        fuera = _mul(n, -1)
        # del panel a la cara de afuera del perfil de cierre (en algunos sistemas la placa va más adentro)
        s_p = s + max(0.0, sum((col["o"][i] - (X, Y, 0.0)[i] * (n[i] < 0)) * n[i] for i in (0, 1)))
        if col["id"] in op.etiquetas:
            man = [c for c in calados.get(p.id, []) if c.tipo == "manija"]
            ly = (man[0].cy - man[0].alto / 2) / 2 if man else p.alto / 2
            centro = _sum(o, _mul(u, p.ancho / 2), _mul(vv, ly), _mul(fuera, 0.5))
            tam = max(min(min(p.ancho, p.alto) * 0.3, 60), 12)
            nf = k.girar(fuera)
            k.rotulos.append(Rotulo(op.etiquetas[col["id"]], k._p(centro, False), nf, tam, *_ejes_rotulo(nf)))
            adentro = _sum(o, _mul(u, p.ancho / 2), _mul(vv, ly), _mul(n, tp + 0.5))   # también del lado de adentro
            ni = k.girar(n)
            k.rotulos.append(Rotulo(op.etiquetas[col["id"]], k._p(adentro, False), ni, tam, *_ejes_rotulo(ni)))
        for c in k.por_pieza(calados.get(p.id, []), id_de):
            if c.tipo == "rebaje":
                continue
            x0, x1, y0, y1 = c.cx - c.ancho / 2, c.cx + c.ancho / 2, c.cy - c.alto / 2, c.cy + c.alto / 2
            cara = _mul(fuera, 0.2)
            k.contorno([_sum(o, cara, _mul(u, a), _mul(vv, b)) for a, b in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))],
                       "profile", f"{p.nombre}: {c.tipo}", p.id)
            k.calados.append((p.nombre, [k._p(_sum(o, _mul(u, a), _mul(vv, b)), False)
                                         for a, b in _contorno_calado(c)]))
            sol_panel.agujeros.append(k.calados[-1][1])
            centro_c = _sum(o, _mul(u, c.cx), _mul(vv, c.cy))
            propio = id(c) in man_ids       # los puestos a mano llevan el modelo de su artículo
            if c.borde and c.tipo.startswith("cierre") and k.visible(P_CIERRES) and id(c) not in con_modelo and (propio or _de_reglas(geo, "cierre") is None):
                _cazoleta_partida(k, geo, o, u, vv, n, c, grupo.startswith("tapa") or p.id.startswith("acceso_"),
                                  col_m(c, P_CIERRES, tono_de(c, "cierre")), s_p)
            uso_c = {"encastre": "plato", "cazoleta": "cazoleta", "manija": "manija"}.get(c.tipo.split(" ")[0])
            paso_c = P_MANIJAS if uso_c == "manija" else P_RUEDAS
            art = _de_reglas(geo, uso_c) if uso_c and not propio and k.visible(paso_c) else None
            if art is not None:
                _modelo_en_cara(k, art, centro_c, u, vv, fuera,
                                col_m(c, paso_c, _tono(geo, "manija") if uso_c == "manija" else "plato"), (c.ancho, c.alto))
                continue
            if c.tipo.startswith("encastre") and k.visible(P_RUEDAS) and id(c) not in con_modelo:
                # plato de apilado: reborde por fuera y cubeta metida en la tapa (encastre de flightcase.scad)
                ala, prof = geo.get("encastre_ala", 10), geo.get("encastre_prof", 30)
                col_p = col_m(c, P_RUEDAS, "plato")
                for a0, b0, aw, bh in ((x0 - ala, y0 - ala, c.ancho + 2 * ala, ala), (x0 - ala, y1, c.ancho + 2 * ala, ala),
                                       (x0 - ala, y0, ala, c.alto), (x1, y0, ala, c.alto)):
                    k.caja(_sum(o, _mul(u, a0), _mul(vv, b0), _mul(fuera, 1.5)), u, vv, n, aw, bh, 1.5, col_p,
                           ComponentLayer.BASE_ALU, "Plato")
                k.caja(_sum(o, _mul(u, x0 + 0.5), _mul(vv, y0 + 0.5), _mul(n, prof - 1.5)), u, vv, n,
                       c.ancho - 1, c.alto - 1, 1.5, col_p, ComponentLayer.BASE_ALU, "Plato")
                e_ = 1.5   # paredes de la cubeta
                for a0, b0, aw, bh in ((x0, y0, c.ancho, e_), (x0, y1 - e_, c.ancho, e_),
                                       (x0, y0, e_, c.alto), (x1 - e_, y0, e_, c.alto)):
                    k.caja(_sum(o, _mul(u, a0), _mul(vv, b0)), u, vv, n, aw, bh, prof, col_p,
                           ComponentLayer.BASE_ALU, "Plato")
            if c.tipo == "cazoleta" and k.visible(P_RUEDAS):
                # cazoleta de rueda: reborde por fuera del piso y cubeta metida en el case
                cz = geo.get("cazoleta") or {}
                ala, prof = cz.get("ala", 12), cz.get("prof", 35)
                col_p = col_m(c, P_RUEDAS, "plato")
                for a0, b0, aw, bh in ((x0 - ala, y0 - ala, c.ancho + 2 * ala, ala), (x0 - ala, y1, c.ancho + 2 * ala, ala),
                                       (x0 - ala, y0, ala, c.alto), (x1, y0, ala, c.alto)):
                    k.caja(_sum(o, _mul(u, a0), _mul(vv, b0), _mul(fuera, 1.5)), u, vv, n, aw, bh, 1.5, col_p,
                           ComponentLayer.BASE_ALU, "Cazoleta")
                k.caja(_sum(o, _mul(u, x0 + 0.5), _mul(vv, y0 + 0.5), _mul(n, prof)), u, vv, n,
                       c.ancho - 1, c.alto - 1, 1.5, col_p, ComponentLayer.BASE_ALU, "Cazoleta")
                e_ = 1.5
                for a0, b0, aw, bh in ((x0, y0, c.ancho, e_), (x0, y1 - e_, c.ancho, e_),
                                       (x0, y0, e_, c.alto), (x1 - e_, y0, e_, c.alto)):
                    k.caja(_sum(o, _mul(u, a0), _mul(vv, b0)), u, vv, n, aw, bh, prof + 1.5, col_p,
                           ComponentLayer.BASE_ALU, "Cazoleta")
            if c.tipo in ("manija", "manija a mano") and k.visible(P_MANIJAS) and id(c) not in con_modelo:
                _manija_embutida(k, o, u, vv, n, x0, y0, x1, y1, col_m(c, P_MANIJAS, tono_de(c, "manija")))
        for m in k.por_pieza(marcas.get(p.id, []), id_de):
            if id(m) in con_modelo:
                continue
            art = None
            if id(m) not in man_ids:
                art = _de_reglas(geo, {"manija_sup": "manija", "cierre_acceso": "cierre"}.get(m.tipo, m.tipo)
                                 if m.tipo in ("manija_sup", "cierre_acceso", "cierre", "bisagra", "pie") else "")
            if art is not None and m.tipo == "manija_sup":
                if k.visible(P_MANIJAS):
                    _modelo_en_cara(k, art, _sum(o, _mul(u, m.x), _mul(vv, m.y)), u, vv, fuera,
                                    k.color(P_MANIJAS, _tono(geo, "manija")), (m.ancho, m.alto))
            elif art is not None and m.tipo in ("cierre", "bisagra"):
                # el modelo es la pieza entera: va una sola vez, con la mitad del cuerpo (salvo un cierre
                # de dos mitades con el case abierto: cada una va en su panel)
                muesca = calado_partido.de_marca(calados.get(p.id, []), m) if m.tipo == "cierre" else None
                if muesca is not None and abierto:
                    if k.visible(P_CIERRES):
                        _mitad_cierre(k, geo, art, o, u, vv, fuera, muesca, grupo,
                                      col_m(m, P_CIERRES, _tono(geo, "cierre")), s_p)
                elif grupo == "cuerpo" and k.visible(P_CIERRES):
                    d = 1 if m.texto == "c1" else -1
                    dy, saliente = _lugar_cierre(geo, m.tipo, s_p, muesca)
                    _modelo_en_cara(k, art, _sum(o, _mul(u, m.x), _mul(vv, m.y + d * dy), _mul(fuera, saliente)),
                                    u, _mul(vv, d), fuera,
                                    col_m(m, P_CIERRES, _tono(geo, "cierre") if m.tipo == "cierre" else "cierre"))
            elif art is not None and m.tipo == "cierre_acceso" and abierto and \
                    calado_partido.de_marca(calados.get(p.id, []), m) is not None:
                if k.visible(P_CIERRES):
                    _mitad_cierre(k, geo, art, o, u, vv, fuera, calado_partido.de_marca(calados[p.id], m),
                                  "cuerpo" if m.panel.startswith("cuerpo_") else "tapa",
                                  k.color(P_CIERRES, _tono(geo, "cierre")), s)
            elif art is not None and m.tipo == "cierre_acceso":
                if m.panel in ("cuerpo_izq", "cuerpo_der") and k.visible(P_CIERRES):
                    d = 1 if m.texto == "+" else -1
                    junta = geo["cierre_m_alto"] - geo["cierre_m_sup"] + geo["j_acc"] / 2
                    if calado_partido.de_marca(calados.get(p.id, []), m) is not None:   # el centro del calado, no la junta
                        junta += _centro_cierre(geo["modelos"]["cierre"]["datos"])
                    _modelo_en_cara(k, art, _sum(o, _mul(u, m.x + d * junta), _mul(vv, m.y), _mul(fuera, s)), vv,
                                    _mul(u, d), fuera, k.color(P_CIERRES, _tono(geo, "cierre")))
            elif art is not None and m.tipo == "pie":
                if (geo["horizontal"] or geo["frontal"]) and k.visible(P_RUEDAS):
                    _modelo_en_cara(k, art, _sum(o, _mul(u, m.x), _mul(vv, m.y), _mul(fuera, ex * 2.2)), u, vv, fuera,
                                    k.color(P_RUEDAS, "herraje"))
            elif m.tipo == "manija_sup" and k.visible(P_MANIJAS):
                if m.alto > m.ancho:        # a lo alto: la barra corre por v
                    _manija_superficie(k, o, vv, _mul(u, -1), n, m.y, -m.x, m.alto, k.color(P_MANIJAS, _tono(geo, "manija")))
                else:
                    _manija_superficie(k, o, u, vv, n, m.x, m.y, m.ancho, k.color(P_MANIJAS, _tono(geo, "manija")))
            elif m.tipo == "cierre_acceso" and k.visible(P_CIERRES):
                dx = 1 if m.texto == "+" else -1
                lado = m.panel in ("cuerpo_izq", "cuerpo_der")
                xs = (m.x - 35 * dx, m.x + 18 * dx) if lado else (m.x - 22 * dx, m.x + 14 * dx)
                # el mismo cierre mariposa, acostado (cruza la junta de la tapa de acceso a lo ancho)
                if lado:
                    _cierre_mariposa(k, o, vv, u, n, m.y, xs, s, k.color(P_CIERRES, _tono(geo, "cierre")))
                else:
                    _gancho_cierre(k, o, vv, u, n, m.y, xs, s, k.color(P_CIERRES, _tono(geo, "cierre")))
            elif m.tipo in ("cierre", "bisagra") and k.visible(P_CIERRES):
                d = (1 if m.texto == "c1" else -1) if grupo == "cuerpo" else (-1 if grupo == "tapa" else 1)
                a = 50 if m.tipo == "cierre" else 60
                ys = ((m.y - 35 * d, m.y + (14 if m.tipo == "bisagra" else 18) * d) if grupo == "cuerpo"
                      else (m.y - 22 * d, m.y + 14 * d))
                col_c = col_m(m, P_CIERRES, tono_de(m, "cierre") if m.tipo == "cierre" else "cierre")
                muesca = calado_partido.de_marca(calados.get(p.id, []), m) if m.tipo == "cierre" else None
                s_m = -8.0 if muesca is not None else s_p      # adentro de la cazoleta o sobre el perfil
                if m.tipo == "bisagra":
                    _bisagra(k, o, u, vv, n, m.x, ys, d, s_p, col_c)
                elif grupo == "cuerpo":
                    _cierre_mariposa(k, o, u, vv, n, m.x, ys, s_m, col_c)
                else:
                    _gancho_cierre(k, o, u, vv, n, m.x, ys, s_m, col_c)
            elif m.tipo == "rueda" and (geo["horizontal"] or geo["frontal"]) and not geo["base"] and k.visible(P_RUEDAS):
                sube = (geo.get("rueda_tira") or {}).get(m.auto, 0.0)
                _rueda(k, geo, _sum(o, _mul(fuera, sube)), u, vv, fuera, m.x, m.y, m.texto == "freno", ex,
                       "fija" if m.texto == "fija" else "", (geo.get("cazoleta") or {}).get("prof", 0.0))
            elif m.tipo == "tira" and k.visible(P_RUEDAS):
                _tira(k, geo, p.id, o, u, vv, fuera, m, ex, k.color(P_RUEDAS, "base_ruedas"))
            elif m.tipo == "pie" and (geo["horizontal"] or geo["frontal"]) and k.visible(P_RUEDAS):
                k.caja(_sum(o, _mul(u, m.x - geo["pie_d"] / 2), _mul(vv, m.y - geo["pie_d"] / 2)), u, vv, fuera,
                       geo["pie_d"], geo["pie_d"], geo["pie_h"] + ex * 2.2, k.color(P_RUEDAS, "herraje"),
                       ComponentLayer.BASE_ALU, "Pie")
        if k.visible(P_MANIJAS):
            for hm_, c in k.por_pieza(en_mitades.get(p.id, []), lambda q: f"mano:{q[0].indice}"):
                art = _de_reglas({"modelos": {"x": dict(datos=hm_.datos, nombre=hm_.nombre)}}, "x")
                if art is not None:
                    _mitad_cierre(k, geo, art, o, u, vv, fuera, c, grupo, "resalte" if res_man else tono(hm_.datos, "herraje"),
                                  s_p, hm_.datos)
            for hm_ in k.por_pieza(man_panel.get(p.id, []), lambda q: f"mano:{q.indice}"):
                if any(hm_ is q for q, _c in en_mitades.get(p.id, [])):
                    continue
                _herraje_manual(k, geo, o, u, vv, n, hm_, "resalte" if res_man else None, ex, s_p)

    k.giro = None

    # Base de ruedas bajo el panel de abajo, con sus ruedas
    base = geo["base"]
    if base and base["panel"] in paneles and k.visible(P_RUEDAS):
        col = next(c for c in geo["colocaciones"] if c["id"] == base["panel"])
        u, vv, n = col["u"], col["v"], col["n"]
        fuera = _mul(n, -1)
        o_pan = _sum(col["o"], _mul(n, -ex))
        o = _sum(o_pan, _mul(u, base["x"]), _mul(vv, base["y"]), _mul(fuera, base["separacion"] + base["esp"] + ex * 0.8))
        k.caja(o, u, vv, n, base["ancho"], base["alto"], base["esp"], k.color(P_RUEDAS, "base_ruedas"),
               ComponentLayer.BASE_FLOOR, "Base de ruedas")
        for i, (rx, ry) in k.por_pieza(enumerate(geo["ruedas_en_base"]), lambda q: _id_auto(res, "rueda", q[0])):
            tipo = _tipo_i(geo, i)
            _rueda(k, geo, o, u, vv, fuera, rx, ry, tipo == "freno", ex, tipo)
        # base suelta: marco de ángulo sobre la base, con un ala parada contra el case
        ala_m, e_m = base.get("marco_ala", 32), base.get("marco_esp", 2)
        tope = _sum(o, _mul(n, base["esp"]))    # cara de arriba de la base (n apunta hacia el case)
        col_m_ = k.color(P_RUEDAS, "aluminio")
        for tr in base.get("marco") or []:
            x0, x1, y0, y1 = tr["x0"], tr["x1"], tr["y0"], tr["y1"]
            k.caja(_sum(tope, _mul(u, x0), _mul(vv, y0)), u, vv, n, x1 - x0, y1 - y0, e_m, col_m_,
                   ComponentLayer.BASE_ALU, "Marco de la base")
            b = tr["borde"]
            if b in ("y0", "y1"):
                yb = y0 if b == "y0" else y1 - e_m
                k.caja(_sum(tope, _mul(u, x0), _mul(vv, yb)), u, vv, n, x1 - x0, e_m, ala_m, col_m_,
                       ComponentLayer.BASE_ALU, "Marco de la base")
            else:
                xb = x0 if b == "x0" else x1 - e_m
                k.caja(_sum(tope, _mul(u, xb), _mul(vv, y0)), u, vv, n, e_m, y1 - y0, ala_m, col_m_,
                       ComponentLayer.BASE_ALU, "Marco de la base")

    # Aros de cierre: macho en el cuerpo, hembra en la tapa (aro_cierre); con cubierta
    # removible el del cuerpo va partido a la altura de la junta
    zc1, zc2 = geo["z_cierre"], geo["z_cierre2"]
    m_alto, h_alto, pared = geo["cierre_m_alto"], geo["cierre_h_alto"], geo["pared"]
    yj = Y - geo["j_cub"]

    bocas = calado_partido.segmentos_junta(res.calados, geo["colocaciones"])

    def aro(z0: float, alto: float, color: str, partir: bool = False, zp: Optional[float] = None) -> None:
        """`zp`: la altura del aro con el case cerrado (z0 lleva la apertura de la tapa)."""
        zp = z0 if zp is None else zp

        def marco(ylo: float, yhi: float, dy: float) -> None:
            for x0, x1, y0, y1 in ((-s, X + s, -s, pared), (-s, X + s, Y - pared, Y + s),
                                   (-s, pared, pared, Y - pared), (X - pared, X + s, pared, Y - pared)):
                ya, yb = max(y0, ylo), min(y1, yhi)
                if yb - ya <= 0.01:
                    continue
                # donde va un cierre de dos mitades el perfil está cortado
                for q, a, b, c in calado_partido.tramos_perfil((x0, ya, zp), (1, 0, 0), (0, 1, 0), (0, 0, 1),
                                                               x1 - x0, yb - ya, alto, bocas):
                    k.bloque(q[0], q[0] + a, q[1] + dy, q[1] + b + dy, q[2] - zp + z0, q[2] - zp + z0 + c, color,
                             ComponentLayer.BASE_ALU, "Perfil de cierre")
        if partir and geo["cubierta"]:
            if ver_fija:
                marco(-1e9, yj, 0.0)
            if ver_cub:
                marco(yj, 1e9, cl)
        else:
            marco(-1e9, 1e9, 0.0)

    if k.visible(P_AROS):
        sin_tapas = op.resaltar_cubierta or op.vista_parte or op.resaltar_que
        aro(zc1 - m_alto + ex * 0.7, m_alto, k.color_perfil(P_AROS, "profile"), True, zc1 - m_alto)
        if not sin_tapas:
            k.giro = giros.get("tapa")
            aro(zc1 + lift - ex * 0.7, h_alto, k.color_perfil(P_AROS, "profile_h"), zp=zc1)
            k.giro = None
        if geo["dos_tapas"]:
            aro(zc2 - ex * 0.7, m_alto, k.color_perfil(P_AROS, "profile"), True, zc2)
            if not sin_tapas:
                k.giro = giros.get("tapa2")
                aro(zc2 - h_alto - lift + ex * 0.7, h_alto, k.color_perfil(P_AROS, "profile_h"), zp=zc2 - h_alto)
                k.giro = None

    # Ángulos de las aristas y esquineros (aristas_y_esquineros)
    paso_ar_c, paso_ar_t = (P_CUERPO, P_TAPA) if hib else (P_ARISTAS, P_ARISTAS)
    e_ar, ala = geo["arista_esp"], geo["ala"]
    ed = geo["esq_descuento"]

    def arista(o: Vec, a: Vec, b: Vec, c: Vec, L: float, paso: int, dy: float = 0.0, ala: float = ala,
               e_ar: float = e_ar) -> None:
        if not k.visible(paso) or L < 30:
            return
        o = _sum(o, _mul(_sum(a, b), ex * 1.7), (0, dy, 0))
        col = k.color(paso, "aluminio")
        k.caja(_sum(o, _mul(b, -ala)), a, b, c, e_ar, ala + e_ar, L, col, ComponentLayer.BASE_ALU, "Ángulo de arista")
        k.caja(_sum(o, _mul(a, -ala)), a, b, c, ala + e_ar, e_ar, L, col, ComponentLayer.BASE_ALU, "Ángulo de arista")
        # remaches cada ~150 mm en las dos alas
        n_r = max(2, int(L // 150) + 1)
        for i in range(n_r):
            zc_ = 25 + (L - 50) * i / max(n_r - 1, 1)
            _remache(k, _sum(o, _mul(a, e_ar), _mul(b, -ala / 2), _mul(c, zc_)), a, b, c)
            _remache(k, _sum(o, _mul(b, e_ar), _mul(a, -ala / 2), _mul(c, zc_)), b, a, c)

    def esquinero(o: Vec, a: Vec, b: Vec, c: Vec, p_: float = geo["esq_pata"], ref: str = "") -> None:
        if not k.visible(P_ESQ):
            return
        e = 1.5
        # va por encima de los ángulos: corrido hacia afuera el espesor del perfil en las tres caras
        o = _sum(o, _mul(_sum(a, b, c), ex * 2.4 + e_ar))
        col = k.color(P_ESQ, _tono(geo, "esquinero:" + ref))
        if _esquinero_modelo(k, geo, ref, o, a, b, c, col):
            return
        k.caja(_sum(o, _mul(b, -p_), _mul(c, -p_)), a, b, c, e, p_, p_, col, ComponentLayer.BASE_ALU, "Esquinero")
        k.caja(_sum(o, _mul(a, -p_), _mul(c, -p_)), a, b, c, p_, e, p_, col, ComponentLayer.BASE_ALU, "Esquinero")
        k.caja(_sum(o, _mul(a, -p_), _mul(b, -p_)), a, b, c, p_, p_, e, col, ComponentLayer.BASE_ALU, "Esquinero")
        k.esfera(o, 12 * p_ / max(geo["esq_pata"], 1.0) if p_ < geo["esq_pata"] else 12, col,
                 ComponentLayer.BASE_ALU, "Esquinero")
        for f1, f2 in ((0.35, 0.72), (0.72, 0.35)):     # dos remaches por ala
            _remache(k, _sum(o, _mul(a, e), _mul(b, -p_ * f1), _mul(c, -p_ * f2)), a, b, c)
            _remache(k, _sum(o, _mul(b, e), _mul(a, -p_ * f1), _mul(c, -p_ * f2)), b, a, c)
            _remache(k, _sum(o, _mul(c, e), _mul(a, -p_ * f1), _mul(b, -p_ * f2)), c, a, b)

    # cada ángulo y cada esquinero, con lo que le cambió el usuario (piezas.py)
    giro_de = {"tapa": giros.get("tapa"), "tapa2": giros.get("tapa2"), "cuerpo": None}
    for ar in geo.get("aristas_case") or []:
        if ar["quitar"]:
            continue
        grupo, tipo = ar["grupo"], ar["tipo"]
        dy = 0.0
        if tipo in ("x", "y"):
            if op.vista_parte and grupo == "tapa":
                continue
            paso = paso_ar_c if grupo == "cuerpo" else paso_ar_t
        elif tipo == "zc":
            fondo = ar["o"][1] > 0
            if not (ver_fija or (fondo and ver_cub)):
                continue
            paso, dy = paso_ar_c, (cl if fondo else 0.0)
        else:
            if op.vista_parte:
                continue
            paso = paso_ar_t
        o = _sum(ar["o"], (0, 0, desplaz.get(grupo, 0.0) if tipo != "zc" else 0.0))
        k.giro = giro_de.get(grupo)
        desde = k.aqui()
        arista(o, ar["a"], ar["b"], ar["c"], ar["L"], paso, dy, ar["ala"], ar["esp"])
        k.marcar(desde, ar["id"], ar["color"] if k.color(paso, "aluminio") != "resalte" else "", ("aluminio",))
    for es in geo.get("esquineros_case") or []:
        if es["quitar"]:
            continue
        grupo = es["grupo"]
        if op.vista_parte and grupo == "tapa":
            continue
        k.giro = giro_de.get(grupo)
        o = _sum(es["o"], (0, 0, desplaz.get(grupo, 0.0)))
        desde = k.aqui()
        esquinero(o, es["a"], es["b"], es["c"], es["pata"], es["ref"] or "")
        k.marcar(desde, es["id"], es["color"] if k.color(P_ESQ, "herraje") != "resalte" else "", ("herraje", "zinc", "negro"))
    k.giro = None

    # Juntas de las tapas de acceso laterales (juntas_acceso)
    if geo["acceso"] and k.visible(P_CUERPO):
        bm, bh = m_alto - geo["cierre_m_sup"], h_alto - geo["cierre_h_sup"]
        z0 = zc2 + m_alto if geo["dos_tapas"] else ed
        olc, a_acc, j_acc, w_low = geo["olc"], geo["a_acc"], geo["j_acc"], geo["w_low"]
        for cara in ("izq", "der"):
            y_m = Y - olc - a_acc - j_acc - bm if cara == "izq" else olc + w_low - bm
            y_h = Y - olc - a_acc if cara == "izq" else olc + w_low + j_acc
            x = -s - ex * 1.5 if cara == "izq" else X - t + ex * 1.5
            for y0, largo, es_h in ((y_m, bm + j_acc / 2, False), (y_h - j_acc / 2, bh + j_acc / 2, True)):
                if (ver_cub if es_h else ver_fija):
                    col = "resalte" if op.resaltar_que in ("perfiles", "junta") else k.color(P_AROS, "profile")
                    dy = cl if es_h else 0.0
                    # cortada en los cierres de dos mitades, como los aros (las bocas, sin explotar)
                    x_ = -s if cara == "izq" else X - t
                    for q, a, b, c in calado_partido.tramos_perfil((x_, y0, z0), (1, 0, 0), (0, 1, 0), (0, 0, 1),
                                                                   t + s, largo, geo["L_zc"], bocas):
                        k.bloque(x + q[0] - x_, x + q[0] - x_ + a, q[1] + dy, q[1] + b + dy, q[2], q[2] + c, col,
                                 ComponentLayer.BASE_ALU, "Junta de acceso")

    # Ruedas y pies bajo el piso (case parado)
    lift_pie = desplaz["tapa2"] if geo["dos_tapas"] else 0.0
    if k.visible(P_RUEDAS):
        if not base:
            hundir = (geo.get("cazoleta") or {}).get("prof", 0.0)
            for i, (cx, cy) in k.por_pieza(enumerate(geo["ruedas"]), lambda q: _id_auto(res, "rueda", q[0])):
                tipo = _tipo_i(geo, i)
                sube = (geo.get("rueda_tira") or {}).get(_id_auto(res, "rueda", i), 0.0)
                _rueda(k, geo, (0, 0, lift_pie - sube), (1, 0, 0), (0, 1, 0), (0, 0, -1), cx, cy, tipo == "freno", ex,
                       tipo, hundir)
        if not (geo["horizontal"] or geo["frontal"]):
            art = _de_reglas(geo, "pie")
            for _i, (cx, cy) in k.por_pieza(enumerate(geo["pies"]), lambda q: _id_auto(res, "pie", q[0])):
                if art is not None:
                    _modelo_en_cara(k, art, (cx, cy, lift_pie - ex * 2.2), (1, 0, 0), (0, 1, 0), (0, 0, -1),
                                    k.color(P_RUEDAS, "rueda"))
                    continue
                d = geo["pie_d"]
                k.cilindro((cx, cy, lift_pie - ex * 2.2 - geo["pie_h"] / 2), (0, 0, 1), (1, 0, 0), (0, 1, 0), d / 2,
                           geo["pie_h"], k.color(P_RUEDAS, "rueda"), ComponentLayer.BASE_ALU, "Pie")

    if k.visible(P_RUEDAS):
        _ruedas_canto(k, geo, ex, k.color(P_RUEDAS, "herraje"))

    # Patines bajo el piso y patas de mesa (apoyos.py)
    ap = geo.get("apoyos") or {}
    if ap and k.visible(P_RUEDAS) and not (geo["horizontal"] or geo["frontal"]):
        z_piso = lift_pie - (ex * 2.2 if ex > 0 else 0.0)
        for x0, y0, x1, y1, h in ap.get("patines", []):
            k.bloque(x0, x1, y0, y1, z_piso - h, z_piso, k.color(P_RUEDAS, "base_ruedas"), ComponentLayer.BASE_ALU,
                     "Patín")
        pt = ap.get("patas")
        if pt:
            so, e, la = pt["soporte"], pt["esp"], pt["lado"]
            for cx, cy in pt["centros"]:
                if pt["en"] == "cuerpo":
                    k.bloque(cx - so / 2, cx + so / 2, cy - so / 2, cy + so / 2, z_piso - e, z_piso,
                             k.color(P_RUEDAS, "herraje"), ComponentLayer.BASE_ALU, "Soporte de pata")
                    k.bloque(cx - la / 2, cx + la / 2, cy - la / 2, cy + la / 2, z_piso - e - pt["largo"], z_piso - e,
                             k.color(P_RUEDAS, "aluminio"), ComponentLayer.BASE_ALU, "Pata de mesa")
                elif not op.vista_parte:      # por dentro del techo de la tapa: se mueve con la tapa
                    z1 = Z - t + desplaz["tapa"]
                    k.bloque(cx - so / 2, cx + so / 2, cy - so / 2, cy + so / 2, z1 - e, z1,
                             k.color(P_TAPA, "herraje"), ComponentLayer.BASE_ALU, "Soporte de pata")

    # Bandejas (ya en coordenadas del mundo)
    if k.visible(P_CUERPO) and ver_fija and op.resaltar_que != "perfiles" and \
            not (op.resaltar_que == "junta" and op.vista_parte == "fija"):
        for i, b in enumerate(geo["bandejas"]):
            col = "resalte" if op.resaltar_que == "bandeja" else k.color(P_CUERPO, "wall")
            k.caja((b["cx"] - b["ancho"] / 2, b["cy"] - b["fondo"] / 2, b["z"] + ex * 0.6), (1, 0, 0), (0, 1, 0),
                   (0, 0, 1), b["ancho"], b["fondo"], b["esp"], col,
                   ComponentLayer.INTERNAL_DIVIDERS, f"Bandeja {i + 1}", mundo=True)

    # Forro interior por cara (alfombra o espuma), se mueve con su tapa
    if geo.get("forro") and op.interior and op.paso >= 99 and not op.resaltar_que and not op.vista_parte:
        resaltar = {x.strip() for x in op.resaltar_interior.split(",") if x.strip()}
        for pz in geo["forro"]:
            col = "resalte" if "forro" in resaltar else f"forro_{pz['tipo']}"
            for x0, y0, z0, x1, y1, z1 in pz.get("celdas") or [pz["caja"]]:   # partida alrededor de los huecos
                k.caja((x0, y0, z0 + desplaz.get(pz["grupo"], 0.0)), (1, 0, 0), (0, 1, 0), (0, 0, 1),
                       x1 - x0, y1 - y0, z1 - z0, col, ComponentLayer.INTERNAL_DIVIDERS, pz["nombre"])

    # Interiores (equipos, espuma, cajones, rack), en coordenadas del mundo
    if geo.get("interior") is not None and op.interior and op.paso >= 99 and not op.resaltar_que \
            and not op.vista_parte:
        interior_desde = len(k.solidos)
        _interior_3d(k, geo["interior"], lift)
    else:
        interior_desde = -1

    pts = [p for f in k.caras for p in f.vertices] or [Point3D(0, 0, 0)]
    caja = (Point3D(min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)),
            Point3D(max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    return Malla3D(faces=k.caras, segments=k.segmentos, bounding_box=caja, rotulos=k.rotulos, calados=k.calados,
                   solidos=k.solidos, interior_desde=interior_desde, modelos=k.modelos)


_COLOR_INTERIOR = {"equipo": "equipo", "rack": "equipo", "riel": "aluminio", "corredera": "aluminio",
                   "cajon": "cajon", "suplemento": "cajon", "caratula": "herraje"}


def _interior_3d(k: _Constructor, interior, lift: float = 0.0) -> None:
    """Sólidos del interior (interiores.py): cajas, y la espuma con sus calados. Lo que
    está dentro de una tapa (espuma de la tapa, un equipo que entra en ella) se mueve con ella."""
    capa = ComponentLayer.INTERNAL_DIVIDERS
    arriba = k.girar((0.0, 0.0, 1.0))   # hacia la tapa 1, en el mundo
    resaltar = {x.strip() for x in k.op.resaltar_interior.split(",") if x.strip()}

    def mover(c):
        t = interior.en_tapa(c) * interior.signo_tapa * lift
        if not t:
            return c
        return type(c)(c.x0 + arriba[0] * t, c.y0 + arriba[1] * t, c.z0 + arriba[2] * t,
                       c.x1 + arriba[0] * t, c.y1 + arriba[1] * t, c.z1 + arriba[2] * t)
    for so in interior.solidos:
        if so.tipo in ("espuma", "bandeja"):
            continue   # la espuma se dibuja con sus calados; las bandejas ya están
        c = mover(so.caja)
        color = _COLOR_INTERIOR.get(so.tipo, "equipo")
        if so.tipo == "rack" and so.nombre.endswith("(frente)"):
            color = "rack_frente"
        if so.tipo in resaltar:
            color = "resalte"
        k.caja((c.x0, c.y0, c.z0), (1, 0, 0), (0, 1, 0), (0, 0, 1), c.med(0), c.med(1), c.med(2), color, capa,
               so.nombre, mundo=True)
    for bl in interior.espumas:
        _espuma_3d(k, bl, capa, mover(bl.caja), "resalte" if "espuma" in resaltar else "espuma")


def _espuma_3d(k: _Constructor, bl, capa: int, c=None, color: str = "espuma") -> None:
    """Bloque de espuma como relieve: cada celda de la grilla que forman los calados tiene su
    propia altura (el fondo del calado o la cara abierta del bloque)."""
    c, a = c or bl.caja, bl.eje
    ua, va = {0: (1, 2), 1: (0, 2), 2: (0, 1)}[a]
    Wu, Wv, L = c.med(ua), c.med(va), c.med(a)
    sg = 1.0 if bl.abre_arriba else -1.0

    def P(u: float, v: float, d: float) -> Point3D:
        q = [0.0, 0.0, 0.0]
        q[ua], q[va] = c.lo(ua) + u, c.lo(va) + v
        q[a] = c.lo(a) + d if bl.abre_arriba else c.hi(a) - d
        return Point3D(q[0], q[1], q[2])

    def eje(i: int, signo: float) -> Vec:
        n = [0.0, 0.0, 0.0]
        n[i] = signo
        return (n[0], n[1], n[2])

    def cara(verts, normal):
        k.caras.append(PolygonFace3D(vertices=tuple(verts), normal=normal, color_group=color,
                                     label=bl.nombre, layer_order=capa))

    # Los calados con forma van en escalones: la grilla sale de los vértices del contorno
    # simplificado (en 3D alcanza con eso; el DXF lleva el contorno exacto).
    from .formas_espuma import dentro, simplificar
    formas = {id(b): [simplificar(p, 2.0) for p in b["contorno"]] for b in bl.bolsillos if b.get("contorno")}
    us_, vs_ = {0.0, Wu}, {0.0, Wv}
    for b in bl.bolsillos:
        if id(b) in formas:
            us_ |= {round(x, 0) for p in formas[id(b)] for x, _ in p}
            vs_ |= {round(y, 0) for p in formas[id(b)] for _, y in p}
        else:
            us_ |= {round(b["u0"], 3), round(b["u1"], 3)}
            vs_ |= {round(b["v0"], 3), round(b["v1"], 3)}
    us = sorted(x for x in us_ if 0.0 <= x <= Wu)
    vs = sorted(y for y in vs_ if 0.0 <= y <= Wv)
    nu, nv = len(us) - 1, len(vs) - 1
    alto = [[L] * nv for _ in range(nu)]
    for i in range(nu):
        for j in range(nv):
            um, vm = (us[i] + us[i + 1]) / 2, (vs[j] + vs[j + 1]) / 2
            for b in bl.bolsillos:
                f = formas.get(id(b))
                if (dentro(f, um, vm) if f else (b["u0"] < um < b["u1"] and b["v0"] < vm < b["v1"])):
                    alto[i][j] = min(alto[i][j], b["fondo"])
    # Para que el bloque sea un sólido cerrado (STEP), el fondo va partido en las celdas
    # de la grilla y cada pared lleva vértices en todas las alturas que se juntan en sus
    # aristas verticales: así cada arista la comparten exactamente dos caras.
    H = lambda i, j: alto[i][j] if 0 <= i < nu and 0 <= j < nv and alto[i][j] > 0.01 else 0.0
    desde = len(k.caras)

    def alturas(i: int, j: int, lo_: float, hi_: float) -> List[float]:
        """Alturas de las celdas que tocan el nudo (i, j) de la grilla, entre lo_ y hi_."""
        hs = {H(i - 1, j - 1), H(i, j - 1), H(i - 1, j), H(i, j), 0.0}
        return sorted(h for h in hs if lo_ + 0.01 < h < hi_ - 0.01)

    def pared(n0, n1, punto, lo_, hi_, normal):
        """Pared vertical entre los nudos n0 y n1 (de lo_ a hi_), subiendo por n1 y bajando por n0."""
        verts = [punto(n0, lo_), punto(n1, lo_)]
        verts += [punto(n1, h) for h in alturas(*n1, lo_, hi_)]
        verts += [punto(n1, hi_), punto(n0, hi_)]
        verts += [punto(n0, h) for h in reversed(alturas(*n0, lo_, hi_))]
        cara(verts, normal)

    nudo = lambda nd, d: P(us[nd[0]], vs[nd[1]], d)
    for i in range(nu):
        for j in range(nv):
            h = H(i, j)
            if h > 0:
                cara([P(us[i], vs[j], 0), P(us[i + 1], vs[j], 0), P(us[i + 1], vs[j + 1], 0), P(us[i], vs[j + 1], 0)],
                     eje(a, -sg))
                cara([P(us[i], vs[j], h), P(us[i + 1], vs[j], h), P(us[i + 1], vs[j + 1], h), P(us[i], vs[j + 1], h)],
                     eje(a, sg))
    for i in range(nu + 1):          # paredes perpendiculares a u
        for j in range(nv):
            h0, h1 = H(i - 1, j), H(i, j)
            if abs(h0 - h1) > 0.01:
                pared((i, j), (i, j + 1), nudo, min(h0, h1), max(h0, h1), eje(ua, 1.0 if h0 > h1 else -1.0))
    for j in range(nv + 1):          # paredes perpendiculares a v
        for i in range(nu):
            h0, h1 = H(i, j - 1), H(i, j)
            if abs(h0 - h1) > 0.01:
                pared((i, j), (i + 1, j), nudo, min(h0, h1), max(h0, h1), eje(va, 1.0 if h0 > h1 else -1.0))
    k.cerrar(desde, color, bl.nombre)


def _rect_redondeado(x0: float, y0: float, x1: float, y1: float, r: float, por_esquina: int = 8):
    """Contorno (antihorario) de un rectángulo con esquinas de radio r, como rect_redondeado()."""
    r = max(0.0, min(r or 0.0, (x1 - x0) / 2 - 0.01, (y1 - y0) / 2 - 0.01))
    if r <= 0.5:
        return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    pts = []
    for cx, cy, a0 in ((x1 - r, y0 + r, -90), (x1 - r, y1 - r, 0), (x0 + r, y1 - r, 90), (x0 + r, y0 + r, 180)):
        for i in range(por_esquina + 1):
            a = math.radians(a0 + 90 * i / por_esquina)
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return pts


def _cazoleta_partida(k: _Constructor, geo: dict, o: Vec, u: Vec, v: Vec, n: Vec, c, tapa: bool, color: str,
                      saliente: float) -> None:
    """La mitad de la cazoleta de un cierre de dos mitades (sin modelo 3D): reborde, fondo y paredes,
    desde la muesca hasta la línea de cierre."""
    datos = (geo.get("cierre_datos") or {})
    luz = geo["cierre_h_sup" if tapa else "cierre_m_sup"]
    if c.borde[0] == "x":       # en la junta de la cubierta: acostado
        c, u, v, luz = calado_partido.acostada(c), v, u, geo["j_acc"] / 2
    prof, reb, e = float(datos.get("prof") or 13), 12.0, 1.2
    d = 1 if c.borde == "y1" else -1
    junta = c.cy + d * (c.alto / 2 + luz)
    fondo = c.cy - d * c.alto / 2
    o = _sum(o, _mul(n, -saliente))       # el reborde apoya sobre el perfil y lo tapa
    x0, x1 = c.cx - c.ancho / 2, c.cx + c.ancho / 2

    def caja(a0: float, a1: float, b0: float, b1: float, z0: float, z1: float) -> None:
        """z hacia adentro del case, desde la cara de afuera del panel."""
        b0, b1 = min(b0, b1), max(b0, b1)
        k.caja(_sum(o, _mul(u, a0), _mul(v, b0), _mul(n, z0)), u, v, n, a1 - a0, b1 - b0, z1 - z0, color,
               ComponentLayer.BASE_ALU, "Cazoleta del cierre")
    caja(x0 - reb, x0, fondo, junta, -e, 0)
    caja(x1, x1 + reb, fondo, junta, -e, 0)
    caja(x0 - reb, x1 + reb, fondo - d * reb, fondo, -e, 0)
    caja(x0 + 1, x1 - 1, fondo + d, junta, prof - e, prof)
    caja(x0 + 1, x0 + 1 + e, fondo + d, junta, 0, prof - e)
    caja(x1 - 1 - e, x1 - 1, fondo + d, junta, 0, prof - e)
    caja(x0 + 1 + e, x1 - 1 - e, fondo + d, fondo + d * (1 + e), 0, prof - e)


def _mitad_cierre(k: _Constructor, geo: dict, art, o: Vec, u: Vec, v: Vec, fuera: Vec, c, grupo: str, color: str,
                  saliente: float, datos: Optional[dict] = None) -> None:
    """La mitad del modelo de un cierre que va en este panel, ubicada por su muesca `c`."""
    datos = datos or geo["modelos"]["cierre"]["datos"]
    tapa = grupo.startswith("tapa")
    luz = geo["cierre_h_sup" if tapa else "cierre_m_sup"]
    if c.borde[0] == "x":
        c, u, v, luz = calado_partido.acostada(c), v, u, geo["j_acc"] / 2
    canto = 1 if c.borde == "y1" else -1
    junta = c.cy + canto * (c.alto / 2 + luz)
    d = -canto if tapa else canto           # del cuerpo a la tapa
    y = junta + d * _centro_cierre(datos)
    _modelo_en_cara(k, art, _sum(o, _mul(u, c.cx), _mul(v, y), _mul(fuera, saliente)), u, _mul(v, d),
                    fuera, color, parte="tapa" if tapa else "cuerpo")


def _contorno_calado(c) -> List[Tuple[float, float]]:
    """Contorno de un calado en el panel; el de una muesca va del canto al canto."""
    if c.borde:
        return calado_partido.puntos(c.cx, c.cy, c.ancho, c.alto, c.radio, c.borde)
    return _rect_redondeado(c.cx - c.ancho / 2, c.cy - c.alto / 2, c.cx + c.ancho / 2, c.cy + c.alto / 2, c.radio)


def _abrir_cantos(k: _Constructor, o: Vec, u: Vec, v: Vec, muescas) -> None:
    """Saca del canto del panel recién dibujado (el último sólido) los tramos donde se abren las muescas."""
    import numpy as np
    so = k.solidos[-1] if muescas else None
    u0, v0 = u, v
    for c in muescas:
        u, v = u0, v0
        if c.borde[0] == "x":
            c, u, v = calado_partido.acostada(c), v0, u0
        y = c.cy + c.alto / 2 * (1 if c.borde == "y1" else -1)
        a, b = (np.array(_xyz(k._p(_sum(o, _mul(u, c.cx + sg * c.ancho / 2), _mul(v, y)), False))) for sg in (-1, 1))
        eje = (b - a) / c.ancho
        hacia = np.array(k.girar(v), dtype=float)       # normal del canto (con más o con menos)
        for i in range(so.desde, len(k.caras)):
            f = k.caras[i]
            P = np.array([_xyz(q) for q in f.vertices])
            nor = np.array(f.normal, dtype=float)
            if len(P) != 4 or abs(float(nor @ hacia)) < 0.99 or np.abs((P - a) @ nor).max() > 0.05:
                continue
            t = (P - a) @ eje
            if not (t.min() < -0.01 and t.max() > c.ancho + 0.01):
                continue
            # el rectángulo del canto en dos: lo que queda a cada lado de la muesca
            lados = []
            for desde, hasta in ((t.min(), 0.0), (c.ancho, t.max())):
                q = np.clip(t, desde, hasta)
                lados.append(replace(f, vertices=tuple(Point3D(*(P[j] + eje * (q[j] - t[j]))) for j in range(4))))
            k.caras[i] = lados[0]
            k.caras.append(lados[1])
            so.hasta = len(k.caras)
            break


def _ruedas_canto(k: _Constructor, geo: dict, ex: float, color: str) -> None:
    """Ruedas de canto: la rueda asomando por la arista de abajo y su caja hacia adentro."""
    for r in geo.get("ruedas_canto") or []:
        eje, ab, co = r["eje"], r["abajo"], r["costado"]
        corr = _mul(_sum(ab, co), ex * 1.7)
        e = r["entra"]
        o = _sum(r["punta"], corr, _mul(eje, -r["caja"] / 2), _mul(_sum(ab, co), 1.0))
        k.caja(o, eje, _mul(ab, -1), _mul(co, -1), r["caja"], e, 2.0, color, ComponentLayer.BASE_ALU, "Caja de canto")
        k.caja(o, eje, _mul(co, -1), _mul(ab, -1), r["caja"], e, 2.0, color, ComponentLayer.BASE_ALU, "Caja de canto")
        k.cilindro(_sum(r["centro"], corr), eje, ab, co, r["radio"], r["ancho"], "cierre", ComponentLayer.BASE_ALU,
                   "Canto con rueda", lados=24)


def _tira(k: _Constructor, geo: dict, panel: str, o: Vec, u: Vec, v: Vec, fuera: Vec, m: Any, ex: float,
          color: str) -> None:
    """Una tira de madera atornillada por fuera de un panel (tiras.py)."""
    esquina = _sum(o, _mul(u, m.x - m.ancho / 2), _mul(v, m.y - m.alto / 2), _mul(fuera, ex * 1.1))
    k.caja(esquina, u, v, fuera, m.ancho, m.alto, geo["tiras"][panel], color, ComponentLayer.BASE_ALU, "Tira de madera")


def _xyz(p: Point3D) -> Vec:
    return (p.x, p.y, p.z)


def _id_auto(res: ResultadoTaller, tipo: str, i: int) -> str:
    """El id del herraje de las reglas número `i` de los que quedan de ese tipo."""
    reg = res.valores.get("herrajes_auto")
    quedan = reg.quedan(tipo) if reg is not None else []
    return quedan[i].id if i < len(quedan) else ""


def _tipo_i(geo: dict, i: int) -> str:
    tipos = geo.get("ruedas_tipos") or []
    return tipos[i] if i < len(tipos) else ("freno" if i < geo["rueda_frenos"] else "giratoria")


def _rueda(k: _Constructor, geo: dict, o: Vec, u: Vec, v: Vec, fuera: Vec, cx: float, cy: float,
           freno: bool, ex: float, tipo: str = "", hundir: float = 0.0) -> None:
    """rueda_3d(): placa, giratorio, horquilla, rueda y freno, hacia `fuera` desde o + cx·u + cy·v.

    `tipo` "fija" dibuja la rueda sin giratorio, con el eje bajo el centro de la placa; las medidas
    de cada tipo salen de geo["rueda_dims"]. `hundir` mete la placa dentro del case (cazoleta)."""
    resalta = k.op.paso < 99 and k.op.paso == P_RUEDAS
    uso = tipo or ("freno" if freno else "giratoria")
    art = _de_reglas(geo, "rueda:" + uso, rueda=True)
    if art is not None:
        _modelo_en_cara(k, art, _sum(o, _mul(u, cx), _mul(v, cy), _mul(fuera, ex * 2.2 - hundir)), u, v, fuera,
                        "resalte" if resalta else "rueda_horq")
        return
    pl, d = geo["rueda_placa"], geo["rueda_diametro"]
    alto = geo["rueda_alto"] or (d + 25)
    dims = (geo.get("rueda_dims") or {}).get(uso)
    if dims and geo["rueda_alto"]:
        d, alto = dims[0], dims[1]
    fija = tipo == "fija"
    r = d / 2
    hf = alto - d
    base = _sum(o, _mul(u, cx), _mul(v, cy), _mul(fuera, ex * 2.2 - hundir))
    L = lambda a, b, c: _sum(base, _mul(u, a), _mul(v, b), _mul(fuera, c))   # coords de rueda_3d
    c_placa = "resalte" if resalta else "rueda_placa"
    c_horq = "resalte" if resalta else "rueda_horq"
    k.caja(L(-pl[0] / 2, -pl[1] / 2, 0), u, v, fuera, pl[0], pl[1], 4, c_placa, ComponentLayer.BASE_ALU, "Rueda")
    nombre = "Rueda fija" if fija else "Rueda"
    za = 4
    if not fija:
        hg = max(hf - 4, 1) * 0.35
        k.cilindro(L(0, 0, 4 + hg / 2), fuera, u, v, pl[1] * 0.3, hg, c_horq, ComponentLayer.BASE_ALU, "Rueda")
    eje = 0.0 if fija else r * 0.35          # la giratoria lleva el eje corrido (avance)
    ze = alto - r
    for s_ in (-1, 1):   # horquilla: de la placa al eje (hull de rueda_3d)
        y0, y1 = s_ * r * 0.55 - 1.5, s_ * r * 0.55 + 1.5
        xa0, xa1 = (-r * 0.45, r * 0.45) if fija else (-r * 0.2, r * 0.4)
        k.hexaedro([L(xa0, y0, za), L(xa1, y0, za), L(xa1, y1, za), L(xa0, y1, za),
                    L(eje - 6, y0, ze + 6), L(eje + 6, y0, ze + 6), L(eje + 6, y1, ze + 6),
                    L(eje - 6, y1, ze + 6)], c_horq, ComponentLayer.BASE_ALU, nombre)
    k.cilindro(L(eje, 0, alto - r), v, u, fuera, r, r * 0.8, "rueda", ComponentLayer.BASE_ALU, nombre)
    if freno:
        k.caja(L(eje + r * 0.7, -6, alto - r * 1.4), u, v, fuera, 10, 12, 6, "freno",
               ComponentLayer.BASE_ALU, "Freno")


# ---- herrajes con su forma (coordenadas del panel: u ancho, v alto, n hacia adentro) ----

def _remache(k: _Constructor, centro: Vec, eje: Vec, a: Vec, b: Vec, r: float = 2.6) -> None:
    """Cabeza de remache: disco bajo apoyado en `centro`, hacia `eje`."""
    k.cilindro(_sum(centro, _mul(eje, 0.5)), eje, a, b, r, 1.0, "remache", ComponentLayer.BASE_ALU, "Remache", lados=8)


def _cierre_mariposa(k: _Constructor, o: Vec, u: Vec, v: Vec, n: Vec, x: float, ys, s: float, col: str) -> None:
    """Cierre mariposa embutido: placa con cazoleta y la mariposa encima."""
    fuera = _mul(n, -1)
    y0, y1 = min(ys), max(ys)
    a = 50.0
    P = lambda i, j, h: _sum(o, _mul(u, i), _mul(v, j), _mul(fuera, s + h))
    k.caja(P(x - a / 2, y0, 1.5), u, v, n, a, y1 - y0, 1.5, col, ComponentLayer.BASE_ALU, "Cierre")
    yc = y0 + (y1 - y0) * 0.42
    k.cilindro(P(x, yc, 3.5), fuera, u, v, a * 0.34, 4, "herraje", ComponentLayer.BASE_ALU, "Cierre", lados=20)
    # mariposa: dos alas en rombo sobre el eje
    for sx in (-1, 1):
        k.hexaedro([P(x, yc - 4, 5.5), P(x + sx * a * 0.3, yc - 2, 5.5), P(x + sx * a * 0.3, yc + 2, 5.5), P(x, yc + 4, 5.5),
                    P(x, yc - 4, 8), P(x + sx * a * 0.3, yc - 2, 7.5), P(x + sx * a * 0.3, yc + 2, 7.5), P(x, yc + 4, 8)],
                   col, ComponentLayer.BASE_ALU, "Cierre")
    k.cilindro(P(x, yc, 8.5), fuera, u, v, 5, 1.5, col, ComponentLayer.BASE_ALU, "Cierre", lados=12)


def _gancho_cierre(k: _Constructor, o: Vec, u: Vec, v: Vec, n: Vec, x: float, ys, s: float, col: str) -> None:
    """Contraparte del cierre en la tapa: placa con el gancho."""
    fuera = _mul(n, -1)
    y0, y1 = min(ys), max(ys)
    a = 44.0
    P = lambda i, j, h: _sum(o, _mul(u, i), _mul(v, j), _mul(fuera, s + h))
    k.caja(P(x - a / 2, y0, 1.5), u, v, n, a, y1 - y0, 1.5, col, ComponentLayer.BASE_ALU, "Cierre")
    ym = (y0 + y1) / 2
    k.caja(P(x - a * 0.25, ym - 4, 6), u, v, n, a * 0.5, 8, 4.5, col, ComponentLayer.BASE_ALU, "Cierre")
    for sx in (-1, 1):
        k.caja(P(x + sx * a * 0.25 - 2, ym - 5, 6), u, v, n, 4, 10, 4.5, "herraje", ComponentLayer.BASE_ALU, "Cierre")


def _bisagra(k: _Constructor, o: Vec, u: Vec, v: Vec, n: Vec, x: float, ys, d: float, s: float, col: str) -> None:
    """Bisagra: hoja atornillada al panel y el nudo (eje) en la línea de cierre."""
    fuera = _mul(n, -1)
    y0, y1 = min(ys), max(ys)
    a = 60.0
    P = lambda i, j, h: _sum(o, _mul(u, i), _mul(v, j), _mul(fuera, s + h))
    k.caja(P(x - a / 2, y0, 1.5), u, v, n, a, y1 - y0, 1.5, col, ComponentLayer.BASE_ALU, "Bisagra")
    yn = y1 if d > 0 else y0
    k.cilindro(P(x, yn, 4.5), u, v, fuera, 4.5, a * 0.9, col, ComponentLayer.BASE_ALU, "Bisagra", lados=12)
    for i in (-0.3, 0.3):
        _remache(k, P(x + a * i, (y0 + y1) / 2, 1.5), fuera, u, v, 2.4)


def _manija_embutida(k: _Constructor, o: Vec, u: Vec, v: Vec, n: Vec, x0: float, y0: float, x1: float, y1: float,
                     col: str) -> None:
    """Manija embutida: reborde alrededor del calado, cubeta hacia adentro y el asa (a lo largo
    del lado más largo del calado)."""
    if y1 - y0 > x1 - x0:
        _manija_embutida(k, o, v, u, n, y0, x0, y1, x1, col)
        return
    fuera = _mul(n, -1)
    P = lambda i, j, h: _sum(o, _mul(u, i), _mul(v, j), _mul(fuera, h))
    ala, e, prof = 10.0, 1.5, 38.0
    for a0, b0, aw, bh in ((x0 - ala, y0 - ala, x1 - x0 + 2 * ala, ala), (x0 - ala, y1, x1 - x0 + 2 * ala, ala),
                           (x0 - ala, y0, ala, y1 - y0), (x1, y0, ala, y1 - y0)):
        k.caja(P(a0, b0, 2), u, v, n, aw, bh, 2, col, ComponentLayer.BASE_ALU, "Manija")
    for a0, b0, aw, bh in ((x0, y0, x1 - x0, e), (x0, y1 - e, x1 - x0, e), (x0, y0, e, y1 - y0), (x1 - e, y0, e, y1 - y0)):
        k.caja(P(a0, b0, 0), u, v, n, aw, bh, prof, "plato", ComponentLayer.BASE_ALU, "Manija")
    k.caja(_sum(P(x0, y0, 0), _mul(n, prof - e)), u, v, n, x1 - x0, y1 - y0, e, "plato", ComponentLayer.BASE_ALU, "Manija")
    # asa: barra a lo ancho, arriba de la cubeta, con sus dos soportes
    ya = y1 - (y1 - y0) * 0.3
    largo = (x1 - x0) * 0.8
    k.cilindro(_sum(P((x0 + x1) / 2, ya, 0), _mul(n, 8)), u, v, fuera, 6, largo, col, ComponentLayer.BASE_ALU,
               "Manija", lados=12)
    for xs_ in ((x0 + x1) / 2 - largo / 2, (x0 + x1) / 2 + largo / 2 - 6):
        k.caja(_sum(P(xs_, ya - 6, 0), _mul(n, 2)), u, v, n, 6, 12, 12, col, ComponentLayer.BASE_ALU, "Manija")


def _manija_superficie(k: _Constructor, o: Vec, u: Vec, v: Vec, n: Vec, x: float, y: float, ancho: float,
                       col: str) -> None:
    """Asa de superficie: dos soportes atornillados y la barra entre ellos."""
    fuera = _mul(n, -1)
    P = lambda i, j, h: _sum(o, _mul(u, i), _mul(v, j), _mul(fuera, h))
    for xs_ in (x - ancho / 2, x + ancho / 2 - 22):
        k.caja(P(xs_, y - 15, 3), u, v, n, 22, 30, 3, col, ComponentLayer.BASE_ALU, "Manija")
        k.caja(P(xs_ + 4, y - 7, 14), u, v, n, 14, 14, 11, col, ComponentLayer.BASE_ALU, "Manija")
    k.cilindro(P(x, y, 10), u, v, fuera, 7, ancho - 30, "rueda", ComponentLayer.BASE_ALU, "Manija", lados=14)


def tono(datos: Optional[dict], defecto: str) -> str:
    """Color de un herraje según su acabado (zincado o negro); `defecto` si el catálogo no lo dice."""
    return ACABADOS.get(str((datos or {}).get("acabado") or ""), defecto)


def _tono(geo: dict, uso: str) -> str:
    """El color del herraje que ponen las reglas: "manija", "cierre" o "esquinero:REF"."""
    datos = {"acabado": (geo.get("acabados") or {}).get(uso)}
    return tono(datos, "cierre" if uso == "cierre" else "herraje")


def _de_reglas(geo: dict, uso: str, rueda: bool = False):
    """(nombre, modelo, orientación, medidas) del modelo STEP de un herraje que ponen las reglas, o
    None si el artículo elegido no tiene (va simplificado)."""
    art = (geo.get("modelos") or {}).get(uso)
    if not art:
        return None
    from . import modelos3d, step_leer
    try:
        info = modelos3d.del_articulo(art["datos"], liviano=True, rueda=rueda,
                                     colores=modelos3d.usa_colores(art["datos"]))
    except (step_leer.ErrorStep, OSError):
        return None
    return (art["nombre"],) + info + (modelos3d.usa_colores(art["datos"]),) if info else None


def _modelo_en_cara(k: _Constructor, art, centro: Vec, u: Vec, v: Vec, fuera: Vec, color: str,
                    hueco: Optional[Tuple[float, float]] = None, parte: str = "") -> None:
    """Pone el modelo de una regla apoyado en `centro`, con lo alto hacia `v`. Con `hueco` (ancho y
    alto del calado o de la placa) lo gira 90° si hace falta para que el lado largo coincida."""
    import numpy as np
    nombre, mod, orient, med, colores = art
    if hueco and abs(hueco[0] - hueco[1]) > 1 and abs(med[0] - med[1]) > 1 and \
            (hueco[0] > hueco[1]) != (med[0] > med[1]):
        u, v = v, u
    A, B, C = (np.array(x, dtype=float) for x in (u, v, fuera))
    if float(np.dot(np.cross(A, B), C)) < 0:     # siempre derecho, nunca espejado
        A = -A
    local = np.eye(4)
    local[:3, 0], local[:3, 1], local[:3, 2], local[:3, 3] = A, B, C, centro
    k.modelo(mod, orient, local, color, ComponentLayer.BASE_ALU, nombre, parte, colores)


def _centro_cierre(datos: dict) -> float:
    """Del centro del calado de un cierre de dos mitades a la junta (negativo: queda del lado del cuerpo)."""
    return float(datos["corte_tapa"]) - float(datos["corte"][1]) / 2


def _lugar_cierre(geo: dict, tipo: str, s: float, muesca=None) -> Tuple[float, float]:
    """(alto, saliente) del centro del modelo de un cierre o bisagra respecto de su marca en el
    cuerpo: uno embutido va en su calado; los de superficie, sobre el perfil, centrados en la junta."""
    datos = geo["modelos"][tipo]["datos"]
    if muesca is not None:      # de dos mitades: el calado cruza la junta
        return geo["cierre_m_alto"] + _centro_cierre(datos), s     # apoyado sobre el perfil
    if tipo == "cierre" and datos.get("tipo") == "embutido" and datos.get("corte"):
        return -2.0 - float(datos["corte"][1]) / 2, 0.0
    return geo["cierre_m_alto"], s


def _esquinero_modelo(k: _Constructor, geo: dict, ref: str, o: Vec, a: Vec, b: Vec, c: Vec, color: str) -> bool:
    """El modelo STEP de un esquinero en la esquina `o` (cruce de las caras donde apoya)."""
    import numpy as np
    art = _de_reglas(geo, "esquinero:" + ref) if ref else None
    if art is None:
        return False
    from . import modelos3d
    chapa = 1.5
    local = modelos3d.colocar_esquinero(art[1].malla, _sum(o, _mul(_sum(a, b, c), chapa)), (a, b, c))
    k.modelo(art[1], np.eye(4), local, color, ComponentLayer.BASE_ALU, art[0], colores=art[4])
    return True


def _herraje_con_modelo(k: _Constructor, o: Vec, u: Vec, v: Vec, fuera: Vec, h, color: str, capa: int,
                        saliente: float = 0.0) -> bool:
    """El modelo STEP del herraje en su lugar; False si no se pudo cargar (va simplificado)."""
    import numpy as np
    from . import modelos3d, step_leer
    colores = modelos3d.usa_colores(h.datos, h.categoria)
    try:
        info = modelos3d.del_articulo(h.datos, rueda=h.forma == "rueda", colores=colores)
    except (step_leer.ErrorStep, OSError):
        return False
    if info is None:
        return False
    mod, orient, _medidas = info
    (ax, ay), (bx, by) = h.modelo_ejes
    A = np.array(_sum(_mul(u, ax), _mul(v, ay)))
    B = np.array(_sum(_mul(u, bx), _mul(v, by)))
    C = np.array(fuera, dtype=float)
    # la vista de algunas caras (la de abajo) es un espejo: el modelo va derecho igual,
    # salvo que se pida espejado
    derecho = float(np.dot(np.cross(A, B), C)) > 0
    if derecho == bool(getattr(h.fila, "espejo", False)):
        A = -A
    cx, cy = h.modelo_centro
    local = np.eye(4)
    local[:3, 0], local[:3, 1], local[:3, 2] = A, B, C
    local[:3, 3] = _sum(o, _mul(u, cx), _mul(v, cy), _mul(fuera, saliente))
    k.modelo(mod, orient, local, color, capa, h.nombre, colores=colores)
    return True


def _herraje_manual(k: _Constructor, geo: dict, o: Vec, u: Vec, v: Vec, n: Vec, h, resalte: Optional[str],
                    ex: float, saliente: float = 0.0) -> None:
    """Herraje puesto a mano que no sale de un calado ni de una marca de cierre: piezas de
    superficie, pies, ruedas, asas de superficie y placas de logo."""
    fuera = _mul(n, -1)
    P = lambda i, j, z: _sum(o, _mul(u, i), _mul(v, j), _mul(fuera, z))
    x0, y0 = h.px - h.pw / 2, h.py - h.ph / 2
    col = resalte or tono(h.datos, "herraje")
    capa = ComponentLayer.BASE_ALU
    if getattr(h, "modelo", ""):
        if _herraje_con_modelo(k, o, u, v, fuera, h, col, capa,
                               saliente if any(c.borde for c in h.calados) else 0.0):
            return
    if h.forma == "rueda":
        d = h.datos
        o = _sum(o, _mul(fuera, (geo.get("rueda_tira") or {}).get(f"mano:{h.indice}", 0.0)))
        g2 = dict(geo, rueda_placa=list(d.get("placa") or [h.pw, h.ph]),
                  rueda_diametro=float(d.get("diametro", 100)), rueda_alto=float(d.get("alto", 0)),
                  rueda_dims=None, modelos=None)
        if h.giro_panel % 180:
            _rueda(k, g2, o, v, u, fuera, h.py, h.px, bool(d.get("freno")), ex, "fija" if d.get("tipo") == "fija" else "")
        else:
            _rueda(k, g2, o, u, v, fuera, h.px, h.py, bool(d.get("freno")), ex, "fija" if d.get("tipo") == "fija" else "")
    elif h.forma == "pie":
        alto = float(h.datos.get("alto", 15))
        k.cilindro(P(h.px, h.py, alto / 2), fuera, u, v, h.pw / 2, alto, col, capa, h.nombre, lados=16)
    elif h.forma == "manija_sup":
        if h.pw >= h.ph:
            _manija_superficie(k, o, u, v, n, h.px, h.py, h.pw, col)
        else:
            _manija_superficie(k, o, v, u, n, h.py, h.px, h.ph, col)
    elif h.forma == "conector":
        # brida por fuera, el frente del conector un poco saliente y el cuerpo hacia adentro
        d = h.datos
        corte = d.get("corte") or [24, 24]
        cw, ch = (corte[1], corte[0]) if h.giro_panel % 180 else (corte[0], corte[1])
        cw, ch = float(cw), float(ch)
        fondo = float(d.get("fondo", 30) or 0)
        k.caja(P(x0, y0, 0), u, v, fuera, h.pw, h.ph, 2.0, resalte or "rack_frente", capa, h.nombre)
        if d.get("forma", "redondo") == "redondo":
            r = min(cw, ch) / 2
            k.cilindro(P(h.px, h.py, 3.5), fuera, u, v, r - 1.5, 3.0, resalte or "herraje", capa, h.nombre, lados=20)
            if fondo > 0:
                k.cilindro(P(h.px, h.py, -fondo / 2), fuera, u, v, r - 0.5, fondo, resalte or "rack_frente", capa, h.nombre,
                           lados=20)
        else:
            k.caja(P(h.px - cw / 2 + 1.5, h.py - ch / 2 + 1.5, 2.0), u, v, fuera, cw - 3, ch - 3, 1.5,
                   resalte or "herraje", capa, h.nombre)
            if fondo > 0:
                k.caja(P(h.px - cw / 2 + 0.5, h.py - ch / 2 + 0.5, -fondo), u, v, fuera, cw - 1, ch - 1, fondo,
                       resalte or "rack_frente", capa, h.nombre)
    elif h.forma == "logo":
        grabado = h.fila.modo == "grabado"
        z = 0.2
        if not grabado:
            k.caja(P(x0, y0, 0), u, v, fuera, h.pw, h.ph, 1.5, resalte or "cierre", capa, h.nombre)
            z = 1.6
        trazo = max(min(h.pw, h.ph) / 120, 0.6)
        color_t = resalte or ("plato" if grabado else "herraje")
        for linea in h.lineas_panel:
            for (a, b), (c, d) in zip(linea, linea[1:]):
                L = math.hypot(c - a, d - b)
                if L < 1e-6:
                    continue
                # cada trazo es una barra fina sobre la cara (un sólido, también para el STEP)
                tx, ty = (c - a) / L, (d - b) / L
                dir_ = _sum(_mul(u, tx), _mul(v, ty))
                perp = _sum(_mul(u, -ty), _mul(v, tx))
                k.caja(_sum(P(a, b, z), _mul(perp, -trazo / 2)), dir_, perp, fuera, L, trazo, 0.3, color_t, capa,
                       h.nombre)
    else:
        alto = 8.0 if h.categoria != "tope" else 12.0
        k.caja(P(x0, y0, 0), u, v, fuera, h.pw, h.ph, alto, col, capa, h.nombre)
