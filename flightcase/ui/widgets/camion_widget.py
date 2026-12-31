"""Ventana «Carga del camión…»: qué cases van, en qué vehículo y dónde queda cada uno."""

from __future__ import annotations

import os
from dataclasses import replace
from typing import List, Optional

from PySide6.QtCore import QRectF, Qt, QTimer
from PySide6.QtGui import QPainter, QPalette
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QMessageBox,
    QPushButton,
    QSlider,
    QSpinBox,
    QSplitter,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from ...taller import camion as C
from .iconos import renglones
from .tanda_widget import _llenar, _tabla

NUEVO = C.Vehiculo("Mi vehículo", 3000, 1700, 1700)
CAMPOS = (("largo", "Largo por dentro", " mm", 15000), ("ancho", "Ancho por dentro", " mm", 3000),
          ("alto", "Alto por dentro", " mm", 4000), ("carga", "Carga máxima", " kg", 40000),
          ("puerta_ancho", "Ancho de la puerta", " mm", 3000), ("puerta_alto", "Alto de la puerta", " mm", 4000),
          ("rueda_desde", "Pasarruedas: desde la cabina", " mm", 15000), ("rueda_largo", "Pasarruedas: largo", " mm", 3000),
          ("rueda_ancho", "Pasarruedas: ancho de cada uno", " mm", 800),
          ("rueda_alto", "Pasarruedas: alto", " mm", 1000))


class _Plano(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.carga: Optional[C.Carga] = None
        self.hasta: Optional[int] = None
        self.setMinimumSize(420, 380)

    def paintEvent(self, _ev) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(self.palette().color(QPalette.ColorRole.WindowText))
        if self.carga is None:
            p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, "Agregá los cases que vas a cargar.")
            return
        C.dibujar(p, QRectF(self.rect()).adjusted(10, 6, -10, -6), self.carga, self.hasta)


