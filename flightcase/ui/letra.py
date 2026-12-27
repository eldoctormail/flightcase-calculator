"""Tamaño de la letra: el que se eligió en Ver → Tamaño de letra, en los controles y en lo dibujado a mano."""

from __future__ import annotations

from typing import Optional

from PySide6.QtCore import QSettings
from PySide6.QtGui import QFont, QFontInfo

from .theme import TAMANOS_LETRA, hoja_de_estilo

_escala = 1.0


def _settings() -> QSettings:
    return QSettings("FlightcaseCalculator", "FlightcaseCalculator")


def tamano_guardado() -> str:
    t = _settings().value("tamanoLetra", "normal")
    return t if t in TAMANOS_LETRA else "normal"


def aplicar(app, tamano: Optional[str] = None) -> None:
    """Pone la hoja de estilo con ese tamaño (el guardado si no se dice) y lo recuerda."""
    global _escala
    if tamano is None:
        tamano = tamano_guardado()
    else:
        _settings().setValue("tamanoLetra", tamano)
    _escala = TAMANOS_LETRA[tamano][1]
    app.setStyleSheet(hoja_de_estilo(tamano))


def letra(pixeles: float, negrita: bool = False) -> QFont:
    """Letra para dibujar con QPainter, en píxeles (en puntos, en la Mac sale más chica)."""
    f = QFont("Segoe UI")
    f.setPixelSize(max(round(pixeles * _escala), 7))
    f.setBold(negrita)
    return f


def pixeles(fuente: QFont) -> int:
    """El tamaño de una letra en píxeles, venga en puntos o en píxeles."""
    return max(QFontInfo(fuente).pixelSize(), 7)
