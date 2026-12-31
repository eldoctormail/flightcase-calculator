"""Íconos de la app: SVG del set Tabler (MIT, resources/iconos), pintados del color que haga falta."""

from __future__ import annotations

from functools import lru_cache
from html import escape

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QImage, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

from ...paths import bundled_resource

LADO = 24
COLOR = "#c9d3e6"
ACTIVO = "#ffffff"
C_AVISO = "#f0b44c"
SIGNOS = {"Nuevo": "plus", "Quitar": "minus"}      # botones de las listas
C_PROPIO = "#f5a524"          # la estrella de los estilos propios


@lru_cache(maxsize=None)
def _svg(nombre: str, color: str) -> QByteArray:
    texto = bundled_resource(f"iconos/{nombre}.svg").read_text(encoding="utf-8")
    return QByteArray(texto.replace("currentColor", color).replace('stroke-width="2"', 'stroke-width="1.75"').encode())


def pintar(p: QPainter, nombre: str, r: QRectF, color: str = COLOR) -> None:
    """Dibuja el ícono en ese rectángulo (para lo que se pinta a mano)."""
    p.save()
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    QSvgRenderer(_svg(nombre, color)).render(p, r)
    p.restore()


def _imagen(nombre: str, color: str, lado: int) -> QImage:
    img = QImage(lado, lado, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(Qt.GlobalColor.transparent)
    p = QPainter(img)
    pintar(p, nombre, QRectF(0, 0, lado, lado), color)
    p.end()
    return img


def icono(nombre: str, color: str = COLOR, activo: str = ACTIVO, lado: int = LADO) -> QIcon:
    """Ícono con su versión normal y la del botón marcado (más clara)."""
    ic = QIcon()
    for col, estado in ((color, QIcon.State.Off), (activo, QIcon.State.On)):
        for escala in (1, 2):
            pm = QPixmap.fromImage(_imagen(nombre, col, lado * escala))
            pm.setDevicePixelRatio(escala)
            ic.addPixmap(pm, QIcon.Mode.Normal, estado)
    return ic


@lru_cache(maxsize=None)
def html(nombre: str, color: str = COLOR, lado: int = 15) -> str:
    """El ícono como <img> para un texto enriquecido (QLabel, tooltip)."""
    datos = QByteArray()
    buf = QBuffer(datos)
    buf.open(QIODevice.OpenModeFlag.WriteOnly)
    _imagen(nombre, color, lado * 3).save(buf, "PNG")
    return (f'<img src="data:image/png;base64,{bytes(datos.toBase64()).decode()}" width="{lado}" height="{lado}" '
            'style="vertical-align: middle">')


def aviso(texto: str, color: str = C_AVISO) -> str:
    """Un aviso con su triángulo, para un texto enriquecido. `texto` ya es HTML."""
    return f"{html('alert-triangle', color)}&nbsp;{texto}"


def renglones(textos, avisos) -> str:
    """Renglones de texto común y, debajo, los avisos con su triángulo."""
    return "<br>".join([escape(t) for t in textos] + [aviso(escape(a)) for a in avisos])
