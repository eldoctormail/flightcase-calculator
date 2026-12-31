"""Pasa a PNG los íconos de Tabler que usa la hoja de estilo (resources/iconos/*.png, normal y @2x).

    python tools/generar_dibujos_controles.py

La hoja de estilo no puede cambiarle el color a un SVG, por eso van pintados.
"""

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtCore import QRectF, Qt  # noqa: E402
from PySide6.QtGui import QGuiApplication, QImage, QPainter  # noqa: E402

from flightcase.ui.widgets.iconos import pintar  # noqa: E402

DESTINO = Path(__file__).resolve().parent.parent / "flightcase" / "resources" / "iconos"
TODO = (0, 0, 24)
DIBUJOS = {      # nombre: (ícono, ancho, alto, color, recorte del ícono: x, y, ancho)
    "flecha-abajo": ("chevron-down", 11, 7, "#c9d3e6", (4.5, 7.3, 15)),
    "flecha-arriba": ("chevron-up", 11, 7, "#c9d3e6", (4.5, 7.2, 15)),
    "tilde": ("check", 14, 14, "#ffffff", (3, 3, 18)),
    "punto": ("point-filled", 14, 14, "#ffffff", (3, 3, 18)),
    "limpiar": ("x", 16, 16, "#8b97b0", TODO),
    "mensaje-info": ("info-circle", 48, 48, "#60a5fa", TODO),
    "mensaje-pregunta": ("help-circle", 48, 48, "#60a5fa", TODO),
    "mensaje-aviso": ("alert-triangle", 48, 48, "#f0b44c", TODO),
    "mensaje-error": ("alert-circle", 48, 48, "#f87171", TODO),
}


def main() -> None:
    _app = QGuiApplication.instance() or QGuiApplication([])
    for nombre, (icono, ancho, alto, color, (x, y, w)) in DIBUJOS.items():
        for escala in (1, 2):
            img = QImage(ancho * escala, alto * escala, QImage.Format.Format_ARGB32)
            img.fill(Qt.GlobalColor.transparent)
            k = ancho * escala / w
            p = QPainter(img)
            pintar(p, icono, QRectF(-x * k, -y * k, 24 * k, 24 * k), color)
            p.end()
            img.save(str(DESTINO / f"{nombre}{'@2x' if escala == 2 else ''}.png"))


if __name__ == "__main__":
    main()
