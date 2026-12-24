"""Leer y escribir los archivos propios del usuario (catálogo, estilos, configuraciones, biblioteca)
sin perderlos: se escribe en un temporal que recién al final reemplaza al anterior, queda una copia
(`.bak`) de lo que había, y un archivo dañado se aparta en lugar de tomarse por vacío y pisarse.
"""

from __future__ import annotations

import json
import os
import shutil
import time
from pathlib import Path
from typing import Any, Optional, Union


def _copia(ruta: Path) -> Path:
    return ruta.with_name(ruta.name + ".bak")


def _cargar(ruta: Path, tipo: type) -> Any:
    """El contenido del archivo. ValueError si está dañado (o no es lo esperado); OSError si no se puede leer."""
    datos = json.loads(ruta.read_text(encoding="utf-8"))
    if not isinstance(datos, tipo):
        raise ValueError(f"{ruta.name}: no tiene el formato esperado")
    return datos


def _apartar(ruta: Path) -> None:
    """Un archivo dañado queda al lado con otro nombre, por si se puede rescatar a mano."""
    base = f"{ruta.stem}.danado-{time.strftime('%Y%m%d-%H%M%S')}"
    destino, n = ruta.with_name(base + ruta.suffix), 2
    while destino.exists():
        destino, n = ruta.with_name(f"{base}-{n}{ruta.suffix}"), n + 1
    os.replace(ruta, destino)


def leer_json(ruta: Union[str, Path], tipo: type) -> Optional[Any]:
    """El contenido (de tipo `tipo`), o None si no hay archivo o no se puede leer. Si está dañado,
    se aparta y se recupera la copia de la vez anterior."""
    ruta = Path(ruta)
    if not ruta.is_file():
        return None
    try:
        return _cargar(ruta, tipo)
    except OSError:
        return None
    except ValueError:
        pass
    try:
        _apartar(ruta)
        datos = _cargar(_copia(ruta), tipo)
        shutil.copyfile(_copia(ruta), ruta)
        return datos
    except (OSError, ValueError):
        return None


def escribir_json(ruta: Union[str, Path], datos: Any) -> None:
    """Guarda `datos` de una sola vez. Lo que había queda en la copia `.bak`; si está dañado, se
    aparta. Si el archivo existe y no se puede leer, da OSError en lugar de pisarlo."""
    ruta = Path(ruta)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    texto = json.dumps(datos, ensure_ascii=False, indent=1) + "\n"
    if ruta.is_file():
        try:
            _cargar(ruta, type(datos))
            shutil.copyfile(ruta, _copia(ruta))
        except ValueError:
            _apartar(ruta)
    tmp = ruta.with_name(ruta.name + ".guardando")
    tmp.write_text(texto, encoding="utf-8")
    os.replace(tmp, ruta)
