"""Contorno de un equipo sacado de una foto, para el calado de la espuma.

El equipo se apoya en una hoja blanca de medida conocida (A4, A3, un cartón blanco...) y se saca la
foto desde arriba. Las cuatro esquinas de la hoja dan la escala y corrigen la perspectiva; lo que no
tiene el color del papel es el equipo.

- `buscar_hoja` propone las esquinas (en píxeles de la foto).
- `enderezar` pasa la foto al plano de la hoja, con una escala fija en mm.
- `separar` da la máscara del equipo y `trazar`, su contorno en mm.
- `guardar_svg` / `guardar_dxf` lo dejan en un archivo que lee formas_espuma.

La foto ve el canto de arriba del equipo, que está más cerca de la cámara que la hoja: el contorno sale
algo más grande. `Contorno.escalado` lo lleva a la medida real tomada con calibre.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

Punto = Tuple[float, float]
HOJAS: Dict[str, Tuple[float, float]] = {"A4": (297.0, 210.0), "A3": (420.0, 297.0), "Carta": (279.4, 215.9),
                                         "Oficio": (355.6, 215.9)}
MM_POR_PIXEL = 0.5


class ErrorContorno(ValueError):
    pass


@dataclass
class Contorno:
    """Polígonos en mm (el primero es el de afuera; los demás, agujeros), con la y hacia arriba."""
    poligonos: List[List[Punto]]

    @property
    def medida(self) -> Tuple[float, float]:
        p = np.array(self.poligonos[0])
        a = p.max(axis=0) - p.min(axis=0)
        return float(a[0]), float(a[1])

    def escalado(self, largo: float) -> "Contorno":
        """El mismo contorno con su lado más largo de `largo` mm."""
        k = largo / max(self.medida)
        return Contorno([[(x * k, y * k) for x, y in p] for p in self.poligonos])


# ---------------------------------------------------------------------------
# Imagen
# ---------------------------------------------------------------------------

def abrir(ruta: str, maximo: int = 2400) -> np.ndarray:
    """La foto en RGB (alto x ancho x 3), derecha según su EXIF y achicada si hace falta."""
    from PySide6.QtCore import QSize
    from PySide6.QtGui import QImage, QImageReader
    lector = QImageReader(ruta)
    lector.setAutoTransform(True)
    lector.setAutoDetectImageFormat(True)
    t = lector.size()
    if t.isValid() and max(t.width(), t.height()) > maximo:
        k = maximo / max(t.width(), t.height())
        lector.setScaledSize(QSize(round(t.width() * k), round(t.height() * k)))
    im = lector.read()
    if im.isNull():
        raise ErrorContorno(f"no se pudo abrir la foto ({lector.errorString()}). Si es .heic, exportala como JPG")
    im = im.convertToFormat(QImage.Format.Format_RGB888)
    return np.frombuffer(im.constBits(), np.uint8).reshape(im.height(), im.bytesPerLine())[:, :im.width() * 3] \
        .reshape(im.height(), im.width(), 3).copy()


def otsu(v: np.ndarray) -> float:
    """Umbral que mejor separa los valores (0 a 255) en dos grupos."""
    h = np.bincount(np.clip(v, 0, 255).astype(np.uint8).ravel(), minlength=256).astype(float)
    n = np.cumsum(h)
    s = np.cumsum(h * np.arange(256))
    with np.errstate(divide="ignore", invalid="ignore"):
        var = (s[-1] * n / n[-1] - s) ** 2 / (n * (n[-1] - n))
    var = np.nan_to_num(var, nan=0.0, posinf=0.0)
    mejores = np.flatnonzero(var >= var.max() * (1 - 1e-9))
    return float(mejores.mean()) + 0.5


def _manchas(m: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    """(etiqueta de cada píxel, cantidad por etiqueta); 0 = fondo. Vecindad de 4, por tramos de fila."""
    alto, ancho = m.shape
    borde = np.zeros((alto, ancho + 2), np.int8)
    borde[:, 1:-1] = m
    d = np.diff(borde, axis=1)
    fi, ini = np.nonzero(d == 1)
    _, fin = np.nonzero(d == -1)
    padre = list(range(len(fi)))

    def raiz(i: int) -> int:
        while padre[i] != i:
            padre[i] = padre[padre[i]]
            i = padre[i]
        return i
    desde = np.searchsorted(fi, np.arange(alto + 1))
    a_, b_ = ini.tolist(), fin.tolist()
    for f in range(1, alto):
        i, j = int(desde[f - 1]), int(desde[f])
        fi_, fj_ = int(desde[f]), int(desde[f + 1])
        while i < fi_ and j < fj_:
            if a_[i] < b_[j] and a_[j] < b_[i]:
                ri, rj = raiz(i), raiz(j)
                if ri != rj:
                    padre[max(ri, rj)] = min(ri, rj)
            if b_[i] < b_[j]:
                i += 1
            else:
                j += 1
    raices = np.array([raiz(i) for i in range(len(fi))], dtype=int)
    _, nums = np.unique(raices, return_inverse=True) if len(raices) else (None, raices)
    et = np.zeros((alto, ancho + 1), np.int32)
    np.add.at(et, (fi, ini), nums + 1)
    np.add.at(et, (fi, fin), -(nums + 1))
    et = np.cumsum(et, axis=1)[:, :-1]
    return et, np.bincount(et.ravel(), minlength=1)


def _suavizar(m: np.ndarray, radio: int = 2) -> np.ndarray:
    """Mayoría en una ventana de 2·radio+1: saca pelusa y dientes."""
    n = 2 * radio + 1
    p = np.pad(m.astype(np.int32), radio, mode="edge")
    c = np.pad(p.cumsum(0).cumsum(1), ((1, 0), (1, 0)))
    return (c[n:, n:] - c[:-n, n:] - c[n:, :-n] + c[:-n, :-n]) * 2 > n * n


def _rellenar(m: np.ndarray) -> np.ndarray:
    """Sin los agujeros: todo lo que el fondo de afuera no alcanza."""
    et, _ = _manchas(~m)
    afuera = np.unique(np.concatenate([et[0], et[-1], et[:, 0], et[:, -1]]))
    return ~np.isin(et, afuera[afuera > 0])


# ---------------------------------------------------------------------------
# La hoja
# ---------------------------------------------------------------------------

def _hull(p: np.ndarray) -> np.ndarray:
    from .herrajes_manuales import _envolvente
    return np.array(_envolvente([tuple(map(float, q)) for q in p]))


def buscar_hoja(im: np.ndarray) -> Optional[List[Punto]]:
    """Esquinas de la hoja en la foto, en orden alrededor; None si no se encontró."""
    from .formas_espuma import simplificar
    paso = max(1, max(im.shape[:2]) // 500)
    chica = im[::paso, ::paso].astype(np.float32)
    claro = chica.min(axis=2)           # el papel es claro en los tres colores
    m = _suavizar(claro > otsu(claro), 1)
    et, n = _manchas(m)
    if len(n) < 2:
        return None
    n[0] = 0
    cual = int(n.argmax())
    if n[cual] < 0.05 * m.size:
        return None
    fi, co = np.nonzero(et == cual)
    # alcanza con la primera y la última de cada fila
    pts = []
    for f in np.unique(fi):
        c = co[fi == f]
        pts += [(c.min(), f), (c.max() + 1, f)]
        pts += [(c.min(), f + 1), (c.max() + 1, f + 1)]
    h = np.array(simplificar([tuple(q) for q in _hull(np.array(pts))], 1.5))
    if len(h) < 4:
        return None
    if len(h) > 40:
        h = h[np.linspace(0, len(h) - 1, 40).astype(int)]
    mejor, esquinas = 0.0, None         # el cuadrilátero más grande que entra en la mancha
    k = len(h)
    X, Y = h[:, 0], h[:, 1]
    cruz = X[:, None] * Y[None, :] - X[None, :] * Y[:, None]
    for a in range(k - 3):
        for c in range(a + 2, k - 1):
            b = np.arange(a + 1, c)
            d = np.arange(c + 1, k)
            ab = np.abs(cruz[a, b] + cruz[b, c] + cruz[c, a])
            cd = np.abs(cruz[a, c] + cruz[c, d] + cruz[d, a])
            ar = ab.max() + cd.max()
            if ar > mejor:
                mejor, esquinas = ar, (a, int(b[ab.argmax()]), c, int(d[cd.argmax()]))
    if esquinas is None:
        return None
    lados = _afinar(np.array(ordenar([tuple(h[i]) for i in esquinas])), et == cual)
    # el píxel i de la foto chica es el i·paso de la grande
    return ordenar([(float((x - 0.5) * paso + 0.5), float((y - 0.5) * paso + 0.5)) for x, y in lados])


def _afinar(esq: np.ndarray, m: np.ndarray) -> np.ndarray:
    """Las esquinas, donde se cruzan las rectas que mejor siguen cada canto (las puntas se ven redondeadas)."""
    lazos = _lazos(m)
    borde = max(lazos, key=len) + 0.0
    borde = (borde + np.roll(borde, -1, axis=0)) / 2        # el medio de cada lado de píxel
    rectas = []
    for i in range(4):
        a, b = esq[i], esq[(i + 1) % 4]
        L = float(np.hypot(*(b - a)))
        d = (b - a) / max(L, 1e-9)
        t, s = (borde - a) @ d, (borde - a) @ np.array([-d[1], d[0]])
        q = borde[(t > 0.08 * L) & (t < 0.92 * L) & (np.abs(s) < 0.02 * L + 2)]
        if len(q) < 8:
            return esq
        c = q.mean(axis=0)
        rectas.append((c, np.linalg.svd(q - c, full_matrices=False)[2][0]))
    out = []
    for i in range(4):
        (c1, d1), (c2, d2) = rectas[i - 1], rectas[i]
        A = np.array([d1, -d2]).T
        if abs(np.linalg.det(A)) < 0.1:
            return esq
        out.append(c1 + d1 * np.linalg.solve(A, c2 - c1)[0])
    out = np.array(out)
    return out if np.abs(out - esq).max() < 0.05 * max(m.shape) else esq


def ordenar(esq: Sequence[Punto]) -> List[Punto]:
    """Arriba a la izquierda, arriba a la derecha, abajo a la derecha y abajo a la izquierda (como se ven)."""
    cx, cy = sum(p[0] for p in esq) / 4, sum(p[1] for p in esq) / 4
    v = sorted(esq, key=lambda p: math.atan2(p[1] - cy, p[0] - cx))
    i = min(range(4), key=lambda j: v[j][0] + v[j][1])
    return v[i:] + v[:i]


def hoja_acostada(esq: Sequence[Punto]) -> bool:
    """True si en la foto el lado largo de la hoja va a lo ancho."""
    L = [math.dist(esq[i], esq[(i + 1) % 4]) for i in range(4)]
    return L[0] + L[2] >= L[1] + L[3]


def _homografia(de: Sequence[Punto], a: Sequence[Punto]) -> np.ndarray:
    A, b = [], []
    for (x, y), (u, v) in zip(de, a):
        A += [[x, y, 1, 0, 0, 0, -u * x, -u * y], [0, 0, 0, x, y, 1, -v * x, -v * y]]
        b += [u, v]
    try:
        h = np.linalg.solve(np.array(A, float), np.array(b, float))
    except np.linalg.LinAlgError as e:
        raise ErrorContorno("las esquinas de la hoja no forman un cuadrilátero") from e
    return np.append(h, 1.0).reshape(3, 3)


def enderezar(im: np.ndarray, esq: Sequence[Punto], ancho: float, alto: float,
              escala: float = MM_POR_PIXEL) -> np.ndarray:
    """La hoja vista de frente: ancho x alto mm a `escala` mm por píxel."""
    H = _homografia([(0, 0), (ancho, 0), (ancho, alto), (0, alto)], esq)
    W_, H_ = round(ancho / escala), round(alto / escala)
    x, y = np.meshgrid((np.arange(W_) + 0.5) * escala, (np.arange(H_) + 0.5) * escala)
    q = H[:, 0, None, None] * x + H[:, 1, None, None] * y + H[:, 2, None, None]
    # el centro del píxel (0, 0) de la foto está en (0,5; 0,5)
    px = np.clip(q[0] / q[2] - 0.5, 0, im.shape[1] - 1.001)
    py = np.clip(q[1] / q[2] - 0.5, 0, im.shape[0] - 1.001)
    x0, y0 = px.astype(int), py.astype(int)
    fx, fy = (px - x0)[..., None], (py - y0)[..., None]
    f = im.astype(np.float32)
    out = (f[y0, x0] * (1 - fx) + f[y0, x0 + 1] * fx) * (1 - fy) + (f[y0 + 1, x0] * (1 - fx) + f[y0 + 1, x0 + 1] * fx) * fy
    return out.astype(np.uint8)


# ---------------------------------------------------------------------------
# El equipo
# ---------------------------------------------------------------------------

def separar(hoja: np.ndarray, sensibilidad: float = 0.0, agujeros: bool = False,
            escala: float = MM_POR_PIXEL) -> np.ndarray:
    """Máscara de lo que hay sobre el papel. `sensibilidad` de -1 (sólo lo muy distinto) a 1."""
    alto, ancho = hoja.shape[:2]
    margen = max(2, round(3 / escala))          # el canto de la hoja no cuenta
    f = hoja.astype(np.float32)
    # el papel: un plano por color ajustado a lo claro, así una luz pareja de costado no molesta
    yy, xx = np.mgrid[0:alto, 0:ancho]
    A = np.stack([np.ones(alto * ancho), xx.ravel() / ancho, yy.ravel() / alto], axis=1)
    muestra = np.zeros((alto, ancho), bool)
    muestra[margen:-margen:4, margen:-margen:4] = True
    anillo = np.zeros((alto, ancho), bool)
    a = max(margen + 2, round(min(alto, ancho) * 0.08))
    anillo[margen:-margen, margen:-margen] = True
    anillo[a:-a, a:-a] = False
    claro = f.min(axis=2)
    base = np.median(claro[anillo])
    papel = muestra & (claro > base - 40)
    for _ in range(3):
        idx = papel.ravel()
        if idx.sum() < 50:
            raise ErrorContorno("no se reconoce el papel: revisá las esquinas de la hoja")
        coef, *_ = np.linalg.lstsq(A[idx], f.reshape(-1, 3)[idx], rcond=None)
        dif = np.abs(f - (A @ coef).reshape(alto, ancho, 3)).max(axis=2)
        papel = muestra & (dif < 22)
    dentro = dif[margen:-margen, margen:-margen]
    if dentro.max() < 30:
        raise ErrorContorno("no se ve ningún equipo sobre la hoja")
    u = float(np.clip(otsu(dentro), 18, 90)) * 2.0 ** (-sensibilidad)
    m = dif > u
    m[:margen] = m[-margen:] = False
    m[:, :margen] = m[:, -margen:] = False
    m = _suavizar(m, max(1, round(1 / escala)))
    et, n = _manchas(m)
    if len(n) < 2:
        raise ErrorContorno("no se ve ningún equipo sobre la hoja: subí la sensibilidad")
    n[0] = 0
    m = et == int(n.argmax())
    llena = _rellenar(m)
    if agujeros:        # sólo los de verdad: los reflejos son chicos
        et, n = _manchas(llena & ~m)
        grandes = np.flatnonzero(n * escala * escala > 100)
        llena &= ~np.isin(et, grandes[grandes > 0])
    return llena


def toca_el_borde(m: np.ndarray, escala: float = MM_POR_PIXEL) -> bool:
    g = round(5 / escala)
    return bool(m[:g].any() or m[-g:].any() or m[:, :g].any() or m[:, -g:].any())


def _lazos(m: np.ndarray) -> List[np.ndarray]:
    """Los bordes de la máscara, siguiendo los lados de los píxeles (x, y)."""
    p = np.pad(m, 1).astype(bool)
    sig: Dict[Tuple[int, int], List[Tuple[int, int]]] = {}

    def lados(cual: np.ndarray, a: Tuple[int, int], b: Tuple[int, int]) -> None:
        for y, x in zip(*(c.tolist() for c in np.nonzero(cual))):
            sig.setdefault((x + a[0] - 1, y + a[1] - 1), []).append((x + b[0] - 1, y + b[1] - 1))
    nada = np.zeros_like(p)
    arr, aba, izq, der = nada.copy(), nada.copy(), nada.copy(), nada.copy()
    arr[1:] = p[1:] & ~p[:-1]
    aba[:-1] = p[:-1] & ~p[1:]
    izq[:, 1:] = p[:, 1:] & ~p[:, :-1]
    der[:, :-1] = p[:, :-1] & ~p[:, 1:]
    lados(arr, (0, 0), (1, 0))
    lados(der, (1, 0), (1, 1))
    lados(aba, (1, 1), (0, 1))
    lados(izq, (0, 1), (0, 0))
    out = []
    while sig:
        ini = next(iter(sig))
        lazo, q = [], ini
        while True:
            lazo.append(q)
            ops = sig[q]
            n = ops.pop()
            if not ops:
                del sig[q]
            q = n
            if q == ini:
                break
        out.append(np.array(lazo, float))
    return out


def trazar(m: np.ndarray, escala: float = MM_POR_PIXEL, tolerancia: float = 0.25) -> Contorno:
    """Contorno de la máscara en mm: suavizado y con pocos puntos."""
    from .formas_espuma import simplificar
    alto = m.shape[0]
    polis = []
    for l in _lazos(m):
        if len(l) < 12:
            continue
        n = 2 * max(1, round(1.0 / escala)) + 1         # promedio de 2 mm de recorrido: saca el escalonado
        c = np.concatenate([l[-(n // 2):], l, l[:n // 2]])
        suave = np.stack([np.convolve(c[:, i], np.ones(n) / n, mode="valid") for i in (0, 1)], axis=1)
        p = [(float(x) * escala, float(alto - y) * escala) for x, y in suave]
        p = simplificar(p, tolerancia)
        if len(p) >= 3:
            polis.append([(round(x, 2), round(y, 2)) for x, y in p])
    if not polis:
        raise ErrorContorno("no se pudo seguir el contorno")
    polis.sort(key=lambda p: -abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(p, p[1:] + p[:1]))))
    x0, y0 = min(x for x, _ in polis[0]), min(y for _, y in polis[0])
    return Contorno([[(round(x - x0, 2), round(y - y0, 2)) for x, y in p] for p in polis])


# ---------------------------------------------------------------------------
# Archivos
# ---------------------------------------------------------------------------

def guardar_svg(c: Contorno, ruta: str) -> None:
    w, h = c.medida
    d = " ".join("M " + " L ".join(f"{x:.2f} {h - y:.2f}" for x, y in p) + " Z" for p in c.poligonos)
    with open(ruta, "w", encoding="utf-8") as f:
        f.write(f'<svg xmlns="http://www.w3.org/2000/svg" width="{w:.2f}mm" height="{h:.2f}mm" '
                f'viewBox="0 0 {w:.2f} {h:.2f}"><path d="{d}" fill="none" stroke="#000" stroke-width="0.2" '
                'fill-rule="evenodd"/></svg>\n')


def guardar_dxf(c: Contorno, ruta: str) -> None:
    e = ["0", "SECTION", "2", "HEADER", "9", "$INSUNITS", "70", "4", "0", "ENDSEC", "0", "SECTION", "2", "ENTITIES"]
    for p in c.poligonos:
        e += ["0", "POLYLINE", "8", "CONTORNO", "66", "1", "70", "1"]
        for x, y in p:
            e += ["0", "VERTEX", "8", "CONTORNO", "10", f"{x:.3f}", "20", f"{y:.3f}"]
        e += ["0", "SEQEND"]
    with open(ruta, "w", encoding="ascii") as f:
        f.write("\n".join(e + ["0", "ENDSEC", "0", "EOF"]) + "\n")


def guardar(c: Contorno, ruta: str) -> None:
    (guardar_svg if ruta.lower().endswith(".svg") else guardar_dxf)(c, ruta)
