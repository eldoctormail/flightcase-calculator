"""Pasar todo a otra computadora: los datos de la app y los cases guardados en un solo .zip.

El zip lleva `traspaso.json` (qué es y de cuándo), `datos/` (los archivos de la carpeta de datos del usuario)
y `cases/<carpeta>/` (los .scad, con los dibujos que usan al lado). Las rutas a la carpeta de datos, que en la
otra computadora es otra, se guardan como «{DATOS}/…» y se completan al importar.

Al importar, cada lista que trae el archivo reemplaza a la que había; antes, lo que había se guarda en otro zip
igual, así que se puede volver atrás importándolo. Los cases no se pisan: si ya hay uno con ese nombre y es
distinto, el que llega queda con «(importado)».
"""

from __future__ import annotations

import json
import os
import re
import shutil
import tempfile
import time
import zipfile
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, Tuple

from ..archivos import escribir_json
from ..paths import user_data_dir
from . import biblioteca, calados_cnc, camion, catalogo, configuraciones, estilos, modelos3d, stock

FORMATO = 1
INDICE = "traspaso.json"
RESPALDOS = "antes_de_importar"
MARCA = "{DATOS}"
_DIBUJOS = (".svg", ".dxf")
_MODELOS = (".step", ".stp", ".xz")


@dataclass(frozen=True)
class Parte:
    clave: str
    nombre: str
    archivos: Tuple[Tuple[str, type], ...] = ()                     # listas: (archivo, lista o diccionario)
    carpetas: Tuple[Tuple[str, Tuple[str, ...]], ...] = ()          # carpetas: (nombre, extensiones que se llevan)


PARTES = (
    Parte("catalogo", "Catálogo, modelos 3D y dibujos de los calados", ((catalogo.ARCHIVO, dict),),
          ((modelos3d.CARPETA, _MODELOS), (calados_cnc.CARPETA_DIBUJOS, _DIBUJOS))),
    Parte("estilos", "Estilos propios", ((estilos.ARCHIVO_PROPIOS, list),)),
    Parte("configuraciones", "Configuraciones guardadas por sección", ((configuraciones.ARCHIVO, list),)),
    Parte("biblioteca", "Biblioteca de equipos y contornos", ((biblioteca.ARCHIVO, list),), (("contornos", _DIBUJOS),)),
    Parte("stock", "Stock y retazos", ((stock.ARCHIVO, dict),)),
    Parte("camion", "Vehículos", ((camion.ARCHIVO, list),)),
)
CASES = "cases"


@dataclass
class Contenido:
    """Lo que trae (o lleva) un archivo de traspaso."""
    fecha: str = ""
    partes: List[str] = field(default_factory=list)     # claves de PARTES con algo adentro
    cases: int = 0


@dataclass
class Importado:
    partes: List[str] = field(default_factory=list)
    cases: List[str] = field(default_factory=list)      # rutas de los que quedaron
    iguales: int = 0                                    # ya estaban, iguales
    respaldo: str = ""


# ---------------------------------------------------------------------------
# Rutas a la carpeta de datos
# ---------------------------------------------------------------------------

def _guardable(texto: str) -> str:
    """Una ruta a la carpeta de datos, como «{DATOS}/…»; cualquier otro texto, igual."""
    base = str(user_data_dir()).replace("\\", "/").rstrip("/") + "/"
    t = texto.replace("\\", "/")
    igual = t.lower().startswith(base.lower()) if os.name == "nt" else t.startswith(base)
    return f"{MARCA}/{t[len(base):]}" if igual else texto


def _de_aca(texto: str) -> str:
    return str(user_data_dir()).replace("\\", "/") + texto[len(MARCA):] if texto.startswith(MARCA + "/") else texto


