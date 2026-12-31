"""Ventana «Contorno desde una foto…»: del equipo sobre una hoja blanca al calado de la espuma."""

from __future__ import annotations

import os
import re
from typing import Any, Callable, List, Optional

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPainterPath, QPen, QPolygonF
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from ...paths import user_data_dir
from .iconos import aviso
from ...taller import contorno_foto as F

PROPIA = "Otra medida"
C_HOJA, C_CONTORNO = QColor("#e08a1e"), QColor("#0a84ff")


def _qimage(im: np.ndarray) -> QImage:
    im = np.ascontiguousarray(im)
    return QImage(im.data, im.shape[1], im.shape[0], im.shape[1] * 3, QImage.Format.Format_RGB888).copy()


class _Lienzo(QWidget):
    """Una imagen ajustada a la ventana, con esquinas para arrastrar o un contorno encima."""

    movida = Signal()

    def __init__(self, vacio: str) -> None:
        super().__init__()
        self.vacio = vacio
        self.imagen: Optional[QImage] = None
        self.esquinas: List[QPointF] = []
        self.camino: Optional[QPainterPath] = None      # en píxeles de la imagen
        self._toma: Optional[int] = None
        self.setMinimumSize(320, 300)

    def _marco(self) -> tuple:
        w, h = self.imagen.width(), self.imagen.height()
        k = min(self.width() / w, self.height() / h)
        return k, (self.width() - w * k) / 2, (self.height() - h * k) / 2

    def paintEvent(self, _ev) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        p.fillRect(self.rect(), QColor("#2b2d31"))
        if self.imagen is None:
            p.setPen(QColor("#c9ccd1"))
            p.drawText(self.rect().adjusted(20, 20, -20, -20), Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap,
                       self.vacio)
            return
        k, dx, dy = self._marco()
        p.drawImage(QRectF(dx, dy, self.imagen.width() * k, self.imagen.height() * k), self.imagen)
        if self.camino is not None:
            p.save()
            p.translate(dx, dy)
            p.scale(k, k)
            pluma = QPen(C_CONTORNO, 2)
            pluma.setCosmetic(True)
            p.setPen(pluma)
            p.setBrush(QColor(10, 132, 255, 50))
            p.drawPath(self.camino)
            p.restore()
        if self.esquinas:
            pts = [QPointF(dx + q.x() * k, dy + q.y() * k) for q in self.esquinas]
            p.setPen(QPen(C_HOJA, 2))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPolygon(QPolygonF(pts))
            p.setBrush(QColor(224, 138, 30, 90))
            for q in pts:
                p.drawEllipse(q, 9, 9)
                p.drawPoint(q)

    def mousePressEvent(self, ev) -> None:  # noqa: N802
        if self.imagen is None or not self.esquinas or ev.button() != Qt.MouseButton.LeftButton:
            return
        k, dx, dy = self._marco()
        d = [(QPointF(dx + q.x() * k, dy + q.y() * k) - ev.position()).manhattanLength() for q in self.esquinas]
        i = min(range(4), key=d.__getitem__)
        self._toma = i if d[i] < 40 else None

    def mouseMoveEvent(self, ev) -> None:  # noqa: N802
        if self._toma is None:
            return
        k, dx, dy = self._marco()
        x = min(max((ev.position().x() - dx) / k, 0), self.imagen.width())
        y = min(max((ev.position().y() - dy) / k, 0), self.imagen.height())
        self.esquinas[self._toma] = QPointF(x, y)
        self.update()

    def mouseReleaseEvent(self, _ev) -> None:  # noqa: N802
        if self._toma is not None:
            self._toma = None
            self.movida.emit()


