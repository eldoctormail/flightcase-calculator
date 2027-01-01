"""Cuadro del herraje elegido con un clic en la vista 3D: moverlo, girarlo, copiarlo, reemplazarlo,
quitarlo u ocultarlo. Las acciones son las de la pestaña «Herrajes a mano» (HerrajesManualesWidget),
que tiene elegido el mismo herraje."""

from __future__ import annotations

from typing import Dict, Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QComboBox, QDoubleSpinBox, QFrame, QHBoxLayout, QLabel, QPushButton, QToolButton,
                               QVBoxLayout, QWidget)

from .flujo import Flujo
from .herrajes_2d_widget import MEDIR_DESDE
from .iconos import icono

ACCIONES = (("girar", "Girar"), ("copiar", "Copiar"), ("espejar", "Espejar"), ("quitar", "Quitar"),
            ("restaurar", "Volver a lo calculado"))


class PanelHerraje(QFrame):
    """Se muestra abajo de la vista 3D."""

    accion = Signal(str)            # clave de ACCIONES, "ocultar" o "en_2d"
    reemplazado = Signal(str)       # referencia del catálogo
    movido = Signal(float, float)   # lugar nuevo en la cara, del punto que dice «Medir desde»
    desde_cambiado = Signal(int)
    cerrado = Signal()

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("panelPieza")
        self.pieza = ""
        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 6, 10, 6)
        lay.setSpacing(4)
        arriba = QHBoxLayout()
        self.lbl_titulo = QLabel()
        self.lbl_titulo.setObjectName("tituloSeccion")
        arriba.addWidget(self.lbl_titulo, 1)
        self.btn_ocultar = QPushButton("Ocultar")
        self.btn_ocultar.setToolTip("No dibuja esta pieza, para ver qué hay debajo. Sigue estando en el case")
        self.btn_ocultar.clicked.connect(lambda: self.accion.emit("ocultar"))
        arriba.addWidget(self.btn_ocultar)
        self.btn_cerrar = QToolButton()
        self.btn_cerrar.setIcon(icono("x"))
        self.btn_cerrar.setToolTip("Cerrar (Esc)")
        self.btn_cerrar.clicked.connect(self.cerrado.emit)
        arriba.addWidget(self.btn_cerrar)
        lay.addLayout(arriba)

        self.caja = QWidget()
        cl = QVBoxLayout(self.caja)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.setSpacing(4)
        fila = QHBoxLayout()
        fila.setSpacing(8)
        self.lbl_cambiar = QLabel("Cambiar por:")
        fila.addWidget(self.lbl_cambiar)
        self.cmb_ref = QComboBox()
        self.cmb_ref.setMinimumWidth(200)
        self.cmb_ref.setPlaceholderText("Elegí un artículo del catálogo")
        self.cmb_ref.activated.connect(self._ref_elegida)
        fila.addWidget(self.cmb_ref, 1)
        self.cmb_desde = QComboBox()
        for clave, texto in MEDIR_DESDE:
            self.cmb_desde.addItem(texto, clave)
        self.cmb_desde.setToolTip("Qué punto del herraje ubican X e Y")
        self.cmb_desde.activated.connect(self.desde_cambiado.emit)
        fila.addWidget(QLabel("Medir desde:"))
        fila.addWidget(self.cmb_desde)
        self.sp_x, self.sp_y = QDoubleSpinBox(), QDoubleSpinBox()
        for letra, sp, ayuda in (("X", self.sp_x, "desde el borde izquierdo"), ("Y", self.sp_y, "desde abajo")):
            sp.setRange(-10000, 10000)
            sp.setDecimals(1)
            sp.setSuffix(" mm")
            sp.setKeyboardTracking(False)
            sp.setToolTip(f"Lugar del herraje {ayuda} de la cara, vista desde afuera")
            sp.valueChanged.connect(lambda *_: self.movido.emit(self.sp_x.value(), self.sp_y.value()))
            fila.addWidget(QLabel(letra))
            fila.addWidget(sp)
        cl.addLayout(fila)
        botones = Flujo()
        self.botones: Dict[str, QPushButton] = {}
        for clave, texto in ACCIONES:
            b = QPushButton(texto)
            b.clicked.connect(lambda _=False, c=clave: self.accion.emit(c))
            self.botones[clave] = b
            botones.addWidget(b)
        self.btn_2d = QPushButton("Ver la cara en 2D")
        self.btn_2d.setToolTip("Abre la pestaña «Herrajes a mano» en esta cara, para arrastrarlo con el mouse")
        self.btn_2d.clicked.connect(lambda: self.accion.emit("en_2d"))
        botones.addWidget(self.btn_2d)
        cl.addLayout(botones)
        self.lbl_info = QLabel()
        self.lbl_info.setObjectName("nota")
        self.lbl_info.setWordWrap(True)
        cl.addWidget(self.lbl_info)
        lay.addWidget(self.caja)
        self.setVisible(False)

    def mostrar_otra(self, pieza: str, titulo: str) -> None:
        """Una pieza que sólo se puede ocultar (un perfil, una bandeja, un equipo...)."""
        self.pieza = pieza
        self.lbl_titulo.setText(titulo)
        self.caja.setVisible(False)
        self.btn_ocultar.setVisible(True)
        self.setVisible(True)

    def mostrar(self, pieza: str, titulo: str, w, quitado: bool) -> None:
        """El herraje que tiene elegido la pestaña «Herrajes a mano» (`w`)."""
        self.pieza = pieza
        self.lbl_titulo.setText(titulo)
        self.caja.setVisible(True)
        self.btn_ocultar.setVisible(not quitado)
        ref, opciones = w.opciones_reemplazo()
        self.cmb_ref.clear()
        for r, texto in opciones:
            self.cmb_ref.addItem(texto, r)
        self.cmb_ref.setCurrentIndex(self.cmb_ref.findData(ref))
        self.cmb_ref.setEnabled(w.botones["reemplazar"].isEnabled())
        self.cmb_desde.setCurrentIndex(w.cmb_desde.currentIndex())
        for mio, suyo in ((self.sp_x, w.sp_x), (self.sp_y, w.sp_y)):
            mio.blockSignals(True)
            mio.setValue(suyo.value())
            mio.setEnabled(suyo.isEnabled())
            mio.blockSignals(False)
        for clave, b in self.botones.items():
            b.setEnabled(w.botones[clave].isEnabled())
            b.setToolTip(w.botones[clave].toolTip())
        self.botones["girar"].setEnabled(w.botones["girar"].isEnabled() and (not pieza.startswith("mano:") or
                                                                         w.cmb_giro.isEnabled()))
        self.botones["restaurar"].setVisible(not pieza.startswith("mano:"))
        self.lbl_info.setText(w.lbl_info.text())
        self.setVisible(True)

    def _ref_elegida(self, _i: int) -> None:
        if self.cmb_ref.currentData():
            self.reemplazado.emit(self.cmb_ref.currentData())

    def keyPressEvent(self, ev) -> None:  # noqa: N802
        if ev.key() == Qt.Key.Key_Escape:
            self.cerrado.emit()
        else:
            super().keyPressEvent(ev)
