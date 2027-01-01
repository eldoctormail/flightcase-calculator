"""Modelos 3D (STEP) de los herrajes propios del catálogo.

Un artículo del catálogo puede tener en ``datos``:

- ``modelo``: el archivo .step de la pieza. Al importarlo se copia a la carpeta de datos del
  usuario (``modelos_3d/``) y queda sólo el nombre; también puede ser una ruta completa.
- ``modelo_frente``: qué eje del modelo mira hacia afuera del case cuando la pieza está
  puesta: ``+Z`` (el que se usa si no se dice), ``-Z``, ``+X``, ``-X``, ``+Y`` o ``-Y``.
- ``modelo_adentro``: cuántos mm del modelo quedan metidos en la placa (un cierre embutido,
  un conector): 0 = la pieza apoya sobre la cara de afuera.
- ``modelo_giro``: grados (0, 90, 180 o 270) que se gira la pieza sobre la cara.
- ``modelo_color``: ``del modelo`` (los colores del archivo) o ``de la app`` (el del acabado o el de
  siempre). Sin decirlo, los accesorios (logos, piezas propias) llevan los del modelo y los demás no.

Al cargar un modelo, ``detectar`` propone el frente y lo que entra en la placa mirando la forma
de la pieza. El modelo se dibuja en los herrajes puestos a mano y en los que pone la app
(``de_las_reglas`` y ``colocar_esquinero``); si no hay modelo van simplificados.

Los modelos de Penn Elcom vienen con la app (``resources/modelos_3d``, comprimidos y con sus
triángulos ya calculados). La primera vez que se usa uno se copia a la carpeta del usuario; si ahí
ya hay un archivo con ese nombre, manda el del usuario.

Los triángulos de cada modelo se guardan al lado del .step (``.malla.npz``) para no volver a
calcularlos cada vez que se abre la app.
"""

from __future__ import annotations

import hashlib
import lzma
import os
import re
import shutil
import tempfile
import zipfile
from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

import numpy as np

from ..paths import bundled_resource, user_resource
from . import step_leer

CARPETA = "modelos_3d"
FRENTES = ("+Z", "-Z", "+X", "-X", "+Y", "-Y")
VERSION_CACHE = 3
FECHA_INCLUIDOS = 1704067200     # fecha de los modelos que vienen con la app (parte de la firma de su .malla.npz)
MAX_TRIANGULOS = 40000      # más que esto no hace falta para ver un herraje
MAX_LIVIANO = 5000          # para los herrajes que se repiten en el case (8 esquineros, 4 ruedas…)


def carpeta() -> str:
    return str(user_resource(CARPETA))


def ruta(nombre: str) -> str:
    """Ruta del archivo de un modelo (el nombre guardado en el catálogo)."""
    if not nombre:
        return ""
    if os.path.isabs(nombre):
        return nombre
    r = os.path.join(carpeta(), nombre)
    return r if os.path.exists(r) else _sacar_incluido(nombre, carpeta()) or r


def viene_con_la_app(nombre: str) -> bool:
    """True si el modelo es uno de los incluidos en el programa (y no uno que cargó el usuario)."""
    return os.path.basename(nombre) == nombre and os.path.exists(str(bundled_resource(CARPETA) / nombre) + ".xz")


def _sacar_incluido(nombre: str, destino: str) -> str:
    """Deja en `destino` un modelo de los que vienen con la app y devuelve su ruta ("" si no viene).
    Lleva una fecha fija para que valgan los triángulos ya calculados que lo acompañan."""
    origen = str(bundled_resource(CARPETA) / nombre)
    if os.path.basename(nombre) != nombre or not os.path.exists(origen + ".xz"):
        return ""
    r = os.path.join(destino, nombre)
    try:
        os.makedirs(destino, exist_ok=True)
        for sufijo in (".malla.npz", ".liviano.malla.npz"):
            if os.path.exists(origen + sufijo):
                shutil.copyfile(origen + sufijo, r + sufijo)
        # primero con otro nombre: así nadie lee un archivo a medio escribir
        fd, parcial = tempfile.mkstemp(dir=destino, suffix=".parcial")
        with os.fdopen(fd, "wb") as a, lzma.open(origen + ".xz") as de:
            shutil.copyfileobj(de, a)
        os.utime(parcial, (FECHA_INCLUIDOS, FECHA_INCLUIDOS))
        os.replace(parcial, r)
    except OSError:
        return ""
    return r


