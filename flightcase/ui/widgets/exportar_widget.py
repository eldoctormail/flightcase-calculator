"""«Exportar paquete…»: qué generar. Los DXF y las listas van siempre; lo demás se elige y queda recordado."""

from __future__ import annotations

from typing import Dict

from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QCheckBox, QDialog, QDialogButtonBox, QLabel, QVBoxLayout

PARTES = (      # clave de produccion.exportar(), texto, explicación
    ("etiquetas", "Etiquetas para las piezas (PDF)", "Una por pieza, para pegar al cortar: número, medida, cara de afuera y canto del cierre."),
    ("planos", "Planos (PDF)", "Resumen, cada pieza acotada, placas, perfiles y materiales."),
    ("instructivo", "Instructivo de montaje (PDF)", "Paso a paso con dibujos 3D. Es lo que más tarda."),
    ("step", "Modelo 3D (STEP)", "El case armado, para abrir en Fusion, SolidWorks o FreeCAD."),
)


def _settings() -> QSettings:
    return QSettings("FlightcaseCalculator", "FlightcaseCalculator")


class DialogoExportar(QDialog):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Exportar paquete")
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel("¿Qué generar?"))
        fijo = QCheckBox("DXF para cortar y listas de cortes, placas y materiales")
        fijo.setChecked(True)
        fijo.setEnabled(False)
        fijo.setToolTip("Van siempre: tardan menos de un segundo.")
        lay.addWidget(fijo)
        self.casillas: Dict[str, QCheckBox] = {}
        s = _settings()
        for clave, texto, ayuda in PARTES:
            c = QCheckBox(texto)
            c.setToolTip(ayuda)
            c.setChecked(str(s.value(f"exportar/{clave}", "true")).lower() != "false")
            lay.addWidget(c)
            self.casillas[clave] = c
        botones = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        botones.button(QDialogButtonBox.StandardButton.Ok).setText("Elegir carpeta…")
        botones.button(QDialogButtonBox.StandardButton.Cancel).setText("Cancelar")
        botones.accepted.connect(self.accept)
        botones.rejected.connect(self.reject)
        lay.addWidget(botones)

    def elegido(self) -> Dict[str, bool]:
        return {k: c.isChecked() for k, c in self.casillas.items()}

    def accept(self) -> None:
        s = _settings()
        for k, si in self.elegido().items():
            s.setValue(f"exportar/{k}", si)
        super().accept()


def elegir_partes(parent=None) -> Dict[str, bool] | None:
    dlg = DialogoExportar(parent)
    return dlg.elegido() if dlg.exec() else None
