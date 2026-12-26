"""«Plantillas 1:1…»: elegir de qué piezas y con qué agujeros."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QCheckBox, QDialog, QDialogButtonBox, QLabel, QListWidget, QListWidgetItem, QVBoxLayout, QWidget

from ...taller import produccion as PR
from ...taller.planos import plantillas as PL


class PlantillasDialog(QDialog):
    def __init__(self, parent: Optional[QWidget], res: Any) -> None:
        super().__init__(parent)
        self.setWindowTitle("Plantillas 1:1")
        self.resize(560, 420)
        d = PR.datos(res)
        self.piezas = PR.piezas_con_extras(res, d)
        self.trazos = {pz["num"]: PR.trazos_manuales(d["manuales"].get(pz["ids"][0], [])) for pz in self.piezas if not pz.get("extra")}
        lay = QVBoxLayout(self)
        t = QLabel("Cada pieza en tamaño real, repartida en hojas A4 para pegar y marcar encima. Imprimilas al 100 %, sin ajustar a "
                   "la página, y comprobá con la regla de 100 mm que lleva cada hoja.")
        t.setWordWrap(True)
        lay.addWidget(t)
        self.lista = QListWidget()
        for pz in self.piezas:
            _, c, f = PL.reparto(pz["w"], pz["h"])
            it = QListWidgetItem(f"P{pz['num']} · {pz['nombre']} · {PR.fmt(pz['w'])} × {PR.fmt(pz['h'])} mm · hasta {c * f} hojas")
            it.setData(Qt.ItemDataRole.UserRole, pz["num"])
            it.setCheckState(Qt.CheckState.Checked if any("rebaje" not in c["tipo"] for c in pz["calados"]) else Qt.CheckState.Unchecked)
            self.lista.addItem(it)
        self.lista.itemChanged.connect(self._estado)
        lay.addWidget(self.lista, 1)
        self.chk_remaches = QCheckBox("Con los agujeros de remaches y tornillos")
        self.chk_remaches.setChecked(True)
        lay.addWidget(self.chk_remaches)
        self.botones = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        self.botones.button(QDialogButtonBox.StandardButton.Save).setText("Guardar PDF…")
        self.botones.button(QDialogButtonBox.StandardButton.Cancel).setText("Cancelar")
        self.botones.accepted.connect(self.accept)
        self.botones.rejected.connect(self.reject)
        lay.addWidget(self.botones)
        self._estado()

    def _estado(self, *_a) -> None:
        self.botones.button(QDialogButtonBox.StandardButton.Save).setEnabled(bool(self.elegidas()))

    def elegidas(self) -> List[Dict[str, Any]]:
        nums = {self.lista.item(i).data(Qt.ItemDataRole.UserRole) for i in range(self.lista.count())
                if self.lista.item(i).checkState() == Qt.CheckState.Checked}
        return [pz for pz in self.piezas if pz["num"] in nums]

    def agujeros(self) -> Dict[int, List[tuple]]:
        return {pz["num"]: pz.get("agujeros", []) for pz in self.piezas} if self.chk_remaches.isChecked() else {}