def _nombre_libre(base: str, datos: bytes) -> str:
    """Nombre para la copia: el de la pieza; si ya hay otro archivo distinto con ese nombre,
    se le agrega un pedacito del contenido."""
    base = re.sub(r"[^A-Za-z0-9._-]+", "_", base).strip("._") or "modelo"
    nombre = base + ".step"
    destino = ruta(nombre)      # también si es uno de los que vienen con la app: otros artículos lo usan
    if os.path.exists(destino):
        with open(destino, "rb") as f:
            if f.read() == datos:
                return nombre
        nombre = f"{base}_{hashlib.sha1(datos).hexdigest()[:6]}.step"
    return nombre


@dataclass
class Modelo:
    """Un modelo listo para ubicar: triángulos y aristas en mm, en las coordenadas del archivo."""
    ruta: str
    malla: step_leer.Malla

    @property
    def triangulos(self) -> int:
        return len(self.malla.triangulos)


_memoria: Dict[str, Tuple[Tuple[float, int], Modelo]] = {}


def _firma(r: str) -> Tuple[float, int]:
    st = os.stat(r)
    return (st.st_mtime, st.st_size)


def _guardar_cache(r: str, m: step_leer.Malla, firma: Tuple[float, int], sufijo: str = "") -> None:
    largos = np.array([len(a) for a in m.aristas], dtype=np.int64)
    aristas = np.vstack(m.aristas) if m.aristas else np.zeros((0, 3))
    sol_ids = np.array([s for s, _m in m.solidos], dtype=np.int64)
    sol_m = np.array([mm for _s, mm in m.solidos]).reshape(-1, 4, 4)
    try:
        with open(r + sufijo + ".malla.npz", "wb") as f:
            np.savez_compressed(f, version=VERSION_CACHE, firma=np.array(firma, dtype=float),
                                v=m.vertices.astype(np.float32), t=m.triangulos.astype(np.int32),
                                aristas=aristas.astype(np.float32), largos=largos, sol_ids=sol_ids, sol_m=sol_m,
                                escala=m.escala, cortes=np.array(m.cortes, dtype=np.int64), avisos=np.array(m.avisos, dtype=object),
                                **({} if m.colores is None else {"colores": m.colores}))
    except OSError:
        pass


def _leer_cache(r: str, firma: Tuple[float, int], sufijo: str = "") -> Optional[step_leer.Malla]:
    try:
        with np.load(r + sufijo + ".malla.npz", allow_pickle=True) as z:
            if int(z["version"]) != VERSION_CACHE or tuple(z["firma"]) != tuple(float(x) for x in firma):
                return None
            largos = z["largos"].tolist()
            ar = z["aristas"].astype(float)
            aristas, i = [], 0
            for n in largos:
                aristas.append(ar[i:i + n])
                i += n
            return step_leer.Malla(z["v"].astype(float), z["t"].astype(np.int64), aristas,
                                   [str(a) for a in z["avisos"]],
                                   list(zip(z["sol_ids"].tolist(), list(z["sol_m"]))), float(z["escala"]),
                                   z["cortes"].tolist(), z["colores"] if "colores" in z.files else None)
    except (OSError, KeyError, ValueError):
        return None


def cargar(nombre: str, colores: bool = False) -> Modelo:
    """El modelo del archivo (de la memoria, de la copia guardada o leyendo el STEP). Con `colores`
    vuelve a leer el STEP si la copia guardada es de antes de que la app los leyera."""
    r = ruta(nombre)
    if not r or not os.path.exists(r):
        raise step_leer.ErrorStep(f"no está el archivo {os.path.basename(nombre) or '(sin nombre)'}")
    firma = _firma(r)
    guardado = _memoria.get(r)
    if guardado and guardado[0] == firma and not (colores and guardado[1].malla.colores is None):
        return guardado[1]
    malla = _leer_cache(r, firma)
    if malla is None or (colores and malla.colores is None):
        ms = step_leer.leer(r)
        malla = ms.malla()
        if len(malla.triangulos) > MAX_TRIANGULOS:     # muy detallado: más grueso
            ms = step_leer.leer(r)
            lo, hi = malla.caja
            malla = ms.malla(tol_mm=float(np.linalg.norm(hi - lo)) / 80.0)
        _guardar_cache(r, malla, firma)
    mod = Modelo(r, malla)
    _memoria[r] = (firma, mod)
    return mod


