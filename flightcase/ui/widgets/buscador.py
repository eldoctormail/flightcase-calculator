"""Buscador de datos del Taller: se escribe «freno» y lleva al campo de los frenos."""

from __future__ import annotations

from typing import Callable, List, Tuple

from PySide6.QtCore import QModelIndex, QStringListModel, Qt, Signal
from PySide6.QtWidgets import QCompleter, QLineEdit

from ...taller import campos

MAX_RESULTADOS = 12


class BuscadorDatos(QLineEdit):
    """Campo de búsqueda con la lista de coincidencias debajo. `filas` da (nombre, etiqueta, sección, ayuda)."""

    elegido = Signal(str)          # el parámetro al que hay que ir

    def __init__(self, filas: Callable[[], List[Tuple[str, str, str, str]]], parent=None) -> None:
        super().__init__(parent)
        self._filas = filas
        self.resultados: List[str] = []
        self.setObjectName("buscador")
        self.setPlaceholderText("Buscar un dato: freno, espuma, radio…")
        self.setClearButtonEnabled(True)
        self.setToolTip("Escribí qué querés cambiar y elegilo de la lista (Ctrl+F)")
        self._modelo = QStringListModel(self)
        self._lista = QCompleter(self._modelo, self)
        self._lista.setCompletionMode(QCompleter.CompletionMode.UnfilteredPopupCompletion)
        self._lista.setMaxVisibleItems(MAX_RESULTADOS)
        self._lista.popup().setObjectName("resultadosBusqueda")
        self._lista.setWidget(self)          # sin setCompleter: el texto elegido no se escribe en el campo
        self._lista.activated[QModelIndex].connect(lambda i: self._ir(i.row()))
        self.textEdited.connect(self._buscar)
        self.returnPressed.connect(lambda: self._ir(0))

    def _buscar(self, texto: str) -> None:
        filas = self._filas()
        nombres = campos.buscar(texto, [(n, e, f"{s} {a}") for n, e, s, a in filas])[:MAX_RESULTADOS]
        por_nombre = {n: f"{e}   ({s})" for n, e, s, _ in filas}
        self.resultados = nombres
        hay = [por_nombre[n] for n in nombres] or (["No hay ningún dato con ese nombre"] if texto.strip() else [])
        self._modelo.setStringList(hay)
        if hay:
            self._lista.popup().setMinimumWidth(max(self.width(), 340))
            self._lista.complete()
        else:
            self._lista.popup().hide()

    def _ir(self, fila: int) -> None:
        if not 0 <= fila < len(self.resultados):
            return
        nombre = self.resultados[fila]
        self._lista.popup().hide()
        self.clear()
        self.resultados = []
        self.elegido.emit(nombre)

    def keyPressEvent(self, ev) -> None:  # noqa: N802 (nombre de Qt)
        if ev.key() == Qt.Key.Key_Escape:
            self.clear()
            self.resultados = []
            return
        super().keyPressEvent(ev)

    def hideEvent(self, ev) -> None:  # noqa: N802
        self._lista.popup().hide()         # la lista es otra ventana: no queda abierta sin el campo
        super().hideEvent(ev)
