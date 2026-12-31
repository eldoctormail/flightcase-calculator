"""Todos los íconos de la interfaz son del set Tabler."""

import re
from pathlib import Path

from flightcase.ui.widgets import iconos

RAIZ = Path(__file__).resolve().parent.parent / "flightcase"
ICONOS = RAIZ / "resources" / "iconos"
PROPIOS = {"girar-izq", "girar-der"}      # arcos hechos sobre los de Tabler, a pedido


def test_los_svg_son_de_tabler_y_se_dibujan():
    for f in ICONOS.glob("*.svg"):
        assert f.stem in PROPIOS or "icon-tabler" in f.read_text(encoding="utf-8"), f.name
        img = iconos._imagen(f.stem, "#ffffff", 24)
        assert any(img.pixelColor(x, y).alpha() for x in range(24) for y in range(24)), f.name


def test_la_interfaz_no_usa_simbolos_de_letra_como_iconos():
    for f in (RAIZ / "ui").rglob("*.py"):
        assert not re.search("[⚠★✓✕▾]", f.read_text(encoding="utf-8")), f.name


def test_los_dibujos_de_la_hoja_de_estilo_existen():
    qss = (RAIZ / "resources" / "dark-desktop.qss").read_text(encoding="utf-8")
    for nombre in re.findall(r"@DIBUJOS@/([\w-]+)\.png", qss):
        assert (ICONOS / f"{nombre}.png").is_file() and (ICONOS / f"{nombre}@2x.png").is_file(), nombre


def test_los_avisos_escapan_el_texto():
    t = iconos.renglones(["a < b"], ["c & d"])
    assert "a &lt; b<br><img" in t and t.endswith("c &amp; d")