def cargar_liviano(nombre: str, colores: bool = False) -> Modelo:
    """El modelo con menos triángulos, para los herrajes que se repiten muchas veces en el case.
    Al STEP del case va igual el original, entero."""
    mod = cargar(nombre, colores)
    if mod.triangulos <= MAX_LIVIANO:
        return mod
    r = mod.ruta
    firma, clave = _firma(r), r + "|liviano"
    guardado = _memoria.get(clave)
    if guardado and guardado[0] == firma and not (colores and guardado[1].malla.colores is None):
        return guardado[1]
    malla = _leer_cache(r, firma, ".liviano")
    if malla is None or (colores and malla.colores is None):
        lo, hi = mod.malla.caja
        malla = step_leer.leer(r).malla(tol_mm=float(np.linalg.norm(hi - lo)) / 50.0)
        if len(malla.triangulos) >= mod.triangulos:
            malla = mod.malla
        _guardar_cache(r, malla, firma, ".liviano")
    liviano = Modelo(r, malla)
    _memoria[clave] = (firma, liviano)
    return liviano


def importar(origen: str, ref: str) -> Tuple[str, Modelo]:
    """Copia el .step a la carpeta de modelos y lo lee. Devuelve (nombre para el catálogo, modelo).
    Lanza ErrorStep si no se puede leer (y no deja la copia)."""
    with open(origen, "rb") as f:
        datos = f.read()
    os.makedirs(carpeta(), exist_ok=True)
    nombre = _nombre_libre(ref or os.path.splitext(os.path.basename(origen))[0], datos)
    destino = os.path.join(carpeta(), nombre)
    nuevo = not os.path.exists(destino)
    if nuevo:
        shutil.copyfile(origen, destino)
    try:
        return nombre, cargar(nombre)
    except (step_leer.ErrorStep, ValueError, IndexError, KeyError, TypeError, RecursionError) as e:
        if nuevo:
            for x in (destino, destino + ".malla.npz"):
                try:
                    os.remove(x)
                except OSError:
                    pass
        if isinstance(e, step_leer.ErrorStep):
            raise
        raise step_leer.ErrorStep(f"no se pudo leer el modelo ({e.__class__.__name__}: {e})") from e


# ---------------------------------------------------------------------------
# Orientación sobre la cara
# ---------------------------------------------------------------------------

def ejes_frente(frente: str, giro: float = 0) -> np.ndarray:
    """Matriz 3x3 cuyas filas son los ejes del modelo que van a lo ancho, a lo alto y hacia
    afuera de la cara (a, b, c), con la pieza girada `giro` grados (de a 90) sobre la cara."""
    frente = frente if frente in FRENTES else "+Z"
    s = -1.0 if frente[0] == "-" else 1.0
    eje = {"X": 0, "Y": 1, "Z": 2}[frente[1]]
    afuera = np.zeros(3)
    afuera[eje] = s
    arriba = np.array([0.0, 1.0, 0.0]) if eje == 2 else np.array([0.0, 0.0, 1.0])
    ancho = np.cross(arriba, afuera)
    for _ in range(int(round(giro / 90.0)) % 4):
        ancho, arriba = -arriba, ancho
    return np.array([ancho, arriba, afuera])


def orientacion(m: step_leer.Malla, frente: str = "+Z", adentro: float = 0.0, giro: float = 0) -> np.ndarray:
    """Matriz 4x4 de las coordenadas del modelo (mm) a las de la pieza puesta: centrada a lo
    ancho y a lo alto, apoyada en c = 0 (menos lo que entra en la placa)."""
    R = ejes_frente(frente, giro)
    q = m.vertices @ R.T
    lo, hi = q.min(axis=0), q.max(axis=0)
    t = np.array([-(lo[0] + hi[0]) / 2, -(lo[1] + hi[1]) / 2, -lo[2] - float(adentro or 0)])
    M = np.eye(4)
    M[:3, :3], M[:3, 3] = R, t
    return M


def medidas(m: step_leer.Malla, frente: str = "+Z", giro: float = 0) -> Tuple[float, float, float]:
    """(ancho, alto, fondo) de la pieza puesta, en mm."""
    q = m.vertices @ ejes_frente(frente, giro).T
    d = q.max(axis=0) - q.min(axis=0)
    return float(d[0]), float(d[1]), float(d[2])


def _numero(v: Any) -> float:
    try:
        return float(v or 0)
    except (TypeError, ValueError):
        return 0.0


