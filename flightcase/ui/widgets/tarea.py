"""Trabajos largos (exportar) en otro hilo, con una ventana que dice qué se está haciendo y deja cancelar.

La ventana es modal: mientras se exporta no se puede tocar el case, así lo que sale es lo que se ve,
pero la app sigue respondiendo."""

from __future__ import annotations

from typing import Any, Callable

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtWidgets import QDialog, QLabel, QProgressBar, QPushButton, QVBoxLayout, QWidget

from ...taller.produccion import Cancelado


class _Hilo(QThread):
    paso = Signal(str)

    def __init__(self, funcion: Callable[[Callable[[str], None]], Any], parent=None) -> None:
        super().__init__(parent)
        self.funcion = funcion
        self.resultado: Any = None
        self.error: BaseException | None = None

    def avance(self, texto: str) -> None:
        if self.isInterruptionRequested():
            raise Cancelado()
        self.paso.emit(texto)

    def run(self) -> None:
        try:
            self.resultado = self.funcion(self.avance)
        except BaseException as e:  # noqa: BLE001  (se vuelve a lanzar en el hilo de la ventana)
            self.error = e


class DialogoTarea(QDialog):
    def __init__(self, titulo: str, hilo: _Hilo, parent=None) -> None:
        super().__init__(parent)
        self.hilo = hilo
        self.setWindowTitle(titulo)
        self.setWindowModality(Qt.WindowModality.ApplicationModal)
        self.setMinimumWidth(380)
        lay = QVBoxLayout(self)
        self.lbl = QLabel("Empezando…")
        lay.addWidget(self.lbl)
        barra = QProgressBar()
        barra.setRange(0, 0)
        barra.setTextVisible(False)
        lay.addWidget(barra)
        self.btn = QPushButton("Cancelar")
        self.btn.clicked.connect(self.reject)
        lay.addWidget(self.btn, 0, Qt.AlignmentFlag.AlignRight)
        hilo.paso.connect(self._paso)
        hilo.finished.connect(self.accept)

    def _paso(self, texto: str) -> None:
        if self.btn.isEnabled():
            self.lbl.setText(texto + "…")

    def reject(self) -> None:       # Cancelar, Esc o la cruz: se cierra cuando el hilo termina de verdad
        if self.hilo.isFinished():
            super().reject()
            return
        self.hilo.requestInterruption()
        self.btn.setEnabled(False)
        self.lbl.setText("Cancelando, termina el dibujo en curso…")


def correr(ventana: QWidget, titulo: str, funcion: Callable[[Callable[[str], None]], Any]) -> Any:
    """Corre funcion(avance) y devuelve su resultado, o lanza su excepción (Cancelado si se canceló).
    Con la ventana sin mostrar corre en el acto, sin hilo."""
    if not ventana.isVisible():
        return funcion(lambda _t: None)
    hilo = _Hilo(funcion, ventana)
    dlg = DialogoTarea(titulo, hilo, ventana)
    hilo.start()
    dlg.exec()
    hilo.wait()
    error, resultado = hilo.error, hilo.resultado
    dlg.deleteLater()
    hilo.deleteLater()
    if error is not None:
        raise error
    return resultado
