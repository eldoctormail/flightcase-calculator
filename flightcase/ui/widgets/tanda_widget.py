"""Ventanas «Tanda de varios cases» y «Stock y retazos»."""

from __future__ import annotations

import os
from typing import Any, Dict, List, Optional

from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from ...taller import stock as S
from ...taller import tanda as T
from .iconos import renglones
from .placas_widget import _f, _Lienzo, girar_permitido


def _tabla(titulos: List[str], ancha: int, editable: bool = False) -> QTableWidget:
    t = QTableWidget(0, len(titulos))
    t.setHorizontalHeaderLabels(titulos)
    t.verticalHeader().hide()
    t.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
    t.horizontalHeader().setSectionResizeMode(ancha, QHeaderView.ResizeMode.Stretch)
    t.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    if not editable:
        t.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    return t


def _llenar(t: QTableWidget, filas: List[List[Any]]) -> None:
    t.setRowCount(len(filas))
    for i, fila in enumerate(filas):
        for j, v in enumerate(fila):
            t.setItem(i, j, QTableWidgetItem(str(v)))


class StockDialog(QDialog):
    """Tres tablas para cargar a mano lo que hay. Se guarda con «Guardar»."""

    CAMPOS = {"retazos": ["material", "largo", "ancho", "cantidad"], "barras": ["perfil", "largo", "cantidad"],
              "herrajes": ["nombre", "ref", "cantidad"]}

    def __init__(self, parent: Optional[QWidget] = None, res=None, compras: Optional[List[Dict[str, Any]]] = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Stock y retazos")
        self.resize(720, 460)
        self.nombres = self._nombres_conocidos(res, compras or [])
        lay = QVBoxLayout(self)
        ayuda = QLabel("Lo que tenés en el taller. La tanda lo usa antes de pedir material nuevo. El nombre tiene que ser "
                       "el mismo que usa el case: elegilo de la lista.")
        ayuda.setWordWrap(True)
        lay.addWidget(ayuda)
        self.tabs = QTabWidget()
        lay.addWidget(self.tabs, 1)
        self.tablas = {
            "retazos": _tabla(["Material", "Largo (mm)", "Ancho (mm)", "Cantidad"], 0, True),
            "barras": _tabla(["Perfil", "Largo (mm)", "Cantidad"], 0, True),
            "herrajes": _tabla(["Herraje", "Referencia", "Cantidad"], 0, True)}
        datos = S.cargar()
        for clave, titulo in (("retazos", "Retazos de placa"), ("barras", "Tramos de perfil"), ("herrajes", "Herrajes")):
            pag = QWidget()
            pl = QVBoxLayout(pag)
            pl.addWidget(self.tablas[clave], 1)
            fila = QHBoxLayout()
            mas, menos = QPushButton("Agregar"), QPushButton("Quitar")
            mas.clicked.connect(lambda _=False, k=clave: self.agregar(k, {}))
            menos.clicked.connect(lambda _=False, k=clave: self.quitar(k))
            fila.addWidget(mas)
            fila.addWidget(menos)
            fila.addStretch(1)
            pl.addLayout(fila)
            self.tabs.addTab(pag, titulo)
            for f in datos[clave]:
                self.agregar(clave, f)
        botones = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        botones.button(QDialogButtonBox.StandardButton.Save).setText("Guardar")
        botones.button(QDialogButtonBox.StandardButton.Cancel).setText("Cancelar")
        botones.accepted.connect(self.accept)
        botones.rejected.connect(self.reject)
        lay.addWidget(botones)

    @staticmethod
    def _nombres_conocidos(res, compras) -> Dict[str, List[tuple]]:
        out: Dict[str, List[tuple]] = {"retazos": [], "barras": [], "herrajes": []}
        if res is not None:
            compras = compras + T.armar([T.CaseDeTanda("", res)]).compras
        for c in compras:
            k = {"placa": "retazos", "barra": "barras"}.get(c["tipo"], "herrajes")
            out[k].append((c["material"].removeprefix("Placa ") if k == "retazos" else c["material"], c["ref"]))
        return {k: sorted(set(v)) for k, v in out.items()}

    def agregar(self, clave: str, f: Dict[str, Any]) -> None:
        t = self.tablas[clave]
        i = t.rowCount()
        t.insertRow(i)
        for j, campo in enumerate(self.CAMPOS[clave]):
            v = f.get(campo, 1 if campo == "cantidad" else "")
            if j == 0:
                combo = QComboBox()
                combo.setEditable(True)
                for nombre, ref in self.nombres[clave]:
                    combo.addItem(nombre, ref)
                combo.setCurrentIndex(-1)
                combo.setEditText(str(v))
                if clave == "herrajes":         # al elegirlo de la lista trae su referencia
                    combo.activated.connect(lambda n, c=combo: self._poner_ref(c, n))
                t.setCellWidget(i, j, combo)
            else:
                t.setItem(i, j, QTableWidgetItem(_f(v) if isinstance(v, float) else str(v)))

    def _poner_ref(self, combo: QComboBox, n: int) -> None:
        t = self.tablas["herrajes"]
        for i in range(t.rowCount()):
            if t.cellWidget(i, 0) is combo:
                t.item(i, 1).setText(str(combo.itemData(n) or ""))

    def quitar(self, clave: str) -> None:
        t = self.tablas[clave]
        filas = {ix.row() for ix in t.selectedIndexes()} or ({t.currentRow()} if t.currentRow() >= 0 else set())
        for i in sorted(filas, reverse=True):
            t.removeRow(i)

    def datos(self) -> Dict[str, List[Dict[str, Any]]]:
        out = {}
        for clave, t in self.tablas.items():
            out[clave] = [{c: (t.cellWidget(i, 0).currentText() if j == 0 else t.item(i, j).text())
                           for j, c in enumerate(self.CAMPOS[clave])} for i in range(t.rowCount())]
        return out

    def accept(self) -> None:
        crudo = self.datos()
        for clave, t in self.tablas.items():
            for i, f in enumerate(crudo[clave]):
                if any(str(v).strip() for k, v in f.items() if k != "cantidad") and not S.limpiar({clave: [f]})[clave]:
                    self.tabs.setCurrentIndex(list(self.tablas).index(clave))
                    t.selectRow(i)
                    QMessageBox.warning(self, "Stock y retazos", f"A la fila {i + 1} le falta el nombre, una medida o la cantidad.")
                    return
        try:
            S.guardar(crudo)
        except OSError as e:
            QMessageBox.critical(self, "Stock y retazos", f"No se pudo guardar:\n{e}")
            return
        super().accept()


class TandaDialog(QDialog):
    def __init__(self, parent: Optional[QWidget] = None, actual: Optional[T.CaseDeTanda] = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Tanda de varios cases")
        self.resize(1100, 700)
        self.cases: List[T.CaseDeTanda] = []
        self.tanda: Optional[T.Tanda] = None
        self._cortada = False
        lay = QVBoxLayout(self)
        partes = QSplitter()
        lay.addWidget(partes, 1)
        izq = QWidget()
        li = QVBoxLayout(izq)
        li.setContentsMargins(0, 0, 0, 0)
        li.addWidget(QLabel("Cases de la tanda"))
        self.tabla = _tabla(["N.º", "Case", "Cantidad"], 1)
        li.addWidget(self.tabla, 1)
        fila = QHBoxLayout()
        self.btn_agregar, self.btn_quitar = QPushButton("Agregar cases…"), QPushButton("Quitar")
        self.btn_agregar.clicked.connect(lambda: self.agregar())
        self.btn_quitar.clicked.connect(self.quitar)
        fila.addWidget(self.btn_agregar)
        fila.addWidget(self.btn_quitar)
        li.addLayout(fila)
        partes.addWidget(izq)
        self.tabs = QTabWidget()
        partes.addWidget(self.tabs)
        partes.setSizes([330, 770])
        self.t_compras = _tabla(["Ref.", "Material", "Detalle", "Lleva", "Hay", "Comprar"], 1)
        self.tabs.addTab(self.t_compras, "Qué comprar")
        self.lienzo = _Lienzo()
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(self.lienzo)
        self.tabs.addTab(scroll, "Placas")
        self.t_barras = _tabla(["Perfil", "Barra", "Cortes", "Sobra"], 2)
        self.tabs.addTab(self.t_barras, "Perfiles")
        self.lbl = QLabel()
        self.lbl.setWordWrap(True)
        lay.addWidget(self.lbl)
        pie = QHBoxLayout()
        self.btn_stock = QPushButton("Stock y retazos…")
        self.btn_stock.clicked.connect(self.ver_stock)
        self.btn_cortada = QPushButton("Ya la corté: actualizar el stock")
        self.btn_cortada.setToolTip("Descuenta del stock lo que usó la tanda y suma los retazos y tramos que sobraron")
        self.btn_cortada.clicked.connect(self.dar_por_cortada)
        self.btn_exportar = QPushButton("Exportar la tanda…")
        self.btn_exportar.setObjectName("principal")
        self.btn_exportar.clicked.connect(lambda: self.exportar())
        cerrar = QPushButton("Cerrar")
        cerrar.clicked.connect(self.accept)
        for b in (self.btn_stock, self.btn_cortada):
            pie.addWidget(b)
        pie.addStretch(1)
        for b in (self.btn_exportar, cerrar):
            pie.addWidget(b)
        lay.addLayout(pie)
        for b in self.findChildren(QPushButton):
            b.setAutoDefault(False)
        if actual is not None:
            self.cases.append(actual)
        self._listar()

    def _listar(self) -> None:
        self.tabla.setRowCount(len(self.cases))
        for i, c in enumerate(self.cases):
            self.tabla.setItem(i, 0, QTableWidgetItem(str(i + 1)))
            it = QTableWidgetItem(c.nombre)
            it.setToolTip(c.ruta or "El case abierto, sin guardar")
            self.tabla.setItem(i, 1, it)
            sp = QSpinBox()
            sp.setRange(1, 999)
            sp.setValue(c.cantidad)
            sp.valueChanged.connect(lambda v, c=c: self._cantidad(c, v))
            self.tabla.setCellWidget(i, 2, sp)
        self.recalcular()

    def _cantidad(self, c: T.CaseDeTanda, v: int) -> None:
        c.cantidad = v
        self.recalcular()

    def agregar(self, rutas: Optional[List[str]] = None) -> None:
        if rutas is None:
            from .proyectos_widget import carpeta_proyectos
            rutas, _ = QFileDialog.getOpenFileNames(self, "Cases para la tanda", carpeta_proyectos(), "Proyecto del taller (*.scad)")
        fallas = []
        for r in rutas:
            try:
                self.cases.append(T.leer_case(r))
            except Exception as e:  # noqa: BLE001  (un archivo roto no debe frenar a los demás)
                fallas.append(f"{os.path.basename(r)}: {e}")
        if fallas:
            QMessageBox.warning(self, "Tanda", "No se pudieron leer:\n" + "\n".join(fallas))
        self._listar()

    def quitar(self) -> None:
        for i in sorted({ix.row() for ix in self.tabla.selectedIndexes()}, reverse=True):
            del self.cases[i]
        self._listar()

    def recalcular(self) -> None:
        self._cortada = False
        try:
            self.tanda = T.armar(self.cases, S.cargar(), girar_permitido()) if self.cases else None
            error = ""
        except Exception as e:  # noqa: BLE001
            self.tanda, error = None, f"No se pudo armar la tanda: {e}"
        t = self.tanda
        self.lienzo.set_placas(t.placas if t else [])
        _llenar(self.t_compras, [[c["ref"], c["material"], c["detalle"], c["necesita"], c["hay"], c["comprar"]]
                                 for c in t.compras] if t else [])
        _llenar(self.t_barras, [[b["perfil"], _f(b["largo"]) + (" (stock)" if b["retazo"] else ""),
                                 " + ".join(T.resumen_tramos(b)), _f(b["sobra"])] for b in t.barras] if t else [])
        for b in (self.btn_exportar, self.btn_cortada):
            b.setEnabled(bool(t and t.piezas))
        if t:
            nuevas = sum(1 for p in t.placas if not p.get("retazo"))
            texto = f"{nuevas} placa{'s' if nuevas != 1 else ''} para comprar"
            if len(t.placas) > nuevas:
                texto += f" y {len(t.placas) - nuevas} retazo{'s' if len(t.placas) - nuevas > 1 else ''} del stock"
            if len(self.cases) > 1:
                sueltas = sum(1 for c in self.cases for p in T.armar([c], None, girar_permitido()).placas)
                texto += f". Cortando cada case aparte serían {sueltas}."
            self.lbl.setText(renglones([texto], t.avisos[:6])
                             + (f"<br>… y {len(t.avisos) - 6} avisos más" if len(t.avisos) > 6 else ""))
        else:
            self.lbl.setText(error or "Agregá los cases que vas a cortar juntos.")

    def ver_stock(self) -> None:
        if StockDialog(self, None, self.tanda.compras if self.tanda else []).exec():
            self.recalcular()

    def dar_por_cortada(self, confirmar: bool = True) -> bool:
        if self.tanda is None or self._cortada:
            return False
        nuevo = S.despues_de(S.cargar(), self.tanda)
        if confirmar:
            r = QMessageBox.question(self, "Tanda", "Se descuenta del stock lo que usa esta tanda y se suman los retazos y tramos "
                                     "que sobran. ¿Ya la cortaste?", QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel)
            if r != QMessageBox.StandardButton.Yes:
                return False
        try:
            S.guardar(nuevo)
        except OSError as e:
            QMessageBox.critical(self, "Tanda", f"No se pudo guardar el stock:\n{e}")
            return False
        self._cortada = True            # no se descuenta dos veces: hay que cambiar la tanda
        self.btn_cortada.setEnabled(False)
        self.lbl.setText(f"Stock actualizado: {sum(f['cantidad'] for f in nuevo['retazos'])} retazos de placa y "
                         f"{sum(f['cantidad'] for f in nuevo['barras'])} tramos de perfil.")
        return True

    def exportar(self, carpeta: Optional[str] = None) -> Optional[List[str]]:
        from ...taller.control import calados_fuera
        from ...taller.produccion import Cancelado
        from .tarea import correr
        if self.tanda is None:
            return None
        malos = [c.nombre for c in self.cases if calados_fuera(c.res)]
        if malos and QMessageBox.warning(self, "Tanda", "Hay calados que se salen de la placa en: " + ", ".join(malos)
                                         + "\n\n¿Exportar igual?", QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
                                         QMessageBox.StandardButton.Cancel) != QMessageBox.StandardButton.Yes:
            return None
        if not carpeta:
            base = QFileDialog.getExistingDirectory(self, "Carpeta para la tanda")
            if not base:
                return None
            import datetime
            carpeta = os.path.join(base, f"tanda_{datetime.date.today():%Y-%m-%d}")
        t, destino = self.tanda, carpeta
        try:
            rutas = correr(self, "Exportar la tanda", lambda av: T.exportar(t, destino, avance=av))
        except Cancelado:
            return None
        except Exception as e:  # noqa: BLE001
            QMessageBox.critical(self, "Tanda", f"No se pudo exportar la tanda:\n{e}")
            return None
        if self.isVisible():
            QMessageBox.information(self, "Tanda", f"Se generaron {len(rutas)} archivos en:\n{carpeta}")
        return rutas