def usa_colores(datos: Any, categoria: str = "") -> bool:
    """True si el artículo se dibuja con los colores de su modelo."""
    elegido = str((datos or {}).get("modelo_color") or "")
    return elegido == "del modelo" or (not elegido and categoria == "extra")


def del_articulo(datos: dict, liviano: bool = False,
                 rueda: bool = False, colores: bool = False) -> Optional[Tuple[Modelo, np.ndarray, Tuple[float, float, float]]]:
    """(modelo, orientación, medidas) del modelo de un artículo, o None si no tiene o no se lee.
    Una `rueda` se centra por su placa (la rueda giratoria queda corrida) y no por toda la pieza."""
    nombre = datos.get("modelo") if isinstance(datos, dict) else None
    if not nombre or not isinstance(nombre, str):
        return None
    mod = (cargar_liviano if liviano else cargar)(nombre, colores)
    frente = str(datos.get("modelo_frente") or "+Z").upper()
    adentro, giro = _numero(datos.get("modelo_adentro")), _numero(datos.get("modelo_giro"))
    M = orientacion(mod.malla, frente, adentro, giro)
    if rueda:
        q = mod.malla.vertices @ M[:3, :3].T + M[:3, 3]
        apoyo = q[q[:, 2] < q[:, 2].min() + 1.0]
        M[:2, 3] -= (apoyo[:, :2].min(axis=0) + apoyo[:, :2].max(axis=0)) / 2
    return mod, M, medidas(mod.malla, frente, giro)


# ---------------------------------------------------------------------------
# Reconocer la posición por la forma de la pieza
# ---------------------------------------------------------------------------