def _en_textos(dato: Any, cambiar: Callable[[str], str]) -> Any:
    if isinstance(dato, str):
        return cambiar(dato)
    if isinstance(dato, list):
        return [_en_textos(d, cambiar) for d in dato]
    if isinstance(dato, dict):
        return {k: _en_textos(d, cambiar) for k, d in dato.items()}
    return dato


def _en_scad(texto: str, cambiar: Callable[[str], str]) -> str:
    """Cambia los textos entre comillas de un .scad y deja el resto como está."""
    def uno(m: "re.Match[str]") -> str:
        try:
            antes = json.loads(m.group(0))
        except ValueError:
            return m.group(0)
        despues = cambiar(antes)
        return m.group(0) if despues == antes else json.dumps(despues, ensure_ascii=False)
    return re.sub(r'"(?:[^"\\\n]|\\.)*"', uno, texto)


# ---------------------------------------------------------------------------
# Exportar
# ---------------------------------------------------------------------------

def _de_la_carpeta(nombre: str, extensiones: Sequence[str]) -> List[Path]:
    base = user_data_dir() / nombre
    return sorted(p for p in base.glob("*") if p.is_file() and p.suffix.lower() in extensiones) if base.is_dir() else []


def disponibles() -> List[str]:
    """Las partes que tienen algo guardado en esta computadora."""
    return [p.clave for p in PARTES if any((user_data_dir() / a).is_file() for a, _t in p.archivos)
            or any(_de_la_carpeta(c, ext) for c, ext in p.carpetas)]


def _nombre_libre(nombre: str, usados: Iterable[str]) -> str:
    usados = {u.lower() for u in usados}
    base, ext = os.path.splitext(nombre)
    final, n = nombre, 2
    while final.lower() in usados:
        final, n = f"{base} {n}{ext}", n + 1
    return final


def exportar(ruta: str, partes: Optional[Sequence[str]] = None, cases: Sequence[str] = (),
             avance: Callable[[str], None] = lambda _t: None) -> Contenido:
    """Escribe el zip con esas partes (todas si no se pasan) y esos cases (.scad)."""
    c = Contenido(time.strftime("%Y-%m-%d %H:%M"))
    destino = Path(ruta)
    destino.parent.mkdir(parents=True, exist_ok=True)
    tmp = destino.with_name(destino.name + ".guardando")
    try:
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
            for p in PARTES:
                if partes is not None and p.clave not in partes:
                    continue
                avance(p.nombre)
                hay = False
                for archivo, tipo in p.archivos:
                    r = user_data_dir() / archivo
                    if r.is_file():
                        datos = json.loads(r.read_text(encoding="utf-8"))
                        if not isinstance(datos, tipo):
                            raise ValueError(f"{archivo} está dañado.")
                        z.writestr(f"datos/{archivo}", json.dumps(_en_textos(datos, _guardable), ensure_ascii=False, indent=1))
                        hay = True
                for carpeta, ext in p.carpetas:
                    for r in _de_la_carpeta(carpeta, ext):
                        avance(r.name)
                        z.write(r, f"datos/{carpeta}/{r.name}")
                        hay = True
                if hay:
                    c.partes.append(p.clave)
            _poner_cases(z, cases, avance)
            c.cases = len(cases)
            z.writestr(INDICE, json.dumps(dict(programa="LBD Flightcase Maker", formato=FORMATO, fecha=c.fecha,
                                               partes=c.partes, cases=c.cases), ensure_ascii=False, indent=1))
        os.replace(tmp, destino)
    finally:
        tmp.unlink(missing_ok=True)
    return c


