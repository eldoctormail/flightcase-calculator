"""Dibuja las flechas y el tilde de la hoja de estilo (resources/iconos/*.png, normal y @2x).

    python tools/generar_dibujos_controles.py
"""

import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPointF, Qt  # noqa: E402
from PySide6.QtGui import QColor, QGuiApplication, QImage, QPainter, QPen, QPolygonF  # noqa: E402

DESTINO = Path(__file__).resolve().parent.parent / "flightcase" / "resources" / "iconos"
DIBUJOS = {      # nombre: (ancho, alto, color, puntos de la línea)
    "flecha-abajo": (9, 6, "#c9d3e6", [(1, 1.2), (4.5, 4.8), (8, 1.2)]),
    "flecha-arriba": (9, 6, "#c9d3e6", [(1, 4.8), (4.5, 1.2), (8, 4.8)]),
    "tilde": (14, 14, "#ffffff", [(3, 7.4), (6, 10.4), (11, 4)]),
    "punto": (14, 14, "#ffffff", []),
}


def main() -> None:
    _app = QGuiApplication.instance() or QGuiApplication([])
    for nombre, (ancho, alto, color, puntos) in DIBUJOS.items():
        for escala in (1, 2):
            img = QImage(ancho * escala, alto * escala, QImage.Format.Format_ARGB32)
            img.fill(Qt.GlobalColor.transparent)
            p = QPainter(img)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.scale(escala, escala)
            if puntos:
                pen = QPen(QColor(color), 1.8)
                pen.setCapStyle(Qt.PenCapStyle.RoundCap)
                pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
                p.setPen(pen)
                p.drawPolyline(QPolygonF([QPointF(*q) for q in puntos]))
            else:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(color))
                p.drawEllipse(QPointF(7, 7), 3, 3)
            p.end()
            img.save(str(DESTINO / f"{nombre}{'@2x' if escala == 2 else ''}.png"))


if __name__ == "__main__":
    main()