def _caras(m: step_leer.Malla) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(normal, área, centro) de cada triángulo."""
    a, b, c = (m.vertices[m.triangulos[:, i]] for i in range(3))
    n = np.cross(b - a, c - a)
    doble = np.linalg.norm(n, axis=1)
    return n / np.maximum(doble, 1e-12)[:, None], doble / 2, (a + b + c) / 3


def detectar(m: step_leer.Malla, embutida: bool) -> Tuple[str, float]:
    """(frente, cuánto entra en la placa) que corresponden a la forma de la pieza.

    Una pieza `embutida` tiene un ala que apoya en el panel y una cubeta más honda de un lado: el
    frente es el eje más corto y la cubeta va hacia adentro. Las demás apoyan sobre su cara plana
    más grande (la placa de una rueda, la base de un pie)."""
    V = m.vertices
    lo, hi = V.min(axis=0), V.max(axis=0)
    tam = hi - lo
    if embutida:
        eje = int(np.argmin(tam))
        otros = [i for i in range(3) if i != eje]
        borde = np.zeros(len(V), dtype=bool)        # vértices del contorno: son los del ala
        for i in otros:
            borde |= (V[:, i] < lo[i] + 0.01 * tam[i]) | (V[:, i] > hi[i] - 0.01 * tam[i])
        z0, z1 = V[borde, eje].min(), V[borde, eje].max()
        abajo, arriba = float(z0 - lo[eje]), float(hi[eje] - z1)
        # el lado lo dicen las piezas grandes (el ala y la cubeta): la mariposa o el asa pueden venir
        # dibujadas levantadas y sobresalir más que la cubeta
        chapa = np.zeros(len(V), dtype=bool)
        i = 0
        for n in m.cortes if sum(m.cortes) == len(V) else [len(V)]:
            if n:
                lados = np.ptp(V[i:i + n][:, otros], axis=0)
                chapa[i:i + n] = borde[i:i + n].any() or bool((lados > 0.5 * tam[otros]).all())
            i += n
        hacia_abajo = z0 - V[chapa, eje].min() >= V[chapa, eje].max() - z1
        signo, adentro = ("+", abajo) if hacia_abajo else ("-", arriba)
        return signo + "XYZ"[eje], round(adentro, 2)
    n, area, centro = _caras(m)
    mejor, frente = -1.0, "+Z"
    for eje in (2, 0, 1):
        for signo in (1, -1):       # el frente mira al revés que la cara que apoya
            base = lo[eje] if signo > 0 else hi[eje]
            plana = (n[:, eje] * signo < -0.98) & (np.abs(centro[:, eje] - base) < 1.0)
            total = float(area[plana].sum())
            if total > mejor * 1.02:
                mejor, frente = total, ("+" if signo > 0 else "-") + "XYZ"[eje]
    return frente, 0.0


def giro_cierre(m: step_leer.Malla, frente: str) -> int:
    """Grados que hay que girar un cierre para que la tapa quede arriba. La cazoleta viene en dos
    mitades que se tocan en la junta: la más chica (la del gancho) es la de la tapa. 0 si el modelo
    no trae las dos mitades."""
    q = (m.vertices @ ejes_frente(frente).T)[:, :2]
    lo, hi = q.min(axis=0), q.max(axis=0)
    tam = hi - lo
    cajas, i = [], 0
    for n in m.cortes:
        if n:
            cajas.append((q[i:i + n].min(axis=0), q[i:i + n].max(axis=0)))
        i += n
    for eje, otro in ((1, 0), (0, 1)):
        enteras = [(a, b) for a, b in cajas if b[otro] - a[otro] > 0.95 * tam[otro]]
        abajo = [(a, b) for a, b in enteras if a[eje] < lo[eje] + 0.02 * tam[eje] and b[eje] < hi[eje] - 0.1 * tam[eje]]
        arriba = [(a, b) for a, b in enteras if b[eje] > hi[eje] - 0.02 * tam[eje] and a[eje] > lo[eje] + 0.1 * tam[eje]]
        for _a, b in abajo:
            for a, _b in arriba:
                if abs(a[eje] - b[eje]) < 3:
                    tapa_arriba = hi[eje] - a[eje] <= b[eje] - lo[eje]
                    if eje == 1:
                        return 0 if tapa_arriba else 180
                    return 90 if tapa_arriba else 270
    return 0


def giro_manija(m: step_leer.Malla, frente: str) -> int:
    """Grados que hay que girar una manija embutida para que el asa cuelgue de la bisagra: la chapa que
    sujeta el asa cruza casi todo el ancho y va arriba. 0 si el modelo no la trae aparte."""
    q = (m.vertices @ ejes_frente(frente).T)[:, :2]
    lo, hi = q.min(axis=0), q.max(axis=0)
    tam = hi - lo
    eje = 0 if tam[0] < 0.9 * tam[1] else 1      # la manija es más ancha que alta
    i = 0
    for n in m.cortes:
        a, b = (q[i:i + n].min(axis=0), q[i:i + n].max(axis=0)) if n else (hi, lo)
        i += n
        if (b - a)[1 - eje] < 0.7 * tam[1 - eje] or (b - a)[eje] > 0.6 * tam[eje]:
            continue
        abajo, arriba = a[eje] - lo[eje] < 0.02 * tam[eje], hi[eje] - b[eje] < 0.02 * tam[eje]
        if abajo != arriba:
            return (0 if arriba else 180) if eje == 1 else (90 if arriba else 270)
    return 0 if eje == 1 else 90


def mitad_de_tapa(m: step_leer.Malla, orient: np.ndarray) -> Optional[np.ndarray]:
    """Qué vértices de un cierre de dos mitades van con la tapa (los sólidos que quedan enteros pasando
    la junta), con el modelo ya derecho por `orient`. None si no trae las dos mitades de la cazoleta."""
    q = (m.vertices @ orient[:3, :3].T + orient[:3, 3])[:, :2]
    if len(q) == 0 or sum(m.cortes) != len(q):
        return None
    lo, hi = q.min(axis=0), q.max(axis=0)
    tam = hi - lo
    tramos, i = [], 0
    for n in m.cortes:
        if n:
            tramos.append((i, i + n, q[i:i + n].min(axis=0), q[i:i + n].max(axis=0)))
        i += n
    enteros = [(a, b) for _i, _j, a, b in tramos if b[0] - a[0] > 0.95 * tam[0]]
    juntas = [a[1] for a, b in enteros if b[1] > hi[1] - 0.02 * tam[1] and a[1] > lo[1] + 0.1 * tam[1]
              and any(abs(b2[1] - a[1]) < 3 and a2[1] < lo[1] + 0.02 * tam[1] for a2, b2 in enteros)]
    if not juntas:
        return None
    tapa = np.zeros(len(q), dtype=bool)
    for i, j, a, _b in tramos:
        tapa[i:j] = a[1] > min(juntas) - 0.5
    return tapa


_COLOCACION = ("modelo_frente", "modelo_giro", "modelo_adentro")


def es_embutida(categoria: str, datos: Dict[str, Any]) -> bool:
    """True si el herraje se mete en un calado de la placa."""
    if categoria in ("plato", "cazoleta"):
        return True
    if categoria == "manija":
        return (datos.get("tipo") or "embutida") == "embutida"
    return categoria == "cierre" and datos.get("tipo") == "embutido"


def _colocacion(f: Dict[str, Any], m: step_leer.Malla) -> Dict[str, Any]:
    """El frente, el giro y lo que entra en la placa que reconoce la app por la forma del modelo."""
    d = f["datos"]
    frente, adentro = detectar(m, es_embutida(f["categoria"], d))
    out: Dict[str, Any] = {"modelo_frente": frente}
    girar = giro_cierre if f["categoria"] == "cierre" else \
        giro_manija if f["categoria"] == "manija" and es_embutida("manija", d) else None
    giro = girar(m, frente) if girar else 0
    if giro:
        out["modelo_giro"] = str(giro)
    if adentro > 0:
        out["modelo_adentro"] = adentro
    return out


def poner_modelo(f: Dict[str, Any], nombre: str, m: step_leer.Malla) -> None:
    """Le pone a un artículo su modelo, con el frente y lo que entra en la placa reconocidos por la
    forma. Al cambiar el modelo se respeta lo que escribió el usuario, pero lo que había reconocido la
    app se vuelve a calcular: el modelo nuevo puede venir dibujado en otra posición."""
    d = f["datos"]
    anterior, d["modelo"] = d.get("modelo"), nombre
    if f["categoria"] in ("esquinero", "conector", "extra", "rack"):
        return
    if anterior and anterior != nombre and d.get("modelo_frente"):
        try:
            era = _colocacion(f, cargar(str(anterior)).malla)
        except (step_leer.ErrorStep, OSError):
            era = None
        if era is not None and era == {k: d[k] for k in _COLOCACION if d.get(k) not in (None, "")}:
            for k in _COLOCACION:
                d.pop(k, None)
    if d.get("modelo_frente"):
        return
    for k, v in _colocacion(f, m).items():
        if d.get(k) in (None, ""):
            d[k] = v


def punta_esquinero(m: step_leer.Malla) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(signos, punta, patas) de un esquinero: hacia qué lado de cada eje del modelo mira su cara de
    afuera, dónde se cruzan las tres caras de afuera y el largo de la pieza en cada eje."""
    n, area, centro = _caras(m)
    lo, hi = m.vertices.min(axis=0), m.vertices.max(axis=0)
    signos, punta = np.ones(3), np.zeros(3)
    for i in range(3):
        plana = np.abs(n[:, i]) > 0.98
        if plana.any():
            medio = float((centro[plana, i] * area[plana]).sum() / area[plana].sum())
        else:
            medio = float((centro[:, i] * area).sum() / area.sum())
        s_ = signos[i] = 1.0 if medio >= (lo[i] + hi[i]) / 2 else -1.0
        afuera = n[:, i] * s_ > 0.98
        punta[i] = hi[i] if s_ > 0 else lo[i]
        if afuera.any():
            # la cara más saliente que sea grande: la bola y los remaches sobresalen, pero son chicos
            pos = np.round(centro[afuera, i] / 0.2).astype(int)
            total = np.zeros(pos.max() - pos.min() + 1)
            np.add.at(total, pos - pos.min(), area[afuera])
            grandes = np.nonzero(total >= 0.25 * total.max())[0] + pos.min()
            punta[i] = 0.2 * float(grandes.max() if s_ > 0 else grandes.min())
    patas = np.where(signos > 0, punta - lo, hi - punta)
    return signos, punta, patas


