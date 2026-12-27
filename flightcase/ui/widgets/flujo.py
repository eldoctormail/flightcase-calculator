"""Un renglón de controles que pasa al siguiente cuando no entran."""

from __future__ import annotations

from typing import Optional

from PySide6.QtCore import QPoint, QRect, QSize, Qt
from PySide6.QtWidgets import QLayout, QWidget


class Flujo(QLayout):
    """Pone los widgets en fila y pasa a la siguiente cuando no entran."""

    def __init__(self, parent: Optional[QWidget] = None, espacio: int = 5) -> None:
        super().__init__(parent)
        self._items = []
        self._esp = espacio
        self.setContentsMargins(0, 0, 0, 0)

    def addItem(self, item) -> None:  # noqa: N802
        self._items.append(item)

    def count(self) -> int:
        return len(self._items)

    def itemAt(self, i: int):  # noqa: N802
        return self._items[i] if 0 <= i < len(self._items) else None

    def takeAt(self, i: int):  # noqa: N802
        return self._items.pop(i) if 0 <= i < len(self._items) else None

    def expandingDirections(self):  # noqa: N802
        return Qt.Orientation(0)

    def hasHeightForWidth(self) -> bool:  # noqa: N802
        return True

    def heightForWidth(self, ancho: int) -> int:  # noqa: N802
        return self._acomodar(QRect(0, 0, ancho, 0), True)

    def setGeometry(self, rect: QRect) -> None:  # noqa: N802
        super().setGeometry(rect)
        self._acomodar(rect, False)

    def sizeHint(self) -> QSize:  # noqa: N802
        return self.minimumSize()

    def minimumSize(self) -> QSize:  # noqa: N802
        s = QSize()
        for it in self._items:
            s = s.expandedTo(it.minimumSize())
        return s

    def _acomodar(self, rect: QRect, solo_medir: bool) -> int:
        x, y, alto_fila = rect.x(), rect.y(), 0
        for it in self._items:
            t = it.sizeHint()
            if x + t.width() > rect.right() + 1 and alto_fila > 0:
                x, y, alto_fila = rect.x(), y + alto_fila + self._esp, 0
            if not solo_medir:
                it.setGeometry(QRect(QPoint(x, y), t))
            x += t.width() + self._esp
            alto_fila = max(alto_fila, t.height())
        return y + alto_fila - rect.y()
