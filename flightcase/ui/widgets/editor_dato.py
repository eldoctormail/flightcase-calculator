"""Controles para los datos que no son un número, un tilde o una lista desplegable sueltos: número con
unidad, dos números («largo × ancho»), la base de ruedas y los largos de corredera."""

from __future__ import annotations

from typing import Any, List, Optional, Tuple

from PySide6.QtCore import Signal
from PySide6.QtGui import QValidator
from PySide6.QtWidgets import QCheckBox, QDoubleSpinBox, QHBoxLayout, QLabel, QLineEdit, QVBoxLayout, QWidget

from ...taller.modelo import fmt


class Numero(QDoubleSpinBox):
    """Número sin ceros de más (600 en lugar de 600.00). Acepta coma o punto. Si el mínimo tiene
    nombre («automático»), dejar el campo vacío lo pone. Fuera de los límites, queda el más cercano."""

    def textFromValue(self, valor: float) -> str:  # noqa: N802 (nombre de Qt)
        return f"{valor:.{self.decimals()}f}".rstrip("0").rstrip(".") if self.decimals() else f"{valor:.0f}"

    def _limpio(self, texto: str) -> str:
        return texto.removeprefix(self.prefix()).removesuffix(self.suffix()).strip().replace(",", ".")

    def _leer(self, texto: str) -> Optional[float]:
        t = self._limpio(texto)
        if self.specialValueText() and (not t or t == self.specialValueText()):
            return self.minimum()
        try:
            v = float(t)
        except ValueError:
            return None
        return v if abs(v) < 1e9 else None

    def valueFromText(self, texto: str) -> float:  # noqa: N802
        v = self._leer(texto)
        return self.value() if v is None else round(v, self.decimals())

    def validate(self, texto: str, pos: int) -> Tuple[QValidator.State, str, int]:
        t = self._limpio(texto)
        v = self._leer(texto)
        if v is not None:
            dentro = self.minimum() <= v <= self.maximum()
            return (QValidator.State.Acceptable if dentro else QValidator.State.Intermediate), texto, pos
        a_medias = not t.strip("0123456789.-") or bool(self.specialValueText())
        return (QValidator.State.Intermediate if a_medias else QValidator.State.Invalid), texto, pos

    def fixup(self, texto: str) -> str:
        v = self._leer(texto)
        v = self.value() if v is None else min(max(v, self.minimum()), self.maximum())
        return self.textFromValue(v)


class Par(QWidget):
    """Una lista de dos números («100 × 85 mm»). Si la lista guardada no tiene esa forma, queda como
    está hasta que se cambia."""

    valueChanged = Signal()

    def __init__(self, nombres: Tuple[str, str], parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._crudo: Any = None
        fila = QHBoxLayout(self)
        fila.setContentsMargins(0, 0, 0, 0)
        fila.setSpacing(4)
        self.campos: List[Numero] = []
        for i, n in enumerate(nombres):
            sp = Numero()
            sp.setRange(0, 10000)
            sp.setDecimals(2)
            sp.setKeyboardTracking(False)
            sp.setAccessibleName(n)
            sp.setMinimumWidth(56)
            sp.valueChanged.connect(self._editado)
            if i:
                fila.addWidget(QLabel("×"))
            fila.addWidget(sp, 1)
            self.campos.append(sp)
        fila.addWidget(QLabel("mm"))
        self.setFocusProxy(self.campos[0])

    def _editado(self, *_args) -> None:
        self._crudo = None
        self.valueChanged.emit()

    def poner(self, valor: Any) -> None:
        self._crudo = valor
        entero = isinstance(valor, list) and len(valor) == 2 and all(isinstance(v, (int, float)) for v in valor)
        for sp, v in zip(self.campos, valor if entero else (0, 0)):
            sp.blockSignals(True)
            sp.setValue(v)
            sp.blockSignals(False)

    def valor(self) -> Any:
        return [_entero(sp.value()) for sp in self.campos] if self._crudo is None else self._crudo


class BaseRuedas(QWidget):
    """La base de ruedas: nada ([]) o ancho, largo y espesor de la placa."""

    valueChanged = Signal()

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._crudo: Any = []
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(3)
        self.chk = QCheckBox("Poner una base atornillada")
        self.chk.toggled.connect(self._editado)
        lay.addWidget(self.chk)
        self.caja = QWidget()
        fila = QHBoxLayout(self.caja)
        fila.setContentsMargins(0, 0, 0, 0)
        fila.setSpacing(4)
        self.campos: List[Numero] = []
        for i, (texto, maximo, inicial) in enumerate((("Ancho", 10000, 500), ("Largo", 10000, 500), ("Espesor", 60, 18))):
            sp = Numero()
            sp.setRange(1, maximo)
            sp.setDecimals(2)
            sp.setKeyboardTracking(False)
            sp.setValue(inicial)
            sp.setMinimumWidth(48)
            sp.setAccessibleName(texto)
            sp.setToolTip(f"{texto} de la base")
            sp.valueChanged.connect(self._editado)
            if i:
                fila.addWidget(QLabel("×"))
            fila.addWidget(sp, 1)
            self.campos.append(sp)
        fila.addWidget(QLabel("mm"))
        lay.addWidget(self.caja)
        self.caja.setVisible(False)
        self.setFocusProxy(self.chk)

    def sugerir(self, medidas: List[float]) -> None:
        """Las medidas con que arranca la base al tildarla (las del piso del case)."""
        if not self.chk.isChecked():
            self._llenar(medidas)

    def _llenar(self, medidas: List[float]) -> None:
        for sp, v in zip(self.campos, medidas):
            sp.blockSignals(True)
            sp.setValue(v)
            sp.blockSignals(False)

    def _editado(self, *_args) -> None:
        self._crudo = None
        self.caja.setVisible(self.chk.isChecked())
        self.valueChanged.emit()

    def poner(self, valor: Any) -> None:
        self._crudo = valor
        hay = isinstance(valor, list) and len(valor) >= 2
        self.chk.blockSignals(True)
        self.chk.setChecked(hay)
        self.chk.blockSignals(False)
        self.caja.setVisible(hay)
        if hay:
            self._llenar(list(valor[:3]) + [18] * (3 - len(valor)))

    def valor(self) -> Any:
        if self._crudo is not None:
            return self._crudo
        return [_entero(sp.value()) for sp in self.campos] if self.chk.isChecked() else []


class Largos(QLineEdit):
    """Varias medidas separadas por comas: «250, 300, 350»."""

    def poner(self, valor: Any) -> None:
        self.setText(", ".join(fmt(v) for v in valor) if isinstance(valor, list) else str(valor))

    def valor(self) -> List[float]:
        partes = self.text().replace(";", ",").strip().strip("[]").split(",")
        return [_entero(float(p.replace("mm", "").strip())) for p in partes if p.strip()]


def _entero(v: float) -> Any:
    v = round(v, 2)
    return int(v) if float(v).is_integer() else v