def colocar_esquinero(m: step_leer.Malla, o: Sequence[float], ejes: Sequence[Sequence[float]]) -> np.ndarray:
    """Matriz 4x4 que lleva el esquinero a la esquina `o`, con sus caras de afuera mirando hacia los
    tres `ejes` (unitarios). La pata más larga, si la hay, va en vertical."""
    signos, punta, patas = punta_esquinero(m)
    E = np.array(ejes, dtype=float)
    vertical = int(np.argmax(np.abs(E[:, 2])))
    mejor: Optional[Tuple[float, np.ndarray]] = None
    for orden in ((0, 1, 2), (1, 2, 0), (2, 0, 1), (0, 2, 1), (2, 1, 0), (1, 0, 2)):
        R = np.stack([signos[i] * E[orden[i]] for i in range(3)], axis=1)
        if np.linalg.det(R) < 0:        # sin espejar la pieza
            continue
        largo = float(patas[orden.index(vertical)])
        if mejor is None or largo > mejor[0] + 0.5:
            mejor = (largo, R)
    assert mejor is not None
    M = np.eye(4)
    M[:3, :3] = mejor[1]
    M[:3, 3] = np.array(o, dtype=float) - mejor[1] @ punta
    return M


# ---------------------------------------------------------------------------
# Los herrajes que ponen las reglas
# ---------------------------------------------------------------------------