class ContornoDialog(QDialog):
    """`agregar(fila)` recibe la fila lista para la tabla de equipos."""

    def __init__(self, parent: Optional[QWidget] = None, agregar: Optional[Callable[[List[Any]], None]] = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Contorno desde una foto")
        self.resize(1080, 700)
        self.agregar = agregar
        self.foto: Optional[np.ndarray] = None
        self.contorno: Optional[F.Contorno] = None
        lay = QVBoxLayout(self)
        ayuda = QLabel("Apoyá el equipo en una hoja blanca, sobre una mesa más oscura, sin que tape las esquinas ni el "
                       "borde. Sacá la foto derecho desde arriba y de lejos (con zoom si podés), con luz pareja.")
        ayuda.setWordWrap(True)
        lay.addWidget(ayuda)
        vistas = QHBoxLayout()
        self.v_foto = _Lienzo("Elegí la foto del equipo sobre la hoja.")
        self.v_foto.movida.connect(self.calcular)
        self.v_hoja = _Lienzo("Acá se ve la hoja derecha, con el contorno encontrado.")
        vistas.addWidget(self.v_foto, 1)
        vistas.addWidget(self.v_hoja, 1)
        lay.addLayout(vistas, 1)

        fila = QHBoxLayout()
        lay.addLayout(fila)
        f1, f2 = QFormLayout(), QFormLayout()
        fila.addLayout(f1, 1)
        fila.addLayout(f2, 1)
        self.cmb_hoja = QComboBox()
        self.cmb_hoja.addItems([*F.HOJAS, PROPIA])
        self.sp_w, self.sp_h = QDoubleSpinBox(), QDoubleSpinBox()
        for sp, v in ((self.sp_w, 700.0), (self.sp_h, 500.0)):
            sp.setRange(50, 2500)
            sp.setDecimals(1)
            sp.setSuffix(" mm")
            sp.setValue(v)
            sp.setEnabled(False)
            sp.valueChanged.connect(self._programar)
        medida = QHBoxLayout()
        for w in (self.cmb_hoja, self.sp_w, self.sp_h):
            medida.addWidget(w)
        f1.addRow("Hoja", medida)
        self.sl_sens = QSlider(Qt.Orientation.Horizontal)
        self.sl_sens.setRange(-10, 10)
        self.sl_sens.setToolTip("A la derecha toma también lo que se parece al papel; a la izquierda, sólo lo muy distinto")
        f1.addRow("Sensibilidad", self.sl_sens)
        self.chk_agujeros = QCheckBox("Seguir también los agujeros del equipo")
        f1.addRow("", self.chk_agujeros)
        self.sp_real = QDoubleSpinBox()
        self.sp_real.setRange(0, 2500)
        self.sp_real.setDecimals(1)
        self.sp_real.setSuffix(" mm")
        self.sp_real.setSpecialValueText("sin corregir")
        self.sp_real.setToolTip("La foto agranda un poco lo que está más cerca de la cámara que la hoja. Medí el lado más "
                                "largo del equipo con calibre o cinta y el contorno se lleva a esa medida.")
        f2.addRow("Lado largo, medido", self.sp_real)
        self.ed_nombre = QLineEdit()
        f2.addRow("Nombre del equipo", self.ed_nombre)
        self.sp_alto = QDoubleSpinBox()
        self.sp_alto.setRange(1, 1000)
        self.sp_alto.setValue(50)
        self.sp_alto.setSuffix(" mm")
        f2.addRow("Alto del equipo", self.sp_alto)

        self.lbl = QLabel("")
        self.lbl.setWordWrap(True)
        lay.addWidget(self.lbl)
        bs = QHBoxLayout()
        lay.addLayout(bs)
        b = QPushButton("Elegir foto…")
        b.clicked.connect(lambda: self.elegir())
        bs.addWidget(b)
        self.btn_buscar = QPushButton("Buscar la hoja de nuevo")
        self.btn_buscar.clicked.connect(self.buscar)
        bs.addWidget(self.btn_buscar)
        bs.addStretch(1)
        self.btn_guardar = QPushButton("Guardar el contorno (.dxf / .svg)…")
        self.btn_guardar.clicked.connect(lambda: self.guardar())
        bs.addWidget(self.btn_guardar)
        self.btn_agregar = QPushButton("Agregar a los equipos del case")
        self.btn_agregar.setVisible(agregar is not None)
        self.btn_agregar.clicked.connect(lambda: self.agregar_equipo())
        bs.addWidget(self.btn_agregar)
        b = QPushButton("Cerrar")
        b.clicked.connect(self.accept)
        bs.addWidget(b)

        self._reloj = QTimer(self)
        self._reloj.setSingleShot(True)
        self._reloj.timeout.connect(self.calcular)
        self.cmb_hoja.currentTextChanged.connect(self._cambio_hoja)
        self.sl_sens.valueChanged.connect(self._programar)
        self.chk_agujeros.toggled.connect(self._programar)
        self.sp_real.valueChanged.connect(self._mostrar)
        self._mostrar()

    # ------------------------------------------------------------ foto
    def elegir(self, ruta: Optional[str] = None) -> None:
        if ruta is None:
            ruta, _ = QFileDialog.getOpenFileName(self, "Foto del equipo sobre la hoja", "",
                                                  "Fotos (*.jpg *.jpeg *.png *.webp *.tif *.tiff *.bmp)")
        if not ruta:
            return
        try:
            self.foto = F.abrir(ruta)
        except (F.ErrorContorno, OSError) as e:
            QMessageBox.warning(self, "Contorno desde una foto", f"{e}.")
            return
        self.v_foto.imagen = _qimage(self.foto)
        if not self.ed_nombre.text():
            self.ed_nombre.setText(os.path.splitext(os.path.basename(ruta))[0])
        self.buscar()

    def buscar(self) -> None:
        if self.foto is None:
            return
        esq = F.buscar_hoja(self.foto)
        self._encontrada = esq is not None
        if esq is None:
            h, w = self.foto.shape[:2]
            esq = [(w * a, h * b) for a, b in ((0.15, 0.15), (0.85, 0.15), (0.85, 0.85), (0.15, 0.85))]
        self.v_foto.esquinas = [QPointF(*q) for q in esq]
        self.v_foto.update()
        if self._encontrada:
            self.calcular()
        else:
            self.contorno = None
            self.v_hoja.imagen = self.v_hoja.camino = None
            self._mostrar("No se encontró la hoja: arrastrá los cuatro círculos hasta sus esquinas.")

    def _cambio_hoja(self, texto: str) -> None:
        for sp in (self.sp_w, self.sp_h):
            sp.setEnabled(texto == PROPIA)
        self._programar()

    def _programar(self, *_a) -> None:
        self._reloj.start(250)

    def medida_hoja(self) -> tuple:
        """(ancho, alto) como se ve la hoja en la foto."""
        a, b = F.HOJAS.get(self.cmb_hoja.currentText()) or (self.sp_w.value(), self.sp_h.value())
        largo, corto = max(a, b), min(a, b)
        acostada = F.hoja_acostada([(q.x(), q.y()) for q in self.v_foto.esquinas])
        return (largo, corto) if acostada else (corto, largo)

    def calcular(self) -> None:
        if self.foto is None:
            return
        self.contorno, error = None, ""
        self._toca = False
        w, h = self.medida_hoja()
        escala = max(F.MM_POR_PIXEL, max(w, h) / 1400)
        try:
            derecha = F.enderezar(self.foto, [(q.x(), q.y()) for q in self.v_foto.esquinas], w, h, escala)
            self.v_hoja.imagen, self.v_hoja.camino = _qimage(derecha), None
            m = F.separar(derecha, self.sl_sens.value() / 10, self.chk_agujeros.isChecked(), escala)
            self._toca = F.toca_el_borde(m, escala)
            self.contorno = F.trazar(m, escala)
        except F.ErrorContorno as e:
            error = f"{str(e)[:1].upper()}{str(e)[1:]}."
        else:
            ys, xs = np.nonzero(m)
            x0, y1 = xs.min(), ys.max() + 1
            camino = QPainterPath()
            for p in self.contorno.poligonos:
                camino.addPolygon(QPolygonF([QPointF(x0 + x / escala, y1 - y / escala) for x, y in p]))
                camino.closeSubpath()
            self.v_hoja.camino = camino
        self._mostrar(error)

    # ------------------------------------------------------------ resultado
    def final(self) -> Optional[F.Contorno]:
        """El contorno con la corrección de la medida real."""
        if self.contorno is None:
            return None
        return self.contorno.escalado(self.sp_real.value()) if self.sp_real.value() > 0 else self.contorno

    def _mostrar(self, texto: Any = "") -> None:
        self.v_hoja.update()
        c = self.final()
        for b in (self.btn_guardar, self.btn_agregar):
            b.setEnabled(c is not None)
        self.btn_buscar.setEnabled(self.foto is not None)
        if c is None:
            self.lbl.setText(texto if isinstance(texto, str) else "")
            return
        w, h = c.medida
        t = f"<b>{w:.1f} × {h:.1f} mm</b>".replace(".", ",")
        if self.sp_real.value() > 0:
            k = self.sp_real.value() / max(self.contorno.medida)
            t += f" (corregido {100 * (k - 1):+.1f} %)".replace(".", ",")
            if not 0.85 < k < 1.05:
                t += ". Es mucha corrección: revisá las esquinas y la medida de la hoja"
        else:
            t += ". Sin corregir: cuanto más alto es el equipo, más grande sale. Cargá su lado largo medido"
        t += ". La holgura de la espuma se suma después, en el case."
        if self._toca:
            t += ("<br><span style='color:#f0b44c'>" + aviso("El equipo llega al borde de la hoja: puede faltar una parte. Usá una "
                  "hoja más grande.") + "</span>")
        self.lbl.setText(t)

    def guardar(self, ruta: Optional[str] = None) -> Optional[str]:
        c = self.final()
        if c is None:
            return None
        if ruta is None:
            ruta, filtro = QFileDialog.getSaveFileName(self, "Guardar el contorno", self._archivo() + ".dxf",
                                                       "DXF en mm (*.dxf);;SVG en mm (*.svg)")
            if ruta and not ruta.lower().endswith((".dxf", ".svg")):
                ruta += ".svg" if "svg" in filtro else ".dxf"
        if not ruta:
            return None
        try:
            F.guardar(c, ruta)
        except OSError as e:
            QMessageBox.critical(self, "Contorno desde una foto", f"No se pudo guardar:\n{e}")
            return None
        return ruta

    def _archivo(self) -> str:
        return re.sub(r"[^\w\- ]+", "_", self.ed_nombre.text().strip()) or "equipo"

    def agregar_equipo(self) -> None:
        """Guarda el contorno en los datos de la app y suma el equipo al case."""
        c = self.final()
        if c is None or self.agregar is None:
            return
        carpeta = os.path.join(str(user_data_dir()), "contornos")
        os.makedirs(carpeta, exist_ok=True)
        base, i = self._archivo(), 1
        while os.path.exists(ruta := os.path.join(carpeta, base + (f" {i}" if i > 1 else "") + ".svg")):
            i += 1
        if self.guardar(ruta) is None:
            return
        w, h = c.medida
        self.agregar([self.ed_nombre.text().strip() or "Equipo", round(w, 1), round(h, 1), self.sp_alto.value(), 0,
                      "c", "c", 0, ruta])
        self.lbl.setText("Agregado a los equipos del case. Su contorno quedó en " + ruta)