def _poner_cases(z: zipfile.ZipFile, cases: Sequence[str], avance: Callable[[str], None]) -> None:
    carpetas: Dict[str, str] = {}               # carpeta de origen -> nombre en el zip
    puestos: Dict[str, Dict[str, str]] = {}     # carpeta en el zip -> {nombre: archivo de origen}
    for case in cases:
        avance(os.path.basename(case))
        origen = os.path.dirname(os.path.abspath(case))
        if origen not in carpetas:
            carpetas[origen] = _nombre_libre(os.path.basename(origen) or "cases", carpetas.values())
            puestos[carpetas[origen]] = {}
        sub = carpetas[origen]
        ya = puestos[sub]

        def dibujo(texto: str) -> str:
            """Los dibujos que usa el case viajan en su carpeta (los de la carpeta de datos, con ella)."""
            marcado = _guardable(texto)
            if marcado != texto or not texto.lower().endswith(_DIBUJOS):
                return marcado
            r = os.path.normpath(os.path.join(origen, texto))
            if not os.path.isfile(r):
                return texto
            rel = os.path.relpath(r, origen).replace(os.sep, "/") if r.startswith(origen + os.sep) else ""
            if not rel:                         # estaba en otro lado: queda junto al case
                rel = next((n for n, q in ya.items() if q == r), "") or _nombre_libre(os.path.basename(r), ya)
            if rel not in ya:
                ya[rel] = r
                z.write(r, f"cases/{sub}/{rel}")
            return rel
        texto = _en_scad(Path(case).read_text(encoding="utf-8-sig"), dibujo)
        nombre = os.path.basename(case)
        ya[nombre] = case
        info = zipfile.ZipInfo(f"cases/{sub}/{nombre}", time.localtime(max(os.path.getmtime(case), 315619200))[:6])
        info.compress_type = zipfile.ZIP_DEFLATED
        z.writestr(info, texto)


# ---------------------------------------------------------------------------
# Importar
# ---------------------------------------------------------------------------

def _permitidos(nombre: str) -> Optional[str]:
    """La parte a la que pertenece un archivo del zip, o None si no es de un traspaso (no se extrae)."""
    if "\\" in nombre or ":" in nombre or nombre.startswith("/"):
        return None
    q = PurePosixPath(nombre)
    if ".." in q.parts or any(x.startswith(".") for x in q.parts):
        return None
    if q.parts[0] == "cases" and len(q.parts) >= 3 and q.suffix.lower() in (".scad",) + _DIBUJOS:
        return CASES
    if q.parts[0] != "datos":
        return None
    for p in PARTES:
        if len(q.parts) == 2 and any(a == q.name for a, _t in p.archivos):
            return p.clave
        if len(q.parts) == 3 and any(c == q.parts[1] and q.suffix.lower() in ext for c, ext in p.carpetas):
            return p.clave
    return None


def _indice(z: zipfile.ZipFile) -> Dict[str, Any]:
    try:
        d = json.loads(z.read(INDICE).decode("utf-8"))
        formato = int(d["formato"])
    except (KeyError, ValueError, TypeError, UnicodeDecodeError):
        raise ValueError("No es un archivo con los datos de la app.") from None
    if formato > FORMATO:
        raise ValueError("Lo guardó una versión más nueva de la app: actualizá ésta antes de importarlo.")
    return d


def leer(ruta: str) -> Contenido:
    """Qué trae el archivo. ValueError si no es un traspaso."""
    try:
        with zipfile.ZipFile(ruta) as z:
            d = _indice(z)
            tipos = [(_permitidos(n), n) for n in z.namelist() if not n.endswith("/")]
    except zipfile.BadZipFile:
        raise ValueError("El archivo está dañado o no es un archivo con los datos de la app.") from None
    hay = {t for t, _n in tipos}
    return Contenido(str(d.get("fecha", "")), [p.clave for p in PARTES if p.clave in hay],
                     sum(1 for t, n in tipos if t == CASES and n.lower().endswith(".scad")))