def de_las_reglas(cat: Any, refs: Dict[str, str]) -> Dict[str, dict]:
    """{uso: dict(nombre, datos)} de los herrajes de las reglas que tienen modelo 3D. `refs` da el
    artículo elegido para cada uso ("cierre", "manija", "rueda_freno", "esquinero"…)."""
    out: Dict[str, dict] = {}
    for uso, ref in refs.items():
        fila = cat.fila(ref)
        if fila and fila["datos"].get("modelo"):
            out[uso] = dict(nombre=fila["nombre"], datos=dict(fila["datos"]))
    return out


def acabados(cat: Any, refs: Dict[str, str]) -> Dict[str, str]:
    """{uso: acabado} de los herrajes de las reglas que lo tienen en el catálogo (el color del dibujo)."""
    filas = {uso: cat.fila(ref) for uso, ref in refs.items()}
    return {uso: f["datos"]["acabado"] for uso, f in filas.items() if f and f["datos"].get("acabado")}


def problemas(usos: Dict[str, dict]) -> List[str]:
    """Avisos de los modelos que no se pudieron leer (esos herrajes se dibujan simplificados)."""
    out: List[str] = []
    for u in usos.values():
        try:
            cargar_liviano(str(u["datos"]["modelo"]))
        except (step_leer.ErrorStep, OSError) as e:
            texto = f"{u['nombre']}: no se pudo usar el modelo 3D: {e}. Se dibuja simplificado."
            if texto not in out:
                out.append(texto)
    return out


# ---------------------------------------------------------------------------
# Cargar muchos modelos juntos
# ---------------------------------------------------------------------------

_TERMINACION = re.compile(r"(EZ|EK|CH|Z|K|C|S|N|BK)$")
_TERMINACION_EN_MEDIO = re.compile(r"(?<=\d)(EZ|EK|CH|BK|Z|K)(?=[-/ ]+[A-Z])", re.I)
MAX_ZIP = 300 * 1024 * 1024     # tamaño descomprimido que se acepta por archivo


def codigo(texto: str) -> str:
    """El código sin barras, guiones ni espacios, para comparar («L905/915-K» = «l905 915k»)."""
    return re.sub(r"[^A-Z0-9]", "", texto.upper())


def _sin_terminacion(cod: str) -> str:
    """El código sin las letras del color o el baño, al final o en el medio (L905915K -> L905915,
    H7165-10EZ-RP -> H716510RP)."""
    cod = codigo(_TERMINACION_EN_MEDIO.sub("", cod))
    return _TERMINACION.sub("", cod) if re.search(r"\d(EZ|EK|CH|Z|K|C|S|N|BK)$", cod) else cod


def reconocer(archivo: str, filas: Iterable[Dict[str, Any]]) -> List[int]:
    """Posiciones en `filas` de los artículos a los que corresponde un archivo, por el código que
    lleva en el nombre: primero el exacto y después el mismo herraje en otra terminación."""
    nombre = codigo(re.sub(r"\.(step|stp|zip)$", "", os.path.basename(archivo), flags=re.I))
    if not nombre:
        return []
    codigos = [(i, codigo(f["ref"])) for i, f in enumerate(filas)]
    bases = {i: _sin_terminacion(f["ref"]) for i, f in enumerate(filas)}
    exactos = [i for i, c in codigos if c == nombre]
    base = _sin_terminacion(re.sub(r"\.(step|stp|zip)$", "", os.path.basename(archivo), flags=re.I))
    if not exactos:
        mismos = [i for i, c in codigos if len(c) >= 4 and bases[i] == base]
        if mismos:
            return mismos
        # el código dentro de un nombre más largo («Penn Elcom L905-915K latch»): el más largo
        # (también sin la terminación: el fabricante suele hacer un solo modelo para todos los colores)
        # un código corto («Penn Elcom-8579») sólo vale si está separado del resto
        palabras = set(re.split(r"[^A-Z0-9]+", os.path.basename(archivo).upper()))
        dentro = [(len(x), i) for i, c in codigos for x in {c, bases[i]}
                  if (len(x) >= 5 and x in nombre) or (len(x) == 4 and x.isdigit() and x in palabras)]
        if not dentro:
            return []
        largo = max(n for n, _i in dentro)
        exactos = [i for n, i in dentro if n == largo]
        base = bases[exactos[0]]
    return exactos + [i for i, c in codigos if i not in exactos and len(c) >= 4 and bases[i] == base]