class CamionDialog(QDialog):
    def __init__(self, parent: Optional[QWidget] = None, actual: Optional[C.Bulto] = None, cantidad: int = 1) -> None:
        super().__init__(parent)
        self.setWindowTitle("Carga del camión")
        self.resize(1180, 740)
        self.filas: List[tuple] = []            # (Bulto, cantidad)
        self.carga: Optional[C.Carga] = None
        self.vehiculos = C.cargar_vehiculos() or [replace(NUEVO)]
        lay = QVBoxLayout(self)
        partes = QSplitter()
        lay.addWidget(partes, 1)
        izq = QWidget()
        li = QVBoxLayout(izq)
        li.setContentsMargins(0, 0, 0, 0)
        fv = QHBoxLayout()
        self.cmb = QComboBox()
        fv.addWidget(QLabel("Vehículo"))
        fv.addWidget(self.cmb, 1)
        for texto, slot in (("Nuevo…", self.nuevo_vehiculo), ("Quitar", self.quitar_vehiculo)):
            b = QPushButton(texto)
            b.clicked.connect(lambda _=False, s=slot: s())
            fv.addWidget(b)
        li.addLayout(fv)
        form = QFormLayout()
        self.campos = {}
        for clave, titulo, unidad, tope in CAMPOS:
            sp = QDoubleSpinBox()
            sp.setDecimals(0)
            sp.setRange(200 if clave in ("largo", "ancho", "alto") else 0, tope)
            sp.setSingleStep(10)
            sp.setSuffix(unidad)
            if clave == "carga":
                sp.setSpecialValueText("sin controlar")
            elif clave.startswith("puerta"):
                sp.setSpecialValueText("como la caja")
            elif clave != "rueda_desde" and clave.startswith("rueda"):
                sp.setSpecialValueText("no tiene")
            sp.valueChanged.connect(lambda v, c=clave: self._campo(c, v))
            self.campos[clave] = sp
            form.addRow(titulo, sp)
        li.addLayout(form)
        li.addWidget(QLabel("Cases"))
        self.tabla = _tabla(["Case", "Cant.", "Medida de afuera", "Peso", "Encima", "Baja primero"], 0)
        self.tabla.horizontalHeader().setMinimumSectionSize(60)
        li.addWidget(self.tabla, 1)
        fb = QHBoxLayout()
        for texto, slot in (("Agregar cases…", self.agregar), ("Agregar otro bulto…", self.agregar_bulto),
                            ("Quitar", self.quitar)):
            b = QPushButton(texto)
            b.clicked.connect(lambda _=False, s=slot: s())
            fb.addWidget(b)
        li.addLayout(fb)
        partes.addWidget(izq)
        tabs = QTabWidget()
        der = QWidget()
        ld = QVBoxLayout(der)
        self.plano = _Plano()
        ld.addWidget(self.plano, 1)
        fp = QHBoxLayout()
        self.lbl_paso = QLabel()
        self.paso = QSlider(Qt.Orientation.Horizontal)
        self.paso.valueChanged.connect(self._ver_paso)
        fp.addWidget(QLabel("Orden de carga"))
        fp.addWidget(self.paso, 1)
        fp.addWidget(self.lbl_paso)
        ld.addLayout(fp)
        tabs.addTab(der, "Plano")
        self.lista = _tabla(["N.º", "Case", "Lugar"], 2)
        tabs.addTab(self.lista, "Lista")
        partes.addWidget(tabs)
        partes.setSizes([560, 620])
        self.lbl = QLabel()
        self.lbl.setWordWrap(True)
        lay.addWidget(self.lbl)
        pie = QHBoxLayout()
        pie.addStretch(1)
        self.btn_pdf = QPushButton("Guardar en PDF…")
        self.btn_pdf.clicked.connect(lambda: self.exportar())
        cerrar = QPushButton("Cerrar")
        cerrar.clicked.connect(self.accept)
        pie.addWidget(self.btn_pdf)
        pie.addWidget(cerrar)
        lay.addLayout(pie)
        for b in self.findChildren(QPushButton):
            b.setAutoDefault(False)
        self._reloj = QTimer(self)
        self._reloj.setSingleShot(True)
        self._reloj.timeout.connect(self.recalcular)
        self.cmb.currentIndexChanged.connect(self._elegir_vehiculo)
        self._listar_vehiculos(0)
        if actual is not None:
            self.filas.append((actual, cantidad))
        self._listar()
        self.recalcular()

    # ------------------------------------------------------------ vehículo
    @property
    def vehiculo(self) -> C.Vehiculo:
        return self.vehiculos[max(self.cmb.currentIndex(), 0)]

    def _listar_vehiculos(self, i: int) -> None:
        self.cmb.blockSignals(True)
        self.cmb.clear()
        self.cmb.addItems([v.nombre for v in self.vehiculos])
        self.cmb.setCurrentIndex(i)
        self.cmb.blockSignals(False)
        self._elegir_vehiculo()

    def _elegir_vehiculo(self, *_a) -> None:
        for clave, sp in self.campos.items():
            sp.blockSignals(True)
            sp.setValue(getattr(self.vehiculo, clave))
            sp.blockSignals(False)
        self._reloj.start(50)

    def _campo(self, clave: str, valor: float) -> None:
        setattr(self.vehiculo, clave, valor)
        self._reloj.start(500)

    def nuevo_vehiculo(self, nombre: Optional[str] = None) -> None:
        if nombre is None:
            nombre, ok = QInputDialog.getText(self, "Vehículo nuevo", "Nombre del vehículo")
            if not ok:
                return
        if nombre.strip():
            self.vehiculos.append(replace(self.vehiculo, nombre=nombre.strip()))
            self._listar_vehiculos(len(self.vehiculos) - 1)

    def quitar_vehiculo(self) -> None:
        del self.vehiculos[max(self.cmb.currentIndex(), 0)]
        self.vehiculos = self.vehiculos or [replace(NUEVO)]
        self._listar_vehiculos(0)

    def done(self, r: int) -> None:
        try:
            C.guardar_vehiculos(self.vehiculos)
        except OSError as e:
            QMessageBox.warning(self, "Carga del camión", f"No se pudieron guardar los vehículos:\n{e}")
        super().done(r)

    # ------------------------------------------------------------ cases
    def _listar(self) -> None:
        self.tabla.setRowCount(len(self.filas))
        for i, (b, n) in enumerate(self.filas):
            self.tabla.setItem(i, 0, QTableWidgetItem(b.nombre))
            sp = QSpinBox()
            sp.setRange(1, 200)
            sp.setValue(n)
            sp.valueChanged.connect(lambda v, i=i: self._cantidad(i, v))
            self.tabla.setCellWidget(i, 1, sp)
            self.tabla.setItem(i, 2, QTableWidgetItem(f"{b.ancho:.0f} × {b.prof:.0f} × {b.alto:.0f}"))
            for col, clave in ((3, "peso"), (4, "encima")):
                w = QSpinBox()
                w.setRange(0, 5000)
                w.setSuffix(" kg")
                w.setValue(round(getattr(b, clave)))
                if clave == "encima":
                    w.setSpecialValueText("nada")
                    w.setToolTip("Cuántos kg se le pueden apoyar arriba. La app propone 100: ponelo según cómo está armado")
                w.valueChanged.connect(lambda v, b=b, c=clave: self._cambiar(b, c, float(v)))
                self.tabla.setCellWidget(i, col, w)
            ch = QCheckBox()
            ch.setChecked(b.primero)
            ch.toggled.connect(lambda v, b=b: self._cambiar(b, "primero", v))
            self.tabla.setCellWidget(i, 5, ch)
        self._reloj.start(50)

    def _cantidad(self, i: int, n: int) -> None:
        self.filas[i] = (self.filas[i][0], n)
        self._reloj.start(300)

    def _cambiar(self, b: C.Bulto, clave: str, valor) -> None:
        setattr(b, clave, valor)
        self._reloj.start(300)

    def agregar(self, rutas: Optional[List[str]] = None) -> None:
        from ...taller.tanda import leer_case
        if rutas is None:
            from .proyectos_widget import carpeta_proyectos
            rutas, _ = QFileDialog.getOpenFileNames(self, "Cases para cargar", carpeta_proyectos(), "Proyecto del taller (*.scad)")
        fallas = []
        for r in rutas:
            try:
                c = leer_case(r)
                self.filas.append((C.de_resultado(c.nombre, c.res), c.cantidad))
            except Exception as e:  # noqa: BLE001  (un archivo roto no debe frenar a los demás)
                fallas.append(f"{os.path.basename(r)}: {e}")
        if fallas:
            QMessageBox.warning(self, "Carga del camión", "No se pudieron leer:\n" + "\n".join(fallas))
        self._listar()

    def agregar_bulto(self, texto: Optional[str] = None) -> None:
        """Algo que no es un case de la app: una tarima, un parlante…"""
        if texto is None:
            texto, ok = QInputDialog.getText(self, "Otro bulto", "Nombre, ancho, fondo, alto (mm) y peso (kg), separados "
                                             "con punto y coma:", text="Tarima; 2000; 1000; 200; 45")
            if not ok:
                return
        try:
            nombre, *n = [x.strip() for x in texto.split(";")]
            w, d, h, kg = (float(x.replace(",", ".")) for x in n)
            if min(w, d, h) <= 0 or kg < 0 or max(w, d, h, kg) > 1e5:       # también descarta nan
                raise ValueError
            if not all(x == x for x in (w, d, h, kg)):
                raise ValueError
        except ValueError:
            QMessageBox.warning(self, "Otro bulto", "Tiene que ser: nombre; ancho; fondo; alto; peso.")
            return
        self.filas.append((C.Bulto(nombre or "Bulto", w, d, h, kg), 1))
        self._listar()

    def quitar(self) -> None:
        for i in sorted({ix.row() for ix in self.tabla.selectedIndexes()}, reverse=True):
            del self.filas[i]
        self._listar()

    # ------------------------------------------------------------ resultado
    def recalcular(self) -> None:
        self._reloj.stop()
        bultos = [replace(b, indice=i) for i, (b, n) in enumerate(self.filas) for _ in range(n)]
        self.carga = C.acomodar(self.vehiculo, bultos) if bultos else None
        self.plano.carga = self.carga
        c = self.carga
        n = len(c.puestos) if c else 0
        self.paso.blockSignals(True)
        self.paso.setRange(0, n)
        self.paso.setValue(n)
        self.paso.blockSignals(False)
        self._ver_paso(n)
        self.btn_pdf.setEnabled(n > 0)
        filas = [[i + 1, p.bulto.nombre, C.lugar(c, i)] for i, p in enumerate(c.puestos)] if c else []
        _llenar(self.lista, filas + [["", b.nombre, "No va: " + m] for b, m in (c.afuera if c else [])])
        if c is None:
            self.lbl.setText("Medí la caja del vehículo por dentro y agregá los cases.")
            return
        no_van = []
        if c.afuera:
            motivos = {}
            for b, m in c.afuera:
                motivos.setdefault((b.nombre, m), []).append(b)
            no_van = [f"No {'entra' if len(v) == 1 else 'entran'}: {nom}" + (f" ({len(v)})" if len(v) > 1 else "") + f", {m}."
                  for (nom, m), v in list(motivos.items())[:5]]
        self.lbl.setText(renglones(C.resumen(c).split("\n"), no_van + list(c.avisos)))

    def _ver_paso(self, n: int) -> None:
        self.plano.hasta = n
        self.lbl_paso.setText(f"{n} de {self.paso.maximum()}")
        self.plano.update()

    def exportar(self, ruta: Optional[str] = None) -> Optional[str]:
        if self.carga is None:
            return None
        if ruta is None:
            ruta, _ = QFileDialog.getSaveFileName(self, "Guardar la carga", f"carga {self.vehiculo.nombre}.pdf", "PDF (*.pdf)")
        if not ruta:
            return None
        try:
            C.exportar_pdf(ruta, self.carga)
        except OSError as e:
            QMessageBox.critical(self, "Carga del camión", f"No se pudo guardar:\n{e}")
            return None
        return ruta