def importar(ruta: str, partes: Optional[Sequence[str]] = None, carpeta_cases: Optional[str] = None,
             avance: Callable[[str], None] = lambda _t: None) -> Importado:
    """Trae esas partes (todas las del archivo si no se pasan) y, si se da una carpeta, los cases. Primero se
    revisa todo el archivo y se respalda lo que hay: si algo está mal, no se toca nada."""
    contenido = leer(ruta)
    elegidas = [p for p in contenido.partes if partes is None or p in partes]
    out = Importado()
    with tempfile.TemporaryDirectory(prefix="traspaso-") as tmp:
        base = Path(tmp)
        listas: Dict[str, Any] = {}
        with zipfile.ZipFile(ruta) as z:
            for n in z.namelist():
                parte = None if n.endswith("/") else _permitidos(n)
                if parte not in elegidas and not (parte == CASES and carpeta_cases):
                    continue
                avance("Revisando " + PurePosixPath(n).name)
                destino = base.joinpath(*PurePosixPath(n).parts)
                destino.parent.mkdir(parents=True, exist_ok=True)
                try:
                    with z.open(n) as de, open(destino, "wb") as a:
                        shutil.copyfileobj(de, a)
                    tipo = next((t for p in PARTES for a_, t in p.archivos if n == f"datos/{a_}"), None)
                    if tipo is not None:
                        datos = json.loads(destino.read_text(encoding="utf-8"))
                        if not isinstance(datos, tipo):
                            raise ValueError
                        listas[PurePosixPath(n).name] = _en_textos(datos, _de_aca)
                except (ValueError, zipfile.BadZipFile):
                    raise ValueError(f"El archivo está dañado ({PurePosixPath(n).name}): no se importó nada.") from None
        if any(p in disponibles() for p in elegidas):
            avance("Guardando una copia de lo que hay")
            donde = user_data_dir() / RESPALDOS
            r = donde / _nombre_libre(f"datos-{time.strftime('%Y%m%d-%H%M%S')}.zip", (q.name for q in donde.glob("*")))
            exportar(str(r), elegidas)
            out.respaldo = str(r)
        for p in PARTES:
            if p.clave not in elegidas:
                continue
            avance(p.nombre)
            for carpeta, _ext in p.carpetas:        # primero los archivos, después las listas que los nombran
                for f in sorted((base / "datos" / carpeta).glob("*")):
                    destino = user_data_dir() / carpeta / f.name
                    destino.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(f, destino)
            for archivo, _t in p.archivos:
                if archivo in listas:
                    escribir_json(user_data_dir() / archivo, listas[archivo])
            out.partes.append(p.clave)
        if carpeta_cases:
            _traer_cases(base / "cases", Path(carpeta_cases), out, avance)
    return out


def _traer_cases(origen: Path, destino: Path, out: Importado, avance: Callable[[str], None]) -> None:
    for sub in sorted(d for d in origen.glob("*") if d.is_dir()):
        # la carpeta de cases de la otra computadora es la de ésta; las demás quedan como subcarpetas
        a = destino if sub.name.lower() == destino.name.lower() else destino / sub.name
        cambios: Dict[str, str] = {}
        archivos = sorted((f for f in sub.rglob("*") if f.is_file()), key=lambda f: (f.suffix.lower() == ".scad", f))
        for f in archivos:
            rel = f.relative_to(sub).as_posix()
            avance(f.name)
            final = a / rel
            if f.suffix.lower() == ".scad":
                texto = _en_scad(f.read_text(encoding="utf-8"), lambda t: cambios.get(t, _de_aca(t))).encode("utf-8")
            else:
                texto = f.read_bytes()
            n = 1
            while final.exists() and final.read_bytes() != texto:
                marca = "(importado)" if n == 1 else f"(importado {n})"
                final, n = (a / rel).with_name(f"{f.stem} {marca}{f.suffix}"), n + 1
            if f.suffix.lower() != ".scad" and final != a / rel:
                cambios[rel] = final.relative_to(a).as_posix()
            if final.exists():
                out.iguales += f.suffix.lower() == ".scad"
                continue
            final.parent.mkdir(parents=True, exist_ok=True)
            final.write_bytes(texto)
            if f.suffix.lower() == ".scad":
                out.cases.append(str(final))