@dataclass
class CargaModelos:
    """Resultado de cargar varios modelos juntos."""
    cargados: List[Tuple[str, str]] = field(default_factory=list)     # (archivo, ref)
    sin_articulo: List[str] = field(default_factory=list)
    errores: List[str] = field(default_factory=list)
    tocadas: List[int] = field(default_factory=list)


def _descomprimir(ruta_zip: str, destino: str) -> List[Tuple[str, str]]:
    """[(nombre para reconocerlo, ruta)] de los .step que trae un .zip."""
    out: List[Tuple[str, str]] = []
    with zipfile.ZipFile(ruta_zip) as z:
        internos = [x for x in z.infolist() if not x.is_dir() and x.filename.lower().endswith((".step", ".stp"))
                    and not x.filename.startswith("__MACOSX")]
        if sum(x.file_size for x in internos) > MAX_ZIP:
            raise step_leer.ErrorStep("el .zip es demasiado grande")
        for n, x in enumerate(internos):
            copia = os.path.join(destino, f"{len(os.listdir(destino))}_{n}.step")   # nunca con la ruta del .zip
            with z.open(x) as de, open(copia, "wb") as a:
                shutil.copyfileobj(de, a)
            out.append((os.path.basename(x.filename), copia))
    return out


def cargar_varios(rutas: Iterable[str], filas: List[Dict[str, Any]], categorias: Sequence[str]) -> CargaModelos:
    """Carga los .step (o los .zip que los traen) y le pone a cada artículo de `filas` el suyo,
    reconocido por el código. Los del mismo herraje en otra terminación lo toman si no tienen uno."""
    R = CargaModelos()
    with tempfile.TemporaryDirectory() as tmp:
        lista: List[Tuple[List[str], str]] = []       # (nombres donde buscar el código, ruta)
        for r in rutas:
            base = os.path.basename(r)
            if not r.lower().endswith(".zip"):
                lista.append(([base], r))
                continue
            try:
                internos = _descomprimir(r, tmp)
            except (OSError, zipfile.BadZipFile, RuntimeError, NotImplementedError, step_leer.ErrorStep) as e:
                R.errores.append(f"{base}: {e}")
                continue
            if not internos:
                R.errores.append(f"{base}: no trae ningún archivo .step")
            for nombre, copia in internos:
                lista.append(([nombre, base] if len(internos) == 1 else [nombre], copia))
        for nombres, origen in lista:
            indices: List[int] = []
            for nombre in nombres:
                indices = [i for i in reconocer(nombre, filas) if filas[i]["categoria"] in categorias]
                if indices:
                    break
            if not indices:
                R.sin_articulo.append(nombres[0])
                continue
            primero = codigo(filas[indices[0]]["ref"])
            try:
                guardado, mod = importar(origen, filas[indices[0]]["ref"])
            except (step_leer.ErrorStep, OSError) as e:
                R.errores.append(f"{nombres[0]}: {e}")
                continue
            for i in indices:
                f = filas[i]
                if codigo(f["ref"]) != primero and f["datos"].get("modelo") and not viene_con_la_app(f["datos"]["modelo"]):
                    continue
                f = {**f, "datos": dict(f["datos"])}
                poner_modelo(f, guardado, mod.malla)
                filas[i] = f
                R.cargados.append((nombres[0], f["ref"]))
                R.tocadas.append(i)
    return R


def resumen(m: Modelo, frente: str = "+Z") -> str:
    a, b, c = medidas(m.malla, frente)
    return (f"{os.path.basename(m.ruta)}: {a:.1f} x {b:.1f} mm, {c:.1f} mm de alto, "
            f"{len(m.malla.solidos)} sólido(s), {m.triangulos} triángulos")


def avisos(m: Modelo) -> List[str]:
    return list(m.malla.avisos)
