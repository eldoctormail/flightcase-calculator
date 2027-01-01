"""Pestaña Taller: parámetros del generador del taller, resultado al instante y exportación."""

from __future__ import annotations

import json
import os
import re
import textwrap
from html import escape
from typing import Any, Dict, List, Optional

from PySide6.QtCore import QEvent, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QBrush, QColor, QImage, QPainter
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QCompleter,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMenu,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSplitter,
    QStyledItemDelegate,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QButtonGroup,
    QFrame,
    QGridLayout,
    QStackedWidget,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from ...paths import bundled_resource
from ...taller import campos, configuraciones, estilos, tiras
from ...taller.modelo import ENTEROS, CatalogoTaller, ResultadoTaller, calcular, catalogo_actual, fmt, parametros_por_defecto
from ...taller.scad import escribir_proyecto, leer_proyecto
from .flujo import Flujo
from .editor_dato import BaseRuedas, Largos, Numero, Par


def _html(texto: Any) -> str:
    return escape(str(texto), quote=False)


# Listas que se cargan en una tabla: columnas (título, "texto" o "num", valor si queda un hueco
# antes de otra columna cargada: "c" = centrado, None = obligatoria)
TABLAS: Dict[str, List[tuple]] = {
    "bandejas": [("Ancho", "num", None), ("Fondo", "num", None), ("Altura (cara de arriba)", "num", None),
                 ("Espesor", "num", None), ("Material", "texto", None)],
    "equipos": [("Nombre", "texto", ""), ("Ancho", "num", None), ("Fondo", "num", None), ("Alto", "num", None),
                ("Peso kg", "num", 0), ("X", "num", "c"), ("Y", "num", "c"), ("Z", "num", 0),
                ("Forma en la espuma", "forma", ""), ("Radio", "num", -1), ("Dedos", "num", 0)],
    "espumas": [("Ancho", "num", 0), ("Fondo", "num", 0), ("Alto", "num", 0), ("X", "num", "c"), ("Y", "num", "c"),
                ("Z", "num", 0)],
    "cajones": [("Alto del frente", "num", None), ("Altura desde el piso", "num", None), ("Ancho", "num", 0),
                ("Largo corredera", "num", 0)],
    "rack_equipos": [("Nombre", "texto", ""), ("U", "num", None), ("Fondo", "num", None), ("Peso kg", "num", 0),
                     ("Desde U", "num", 0), ("Sobresale adelante", "num", 0)],
    "ruedas_canto": [("Arista de abajo", "lado_canto", "trasera"), ("Rueda del catálogo", "canto_ref", ""),
                     ("Distancia a la punta", "num", 0), ("En lugar del esquinero (1 = sí)", "num", 0)],
    "tiras": [("Cara", "tira_cara", "abajo"), ("Cantidad (1 a 3)", "num", 2), ("Ancho", "num", 0), ("Espesor", "num", 18),
              ("Sentido", "tira_sentido", "largo"), ("Del borde al centro", "num", 0), ("Material", "texto", "")],
    "extras": [("Artículo del catálogo", "ref", None), ("Cantidad", "num", 1)],
    "articulos_libres": [("Artículo", "texto", None), ("Cantidad", "num", 1), ("Peso de cada uno (kg)", "num", 0),
                         ("Detalle", "texto", "")],
    "notas": [("Nota", "texto", None)],
    "formulas": [("Medida o variable", "texto", None), ("Fórmula", "texto", None)],
    "paneles_material": [("Panel o grupo", "panel", None), ("Placa del catálogo", "placa", ""),
                         ("Espesor", "num", 0), ("Material", "texto", "")],
    "piezas_extra": [("Nombre", "texto", "Pieza"), ("Ancho", "num", None), ("Alto", "num", None), ("Espesor", "num", None),
                     ("Cantidad", "num", 1), ("Material", "texto", "")],
    "dxf_capas": [("Capa de la app", "capa_dxf", None), ("Nombre en el DXF", "texto", ""), ("Color (1-255)", "num", None)],
    "piezas": [("Pieza", "pieza", None), ("Artículo del catálogo", "pieza_ref", ""), ("Color", "texto", ""),
               ("Sin la pieza", "num", 0)],
    "forro": [("Cara o grupo", "cara", None), ("Material", "forro_tipo", "alfombra"), ("Espesor", "num", 0),
              ("Artículo del catálogo", "forro_ref", "")],
}

# Tablas cuyas filas se completan con los valores por defecto de las columnas vacías
COMPLETAR = {"ruedas_canto", "tiras", "extras", "articulos_libres", "paneles_material", "forro", "piezas"}

# Herrajes que se eligen del catálogo: categorías que se ofrecen en la lista (None = todas)
REF_CATEGORIAS: Dict[str, Optional[tuple]] = {
    "ref_placa": ("placa",), "ref_angulo": ("angulo",), "ref_hibrido": ("hibrido",),
    "ref_cierre_macho": ("tapa_m", "hibrido"), "ref_cierre_hembra": ("tapa_h", "hibrido"),
    "ref_esquinero": ("esquinero",), "ref_cierre": ("cierre",), "ref_manija": ("manija",),
    "ref_rueda": ("rueda", "rueda_otra"), "ref_rueda_freno": ("rueda",), "ref_rueda_fija": ("rueda",),
    "ref_cazoleta": ("cazoleta",), "ref_plato": ("plato",),
    "ref_remache": ("remache",), "ref_pie": ("pie",), "ref_bisagra": ("bisagra",), "ref_tope": ("tope",),
    "ref_espuma": ("espuma",), "ref_espuma_bloques": ("espuma",), "ref_escuadra": ("escuadra",),
    "ref_riel": ("rack",), "ref_corredera": None,
}
SEPARADOR_REF = " — "


from ...taller.produccion import CAPAS_DE_LA_APP  # noqa: E402


def catalogo() -> CatalogoTaller:
    """El catálogo en uso, con los cambios del usuario (Taller → Catálogo)."""
    return catalogo_actual()


def etiqueta_ref(ref: str) -> str:
    """«ref — nombre» para mostrar un artículo; el ref solo si no está en el catálogo."""
    cat = catalogo()
    return f"{ref}{SEPARADOR_REF}{cat.nombre(ref)}" if cat.existe(ref) else ref


def ref_de_texto(texto: str) -> str:
    return texto.split(SEPARADOR_REF, 1)[0].strip()


def _ayuda_articulo(fila: Dict[str, Any]) -> str:
    from ...taller import catalogo as C
    datos = C.resumen_datos(fila)
    extra = "".join(f"\n{t}: {fila[k]}" for k, t in (("proveedor", "Proveedor"), ("nota", "Nota")) if fila.get(k))
    if fila.get("origen") in ("propio", "modificado"):
        extra += "\nDe tu catálogo" + (" (cambiado)" if fila["origen"] == "modificado" else "")
    nota = "" if fila.get("verificado", True) else "\nMedidas estimadas: verificalas con la pieza."
    return f"{fila['nombre']} ({C.NOMBRES.get(fila['categoria'], fila['categoria'])})" + \
        (f"\n{datos}" if datos else "") + extra + nota


def _llenar_combo_catalogo(w: QComboBox, categorias: Optional[tuple], vacio: bool, marca: str = "",
                           elegido: str = "") -> None:
    """Carga los artículos del catálogo (de esas categorías) en un combo editable con búsqueda. Con
    `marca`, sólo los de esa marca y el `elegido`; si la marca no tiene ninguno, van todos."""
    from ...taller import catalogo as C
    w.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
    w.setMinimumContentsLength(18)
    w.view().setMinimumWidth(420)
    if vacio:
        w.addItem("", "")
    filas = catalogo().filas
    orden = list(categorias) if categorias else sorted({f["categoria"] for f in filas})
    if marca and any(C.es_de_marca(f, marca) and f["categoria"] in orden for f in filas):
        filas = [f for f in filas if C.es_de_marca(f, marca) or f["ref"] == elegido]
    for cat in orden:
        for f in filas:
            if f["categoria"] == cat:
                w.addItem(f"{f['ref']}{SEPARADOR_REF}{f['nombre']}" + ("" if f.get("verificado", True) else " *")
                          + (" · 3D" if f["datos"].get("modelo") else ""), f["ref"])
                w.setItemData(w.count() - 1, _ayuda_articulo(f), Qt.ToolTipRole)
    comp = QCompleter(w.model(), w)
    comp.setFilterMode(Qt.MatchContains)
    comp.setCaseSensitivity(Qt.CaseInsensitive)
    w.setCompleter(comp)


def secciones_parametros() -> List[Dict[str, Any]]:
    """Secciones y ayuda de los parámetros (de taller_parametros_info.json)."""
    return json.loads(bundled_resource("taller_parametros_info.json").read_text(encoding="utf-8"))


def _settings():
    from PySide6.QtCore import QSettings
    return QSettings("FlightcaseCalculator", "FlightcaseCalculator")


def _con_codigo(ayuda: str, nombre: str) -> str:
    """La ayuda con el nombre del parámetro en el .scad, para quien edite el archivo a mano."""
    return f"{ayuda}\n\nEn el .scad: {nombre}" if ayuda else f"En el .scad: {nombre}"


def _ayuda(texto: str) -> str:
    return f"<p style='white-space:pre-wrap'>{texto}</p>" if texto else ""


class _Editor:
    """Un control de edición por parámetro, según el tipo de su valor por defecto (ver taller/campos.py).
    `fila` es lo que va en el panel: el control, y en su lugar la medida del catálogo cuando la pone un
    artículo elegido."""

    def __init__(self, nombre: str, defecto: Any, al_cambiar, al_articulo=None) -> None:
        self.nombre, self.defecto = nombre, defecto
        self.valores: List[Any] = []           # opciones con nombre: el valor de cada renglón de la lista
        if nombre in campos.OPCIONES:
            w = QComboBox()
            w.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
            w.setMinimumContentsLength(14)
            for valor, texto in campos.OPCIONES[nombre].items():
                self.valores.append(valor)
                w.addItem(texto)
            self._propias = len(self.valores)
            w.currentIndexChanged.connect(al_cambiar)
        elif isinstance(defecto, bool):
            w = QCheckBox()
            w.toggled.connect(al_cambiar)
        elif isinstance(defecto, (int, float)):
            w = Numero()
            w.setRange(*campos.limites(nombre))
            w.setDecimals(0 if nombre in ENTEROS else 2)
            w.setSingleStep(0.05 if nombre == "manija_pos" else 1)
            w.setSuffix(f" {campos.unidad(nombre)}" if campos.unidad(nombre) else "")
            w.setKeyboardTracking(False)
            w.valueChanged.connect(al_cambiar)
        elif isinstance(defecto, str) and nombre in REF_CATEGORIAS:
            w = QComboBox()
            w.setEditable(True)
            w.setMaxVisibleItems(20)
            _llenar_combo_catalogo(w, REF_CATEGORIAS[nombre], vacio=True)
            w.lineEdit().setPlaceholderText("sin elegir (usa las medidas)")
            w.currentTextChanged.connect(al_cambiar)
            w.activated.connect(lambda *_: w.lineEdit().setCursorPosition(0))
        elif nombre in campos.PARES:
            w = Par(campos.PARES[nombre])
            w.valueChanged.connect(al_cambiar)
        elif nombre == "base_ruedas":
            w = BaseRuedas()
            w.valueChanged.connect(al_cambiar)
        elif isinstance(defecto, list):
            w = Largos()
            w.editingFinished.connect(al_cambiar)
        else:
            w = QLineEdit()
            w.editingFinished.connect(al_cambiar)
        self.widget = w
        self.fila = QWidget()
        lay = QHBoxLayout(self.fila)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(w, 1)
        self.lbl_catalogo = QLabel()
        self.lbl_catalogo.setObjectName("segunCatalogo")
        self.lbl_catalogo.setVisible(False)
        if al_articulo is not None:
            self.lbl_catalogo.linkActivated.connect(al_articulo)
        lay.addWidget(self.lbl_catalogo, 1)

    def segun_catalogo(self, valor: Any = None, ref: str = "") -> None:
        """Muestra la medida que pone el artículo `ref` en lugar del control. Sin `ref`, vuelve el control.
        El valor escrito a mano no se toca: se usa de nuevo si el artículo se saca."""
        if ref:
            texto = " × ".join(fmt(v) for v in valor) if isinstance(valor, (list, tuple)) else \
                fmt(round(valor, 2)) if isinstance(valor, (int, float)) else str(valor)
            u = campos.unidad(self.nombre) if not isinstance(valor, str) else ""
            self.lbl_catalogo.setText(f"{_html(texto)}{' ' + u if u else ''}, "
                                      f"<a href='{escape(ref)}' style='color:#7fb0ff'>según catálogo</a>")
            self.lbl_catalogo.setToolTip(_ayuda(f"Es la medida de {_html(etiqueta_ref(ref))}. Para cambiarla, elegí otro "
                                                "artículo o corregilo en Taller → Catálogo."))
        self.lbl_catalogo.setVisible(bool(ref))
        self.widget.setVisible(not ref)

    def poner(self, valor: Any) -> None:
        w = self.widget
        w.blockSignals(True)
        try:
            if self.valores:
                while len(self.valores) > self._propias:       # un valor desconocido de otro case
                    w.removeItem(len(self.valores) - 1)
                    self.valores.pop()
                if valor not in self.valores:
                    self.valores.append(valor)
                    w.addItem(f"{valor} (no existe)")
                w.setCurrentIndex(self.valores.index(valor))
            elif isinstance(w, QCheckBox):
                w.setChecked(bool(valor))
            elif isinstance(w, QDoubleSpinBox):
                valor = float(valor)
                bajo, alto = campos.limites(self.nombre)     # lo que trae el archivo se respeta, aunque se pase
                w.setSpecialValueText(campos.ESPECIALES[self.nombre][1]
                                      if self.nombre in campos.ESPECIALES and valor >= bajo else "")
                w.setRange(min(bajo, valor), max(alto, valor))
                w.setValue(valor)
            elif isinstance(w, QComboBox):
                i = w.findData(str(valor))
                if i >= 0:
                    w.setCurrentIndex(i)
                else:
                    w.setEditText(str(valor))
                w.lineEdit().setCursorPosition(0)
            elif isinstance(w, (Par, BaseRuedas, Largos)):
                w.poner(valor)
                w.setStyleSheet("")
            else:
                w.setText(str(valor))
        finally:
            w.blockSignals(False)

    def valor(self) -> Any:
        w = self.widget
        if self.valores:
            return self.valores[max(w.currentIndex(), 0)]
        if isinstance(w, QCheckBox):
            return w.isChecked()
        if isinstance(w, QDoubleSpinBox):
            v = w.value()
            return int(round(v)) if self.nombre in ENTEROS or (isinstance(self.defecto, int) and v.is_integer()) else v
        if isinstance(w, QComboBox):
            return ref_de_texto(w.currentText())
        if isinstance(w, (Par, BaseRuedas)):
            return w.valor()
        if isinstance(w, Largos):
            try:
                v = w.valor()
                w.setStyleSheet("")
                return v
            except ValueError:
                w.setStyleSheet("background:#5a1f28")
                raise
        return w.text()


def _a_numero(texto: str) -> float:
    v = float(texto.strip().replace(",", "."))
    return int(v) if v.is_integer() else v


class _DelegadoArticulo(QStyledItemDelegate):
    """Celda que se edita eligiendo un artículo del catálogo (con búsqueda por texto)."""

    def __init__(self, parent=None, categorias: Optional[tuple] = None) -> None:
        super().__init__(parent)
        self.categorias = categorias

    def createEditor(self, parent, option, index):  # noqa: N802 (nombre de Qt)
        w = QComboBox(parent)
        w.setEditable(True)
        w.setMaxVisibleItems(20)
        _llenar_combo_catalogo(w, self.categorias, vacio=self.categorias is not None)
        return w

    def setEditorData(self, editor, index):  # noqa: N802
        ref = ref_de_texto(index.data() or "")
        i = editor.findData(ref)
        if i >= 0:
            editor.setCurrentIndex(i)
        else:
            editor.setEditText(ref)

    def setModelData(self, editor, model, index):  # noqa: N802
        model.setData(index, etiqueta_ref(ref_de_texto(editor.currentText())))


def etiqueta_panel(clave: str, opciones: List[tuple]) -> str:
    """«id — nombre» de un panel o grupo del case; la clave sola si no está en el case."""
    nombre = dict(opciones).get(clave)
    return f"{clave}{SEPARADOR_REF}{nombre}" if nombre else clave


class _DelegadoPanel(QStyledItemDelegate):
    """Celda que se edita eligiendo un panel (o un grupo de paneles) del case calculado."""

    def __init__(self, parent, opciones) -> None:
        super().__init__(parent)
        self.opciones = opciones          # función: [(clave, nombre)] del último cálculo

    def createEditor(self, parent, option, index):  # noqa: N802 (nombre de Qt)
        w = QComboBox(parent)
        w.setEditable(True)
        w.setMaxVisibleItems(24)
        for clave, nombre in self.opciones():
            w.addItem(f"{clave}{SEPARADOR_REF}{nombre}", clave)
        return w

    def setEditorData(self, editor, index):  # noqa: N802
        clave = ref_de_texto(index.data() or "")
        i = editor.findData(clave)
        if i >= 0:
            editor.setCurrentIndex(i)
        else:
            editor.setEditText(clave)

    def setModelData(self, editor, model, index):  # noqa: N802
        model.setData(index, etiqueta_panel(ref_de_texto(editor.currentText()), self.opciones()))


class _DelegadoOpciones(QStyledItemDelegate):
    """Celda que se elige de una lista fija (se puede escribir otro valor)."""

    def __init__(self, parent, opciones: List[str]) -> None:
        super().__init__(parent)
        self.opciones = opciones

    def createEditor(self, parent, option, index):  # noqa: N802 (nombre de Qt)
        w = QComboBox(parent)
        w.setEditable(True)
        w.addItems(self.opciones)
        return w

    def setEditorData(self, editor, index):  # noqa: N802
        editor.setEditText(index.data() or "")

    def setModelData(self, editor, model, index):  # noqa: N802
        model.setData(index, editor.currentText().strip())


class _DelegadoForma(QStyledItemDelegate):
    """Forma del calado de espuma: rect, redondo o un dibujo (.dxf / .svg) elegido del disco."""

    ELEGIR = "Elegir dibujo (.dxf / .svg)…"

    def createEditor(self, parent, option, index):  # noqa: N802 (nombre de Qt)
        w = QComboBox(parent)
        w.setEditable(True)
        w.addItems(["rect", "redondo", self.ELEGIR])
        w.activated.connect(lambda i, w=w: self._elegir(w) if w.itemText(i) == self.ELEGIR else None)
        return w

    def _elegir(self, w: QComboBox) -> None:
        ruta, _ = QFileDialog.getOpenFileName(w, "Contorno del equipo", "", "Dibujos (*.dxf *.svg)")
        w.setEditText(ruta or "")

    def setEditorData(self, editor, index):  # noqa: N802
        editor.setEditText(index.data() or "")

    def setModelData(self, editor, model, index):  # noqa: N802
        t = editor.currentText().strip()
        model.setData(index, "" if t == self.ELEGIR else t)


class _EditorTabla:
    """Editor de una lista de listas (bandejas, equipos, cajones...) como tabla con filas."""

    def __init__(self, nombre: str, defecto: Any, al_cambiar, opciones_panel=None, opciones_cara=None,
                 opciones_pieza=None) -> None:
        self.nombre, self.defecto = nombre, defecto
        self.columnas = TABLAS[nombre]
        self.opciones_panel = opciones_panel or (lambda: [])
        self.opciones_cara = opciones_cara or (lambda: [])
        self.opciones_pieza = opciones_pieza or (lambda: [])
        self._al_cambiar = al_cambiar
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        self.tabla = QTableWidget(0, len(self.columnas))
        self.tabla.setHorizontalHeaderLabels([c[0] for c in self.columnas])
        self.tabla.verticalHeader().setVisible(False)
        self.tabla.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.tabla.horizontalHeader().setStretchLastSection(True)
        self.tabla.setMinimumHeight(140)
        for c, (_, tipo, _r) in enumerate(self.columnas):
            delegado = {"ref": lambda: _DelegadoArticulo(self.tabla),
                        "placa": lambda: _DelegadoArticulo(self.tabla, ("placa",)),
                        "forma": lambda: _DelegadoForma(self.tabla),
                        "panel": lambda: _DelegadoPanel(self.tabla, self.opciones_panel),
                        "cara": lambda: _DelegadoPanel(self.tabla, self.opciones_cara),
                        "pieza": lambda: _DelegadoPanel(self.tabla, self.opciones_pieza),
                        "pieza_ref": lambda: _DelegadoArticulo(self.tabla, ("esquinero", "angulo", "placa")),
                        "forro_tipo": lambda: _DelegadoOpciones(self.tabla, ["alfombra", "espuma", "no"]),
                        "tira_cara": lambda: _DelegadoOpciones(self.tabla, list(tiras.CARAS)),
                        "tira_sentido": lambda: _DelegadoOpciones(self.tabla, list(tiras.SENTIDOS)),
                        "lado_canto": lambda: _DelegadoOpciones(self.tabla, ["trasera", "frente", "izq", "der"]),
                        "canto_ref": lambda: _DelegadoArticulo(self.tabla, ("rueda_otra",)),
                        "capa_dxf": lambda: _DelegadoOpciones(self.tabla, list(CAPAS_DE_LA_APP)),
                        "forro_ref": lambda: _DelegadoArticulo(self.tabla, ("espuma", "alfombra"))}.get(tipo)
            if delegado:
                d = delegado()
                self._delegados = getattr(self, "_delegados", []) + [d]   # Qt no se queda con la referencia
                self.tabla.setItemDelegateForColumn(c, d)
            if tipo == "forma":   # una ruta larga no tapa las columnas de al lado
                self.tabla.horizontalHeader().setSectionResizeMode(c, QHeaderView.Interactive)
                self.tabla.setColumnWidth(c, 150)
                self.tabla.setTextElideMode(Qt.ElideLeft)
        self.tabla.cellChanged.connect(lambda *_: self._al_cambiar())
        lay.addWidget(self.tabla)
        from .iconos import icono
        botones = Flujo()
        for dibujo, texto, slot in (("plus", "Agregar", self._agregar), ("minus", "Quitar", self._quitar)):
            b = QPushButton(icono(dibujo), texto)
            b.clicked.connect(slot)
            botones.addWidget(b)
        if nombre in ("equipos", "rack_equipos"):   # biblioteca de equipos propios
            b = QPushButton("Desde la biblioteca…")
            b.setToolTip("Elegí equipos guardados en tu biblioteca y agregalos a esta tabla")
            b.clicked.connect(self.desde_biblioteca)
            botones.addWidget(b)
            b = QPushButton("Guardar en la biblioteca")
            b.setToolTip("Guarda las filas elegidas (o todas) en tu biblioteca de equipos, para usarlas en otros cases")
            b.clicked.connect(lambda: self.guardar_en_biblioteca())
            botones.addWidget(b)
        lay.addLayout(botones)
        self.widget = self.fila = w

    # ------------------------------------------------------- biblioteca
    def agregar_filas(self, filas: List[List[Any]]) -> None:
        self.tabla.blockSignals(True)
        try:
            for fila in filas:
                self._poner_fila(self.tabla.rowCount(), fila)
        finally:
            self.tabla.blockSignals(False)
        self._al_cambiar()

    def desde_biblioteca(self) -> None:
        from .biblioteca_widget import BibliotecaDialog
        rack = self.nombre == "rack_equipos"
        dlg = BibliotecaDialog(self.widget, agregar=lambda eqs: self.agregar_filas(
            [e.fila_rack() if rack else e.fila_equipos() for e in eqs]),
            texto_agregar="Agregar al rack" if rack else "Agregar a los equipos")
        dlg.exec()

    def guardar_en_biblioteca(self, filas_elegidas: Optional[List[int]] = None) -> int:
        from ...taller import biblioteca as B
        try:
            filas = self.valor()
        except ValueError:
            QMessageBox.warning(self.widget, "Biblioteca de equipos", "Hay celdas obligatorias vacías en la tabla.")
            return 0
        elegidas = filas_elegidas if filas_elegidas is not None else sorted({i.row() for i in self.tabla.selectedIndexes()})
        if elegidas:
            filas = [f for i, f in enumerate(filas) if i in elegidas]
        nuevos = []
        for f in filas:
            try:
                nuevos.append(B.desde_fila_rack(f) if self.nombre == "rack_equipos" else B.desde_fila_equipos(f))
            except (ValueError, TypeError):
                continue
        if not nuevos:
            return 0
        lista = B.cargar()
        reemplazados = B.sumar(lista, nuevos)
        B.guardar(lista)
        extra = f"\n({len(reemplazados)} ya estaban y se actualizaron)" if reemplazados else ""
        QMessageBox.information(self.widget, "Biblioteca de equipos",
                                f"Se guardaron {len(nuevos)} equipos en la biblioteca.{extra}")
        return len(nuevos)

    def refrescar_etiquetas(self) -> None:
        """«ref — nombre» de nuevo, con los nombres del catálogo actual."""
        self.tabla.blockSignals(True)
        try:
            for c, (_, tipo, _r) in enumerate(self.columnas):
                if tipo not in ("ref", "placa", "pieza_ref"):
                    continue
                for r in range(self.tabla.rowCount()):
                    it = self.tabla.item(r, c)
                    if it and it.text().strip():
                        it.setText(etiqueta_ref(ref_de_texto(it.text())))
        finally:
            self.tabla.blockSignals(False)

    def _agregar(self) -> None:
        self.tabla.insertRow(self.tabla.rowCount())

    def _quitar(self) -> None:
        filas = sorted({i.row() for i in self.tabla.selectedIndexes()} or {self.tabla.rowCount() - 1}, reverse=True)
        for f in filas:
            if f >= 0:
                self.tabla.removeRow(f)
        self._al_cambiar()

    def poner(self, valor: Any) -> None:
        filas = valor if isinstance(valor, list) else []
        self.tabla.blockSignals(True)
        try:
            self.tabla.setRowCount(0)
            for fila in filas:
                self._poner_fila(self.tabla.rowCount(), fila)
        finally:
            self.tabla.blockSignals(False)

    def _poner_fila(self, r: int, fila: Any) -> None:
        self.tabla.insertRow(r)
        celdas = fila if isinstance(fila, list) else [fila]
        for c, v in enumerate(celdas[:len(self.columnas)]):
            vacio = v == "c" or (v == -1 and self.columnas[c][2] == -1)   # relleno que se muestra vacío
            texto = "" if vacio else (fmt(v) if isinstance(v, (int, float)) else str(v))
            if self.columnas[c][1] in ("ref", "placa", "forro_ref", "pieza_ref"):
                texto = etiqueta_ref(texto)
            elif self.columnas[c][1] == "pieza":
                texto = etiqueta_panel(texto, self.opciones_pieza())
            elif self.columnas[c][1] == "panel":
                texto = etiqueta_panel(texto, self.opciones_panel())
            elif self.columnas[c][1] == "cara":
                texto = etiqueta_panel(texto, self.opciones_cara())
            self.tabla.setItem(r, c, QTableWidgetItem(texto))

    def valor(self) -> Any:
        out, error = [], False
        self.tabla.blockSignals(True)
        try:
            for r in range(self.tabla.rowCount()):
                celdas: List[Any] = []
                for c, (_, tipo, _r) in enumerate(self.columnas):
                    item = self.tabla.item(r, c)
                    texto = item.text().strip() if item else ""
                    if item:
                        item.setBackground(QBrush())
                    if not texto:
                        celdas.append(None)
                    elif tipo == "num":
                        try:
                            celdas.append(_a_numero(texto))
                        except ValueError:
                            item.setBackground(QColor("#5a1f28"))
                            error = True
                            celdas.append(None)
                    elif tipo in ("ref", "placa", "panel", "cara", "forro_ref", "pieza", "pieza_ref"):
                        celdas.append(ref_de_texto(texto))
                    else:
                        celdas.append(texto)
                while celdas and celdas[-1] is None:
                    celdas.pop()
                if not celdas:
                    continue
                if self.nombre in COMPLETAR:   # filas que el modelo lee enteras
                    celdas += [None] * (len(self.columnas) - len(celdas))
                for c, v in enumerate(celdas):
                    if v is None:
                        relleno = self.columnas[c][2]
                        if relleno is None:
                            error = True
                            item = self.tabla.item(r, c)
                            if item is None:
                                item = QTableWidgetItem("")
                                self.tabla.setItem(r, c, item)
                            item.setBackground(QColor("#5a1f28"))
                        celdas[c] = relleno
                out.append(celdas)
        finally:
            self.tabla.blockSignals(False)
        if error:
            raise ValueError(f"tabla {self.nombre} incompleta")
        return out


class _NotaEntera(QLabel):
    """Texto de varios renglones que pide el alto justo para su ancho: en un panel apretado no se corta."""

    def _ajustar(self):
        self.setMinimumHeight(max(0, self.heightForWidth(self.width())) if self.text() else 0)

    def setText(self, texto):
        super().setText(texto)
        self._ajustar()

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        self._ajustar()

    def changeEvent(self, ev):
        super().changeEvent(ev)
        if ev.type() in (QEvent.Type.FontChange, QEvent.Type.StyleChange):     # letra más grande en Ver
            self._ajustar()

    def showEvent(self, ev):
        super().showEvent(ev)
        self._ajustar()


class TallerWidget(QWidget):
    """Editor de un case con las reglas del taller (las del generador de OpenSCAD)."""

    resultado_cambiado = Signal(object)
    ruta_cambiada = Signal(str)          # se abrió o se guardó un .scad (vacío = case nuevo)
    proyectos_pedidos = Signal()         # botón «Mis cases…»
    historial_cambiado = Signal()          # cambió lo que se puede deshacer o rehacer
    pantalla_inicio = None                 # la ventana pone acá su pantalla de inicio (botón «Nuevo…»)
    case_nuevo = Signal()                  # se empezó un case nuevo (botón o menú «Nuevo»)
    guardado = Signal(bool)                # se escribió el .scad (True = autoguardado)
    mensaje = Signal(str)                  # aviso corto para la barra de estado de la ventana

    MAX_HISTORIAL = 200

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.defectos = parametros_por_defecto()
        self.params: Dict[str, Any] = dict(self.defectos)
        self.ruta: Optional[str] = None
        self.resultado: Optional[ResultadoTaller] = None
        self._error_calculo = ""            # por qué `resultado` no es el de los datos que se ven
        self.editores: Dict[str, Any] = {}
        self._habia_interior = False
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(250)
        self._timer.timeout.connect(self.recalcular)
        self._deshacer: List[str] = []       # fotos del case (JSON) antes de cada cambio
        self._rehacer: List[str] = []
        self._foto_actual: Optional[str] = None
        self._respaldados: set = set()        # cases con copia fechada desde que se abrieron
        self._etiquetas = {p["nombre"]: p.get("etiqueta") or p["nombre"]
                           for sec in secciones_parametros() for p in sec["parametros"]}
        self._etiquetas.update(int_alto_cuerpo="Alto interior", herrajes_manuales="Herrajes a mano", herrajes_auto="Herrajes automáticos cambiados",
                               estilo_app="Estilo")
        self._init_ui()
        self._cargar_en_editores()
        self.recalcular()
        self._leer_editores()
        self._foto_guardada = self._foto()

    # ------------------------------------------------------------------ UI
    # Grupos de la barra lateral: clave, texto, y qué secciones de parámetros entran
    # (por el comienzo del título). Las que no entran en ninguno van a «Accesorios».
    AYUDA_MARCA = ("Muestra en las listas de herrajes sólo los herrajes de esa marca. No cambia los que ya elegiste. Si la "
                   "marca no tiene artículos de un tipo, esa lista los muestra todos.")
    GRUPOS_LATERAL = (
        ("medidas", "Medidas", ("Fórmulas",)),
        ("armado", "Armado", ("Tipo de case", "Placa", "Sistema de armado", "Corte y compra")),
        ("herrajes", "Herrajes", ("Esquineros", "Piezas sueltas", "Perfil de cierre", "Manijas", "Cierres", "Encastres")),
        ("ruedas", "Ruedas", ("Ruedas",)),
        ("interior", "Interior", ("Interior", "Bandejas", "Forro")),
        ("accesorios", "Accesorios", ()),
        ("vista", "Vista", ()),
    )

    ICONOS_LATERAL = {"medidas": "ruler-2", "armado": "package", "herrajes": "nut", "ruedas": "wheel",
                      "interior": "layout-board", "accesorios": "puzzle", "vista": "eye"}

    def _grupo_de(self, n_sec: int, titulo: str) -> str:
        if n_sec == 0:
            return "medidas"
        for clave, _, prefijos in self.GRUPOS_LATERAL:
            if any(titulo.startswith(p) for p in prefijos):
                return clave
        return "accesorios"

    def _init_ui(self) -> None:
        from .iconos import icono
        from .panel_vista import PanelVista
        raiz = QVBoxLayout(self)
        raiz.setContentsMargins(0, 0, 0, 0)
        raiz.setSpacing(0)

        # ---- cabecera: nombre, archivo, deshacer/rehacer y acciones
        cabecera = QFrame()
        cabecera.setObjectName("cabecera")
        barra = QHBoxLayout(cabecera)
        barra.setContentsMargins(10, 6, 10, 6)
        barra.setSpacing(6)
        marca = QLabel("<span style='color:#f5a524;font-weight:800'>LBD</span>&nbsp;"
                       "<span style='font-weight:600'>Flightcase Maker</span>")
        marca.setObjectName("marca")
        barra.addWidget(marca)
        self.lbl_archivo = QLabel("Proyecto nuevo")
        self.lbl_archivo.setObjectName("archivo")
        barra.addWidget(self.lbl_archivo, 1)
        self.btn_deshacer = QPushButton("Deshacer")
        self.btn_deshacer.setIcon(icono("arrow-back-up"))
        self.btn_deshacer.clicked.connect(self.deshacer)
        self.btn_rehacer = QPushButton("Rehacer")
        self.btn_rehacer.setIcon(icono("arrow-forward-up"))
        self.btn_rehacer.clicked.connect(self.rehacer)
        barra.addWidget(self.btn_deshacer)
        barra.addWidget(self.btn_rehacer)
        barra.addSpacing(12)
        for texto, ayuda, slot in (
                ("Mis cases…", "Tus cases guardados, con miniatura y medidas", self.proyectos_pedidos.emit),
                ("Nuevo…", "Empezar un case: por estilo, con una plantilla o con el asistente",
                 lambda: (self.pantalla_inicio or self.nuevo)()),
                ("Guardar", "Guardar el case (Ctrl+S)", lambda: self.guardar(self.ruta))):
            b = QPushButton(texto)
            b.setToolTip(ayuda)
            b.clicked.connect(slot)
            barra.addWidget(b)
        self.btn_exportar = QPushButton("Exportar")
        self.btn_exportar.setProperty("conMenu", "1")
        self.btn_exportar.setObjectName("principal")       # la acción principal, resaltada
        self.btn_exportar.setIcon(icono("upload", "#ffffff"))
        menu = QMenu(self.btn_exportar)
        for texto, slot in (("Paquete del taller: planos, DXF, listas e instructivo…", lambda: self.exportar()),
                            ("Planos (PDF)…", lambda: self.exportar_planos()),
                            ("Hoja del case (PDF)…", lambda: self.exportar_hoja()),
                            ("Plantillas en tamaño real (PDF)…", lambda: self.exportar_plantillas()),
                            ("Modelo 3D (STEP)…", lambda: self.exportar_step()),
                            ("Imagen de la vista 3D (PNG)…", lambda: self.guardar_imagen_3d())):
            menu.addAction(texto, slot)
        self.btn_exportar.setMenu(menu)
        barra.addWidget(self.btn_exportar)
        raiz.addWidget(cabecera)

        cuerpo = QHBoxLayout()
        cuerpo.setContentsMargins(0, 0, 0, 0)
        cuerpo.setSpacing(0)
        raiz.addLayout(cuerpo, 1)

        # ---- barra lateral de íconos
        lateral = QFrame()
        lateral.setObjectName("lateral")
        ll = QVBoxLayout(lateral)
        ll.setContentsMargins(4, 6, 4, 6)
        ll.setSpacing(2)
        self.botones_lateral: Dict[str, QToolButton] = {}
        self.grupo_lateral = QButtonGroup(self)
        self.grupo_lateral.setExclusive(True)

        def boton_lateral(dibujo: str, texto: str, marcable: bool = True) -> QToolButton:
            b = QToolButton()
            b.setObjectName("botonLateral")
            b.setText(texto)
            b.setIcon(icono(dibujo))
            b.setIconSize(QSize(22, 22))
            b.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
            b.setCheckable(marcable)
            b.setMinimumWidth(66)
            b.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            return b
        for clave, texto, _ in self.GRUPOS_LATERAL:
            b = boton_lateral(self.ICONOS_LATERAL[clave], texto)
            b.clicked.connect(lambda _=False, c=clave: self.mostrar_grupo(c))
            self.grupo_lateral.addButton(b)
            self.botones_lateral[clave] = b
            ll.addWidget(b)
        ll.addStretch(1)
        self.btn_panel = boton_lateral("layout-sidebar", "Panel")
        self.btn_panel.setChecked(True)
        self.btn_panel.setToolTip("Mostrar u ocultar el panel de la izquierda (más lugar para la vista 3D)")
        self.btn_panel.toggled.connect(self._mostrar_panel)
        ll.addWidget(self.btn_panel)
        cuerpo.addWidget(lateral)

        divisor = QSplitter(Qt.Horizontal, self)
        divisor.setObjectName("divisorTaller")
        divisor.setHandleWidth(3)
        cuerpo.addWidget(divisor, 1)

        # ---- panel izquierdo: una página por grupo, con sus secciones una abajo de otra
        self.panel_izq = QFrame()
        self.panel_izq.setObjectName("panelIzq")
        self.panel_izq.setMinimumWidth(330)
        pl = QVBoxLayout(self.panel_izq)
        pl.setContentsMargins(0, 0, 0, 0)
        pl.setSpacing(0)
        self.lbl_grupo = QLabel()
        self.lbl_grupo.setObjectName("tituloPanel")
        pl.addWidget(self.lbl_grupo)
        from .buscador import BuscadorDatos
        self.buscador = BuscadorDatos(self._datos_para_buscar)
        self.buscador.elegido.connect(self.ir_al_dato)
        caja_buscar = QWidget()
        caja_buscar.setObjectName("cajaEstilo")
        lb = QHBoxLayout(caja_buscar)
        lb.setContentsMargins(10, 4, 10, 2)
        lb.addWidget(self.buscador)
        pl.addWidget(caja_buscar)
        if True:   # estilo de case: arriba del panel, a mano en todos los grupos (menos en Vista)
            self.caja_estilo = caja_estilo = QFrame()
            caja_estilo.setObjectName("cajaEstilo")
            fe = QVBoxLayout(caja_estilo)
            fe.setContentsMargins(10, 4, 10, 6)
            fe.setSpacing(4)
            fila_estilo = QHBoxLayout()
            fila_estilo.addWidget(QLabel("Estilo:"))
            self.cmb_estilo = QComboBox()
            self.cmb_estilo.setMinimumWidth(160)
            self.cmb_estilo.setToolTip("Aplica una forma de armado (tapas, accesos, bisagras, ruedas…) "
                                       "sin tocar las medidas ni el interior.")
            self.cmb_estilo.activated.connect(self._estilo_elegido)
            fila_estilo.addWidget(self.cmb_estilo, 1)
            fe.addLayout(fila_estilo)
            fila_b = QHBoxLayout()
            self.btn_guardar_estilo = QPushButton("Guardar como estilo…")
            self.btn_guardar_estilo.setToolTip("Guarda cómo está armado este case (sin medidas ni interior) "
                                               "para usarlo en otros proyectos.")
            self.btn_guardar_estilo.clicked.connect(lambda: self.guardar_estilo())
            fila_b.addWidget(self.btn_guardar_estilo)
            self.btn_borrar_estilo = QPushButton("Borrar estilo")
            self.btn_borrar_estilo.clicked.connect(lambda: self.borrar_estilo())
            fila_b.addWidget(self.btn_borrar_estilo)
            fe.addLayout(fila_b)
            self.lbl_estilo = _NotaEntera()     # descripción del estilo (completa en el tooltip)
            self.lbl_estilo.setObjectName("nota")
            self.lbl_estilo.setWordWrap(True)
            self.lbl_estilo.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
            fe.addWidget(self.lbl_estilo)
            pl.addWidget(caja_estilo)
        self.toolbox = QStackedWidget()      # páginas del panel (el nombre viene del QToolBox de antes)
        self.toolbox.setObjectName("paginas")
        pl.addWidget(self.toolbox, 1)
        self._cargar_estilos()

        paginas: Dict[str, QVBoxLayout] = {}
        self._filas_datos: Dict[str, tuple] = {}         # parámetro -> (formulario, sus renglones)
        self._secciones: List[tuple] = []                # (título, renglones de arriba y formulario, parámetros)
        self._ayudas: Dict[str, tuple] = {}              # parámetro -> (sección, ayuda), para el buscador
        self._revelados: set = set()                     # datos que no se usan, mostrados igual (por el buscador…)
        self._paginas: Dict[str, int] = {}
        self._secciones_guardables = configuraciones.secciones()
        self.botones_config: Dict[str, QToolButton] = {}
        self.secciones_de_grupo: Dict[str, List[str]] = {c: [] for c, _, _ in self.GRUPOS_LATERAL}
        for clave, _, _ in self.GRUPOS_LATERAL:
            pagina = QWidget()
            pagina.setObjectName("pagina")
            lay = QVBoxLayout(pagina)
            lay.setContentsMargins(10, 4, 10, 10)
            lay.setSpacing(4)
            paginas[clave] = lay
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setFrameShape(QFrame.Shape.NoFrame)
            scroll.setWidget(pagina)
            self._paginas[clave] = self.toolbox.addWidget(scroll)
        for n_sec, sec in enumerate(secciones_parametros()):
            titulo = "Medidas" if n_sec == 0 else sec["seccion"]
            grupo = self._grupo_de(n_sec, titulo)
            self.secciones_de_grupo[grupo].append(titulo)
            cabeza = None
            if n_sec:                 # la de medidas ya lleva el título de la página
                cab = QLabel(titulo)
                cab.setObjectName("tituloSeccion")
                cab.setWordWrap(True)
                if titulo in self._secciones_guardables:
                    fila_cab = QWidget()
                    fc = QHBoxLayout(fila_cab)
                    fc.setContentsMargins(0, 0, 0, 0)
                    fc.setSpacing(4)
                    fc.addWidget(cab, 1)
                    fc.addWidget(self._boton_configuraciones(titulo), 0, Qt.AlignBottom)
                    cabeza = fila_cab
                else:
                    cabeza = cab
                paginas[grupo].addWidget(cabeza)
            caja = QWidget()
            form = QFormLayout(caja)
            form.setContentsMargins(0, 0, 0, 6)
            form.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
            form.setRowWrapPolicy(QFormLayout.WrapLongRows)   # nombre largo: el campo pasa abajo
            if n_sec == 0:
                self._seccion_medidas(form, sec)
            if any(p["nombre"] == "ref_esquinero" for p in sec["parametros"]):
                form.addRow(self._etiqueta_marca(), self._selector_marca())
            for p in ([] if n_sec == 0 else sec["parametros"]):
                nombre = p["nombre"]
                if nombre not in self.defectos:
                    continue
                etiqueta = QLabel(p.get("etiqueta") or nombre)
                etiqueta.setToolTip(_ayuda(_con_codigo(p["ayuda"], nombre)))
                if nombre in TABLAS:
                    ed = _EditorTabla(nombre, self.defectos[nombre], self._programar, self._opciones_panel,
                                      self._opciones_cara, self._opciones_pieza)
                    ed.widget.setToolTip(_ayuda(_con_codigo(p["ayuda"], nombre)))
                    form.addRow(etiqueta)
                    form.addRow(ed.widget)
                    self._filas_datos[nombre] = (form, [etiqueta, ed.widget])
                    if nombre == "formulas":      # lo que dio cada fórmula, debajo de la tabla
                        self.lbl_formulas = QLabel()
                        self.lbl_formulas.setObjectName("notaMedidas")
                        self.lbl_formulas.setWordWrap(True)
                        self.lbl_formulas.setTextFormat(Qt.RichText)
                        form.addRow(self.lbl_formulas)
                else:
                    ed = _Editor(nombre, self.defectos[nombre], self._programar, self.ir_al_articulo)
                    aclara = campos.ACLARACIONES.get(nombre)
                    ed.widget.setToolTip(_ayuda(_con_codigo(p["ayuda"] + (f"\n{aclara}" if aclara else ""), nombre)))
                    form.addRow(etiqueta, ed.fila)
                    self._filas_datos[nombre] = (form, [ed.fila])
                self.editores[nombre] = ed
                self._ayudas[nombre] = (titulo, p["ayuda"])
            paginas[grupo].addWidget(caja)
            if n_sec:
                propios = [p["nombre"] for p in sec["parametros"] if p["nombre"] in self._filas_datos]
                self._secciones.append((grupo, [cabeza, caja], propios))
        self.panel_vista = PanelVista()
        paginas["vista"].setContentsMargins(0, 0, 0, 0)
        paginas["vista"].addWidget(self.panel_vista)
        self.botones_ver_todo: Dict[str, QPushButton] = {}
        for clave, lay in paginas.items():
            if any(g == clave for g, _, _ in self._secciones):
                b = QPushButton()
                b.setObjectName("verTodo")
                b.setCheckable(True)
                b.setToolTip("Los datos que en este case no cambian nada (por ejemplo, la cazoleta en un case sin ruedas) "
                             "quedan escondidos. Con este botón se ven todos.")
                b.clicked.connect(self.ver_todo)
                lay.addSpacing(8)
                lay.addWidget(b)
                self.botones_ver_todo[clave] = b
            lay.addStretch(1)
            if not self.secciones_de_grupo[clave] and clave not in ("vista",):
                self.botones_lateral[clave].setVisible(False)
        divisor.addWidget(self.panel_izq)

        # ---- derecha: resumen, pestañas (vista 3D, herrajes a mano, tablas) y avisos
        derecha = QWidget()
        derecha.setObjectName("derecha")
        dl = QVBoxLayout(derecha)
        dl.setContentsMargins(6, 6, 6, 4)
        dl.setSpacing(4)
        self.lbl_resumen = QLabel()
        self.lbl_resumen.setWordWrap(True)
        self.lbl_resumen.setTextFormat(Qt.RichText)
        self.lbl_resumen.setObjectName("resumen")
        dl.addWidget(self.lbl_resumen)
        self.tabs = QTabWidget()
        from .schema_3d_widget import Schema3DCanvas
        pagina_3d = QWidget()
        l3d = QVBoxLayout(pagina_3d)
        l3d.setContentsMargins(0, 0, 0, 0)
        l3d.setSpacing(0)
        from .barra_3d import BarraVista3D
        self.vista_3d = Schema3DCanvas(self)
        self.vista_3d.setMinimumHeight(260)
        self.barra_3d = BarraVista3D(self.vista_3d, self)
        self.chk_interior = self.panel_vista.chk_interior
        self.barra_tapas = QHBoxLayout()            # Abrir/Ocultar de cada tapa, a mano sobre la vista
        self.barra_tapas.setSpacing(2)
        self.barra_3d.layout().addLayout(self.barra_tapas)
        self._boton_foto()
        l3d.addWidget(self.barra_3d)
        l3d.addWidget(self.vista_3d, 1)
        from .panel_pieza import PanelPieza
        self.panel_pieza = PanelPieza(self)      # la pieza elegida con un clic en el 3D
        self.panel_pieza.cambiado.connect(self._pieza_cambiada)
        self.panel_pieza.cerrado.connect(lambda: self.elegir_pieza(""))
        self.vista_3d.pieza_elegida.connect(self.elegir_pieza)
        self.panel_pieza.ocultar.connect(lambda: self._ocultar_pieza(self.panel_pieza.pieza,
                                                                     self.panel_pieza.lbl_titulo.text()))
        self.panel_pieza.agregar.connect(self._agregar_en_panel)
        l3d.addWidget(self.panel_pieza)
        from .panel_herraje import PanelHerraje
        self.panel_herraje = PanelHerraje(self)  # el herraje elegido con un clic en el 3D
        self.panel_herraje.accion.connect(self._accion_herraje)
        self.panel_herraje.reemplazado.connect(lambda ref: self._con_herraje(lambda w: w.reemplazar(ref)))
        self.panel_herraje.movido.connect(lambda x, y: self._con_herraje(lambda w: w.mover_a(x, y)))
        self.panel_herraje.desde_cambiado.connect(
            lambda i: self._con_herraje(lambda w: w.cmb_desde.setCurrentIndex(i)))
        self.panel_herraje.cerrado.connect(lambda: self.elegir_pieza(""))
        l3d.addWidget(self.panel_herraje)
        self.barra_datos = QFrame()
        self.barra_datos.setObjectName("barraDatos")
        bd = QHBoxLayout(self.barra_datos)
        bd.setContentsMargins(10, 4, 10, 4)
        bd.setSpacing(18)
        self.datos: Dict[str, QLabel] = {}
        for clave, titulo in (("medida", "Medida exterior"), ("paneles", "Paneles"), ("perfiles", "Perfiles"),
                              ("herrajes", "Herrajes"), ("peso", "Peso estimado")):
            caja = QWidget()
            cl = QVBoxLayout(caja)
            cl.setContentsMargins(0, 0, 0, 0)
            cl.setSpacing(0)
            t = QLabel(titulo)
            t.setObjectName("datoTitulo")
            v = QLabel("–")
            v.setObjectName("datoValor")
            cl.addWidget(t)
            cl.addWidget(v)
            self.datos[clave] = v
            if clave == "medida":
                self.lbl_orden_medida = t
            bd.addWidget(caja)
        bd.addStretch(1)
        self.lbl_oculto = QLabel()
        self.lbl_oculto.setObjectName("chip")
        bd.addWidget(self.lbl_oculto)
        self.btn_mostrar_piezas = QPushButton("Mostrar")
        self.btn_mostrar_piezas.setToolTip("Vuelve a dibujar las piezas que ocultaste una por una")
        self.btn_mostrar_piezas.clicked.connect(lambda: self.panel_vista.mostrar_piezas())
        self.btn_mostrar_piezas.setVisible(False)
        bd.addWidget(self.btn_mostrar_piezas)
        self.btn_avisos = QPushButton()
        self.btn_avisos.setObjectName("chipAviso")
        self.btn_avisos.setCheckable(True)
        self.btn_avisos.setChecked(True)
        self.btn_avisos.setToolTip("Mostrar u ocultar los avisos debajo de la vista")
        self.btn_avisos.toggled.connect(lambda si: self.lbl_avisos.setVisible(si))
        bd.addWidget(self.btn_avisos)
        l3d.addWidget(self.barra_datos)
        self.tabs.addTab(pagina_3d, "Vista 3D")
        from .herrajes_2d_widget import HerrajesManualesWidget
        self.herrajes = HerrajesManualesWidget(self)
        self.herrajes.cambiado.connect(self._herrajes_cambiados)
        self.tabs.addTab(self.herrajes, "Herrajes a mano")
        self.tabla_paneles = self._tabla(["Pieza", "Ancho", "Alto", "Placa", "Calados"])
        self.tabla_perfiles = self._tabla(["Perfil", "Descripción", "Largo", "Cant.", "Corte"])
        self.tabla_herrajes = self._tabla(["Herraje", "Cant.", "Detalle", "Ref."])
        self.tabs.addTab(self.tabla_paneles, "Paneles")
        from .placas_widget import PlacasWidget
        self.vista_placas = PlacasWidget(self)
        self.vista_placas.antes_de_guardar = lambda: self._listo_para_exportar("Placas", para_cortar=True)
        self.vista_placas.btn_tanda.clicked.connect(self.abrir_tanda)
        self.tabs.addTab(self.vista_placas, "Placas")
        self.tabs.addTab(self.tabla_perfiles, "Perfiles")
        self.tabs.addTab(self.tabla_herrajes, "Lista de herrajes")
        pagina_int = QWidget()
        li = QVBoxLayout(pagina_int)
        li.setContentsMargins(0, 0, 0, 0)
        self.lbl_interior = QLabel()
        self.lbl_interior.setWordWrap(True)
        li.addWidget(self.lbl_interior)
        self.tabla_interior = self._tabla(["Tipo", "Nombre", "Medidas", "Posición", "Nota"])
        li.addWidget(self.tabla_interior, 1)
        self.tabs.addTab(pagina_int, "Lista del interior")
        pagina_peso = QWidget()
        lp = QVBoxLayout(pagina_peso)
        lp.setContentsMargins(0, 0, 0, 0)
        self.lbl_peso = QLabel()
        self.lbl_peso.setWordWrap(True)
        self.lbl_peso.setTextFormat(Qt.RichText)
        lp.addWidget(self.lbl_peso)
        self.tabla_peso = self._tabla(["Parte", "Qué", "Cantidad", "Peso unitario", "Total kg", "De dónde sale"])
        lp.addWidget(self.tabla_peso, 1)
        self.tabs.addTab(pagina_peso, "Peso")
        dl.addWidget(self.tabs, 1)
        self.lbl_avisos = QLabel()
        self.lbl_avisos.setWordWrap(True)
        self.lbl_avisos.setObjectName("avisos")
        self.lbl_avisos.linkActivated.connect(lambda n: self.ir_al_aviso(int(n)))
        dl.addWidget(self.lbl_avisos)
        divisor.addWidget(derecha)
        divisor.setStretchFactor(0, 30)
        divisor.setStretchFactor(1, 70)
        divisor.setSizes([420, 980])   # que entren los nombres de los herrajes elegidos

        # ---- la vista: el panel maneja tapas, cajones y qué se oculta; el lienzo, el aspecto
        self._vista_case = None
        self.panel_vista.cambiado.connect(self._aplicar_vista)
        self.panel_vista.tapas_cambiadas.connect(self._barra_tapas)
        self.panel_vista.chk_realista.toggled.connect(self.vista_3d.set_realista)
        self.panel_vista.chk_fondo.toggled.connect(self.vista_3d.set_fondo_claro)
        self.panel_vista.chk_piso.toggled.connect(self.vista_3d.set_mostrar_piso)
        self.panel_vista.chk_cubo.toggled.connect(lambda si: (setattr(self.vista_3d, "mostrar_cubo", si),
                                                              self.vista_3d.update()))
        try:
            self._viendo_todo = _settings().value("taller/ver_todo", False, type=bool)
        except Exception:  # noqa: BLE001
            self._viendo_todo = False
        self.mostrar_grupo("medidas")

    def mostrar_grupo(self, clave: str) -> None:
        """Muestra en el panel de la izquierda las secciones de ese grupo de la barra lateral."""
        self.toolbox.setCurrentIndex(self._paginas[clave])
        self.botones_lateral[clave].setChecked(True)
        texto = dict((c, t) for c, t, _ in self.GRUPOS_LATERAL)[clave]
        self.lbl_grupo.setText(texto)
        self.caja_estilo.setVisible(clave != "vista")
        if not self.btn_panel.isChecked():
            self.btn_panel.setChecked(True)

    # ------------------------------------------------ qué datos se muestran
    @property
    def viendo_todo(self) -> bool:
        return getattr(self, "_viendo_todo", False)

    def ver_todo(self, si: bool) -> None:
        """Muestra también los datos que este case no usa (se recuerda para la próxima vez)."""
        self._viendo_todo = bool(si)
        if not si:
            self._revelados.clear()
        try:
            _settings().setValue("taller/ver_todo", self._viendo_todo)
        except Exception:  # noqa: BLE001
            pass
        self._acomodar_datos()

    def _acomodar_datos(self) -> None:
        """Esconde los datos que este case no usa y, en los que pone un artículo del catálogo, muestra la
        medida del artículo en lugar del campo."""
        por_formula = getattr(self, "_por_formula", {})
        no_usa = {n for n in self._filas_datos if not campos.se_usa(n, self.params) and n not in por_formula}
        a_la_vista = set(self._filas_datos) if self.viendo_todo else set(self._filas_datos) - (no_usa - self._revelados)
        for nombre, (form, renglones) in self._filas_datos.items():
            si = nombre in a_la_vista
            for w in renglones:
                if form.isRowVisible(w) != si:
                    form.setRowVisible(w, si)
        for _, widgets, propios in self._secciones:
            for w in widgets:
                w.setVisible(any(n in a_la_vista for n in propios))
        for clave, b in self.botones_ver_todo.items():
            n = sum(p in no_usa for g, _, propios in self._secciones if g == clave for p in propios)
            b.setVisible(bool(n))
            b.setChecked(self.viendo_todo)
            datos = "el dato que no se usa" if n == 1 else f"los {n} datos que no se usan"
            b.setText(("Ocultar " if self.viendo_todo else "Ver ") + datos)
        fijos = campos.segun_catalogo(self.params, catalogo())
        for nombre, ed in self.editores.items():
            if isinstance(ed, _Editor) and nombre in self._filas_datos:
                valor, ref = fijos.get(nombre, (None, "")) if nombre not in por_formula else (None, "")
                ed.segun_catalogo(valor, ref)

    def _datos_para_buscar(self) -> List[tuple]:
        """(nombre, etiqueta, dónde está, ayuda) de todo lo que se puede cambiar."""
        nombres = campos.nombres_medidas(str(self.params.get("orientacion")))
        filas = [(self.MEDIDA_PARAMETRO[c], nombres[c], "Medidas", "medida tamaño interior exterior")
                 for c in ("ancho", "largo", "cuerpo", "tapa")]
        return filas + [(n, self._etiquetas.get(n, n), s, a + " " + " ".join(campos.OPCIONES.get(n, {}).values()))
                        for n, (s, a) in self._ayudas.items()]

    def ir_al_articulo(self, ref: str) -> None:
        """Clic en «según catálogo»: va a la lista donde se eligió ese artículo."""
        for nombre, ed in self.editores.items():
            if nombre in REF_CATEGORIAS and self.params.get(nombre) == ref:
                self.ir_al_dato(nombre)
                return

    def grupo_actual(self) -> str:
        i = self.toolbox.currentIndex()
        return next(c for c, n in self._paginas.items() if n == i)

    def _mostrar_panel(self, si: bool) -> None:
        self.panel_izq.setVisible(si)

    def _barra_tapas(self) -> None:
        """Botones «Abrir / Ocultar» de cada tapa arriba de la vista 3D (como en el panel Vista)."""
        while self.barra_tapas.count():
            w = self.barra_tapas.takeAt(0).widget()
            if w is not None:
                w.hide()              # se borra después: que no se vea debajo de los nuevos
                w.deleteLater()
        pv = self.panel_vista
        for i, nombre in enumerate(pv.nombres_tapas):
            n = nombre.lower()
            abierta, oculta = pv.tapa_abierta(i), pv.tapa_oculta(i)
            a = QPushButton(("Cerrar " if abierta else "Abrir ") + n)
            a.setObjectName("botonTapa")
            a.setCheckable(True)
            a.setChecked(abierta)
            a.clicked.connect(lambda si, k=i: pv.abrir_tapa(k, si))
            a.setEnabled(not oculta)
            o = QPushButton(("Mostrar " if oculta else "Ocultar ") + n)
            o.setObjectName("botonTapa")
            o.setCheckable(True)
            o.setChecked(oculta)
            o.clicked.connect(lambda si, k=i: pv.ocultar_tapa(k, si))
            self.barra_tapas.addWidget(a)
            self.barra_tapas.addWidget(o)

    def _aplicar_vista(self, *_args) -> None:
        if self._vista_case is None:
            return
        estado = self.panel_vista.estado
        self.vista_3d.set_mesh(self._vista_case.aplicar(estado))
        ocultas = self._vista_case.ocultas(estado)
        self.lbl_oculto.setText(("Oculto: " + ", ".join(ocultas)) if ocultas else "")
        self.lbl_oculto.setVisible(bool(ocultas))
        self.btn_mostrar_piezas.setVisible(bool(estado.piezas_ocultas))

    def _cargar_estilos(self, elegir: str = "") -> None:
        from .iconos import C_PROPIO, icono
        self.cmb_estilo.setIconSize(QSize(14, 14))
        self.cmb_estilo.blockSignals(True)
        self.cmb_estilo.clear()
        self.cmb_estilo.addItem("Elegí un estilo para aplicarlo…", "")
        lista = estilos.todos()
        for e in lista:
            if e.propio:
                self.cmb_estilo.addItem(icono("star-filled", C_PROPIO, C_PROPIO), e.nombre, e.id)
            else:
                self.cmb_estilo.addItem(e.nombre, e.id)
            self.cmb_estilo.setItemData(self.cmb_estilo.count() - 1, e.descripcion, Qt.ToolTipRole)
        i = self.cmb_estilo.findData(elegir) if elegir else 0
        self.cmb_estilo.setCurrentIndex(max(i, 0))
        self.cmb_estilo.blockSignals(False)
        self._estilos = {e.id: e for e in lista}
        self._mostrar_estilo()

    LARGO_DESCRIPCION = 150      # unos tres renglones; entera, en el tooltip

    def _mostrar_estilo(self) -> None:
        e = self._estilos.get(self.cmb_estilo.currentData() or "")
        self.lbl_estilo.setText(textwrap.shorten(e.descripcion, self.LARGO_DESCRIPCION, placeholder="…") if e else "")
        self.lbl_estilo.setToolTip(e.descripcion if e else "")
        self.btn_borrar_estilo.setEnabled(bool(e and e.propio))

    def _estilo_elegido(self, _indice: int) -> None:
        id_estilo = self.cmb_estilo.currentData()
        if id_estilo:
            self.aplicar_estilo(id_estilo)
        self._mostrar_estilo()

    def aplicar_estilo(self, id_estilo: str, con_medidas: bool = False) -> None:
        """Aplica un estilo sobre las medidas e interior actuales (con ``con_medidas``, en un
        proyecto nuevo, también pone las medidas propias del estilo, si trae)."""
        e = self._estilos.get(id_estilo) or estilos.buscar(id_estilo)
        if e is None:
            return
        self._leer_editores()
        try:
            self.params = estilos.aplicar(self.params, e, self.defectos, con_medidas)
            self.params["estilo_app"] = e.id
        except Exception as ex:   # base automática con medidas que el modelo no admite
            self.lbl_avisos.setText(f"No se pudo aplicar el estilo «{e.nombre}»: {ex}")
            return
        self._cargar_en_editores()
        self.recalcular()

    def _estilo_del_case(self) -> None:
        """La lista de estilos muestra el que tiene puesto el case (se guarda con él)."""
        i = self.cmb_estilo.findData(self.params.get("estilo_app") or "")
        self.cmb_estilo.setCurrentIndex(max(i, 0))
        self._mostrar_estilo()

    def guardar_estilo(self, nombre: Optional[str] = None) -> Optional[str]:
        interactivo = nombre is None
        if interactivo:
            nombre, ok = QInputDialog.getText(self, "Guardar como estilo",
                                              "Nombre del estilo (guarda cómo está armado, sin medidas ni interior):")
            if not ok:
                return None
        if not nombre.strip():
            return None
        if interactivo and (ya := estilos.con_nombre(nombre)) and QMessageBox.question(
                self, "Guardar como estilo", f"Ya hay un estilo «{ya.nombre}». ¿Reemplazarlo?") != QMessageBox.Yes:
            return None
        self._leer_editores()
        e = estilos.guardar_propio(nombre, self.params, self.defectos)
        self.params["estilo_app"] = e.id
        self._cargar_estilos(e.id)
        self._registrar_cambio()
        return e.id

    def borrar_estilo(self, confirmar: bool = True) -> None:
        e = self._estilos.get(self.cmb_estilo.currentData() or "")
        if not e or not e.propio:
            return
        if confirmar and QMessageBox.question(self, "Borrar estilo", f"¿Borrar el estilo «{e.nombre}»?") != QMessageBox.Yes:
            return
        estilos.borrar_propio(e.id)
        self._cargar_estilos()
        if self.params.pop("estilo_app", None):
            self._registrar_cambio()

    # ------------------------------------------------ configuraciones por sección
    def _boton_configuraciones(self, seccion: str) -> QToolButton:
        b = QToolButton()
        b.setObjectName("botonConfig")
        b.setText("Guardar / cargar")
        b.setToolTip("Guarda los valores de esta sección con un nombre, o carga una configuración "
                     "guardada antes (sólo cambia esta sección del case).")
        b.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        menu = QMenu(b)
        menu.aboutToShow.connect(lambda m=menu, s=seccion: self._llenar_menu_config(m, s))
        b.setMenu(menu)
        self.botones_config[seccion] = b
        return b

    def _llenar_menu_config(self, menu: QMenu, seccion: str) -> None:
        menu.clear()
        menu.addAction("Guardar esta sección…", lambda: self.guardar_configuracion(seccion))
        menu.addSeparator()
        lista = configuraciones.de_seccion(seccion)
        if not lista:
            menu.addAction("No hay configuraciones guardadas").setEnabled(False)
            return
        for c in lista:
            a = menu.addAction(f"Cargar «{c.nombre}»", lambda i=c.id: self.cargar_configuracion(i))
            a.setToolTip(", ".join(self._etiquetas.get(k, k) for k in c.params))
        menu.setToolTipsVisible(True)
        borrar = menu.addMenu("Borrar")
        for c in lista:
            borrar.addAction(c.nombre, lambda i=c.id: self.borrar_configuracion(i))

    def guardar_configuracion(self, seccion: str, nombre: Optional[str] = None,
                              con_contenido: Optional[bool] = None) -> Optional[str]:
        """Guarda los valores de una sección con un nombre (pregunta lo que no se pasa)."""
        self._leer_editores()
        interactivo = nombre is None
        if interactivo:
            nombre, ok = QInputDialog.getText(self, "Guardar configuración",
                                              f"Nombre para esta configuración de «{seccion}»:")
            if not ok:
                return None
        nombre = (nombre or "").strip()
        if not nombre:
            return None
        if interactivo and any(c.nombre.lower() == nombre.lower() for c in configuraciones.de_seccion(seccion)):
            if QMessageBox.question(self, "Guardar configuración",
                                    f"Ya hay una configuración «{nombre}» en esta sección. ¿Reemplazarla?") != QMessageBox.Yes:
                return None
        if con_contenido is None:
            con_contenido = False
            if configuraciones.tiene_contenido(seccion, self.params):
                con_contenido = QMessageBox.question(
                    self, "Guardar configuración",
                    "Esta sección tiene listas cargadas en este case (equipos, cajones, bandejas…).\n"
                    "¿Guardarlas también? Si no, se guardan sólo los ajustes.") == QMessageBox.Yes
        c = configuraciones.guardar(nombre, seccion, self.params, con_contenido)
        self.mensaje.emit(f"Configuración «{c.nombre}» guardada en «{seccion}».")
        return c.id

    def cargar_configuracion(self, id_conf: str) -> bool:
        """Carga una configuración guardada: cambia sólo los valores de su sección (se puede deshacer)."""
        c = configuraciones.buscar(id_conf)
        if c is None:
            return False
        self._leer_editores()
        self.params = configuraciones.aplicar(self.params, c, self.defectos)
        self._cargar_en_editores()
        self.recalcular()
        self.mensaje.emit(f"Se cargó «{c.nombre}» en «{c.seccion}» (Deshacer la saca).")
        return True

    def borrar_configuracion(self, id_conf: str, confirmar: bool = True) -> bool:
        c = configuraciones.buscar(id_conf)
        if c is None:
            return False
        if confirmar and QMessageBox.question(self, "Borrar configuración",
                                              f"¿Borrar la configuración «{c.nombre}»?") != QMessageBox.Yes:
            return False
        return configuraciones.borrar(id_conf)

    @staticmethod
    def _tabla(columnas: List[str]) -> QTableWidget:
        t = QTableWidget(0, len(columnas))
        t.setHorizontalHeaderLabels(columnas)
        t.verticalHeader().setVisible(False)
        t.setEditTriggers(QTableWidget.NoEditTriggers)
        t.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        t.horizontalHeader().setStretchLastSection(True)
        return t

    # -------------------------------------------------------------- estado
    @staticmethod
    def _con_mm(w: QWidget) -> QWidget:
        """El control con "mm" a la derecha."""
        caja = QWidget()
        fila = QHBoxLayout(caja)
        fila.setContentsMargins(0, 0, 0, 0)
        fila.setSpacing(6)
        fila.addWidget(w, 1)
        fila.addWidget(QLabel("mm"))
        return caja

    MEDIDAS = (("ancho", "Ancho"), ("largo", "Largo"), ("alto", "Alto"), ("cuerpo", "Alto de cuerpo"),
               ("tapa", "Alto de tapa"))

    def _seccion_medidas(self, form: QFormLayout, sec: Dict[str, Any]) -> None:
        """Medidas del case, interiores o exteriores a elección: Ancho y Largo, el Alto total con
        candado, y el alto del cuerpo y de la tapa. Las interiores son las que se guardan en el .scad;
        al cargar exteriores se recalculan con las paredes, el aluminio y la espuma de este armado."""
        ayudas = {p["nombre"]: p["ayuda"] for p in sec["parametros"]}
        caja = QWidget()
        g = QGridLayout(caja)
        g.setContentsMargins(0, 0, 0, 0)
        g.setHorizontalSpacing(10)
        g.setVerticalSpacing(3)

        def subtitulo(texto: str, fila: int) -> None:
            l = QLabel(texto)
            l.setObjectName("subtituloMedidas")
            g.addWidget(l, fila, 0, 1, 2)

        def etiqueta(texto: str) -> QLabel:
            l = QLabel(texto)
            l.setObjectName("etiquetaCampo")
            return l

        subtitulo("Medición", 0)
        g.addWidget(etiqueta("Medidas tomadas por"), 1, 0, 1, 2)
        self.cmb_medicion = QComboBox()
        self.cmb_medicion.setObjectName("medicion")
        self.cmb_medicion.addItem("Interiores", "interior")
        self.cmb_medicion.addItem("Exteriores (sin ruedas)", "exterior")
        self.cmb_medicion.setToolTip(_ayuda(
            "Interiores: el hueco útil, lo que entra adentro del case.\n"
            "Exteriores: lo que ocupa el case por fuera, sin ruedas. Al cargarlas se calculan las "
            "interiores con las paredes, el aluminio y la espuma de este armado."))
        self.cmb_medicion.currentIndexChanged.connect(lambda *_: self._medicion_cambiada())
        g.addWidget(self.cmb_medicion, 2, 0, 1, 2)

        self.etiqueta_metal = etiqueta("Medir el interior")
        self.etiqueta_metal.setToolTip(_ayuda(_con_codigo(ayudas.get("medida_interior", ""), "medida_interior")))
        g.addWidget(self.etiqueta_metal, 3, 0, 1, 2)
        ed = _Editor("medida_interior", self.defectos["medida_interior"], self._programar)
        ed.widget.setToolTip(self.etiqueta_metal.toolTip())
        self.editores["medida_interior"] = ed
        self._ayudas["medida_interior"] = ("Medidas", ayudas.get("medida_interior", ""))
        g.addWidget(ed.fila, 4, 0, 1, 2)

        subtitulo("Dimensiones", 5)
        self.medidas: Dict[str, QDoubleSpinBox] = {}
        self.etiquetas_medidas: Dict[str, QLabel] = {}
        lugar = {"ancho": (6, 0, 1), "largo": (6, 1, 1), "alto": (8, 0, 2), "cuerpo": (10, 0, 1), "tapa": (10, 1, 1)}
        for clave, texto in self.MEDIDAS:
            sp = Numero()
            sp.setRange(0, 10000)
            sp.setDecimals(1)
            sp.setKeyboardTracking(False)
            sp.setObjectName("medida")
            sp.valueChanged.connect(lambda val, c=clave: self._medida_editada(c, val))
            fila, col, ancho = lugar[clave]
            et = etiqueta(texto)
            et.setWordWrap(True)          # «Fondo de cuerpo (entre cierres)» no ensancha el panel
            g.addWidget(et, fila, col, 1, ancho)
            self.etiquetas_medidas[clave] = et
            if clave == "alto":
                linea = QHBoxLayout()
                linea.setSpacing(6)
                linea.addWidget(sp, 1)
                linea.addWidget(QLabel("mm"))
                self.btn_candado = QToolButton()
                self.btn_candado.setObjectName("candado")
                self.btn_candado.setCheckable(True)
                self.btn_candado.setChecked(True)
                self.btn_candado.setIconSize(QSize(18, 18))
                self.btn_candado.toggled.connect(lambda *_: self._poner_icono_candado())
                linea.addWidget(self.btn_candado)
                g.addLayout(linea, fila + 1, col, 1, ancho)
                self._poner_icono_candado()
            else:
                g.addWidget(self._con_mm(sp), fila + 1, col, 1, ancho)
            self.medidas[clave] = sp
        g.setColumnStretch(0, 1)
        g.setColumnStretch(1, 1)
        self.lbl_medidas_nota = QLabel()
        self.lbl_medidas_nota.setObjectName("notaMedidas")
        self.lbl_medidas_nota.setWordWrap(True)
        g.addWidget(self.lbl_medidas_nota, 12, 0, 1, 2)
        form.addRow(caja)

        # los parámetros del .scad (siempre interiores) quedan como editores ocultos
        for nombre in ("int_ancho", "int_prof", "int_alto_cuerpo", "int_alto_tapa"):
            ed = _Editor(nombre, self.defectos[nombre], self._programar)
            ed.widget.setToolTip(_ayuda(_con_codigo(ayudas.get(nombre, ""), nombre)))
            self.editores[nombre] = ed
            form.addRow(ed.fila)
            form.setRowVisible(ed.fila, False)
        self.medidas["ancho"].setToolTip(_ayuda(_con_codigo(ayudas.get("int_ancho", ""), "int_ancho")))
        self.medidas["largo"].setToolTip(_ayuda(_con_codigo(ayudas.get("int_prof", ""), "int_prof")))
        self.medidas["alto"].setToolTip(_ayuda("Alto total: el cuerpo más la tapa (y la segunda tapa si la hay). "
                                               "Al cambiarlo, la tapa queda igual y el cuerpo toma la diferencia."))
        self.medidas["cuerpo"].setToolTip(_ayuda(_con_codigo(
            "Alto del cuerpo, del piso al cierre de la tapa (entre los dos cierres si el case tiene dos tapas).",
            "int_alto_cuerpo")))
        self.medidas["tapa"].setToolTip(_ayuda(_con_codigo(ayudas.get("int_alto_tapa", ""), "int_alto_tapa")))
        try:
            medicion = _settings().value("taller/medicion", "interior")
        except Exception:  # noqa: BLE001
            medicion = "interior"
        self.cmb_medicion.blockSignals(True)
        self.cmb_medicion.setCurrentIndex(1 if medicion == "exterior" else 0)
        self.cmb_medicion.blockSignals(False)
        self._etiquetas_medicion()

    # ---- medidas: interiores o exteriores
    @property
    def medicion(self) -> str:
        """"interior" o "exterior": cómo se muestran y se cargan las medidas."""
        return self.cmb_medicion.currentData()

    def set_medicion(self, medicion: str) -> None:
        self.cmb_medicion.setCurrentIndex(1 if medicion == "exterior" else 0)

    def _medicion_cambiada(self) -> None:
        try:
            _settings().setValue("taller/medicion", self.medicion)
        except Exception:  # noqa: BLE001
            pass
        self._etiquetas_medicion()
        self._mostrar_exterior()

    def _etiquetas_medicion(self) -> None:
        tapas = int(self.params.get("tapas", 1)) == 2
        for clave, texto in campos.nombres_medidas(str(self.params.get("orientacion"))).items():
            extra = {"cuerpo": " (entre cierres)", "tapa": " 1"}.get(clave, "") if tapas else ""
            self.etiquetas_medidas[clave].setText(texto + extra)

    def _orden_medidas(self) -> str:
        """En qué orden van las tres medidas: «ancho × largo × alto»."""
        n = campos.nombres_medidas(str(self.params.get("orientacion")))
        return " × ".join(n[c].lower() for c in ("ancho", "largo", "alto"))

    def _poner_icono_candado(self) -> None:
        from .barra_3d import _icono
        fijo = self.btn_candado.isChecked()
        self.btn_candado.setIcon(_icono("lock" if fijo else "lock-open"))
        self.btn_candado.setToolTip(
            "Alto fijo: al cambiar el cuerpo o la tapa, el otro se ajusta y el alto total queda igual."
            if fijo else "Alto libre: al cambiar el cuerpo o la tapa, el alto total crece o se achica.")

    def _valores_medidas(self) -> Dict[str, float]:
        """Lo que muestran los cinco campos según la medición elegida."""
        p = self.params
        cuerpo, tapa = float(p["int_alto_cuerpo"]), float(p["int_alto_tapa"])
        interior = {"ancho": float(p["int_ancho"]), "largo": float(p["int_prof"]),
                    "alto": cuerpo + self._alto_tapas(), "cuerpo": cuerpo, "tapa": tapa}
        if self.medicion != "exterior" or self.resultado is None:
            return interior
        v, geo = self.resultado.valores, self.resultado.valores["geo"]
        fuera = {"ancho": v["ext_ancho"], "largo": v["ext_prof"], "alto": v["ext_alto"]}
        if geo.get("forma"):          # rack inclinado, funda, plegable... no tienen una altura de cierre única
            return dict(fuera, cuerpo=geo["ext_cierre"][0], tapa=geo["ext_cierre"][1])
        Z, zc1, zc2 = v["ext_alto"], geo["z_cierre"], geo["z_cierre2"]
        return dict(fuera, cuerpo=zc1 - (zc2 if geo.get("dos_tapas") else 0.0), tapa=Z - zc1)

    def _poner_tapas(self, total_tapas: float) -> bool:
        """Pone la tapa para que las tapas sumen `total_tapas` (con la segunda igual si la copia)."""
        dos = int(self.params.get("tapas", 1)) == 2
        t2 = float(self.params.get("int_alto_tapa2", -1))
        tapa = total_tapas / 2 if dos and t2 < 0 else total_tapas - (t2 if dos else 0.0)
        if tapa <= 0:
            self.lbl_avisos.setText("La tapa no puede quedar sin alto: achicá el cuerpo o soltá el candado del alto.")
            return False
        self.editores["int_alto_tapa"].poner(round(tapa, 2))
        self.params["int_alto_tapa"] = round(tapa, 2)
        return True

    def _medida_editada(self, clave: str, valor: float) -> None:
        if self.resultado is None:
            return
        self._leer_editores()
        antes = self._valores_medidas()
        delta = valor - antes[clave]
        if abs(delta) < 0.005:
            return
        ok = True
        if self.medicion == "exterior" and clave in ("ancho", "largo", "alto"):
            quiero = [antes["ancho"], antes["largo"], antes["alto"]]
            quiero[("ancho", "largo", "alto").index(clave)] = valor
            self.poner_exterior(*quiero)
            return
        if clave in ("ancho", "largo"):
            nombre = "int_ancho" if clave == "ancho" else "int_prof"
            self.editores[nombre].poner(round(float(self.params[nombre]) + delta, 2))
        elif clave == "alto":
            ok = self._poner_cuerpo(float(self.params["int_alto_cuerpo"]) + delta)
        elif clave == "cuerpo":
            total = float(self.params["int_alto_cuerpo"]) + self._alto_tapas()
            cuerpo = float(self.params["int_alto_cuerpo"]) + delta
            if self.btn_candado.isChecked():
                ok = self._poner_tapas(total - cuerpo)
            ok = ok and self._poner_cuerpo(cuerpo)
        elif clave == "tapa":
            total = float(self.params["int_alto_cuerpo"]) + self._alto_tapas()
            ok = self._poner_tapas(self._alto_tapas() + delta * (2 if self._tapa2_copia() else 1))
            if ok and self.btn_candado.isChecked():
                ok = self._poner_cuerpo(total - self._alto_tapas())
        if not ok:
            self._mostrar_exterior()
            return
        self.recalcular()

    def _tapa2_copia(self) -> bool:
        return int(self.params.get("tapas", 1)) == 2 and float(self.params.get("int_alto_tapa2", -1)) < 0

    def _opciones_cara(self) -> List[tuple]:
        """Caras y grupos del forro interior, con los nombres de este case."""
        if self.resultado is not None and self.resultado.valores.get("forro_opciones"):
            return self.resultado.valores["forro_opciones"]
        from ...taller.forro import opciones
        return opciones(False, lambda c: c)

    # ------------------------------------------------------- piezas sueltas
    def _info_pieza(self, pid: str) -> Optional[Dict[str, Any]]:
        """Lo que hay que mostrar de una pieza del case calculado (None si no existe)."""
        from ...taller import piezas as PZ
        res = self.resultado
        if res is None or not pid:
            return None
        geo = res.valores.get("geo") or {}
        cmb = PZ.cambios(self.params).get(pid)
        tipo = PZ.tipo_de(pid)
        cat = catalogo()
        if tipo in ("esquinero", "arista"):
            lista = geo.get("esquineros_case" if tipo == "esquinero" else "aristas_case") or []
            d = next((e for e in lista if e["id"] == pid), None)
            if d is None:
                return None
            ref_gen = self.params.get("ref_esquinero", "") if tipo == "esquinero" else \
                (self.params.get("ref_hibrido", "") if geo.get("hibrido") else self.params.get("ref_angulo", ""))
            nombre_gen = d["nombre"] if not d["cambiada"] or not cmb or not cmb.ref else (
                cat.nombre(ref_gen) if cat.existe(ref_gen) else ("Esquinero bola" if tipo == "esquinero" else "el general"))
            modelos = [("", f"Igual que el resto ({nombre_gen})")]
            hibrido = tipo == "arista" and geo.get("hibrido")
            if not hibrido:
                categoria = "esquinero" if tipo == "esquinero" else "angulo"
                modelos += [(f["ref"], f"{f['ref']}{SEPARADOR_REF}{f['nombre']}") for f in cat.filas
                            if f["categoria"] == categoria]
            if tipo == "esquinero":
                nota = f"Pata {fmt(d['pata'])} mm, {d['remaches']} remaches."
            else:
                nota = f"Tramo de {fmt(d['L'])} mm, ala {fmt(d['ala'])} mm."
                if hibrido:
                    nota += " En el sistema híbrido sólo se cambia el color."
            return dict(tipo=tipo, titulo=d["etiqueta"], modelos=modelos, ref=cmb.ref if cmb else "",
                        color=cmb.color if cmb else "", quitar=bool(cmb and cmb.quitar), puede_quitar=not hibrido,
                        nota=nota)
        pan = res.panel(pid)
        if pan is None:
            return None
        fila = next((f for f in reversed(self.params.get("paneles_material") or [])
                     if isinstance(f, list) and f and f[0] == pid), None)
        ref = str(fila[1] or "") if fila else ""
        modelos = [("", f"Igual que el resto ({res.valores.get('placa_material', '')})")]
        modelos += [(f["ref"], f"{f['ref']}{SEPARADOR_REF}{f['nombre']}") for f in cat.filas if f["categoria"] == "placa"]
        mat = (res.valores.get("materiales_paneles") or {}).get(pid)
        nota = f"{fmt(pan.ancho)} × {fmt(pan.alto)} mm" + (f", {mat.material}" if mat else "") + \
            ". Espesor y material a mano: Armado → Material por panel."
        return dict(tipo="panel", titulo=f"Panel: {pan.nombre}", modelos=modelos, ref=ref,
                    color=cmb.color if cmb else "", quitar=False, puede_quitar=False, nota=nota)

    def elegir_pieza(self, pid: str) -> None:
        """Clic en el 3D: muestra el cuadro de esa pieza (vacío = lo cierra)."""
        from ...taller.piezas import tipo_de
        self.panel_herraje.pieza = ""
        self.panel_herraje.setVisible(False)
        if pid and tipo_de(pid) in ("herraje", "otra"):
            self.panel_pieza.pieza = ""
            self.panel_pieza.setVisible(False)
            self._elegir_herraje(pid)
            return
        info = self._info_pieza(pid)
        if info is None:
            self.panel_pieza.pieza = ""
            self.panel_pieza.setVisible(False)
            self.vista_3d.set_piezas_resaltadas([])
            return
        self.panel_pieza.mostrar(pid, info["tipo"], info["titulo"], info["modelos"], info["ref"], info["color"],
                                 info["quitar"], info["puede_quitar"], info["nota"],
                                 self._herrajes_para_agregar() if info["tipo"] == "panel" else None)
        self.vista_3d.set_piezas_resaltadas([pid])

    # ------------------------------------------------------- herrajes desde el 3D
    def _elegir_herraje(self, pid: str) -> None:
        """El cuadro de un herraje (o de una pieza que sólo se puede ocultar)."""
        if pid.startswith("otra:"):
            self.panel_herraje.mostrar_otra(pid, pid.split(":", 1)[1].rsplit(":", 1)[0])
        elif self.herrajes.elegir(pid):
            a = self.herrajes._auto()
            col = self.herrajes._colocado(self.herrajes.sel)
            titulo = a.nombre if a is not None else f"{col.nombre} (puesto a mano)"
            self.panel_herraje.mostrar(pid, titulo, self.herrajes, a is not None and a.quitado)
        else:
            self.vista_3d.set_piezas_resaltadas([])
            return
        self.vista_3d.set_piezas_resaltadas([pid])

    def _con_herraje(self, hacer) -> None:
        """Una acción de «Herrajes a mano» sobre el herraje del cuadro, que después muestra cómo quedó."""
        if self.herrajes.elegido != self.panel_herraje.pieza and not self.herrajes.elegir(self.panel_herraje.pieza):
            return
        self._leer_editores()
        hacer(self.herrajes)
        self.elegir_pieza(self.herrajes.elegido)

    def _accion_herraje(self, accion: str) -> None:
        ph = self.panel_herraje
        if accion == "ocultar":
            self._ocultar_pieza(ph.pieza, ph.lbl_titulo.text())
        elif accion == "en_2d":
            self.herrajes.elegir(ph.pieza)
            self.tabs.setCurrentWidget(self.herrajes)
        else:
            self._con_herraje(lambda w: getattr(w, accion)())

    def _ocultar_pieza(self, pid: str, nombre: str) -> None:
        if pid:
            self.elegir_pieza("")
            self.panel_vista.ocultar_pieza(pid, nombre)

    def _herrajes_para_agregar(self) -> List[tuple]:
        from ...taller.herrajes_manuales import catalogo_colocable
        from .herrajes_2d_widget import NOMBRE_CATEGORIA
        return [(f["ref"], f"{NOMBRE_CATEGORIA.get(f['categoria'], f['categoria'])} · {f['nombre']} ({f['ref']})")
                for f in catalogo_colocable(catalogo())]

    def punto_del_clic(self, pid: str) -> Optional[tuple]:
        """(cara, x, y) del último clic en la vista 3D sobre ese panel, como los de «Herrajes a mano»."""
        from ...taller.geometria import _girar, _ubicador
        clic, vista = self.vista_3d.ultimo_clic, self._vista_case
        malla = self.vista_3d.mesh
        cara = next((c for c in self.herrajes.caras.values() if c.panel(pid) is not None), None)
        if cara is None:
            return None
        pc = cara.panel(pid)
        px, py = pc.ancho / 2, pc.alto / 2          # sin un clic que sirva, el centro
        if clic is not None and vista is not None and malla is not None and clic[0] < len(malla.faces) \
                and malla.faces[clic[0]].pieza == pid and clic[0] < len(malla.origen):
            q = self.vista_3d.punto_en_cara(clic[0], clic[1], vista.malla.faces[malla.origen[clic[0]]])
            if q is not None:
                geo = self.resultado.valores["geo"]
                if geo.get("forma"):
                    ubicar = girar = (lambda p: p)
                else:
                    ubicar, girar = _ubicador(geo, self.resultado.valores["ext_alto"]), _girar(geo)
                d = [a - b for a, b in zip(q, ubicar(pc.o))]
                px, py = (sum(a * b for a, b in zip(d, girar(e))) for e in (pc.u, pc.v))
                px, py = min(max(px, 0), pc.ancho), min(max(py, 0), pc.alto)
        x, y = cara.a_vista(*cara.panel_a_cara(pc, px, py))
        return cara.id, round(x, 1), round(y, 1)

    def _agregar_en_panel(self, ref: str) -> None:
        donde = self.punto_del_clic(self.panel_pieza.pieza)
        if not ref or donde is None:
            return
        self._leer_editores()
        self.herrajes.set_cara(donde[0])
        self.herrajes.agregar(donde[1], donde[2], ref)
        self.elegir_pieza(self.herrajes.elegido)

    def _pieza_cambiada(self) -> None:
        from ...taller import piezas as PZ
        pp = self.panel_pieza
        pid = pp.pieza
        if not pid or self.resultado is None:
            return
        self._leer_editores()
        val = pp.valores()
        limpiar = pp.restablecer_pedido
        destinos = [pid] if val["alcance"] == "esta" else PZ.iguales(pid, val["alcance"], self.resultado)
        filas = list(self.params.get("piezas") or [])
        if pp.tipo == "panel":
            mats = [list(f) for f in self.params.get("paneles_material") or []
                    if not (isinstance(f, list) and f and f[0] == pid)]
            if val["ref"] and not limpiar:
                mats.append([pid, val["ref"], 0, ""])
            self.params["paneles_material"] = mats
            if "paneles_material" in self.editores:
                self.editores["paneles_material"].poner(mats)
            filas = PZ.poner(filas, PZ.Cambio(pid, "", "" if limpiar else val["color"]))
        else:
            for d in destinos:
                c = PZ.Cambio(d) if limpiar else PZ.Cambio(d, val["ref"], val["color"], val["quitar"])
                filas = PZ.poner(filas, c)
        self.params["piezas"] = filas
        if "piezas" in self.editores:
            self.editores["piezas"].poner(filas)
        self.recalcular()
        self.elegir_pieza(pid)
        self.vista_3d.set_piezas_resaltadas(destinos if pp.tipo != "panel" else [pid])

    def _opciones_pieza(self) -> List[tuple]:
        from ...taller.piezas import opciones
        return opciones(self.resultado) if self.resultado is not None else []

    def _opciones_panel(self) -> List[tuple]:
        from ...taller.materiales import opciones_panel
        return opciones_panel(self.resultado.paneles) if self.resultado is not None else []

    def _alto_tapas(self) -> float:
        """Alto interior de la tapa, más el de la segunda tapa si el case tiene dos."""
        tapa = float(self.editores["int_alto_tapa"].valor())
        if int(self.params.get("tapas", 1)) == 2:
            t2 = float(self.params.get("int_alto_tapa2", -1))
            tapa += tapa if t2 < 0 else t2
        return tapa

    def _poner_cuerpo(self, cuerpo: float) -> bool:
        if cuerpo <= 0:
            self.lbl_avisos.setText("El cuerpo no puede quedar sin alto: agrandá el alto total o achicá la tapa.")
            return False
        self.editores["int_alto_cuerpo"].poner(round(cuerpo, 2))
        self.params["int_alto_cuerpo"] = round(cuerpo, 2)
        return True

    def _mostrar_exterior(self) -> None:
        """Pone en los campos las medidas (interiores o exteriores) del case calculado."""
        if self.resultado is None:
            return
        self._etiquetas_medicion()
        for clave, valor in self._valores_medidas().items():
            sp = self.medidas[clave]
            if not sp.hasFocus():
                sp.blockSignals(True)
                sp.setValue(valor)
                sp.blockSignals(False)
        v = self.resultado.valores
        if self.medicion == "exterior":
            p = self.params
            alto = float(p["int_alto_cuerpo"]) + self._alto_tapas()
            nota = (f"Por dentro ({self._orden_medidas()}): {fmt(p['int_ancho'])} × {fmt(p['int_prof'])} × {fmt(alto)} mm "
                    f"(cuerpo {fmt(p['int_alto_cuerpo'])} + tapa {fmt(p['int_alto_tapa'])}).")
        else:
            nota = (f"Por fuera ({self._orden_medidas()}): {fmt(v['ext_ancho'])} × {fmt(v['ext_prof'])} × {fmt(v['ext_alto'])} mm, "
                    "sin ruedas.")
        self.lbl_medidas_nota.setText(nota)

    def poner_exterior(self, ancho: float, prof: float, alto: float) -> None:
        """Ajusta las medidas interiores para que el case tenga estas medidas exteriores."""
        from ...taller.modelo import interior_para_exterior
        self._leer_editores()
        try:
            interior = interior_para_exterior(self.params, ancho, prof, alto)
        except ValueError as e:
            self.lbl_avisos.setText(str(e))
            self._mostrar_exterior()
            return
        for clave, valor in interior.items():
            self.params[clave] = valor
            if clave in self.editores:
                self.editores[clave].poner(valor)
        self.recalcular()

    def _cargar_en_editores(self) -> None:
        for nombre, ed in self.editores.items():
            ed.poner(self.params.get(nombre, self.defectos[nombre]))
        self._estilo_del_case()

    def _programar(self, *_args) -> None:
        self._timer.start()

    def _leer_editores(self) -> bool:
        ok = True
        for nombre, ed in self.editores.items():
            try:
                self.params[nombre] = ed.valor()
            except ValueError:
                ok = False
        return ok

    def _herrajes_cambiados(self, filas: List[Any], autos: List[Any]) -> None:
        if len(filas) < len(self.params.get("herrajes_manuales") or []):    # se corren los números de las filas
            ocultas = self.panel_vista.estado.piezas_ocultas
            for pid in [p for p in ocultas if p.startswith("mano:")]:
                del ocultas[pid]
        self.params["herrajes_manuales"] = filas
        self.params["herrajes_auto"] = autos
        self.recalcular()
        if self.panel_herraje.pieza:        # el cuadro del 3D sigue al herraje que se tocó
            self.elegir_pieza(self.herrajes.elegido)

    def set_params(self, params: Dict[str, Any], ruta: Optional[str] = None) -> None:
        """Pone otro case en la ventana. Si trae un dato que no se puede cargar, da el error y
        deja el case que estaba, con su archivo, su historial y sus cambios sin guardar."""
        antes = (self.params, self.ruta, list(self._deshacer), list(self._rehacer), self._foto_actual,
                 getattr(self, "_foto_guardada", None), set(self._respaldados))
        try:
            self._poner_params(params, ruta)
        except Exception:
            viejos, ruta_vieja, deshacer, rehacer, actual, guardada, respaldados = antes
            self._poner_params(viejos, ruta_vieja)
            self.params["_carpeta"] = viejos.get("_carpeta", "")
            self._deshacer[:], self._rehacer[:] = deshacer, rehacer
            self._foto_actual, self._foto_guardada, self._respaldados = actual, guardada, respaldados
            self._avisar_historial()
            raise

    def _poner_params(self, params: Dict[str, Any], ruta: Optional[str]) -> None:
        self.params = dict(self.defectos)
        self.params.update(params)
        self.params["_carpeta"] = os.path.dirname(os.path.abspath(ruta)) if ruta else ""
        self.ruta = ruta
        self.lbl_archivo.setText(os.path.basename(ruta) if ruta else "Proyecto nuevo")
        self.ruta_cambiada.emit(ruta or "")
        self._revelados.clear()
        self.elegir_pieza("")
        self.panel_vista.mostrar_piezas()
        self._cargar_en_editores()
        self._deshacer.clear()               # otro proyecto: el historial empieza de cero
        self._rehacer.clear()
        self._foto_actual = None
        self.recalcular()
        self._leer_editores()
        self._foto_guardada = self._foto()   # recién abierto (o nuevo): sin cambios
        self._respaldados.clear()            # la primera vez que se guarde, queda copia de cómo estaba

    # ------------------------------------------------------------ historial
    def _foto(self) -> str:
        datos = {k: v for k, v in self.params.items() if not k.startswith("_")}
        return json.dumps(datos, sort_keys=True, ensure_ascii=False, default=str)

    def _registrar_cambio(self) -> None:
        foto = self._foto()
        if self._foto_actual is not None and foto != self._foto_actual:
            self._deshacer.append(self._foto_actual)
            del self._deshacer[:-self.MAX_HISTORIAL]
            self._rehacer.clear()
        if foto != self._foto_actual:
            self._foto_actual = foto
            self._avisar_historial()

    def _describir(self, a: Optional[str], b: Optional[str]) -> str:
        """Qué cambió entre dos fotos, con los nombres en castellano."""
        if not a or not b:
            return ""
        pa, pb = json.loads(a), json.loads(b)
        claves = sorted(k for k in set(pa) | set(pb) if pa.get(k) != pb.get(k))
        if not claves:
            return ""
        nombres = [self._etiquetas.get(k, k) for k in claves]
        return nombres[0] if len(nombres) == 1 else f"{nombres[0]} y {len(nombres) - 1} más"

    def texto_deshacer(self) -> str:
        return self._describir(self._deshacer[-1], self._foto_actual) if self._deshacer else ""

    def texto_rehacer(self) -> str:
        return self._describir(self._foto_actual, self._rehacer[-1]) if self._rehacer else ""

    def _avisar_historial(self) -> None:
        for boton, pila, texto, accion in ((self.btn_deshacer, self._deshacer, self.texto_deshacer(), "Deshacer"),
                                           (self.btn_rehacer, self._rehacer, self.texto_rehacer(), "Rehacer")):
            boton.setEnabled(bool(pila))
            boton.setToolTip(f"{accion}: {texto}" if texto else accion)
        self.historial_cambiado.emit()

    def _confirmar_edicion(self) -> None:
        """Si hay un número a medio escribir, que cuente como cambio antes de deshacer."""
        foco = QApplication.focusWidget()
        while foco is not None and not isinstance(foco, QDoubleSpinBox):
            foco = foco.parentWidget()
        if isinstance(foco, QDoubleSpinBox) and self.isAncestorOf(foco):
            foco.interpretText()
        if self._timer.isActive():
            self._timer.stop()
            self.recalcular()

    def deshacer(self) -> None:
        self._confirmar_edicion()
        if not self._deshacer:
            return
        self._rehacer.append(self._foto_actual)
        self._restaurar(self._deshacer.pop())

    def rehacer(self) -> None:
        self._confirmar_edicion()
        if not self._rehacer:
            return
        self._deshacer.append(self._foto_actual)
        self._restaurar(self._rehacer.pop())

    def _restaurar(self, foto: str) -> None:
        carpeta = self.params.get("_carpeta", "")
        self.params = dict(self.defectos)
        self.params.update(json.loads(foto))
        self.params["_carpeta"] = carpeta
        self._foto_actual = foto
        self._cargar_en_editores()
        self.recalcular()
        if self.panel_herraje.pieza:        # puede haber vuelto a otro lugar, o no estar más
            self.elegir_pieza(self.panel_herraje.pieza)
        self._avisar_historial()

    def recalcular(self) -> None:
        if not self._leer_editores():
            self._error_calculo = ("Hay un dato mal cargado (en rojo): una lista mal escrita, un número que no se "
                                   "entiende o una celda obligatoria vacía.")
            self.lbl_avisos.setText(self._error_calculo)
            return
        self._registrar_cambio()
        try:
            res = calcular(self.params)
        except Exception as e:   # parámetros fuera de rango que el modelo no admite
            self._error_calculo = f"No se pudo calcular con estos parámetros: {e}"
            self.lbl_avisos.setText(self._error_calculo)
            return
        self._error_calculo = ""
        self.resultado = res
        self._marcar_formulas(res.valores.get("formulas"))
        if self._por_formula and self._leer_editores():     # lo que cambió una fórmula es parte del mismo paso
            self._foto_actual = self._foto()
        self._mostrar(res)
        self._mostrar_exterior()
        self.vista_3d.nombre_largo = "Largo" if self.params.get("orientacion") == "vertical" else "Fondo"
        self._acomodar_datos()
        self._sugerir_base(res)
        self.resultado_cambiado.emit(res)

    def _sugerir_base(self, res: ResultadoTaller) -> None:
        ed = self.editores.get("base_ruedas")
        if ed is not None:
            try:
                ed.widget.sugerir(estilos.base_ruedas_auto(self.params))
            except Exception:  # noqa: BLE001  (formas sin base: queda la medida de partida)
                pass

    # campo de Medidas -> parámetro que mueve (el alto total mueve el cuerpo)
    MEDIDA_PARAMETRO = {"ancho": "int_ancho", "largo": "int_prof", "alto": "int_alto_cuerpo",
                        "cuerpo": "int_alto_cuerpo", "tapa": "int_alto_tapa"}

    def _marcar_formulas(self, fx) -> None:
        """Los parámetros que salen de una fórmula muestran el valor calculado y no se editan a mano."""
        calculados = dict(fx.valores) if fx is not None else {}
        expresiones = fx.expresiones if fx is not None else {}
        antes = getattr(self, "_por_formula", {})
        for nombre, valor in calculados.items():
            self.params[nombre] = valor
            ed = self.editores.get(nombre)
            if ed is None:
                continue
            if nombre not in antes:
                antes[nombre] = ed.widget.toolTip()
            ed.poner(valor)
            ed.widget.setEnabled(False)
            ed.widget.setToolTip(_ayuda(f"Calculado con la fórmula: {nombre} = {expresiones.get(nombre, '')}\n"
                                        "Para cambiarlo a mano, borrá esa fórmula (Medidas → Fórmulas)."))
        for nombre in [n for n in antes if n not in calculados]:
            ed = self.editores.get(nombre)
            if ed is not None:
                ed.widget.setEnabled(True)
                ed.widget.setToolTip(antes[nombre])
            del antes[nombre]
        self._por_formula = antes
        if hasattr(self, "medidas"):
            if not hasattr(self, "_ayuda_medidas"):
                self._ayuda_medidas = {c: sp.toolTip() for c, sp in self.medidas.items()}
            for clave, sp in self.medidas.items():
                nombre = self.MEDIDA_PARAMETRO[clave]
                bloqueado = nombre in calculados
                sp.setEnabled(not bloqueado)
                sp.setToolTip(_ayuda(f"Calculado con la fórmula: {nombre} = {expresiones.get(nombre, '')}")
                              if bloqueado else self._ayuda_medidas[clave])
        if getattr(self, "lbl_formulas", None) is not None:
            todo = {**calculados, **(fx.variables if fx is not None else {})}
            self.lbl_formulas.setText(" &nbsp;·&nbsp; ".join(f"<b>{n}</b> = {fmt(v)}" for n, v in todo.items()))

    def _mostrar(self, res: ResultadoTaller) -> None:
        v = res.valores
        n_paneles = len(res.paneles)
        self.lbl_resumen.setText(
            f"<b>Exterior:</b> {fmt(v['ext_ancho'])} × {fmt(v['ext_prof'])} × {fmt(v['ext_alto'])} mm"
            + (f" &nbsp;·&nbsp; <b>Interior de metal a metal</b> (+{fmt(mi['suma']['int_ancho'])} mm de placa a placa)"
               if (mi := v.get("medida_interior")) else "")
            + f" &nbsp;·&nbsp; <b>Sistema:</b> {campos.etiqueta_opcion('sistema', res.info['sistema'][0]) or res.info['sistema'][0]}"
            f" &nbsp;·&nbsp; <b>Placa:</b> {v['placa_material']}"
            + (f" (+ {len(otros)} paneles en otra placa)" if (otros := v.get("materiales_paneles") or {}) else "") +
            f" &nbsp;·&nbsp; {n_paneles} paneles, {sum(p.cantidad for p in res.perfiles)} tramos de perfil"
            + (f" &nbsp;·&nbsp; <b>Forro:</b> {len(fo.piezas)} piezas" if (fo := v.get("forro")) is not None and fo.piezas else "")
            + (f" &nbsp;·&nbsp; <b>Peso:</b> {pc.resumen()}" if (pc := v.get("peso")) else ""))
        self._malla = self._equilibrio = None
        try:
            from ...taller import equilibrio as EQ
            from ...taller.geometria import malla_3d
            self._malla = malla_3d(res)
            self._equilibrio = EQ.calcular(res, malla=self._malla)
            res.avisos += [a for a in EQ.avisos(self._equilibrio) if a not in res.avisos]
        except Exception:       # sin dibujo no hay centro de gravedad; lo dice _actualizar_3d
            pass
        self._mostrar_peso(v.get("peso"))
        calados: Dict[str, int] = {}
        for c in res.calados:
            calados[c.panel] = calados.get(c.panel, 0) + 1
        mat = {m[0]: f"{m[1]}" for m in res.panelmat}
        self._llenar(self.tabla_paneles, [[p.nombre, fmt(p.ancho), fmt(p.alto), mat.get(p.id, v["placa_material"]),
                                           str(calados.get(p.id, ""))] for p in res.paneles])
        for nombre_t, ops in (("paneles_material", self._opciones_panel), ("forro", self._opciones_cara),
                              ("piezas", self._opciones_pieza)):
            ed = self.editores.get(nombre_t)
            if isinstance(ed, _EditorTabla):      # nombres de los paneles (o caras) ya calculados
                ops = ops()
                ed.tabla.blockSignals(True)
                for r in range(ed.tabla.rowCount()):
                    it = ed.tabla.item(r, 0)
                    if it and it.text().strip():
                        it.setText(etiqueta_panel(ref_de_texto(it.text()), ops))
                ed.tabla.blockSignals(False)
        from ...taller.planos.perfiles import texto_corte
        self._llenar(self.tabla_perfiles, [[p.nombre, p.descripcion, fmt(p.largo), str(p.cantidad),
                                            texto_corte(p.corte, p.descripcion)]
                                           for p in res.perfiles])
        self._llenar(self.tabla_herrajes, [[h.nombre, str(h.cantidad), h.detalle, h.ref] for h in res.herrajes]
                     + [["Nota", "", n, ""] for n in res.valores.get("notas") or []])
        self._poner_avisos(res)
        interior = v.get("interiores")
        forro = v.get("forro")
        txt_forro = ("<b>Forro:</b> " + "; ".join(res.info.get("forro", []))) if forro is not None and forro.piezas else ""
        if interior is not None:
            self.lbl_interior.setText("<br>".join(interior.resumen + ([txt_forro] if txt_forro else [])))
            self._llenar(self.tabla_interior, interior.elementos)
        elif txt_forro:
            self.lbl_interior.setText(txt_forro)
            self._llenar(self.tabla_interior, [])
        else:
            self.lbl_interior.setText("Sin interior cargado. Agregá equipos, espuma, cajones o un rack "
                                      "en las secciones «Interior» de la izquierda.")
            self._llenar(self.tabla_interior, [])
        hay_interior = interior is not None or bool(txt_forro)
        abrir_interior = hay_interior and not self._habia_interior     # recién cargado: mostrarlo
        self._habia_interior = hay_interior
        self._mostrar_datos(res)
        self.herrajes.set_resultado(res, self.params.get("herrajes_manuales", []), self.params.get("_carpeta", ""),
                                    self.params.get("herrajes_auto", []))
        self.vista_placas.set_resultado(res)
        self._actualizar_3d()
        if abrir_interior:
            self.panel_vista.ver_interior(True)

    def _mostrar_peso(self, pc) -> None:
        from ...taller import peso as _peso
        if pc is None:
            self.lbl_peso.setText("")
            self._llenar(self.tabla_peso, [])
            return
        kg = _peso._kg
        partes = " &nbsp;·&nbsp; ".join(f"{p}: {kg(t)} kg" for p, t in pc.partes.items())
        txt = f"<b>Case vacío: {kg(pc.vacio)} kg</b>"
        if pc.total > pc.vacio + 0.005:
            txt += f" &nbsp;·&nbsp; <b>Con equipos: {kg(pc.total)} kg</b>"
        txt += f"<br>{partes}"
        if pc.estimado > 0.005:
            txt += (f"<br><span style='color:#a15c00'>{kg(pc.estimado)} kg salen de valores estimados. "
                    "Para el peso real, cargá la densidad de la placa, los g/m de los perfiles y el peso de "
                    "cada herraje en el catálogo (Ctrl+K).</span>")
        from ...taller.equilibrio import resumen
        eq = resumen(getattr(self, "_equilibrio", None))
        if eq:
            txt += f"<br>{_html(eq)}"
        if pc.sin_dato:
            txt += ("<br><span style='color:#a15c00'>Sin peso (no suman): "
                    + ", ".join(dict.fromkeys(pc.sin_dato)) + ".</span>")
        self.lbl_peso.setText(txt)
        self._llenar(self.tabla_peso, _peso.filas_tabla(pc))

    def _actualizar_3d(self, *_args) -> None:
        res = self.resultado
        if res is None:
            return
        try:
            from ...taller.geometria import malla_3d
            from ...taller.produccion import colores_placa
            from ...taller.vista import VistaCase
            # la malla se arma con las tapas cerradas; abrirlas o sacar cajones sólo la mueve
            self._vista_case = VistaCase(self._malla or malla_3d(res), res)
            self._malla = None
            self.panel_vista.set_vista_case(self._vista_case)
            try:
                self.vista_3d.set_colores_placa(colores_placa({"info": res.info}))
            except Exception:
                self.vista_3d.set_colores_placa({})
            self._aplicar_vista()
        except Exception as e:   # la vista 3D nunca debe impedir ver el resultado
            from ...taller.malla import WireframeMesh3D
            self._vista_case = None          # vacía: que no quede dibujado el case anterior
            self.vista_3d.set_mesh(WireframeMesh3D())
            self.lbl_avisos.setText(self.lbl_avisos.text() + f"<br>(No se pudo armar la vista 3D: {_html(e)})")

    def _con_nombres(self, aviso: str) -> str:
        """El aviso con «Rieles traseros» en lugar de rack_traseros, como se llama en el panel."""
        return re.sub(r"\b[a-z0-9]+(?:_[a-z0-9]+)+\b",
                      lambda m: f"«{self._etiquetas[m[0]]}»" if m[0] in self._etiquetas else m[0], aviso)

    def _poner_avisos(self, res: ResultadoTaller) -> None:
        """Los avisos; los que se sabe dónde se arreglan son enlaces."""
        from ...taller.aviso_destino import destino
        from .iconos import aviso
        self._destinos = [destino(a, res, self.params) for a in res.avisos]
        lineas = []
        textos = [self._con_nombres(a) for a in res.avisos]
        for i, (a, (panel, parametro)) in enumerate(zip(textos, self._destinos)):
            va = panel or parametro in self.editores or parametro == "herrajes_manuales" or parametro in self.MEDIDA_PARAMETRO.values()
            lineas.append(aviso(f"<a href='{i}' style='color:#f0b44c'>{_html(a)}</a>" if va else _html(a)))
        self.lbl_avisos.setText("<br>".join(lineas))
        self.lbl_avisos.setToolTip("Clic en un aviso: muestra la pieza y el dato para corregirlo" if lineas else "")

    def ir_al_aviso(self, i: int) -> None:
        """Clic en un aviso: elige el panel en el 3D y abre la sección con el dato que lo corrige."""
        if self.resultado is None or i >= len(self._destinos):
            return
        panel, parametro = self._destinos[i]
        if parametro == "herrajes_manuales":
            self.tabs.setCurrentWidget(self.herrajes)
            return
        if panel:
            self.tabs.setCurrentIndex(0)
            self.elegir_pieza(panel)
        self.ir_al_dato(parametro or "")

    def ir_al_dato(self, parametro: str) -> None:
        """Abre el grupo de la barra lateral donde está ese dato y lo deja a la vista, con el cursor."""
        medida = next((c for c, p in self.MEDIDA_PARAMETRO.items() if p == parametro and c != "alto"), None)
        if medida:                               # en Medidas se ve el campo de la medida, no el del .scad
            self.mostrar_grupo("medidas")
            self.medidas[medida].setFocus()
            self.medidas[medida].selectAll()
            return
        if parametro not in self.editores:
            return
        if parametro in self._filas_datos and not self.viendo_todo and not campos.se_usa(parametro, self.params):
            self._revelados.add(parametro)
            self._acomodar_datos()
        w = self.editores[parametro].fila
        for clave, n in self._paginas.items():
            scroll = self.toolbox.widget(n)
            if scroll.isAncestorOf(w):
                self.mostrar_grupo(clave)
                QApplication.processEvents()        # la página recién mostrada todavía no tiene su tamaño
                scroll.ensureWidgetVisible(w, 20, 80)
                self.editores[parametro].widget.setFocus(Qt.FocusReason.OtherFocusReason)
                return

    def _mostrar_datos(self, res: ResultadoTaller) -> None:
        """Barra de datos debajo de la vista 3D: medida, piezas, peso y avisos."""
        v = res.valores
        self.lbl_orden_medida.setText(f"Medida exterior ({self._orden_medidas()})")
        self.datos["medida"].setText(f"{fmt(v['ext_ancho'])} × {fmt(v['ext_prof'])} × {fmt(v['ext_alto'])} mm")
        self.datos["paneles"].setText(str(len(res.paneles)))
        self.datos["perfiles"].setText(f"{sum(p.cantidad for p in res.perfiles)} tramos")
        self.datos["herrajes"].setText(str(sum(h.cantidad for h in res.herrajes if isinstance(h.cantidad, (int, float)))))
        peso = v.get("peso")              # PesoCase (cuando está el cálculo de peso real)
        peso = getattr(peso, "total", peso)
        self.datos["peso"].setText(f"{fmt(round(float(peso), 1))} kg" if isinstance(peso, (int, float)) and peso else "–")
        self.datos["peso"].parentWidget().setVisible(self.datos["peso"].text() != "–")
        n = len(res.avisos)
        self.btn_avisos.setText(f"{n} para revisar" if n else "Sin avisos")
        from .iconos import icono
        color = "#f5a524" if n else "#6fd39b"           # el del texto del botón
        self.btn_avisos.setIcon(icono("alert-triangle" if n else "check", color, color))
        self.btn_avisos.setProperty("hay", bool(n))
        self.btn_avisos.style().unpolish(self.btn_avisos)
        self.btn_avisos.style().polish(self.btn_avisos)

    @staticmethod
    def _llenar(tabla: QTableWidget, filas: List[List[str]]) -> None:
        tabla.setRowCount(len(filas))
        for r, fila in enumerate(filas):
            for c, texto in enumerate(fila):
                item = QTableWidgetItem(texto)
                if c and texto.removeprefix("-").replace(".", "", 1).isdigit():   # números, no refs (08-41076)
                    item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                tabla.setItem(r, c, item)

    # ------------------------------------------------------------ archivos
    def asistente(self, preguntar: bool = True) -> bool:
        """Case nuevo paso a paso. Devuelve True si se terminó."""
        if preguntar and not self.confirmar_cambios("Case nuevo", "empezar otro"):
            return False
        from .asistente import AsistenteCase
        dlg = AsistenteCase(self)
        if dlg.exec() and dlg.params is not None:
            self.set_params(dlg.params)
            return True
        return False

    def biblioteca(self) -> None:
        from .biblioteca_widget import BibliotecaDialog
        BibliotecaDialog(self).exec()

    def editar_catalogo(self, categoria: str = "") -> None:
        from .catalogo_widget import CatalogoDialog
        dlg = CatalogoDialog(self, categoria)
        dlg.exec()
        if dlg.cambiado:
            self.catalogo_cambiado()

    # ------------------------------------------------------------------ marca de los herrajes
    def _etiqueta_marca(self) -> QLabel:
        w = QLabel("Marca de los herrajes")
        w.setToolTip(_ayuda(self.AYUDA_MARCA))
        return w

    def _selector_marca(self) -> QComboBox:
        self.cmb_marca = QComboBox()
        self.cmb_marca.setToolTip(_ayuda(self.AYUDA_MARCA))
        self.cmb_marca.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.cmb_marca.setMinimumContentsLength(14)
        self._llenar_marcas()
        self.cmb_marca.currentIndexChanged.connect(lambda *_: self._llenar_refs())
        return self.cmb_marca

    def _llenar_marcas(self) -> None:
        from ...taller import catalogo as C
        w = self.cmb_marca
        marca = w.currentData() or ""
        w.blockSignals(True)
        w.clear()
        w.addItem("Todas", "")
        for m in C.marcas(catalogo().filas):
            w.addItem(m, m)
        w.setCurrentIndex(max(w.findData(marca), 0))
        w.blockSignals(False)

    def _llenar_refs(self) -> None:
        """Las listas de herrajes, con la marca elegida. No cambia lo que ya está elegido."""
        marca = self.cmb_marca.currentData() or ""
        for nombre, ed in self.editores.items():
            if isinstance(ed, _Editor) and isinstance(ed.widget, QComboBox) and nombre in REF_CATEGORIAS:
                valor = ed.valor()
                w = ed.widget
                w.blockSignals(True)
                w.clear()
                _llenar_combo_catalogo(w, REF_CATEGORIAS[nombre], vacio=True, marca=marca, elegido=valor)
                w.blockSignals(False)
                ed.poner(valor)

    def datos_traidos(self) -> None:
        """Se trajeron los datos de otra computadora: estilos, catálogo y el case abierto, al día."""
        self._cargar_estilos()
        self.catalogo_cambiado()

    def catalogo_cambiado(self) -> None:
        """Se editó el catálogo: listas de herrajes y placas al día y el case recalculado."""
        self._llenar_marcas()
        self._llenar_refs()
        for ed in self.editores.values():
            if isinstance(ed, _EditorTabla):
                ed.refrescar_etiquetas()
        self.herrajes.catalogo_cambiado()
        self.recalcular()

    def hay_cambios(self) -> bool:
        """True si el case cambió desde que se abrió, se guardó o se empezó."""
        self._leer_editores()
        return self._foto() != getattr(self, "_foto_guardada", None)

    def hay_dato_en_rojo(self) -> bool:
        """True si hay algo escrito que no se entiende: no está en el case ni se puede guardar."""
        return not self._leer_editores()

    def confirmar_cambios(self, titulo: str, antes_de: str) -> bool:
        """Si hay cambios sin guardar pregunta Guardar/No guardar/Cancelar. False = canceló."""
        rojo = self.hay_dato_en_rojo()
        if not self.hay_cambios() and not rojo:
            return True
        r = QMessageBox.question(
            self, titulo, f"«{self.lbl_archivo.text()}» tiene cambios sin guardar"
            + (" y un dato mal cargado (en rojo), que se pierde si no lo corregís" if rojo else "")
            + f".\n¿Guardarlos antes de {antes_de}?",
            QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel, QMessageBox.Save)
        if r == QMessageBox.Cancel:
            return False
        if r == QMessageBox.Save:
            if not self.guardar(self.ruta) or self.hay_cambios():      # canceló el diálogo de guardar
                return False
        return True

    def nuevo(self, preguntar: bool = True) -> bool:
        """Empieza un case con las medidas por defecto; si hay cambios sin guardar, pregunta antes."""
        if preguntar and not self.confirmar_cambios("Case nuevo", "empezar uno nuevo"):
            return False
        self.set_params({})
        self.case_nuevo.emit()
        return True

    def crear(self, id_estilo: Optional[str] = None, plantilla: Optional[str] = None, nombre: str = "",
              carpeta: Optional[str] = None) -> bool:
        """Proyecto nuevo desde la pantalla de inicio: con un estilo sobre las medidas por defecto,
        o copia de un case guardado (`plantilla`). Con nombre se guarda enseguida en la carpeta de
        cases (o en `carpeta`), sin pisar otro archivo."""
        if plantilla:
            try:
                params = leer_proyecto(plantilla)
            except Exception as e:  # noqa: BLE001
                QMessageBox.critical(self, "Proyecto nuevo", f"No se pudo leer {os.path.basename(plantilla)}:\n{e}")
                return False
            params["_carpeta"] = os.path.dirname(os.path.abspath(plantilla))   # logos y archivos a mano
            self.set_params(params)
        else:
            self.set_params({})
            if id_estilo:
                self.aplicar_estilo(id_estilo, con_medidas=True)
        self._foto_guardada = self._foto()        # recién empezado: sin cambios
        if nombre:
            from ...taller.proyectos import nombre_libre, nombre_valido
            from .proyectos_widget import carpeta_proyectos
            carpeta = carpeta or carpeta_proyectos()
            try:
                os.makedirs(carpeta, exist_ok=True)
                ruta = nombre_libre(carpeta, nombre_valido(nombre))
            except (OSError, ValueError) as e:
                QMessageBox.warning(self, "Proyecto nuevo", f"No se pudo guardar «{nombre}»: {e}\n"
                                    "El case quedó abierto sin guardar (Ctrl+S).")
                return True
            self.guardar(ruta)
        else:
            self.case_nuevo.emit()
        return True

    def _es_el_abierto(self, ruta: Optional[str]) -> bool:
        return bool(ruta and self.ruta) and \
            os.path.normcase(os.path.abspath(ruta)) == os.path.normcase(os.path.abspath(self.ruta))

    def abrir(self, ruta: Optional[str] = None, preguntar: bool = True) -> bool:
        if not ruta:
            ruta, _ = QFileDialog.getOpenFileName(self, "Abrir proyecto del taller", "",
                                                  "Proyecto OpenSCAD (*.scad)")
        if not ruta:
            return False
        antes_de = "volver a abrirlo" if self._es_el_abierto(ruta) else "abrir otro"
        if preguntar and not self.confirmar_cambios("Abrir case", antes_de):
            return False
        try:
            self.set_params(leer_proyecto(ruta), ruta)
        except Exception as e:
            QMessageBox.critical(self, "Abrir proyecto", f"No se pudo leer {os.path.basename(ruta)}:\n{e}")
            return False
        return True

    def cargar_con_cambios(self, scad: str, ruta: Optional[str], carpeta: str = "") -> None:
        """Pone en la ventana el contenido de `scad` (una versión anterior o una copia de
        recuperación) como cambios sin guardar del case `ruta`: hasta que se guarde, el
        archivo queda como estaba."""
        params = leer_proyecto(scad)
        if ruta and not os.path.isfile(ruta):
            carpeta, ruta = carpeta or os.path.dirname(os.path.abspath(ruta)), None
        self.set_params(params, ruta)
        if not ruta and carpeta:
            self.params["_carpeta"] = carpeta
            self.recalcular()
        self._foto_guardada = None

    def texto_proyecto(self) -> str:
        self._leer_editores()
        titulo = os.path.splitext(os.path.basename(self.ruta))[0] if self.ruta else ""
        return escribir_proyecto(self.params, self.defectos, titulo)

    def guardar(self, ruta: Optional[str] = None, automatico: bool = False) -> bool:
        """Escribe el .scad. Antes, lo que había en el archivo queda como versión fechada
        (ver taller/versiones.py). `automatico`: sin diálogos (el autoguardado)."""
        if not automatico and not self._leer_editores():
            r = QMessageBox.question(
                self, "Guardar case", "Hay un dato mal cargado (en rojo) que no se va a guardar: en el archivo queda "
                "el valor anterior.\n¿Guardar igual?", QMessageBox.Save | QMessageBox.Cancel, QMessageBox.Cancel)
            if r != QMessageBox.Save:
                return False
        if not ruta:
            if automatico:
                return False
            ruta, _ = QFileDialog.getSaveFileName(self, "Guardar proyecto del taller",
                                                  self.ruta or self._ruta_sugerida(), "Proyecto OpenSCAD (*.scad)")
        if not ruta:
            return False
        if not ruta.lower().endswith(".scad"):
            ruta += ".scad"
        from ...taller import versiones
        carpeta_antes = self.params.get("_carpeta", "")
        self._mudar_logos(os.path.dirname(os.path.abspath(ruta)))
        texto = self.texto_proyecto()
        clave = os.path.normcase(os.path.abspath(ruta))
        try:
            versiones.respaldar(ruta, forzar=clave not in self._respaldados)
            tmp = ruta + ".guardando"
            with open(tmp, "w", encoding="utf-8") as f:     # si se corta a la mitad, el case no queda roto
                f.write(texto)
            os.replace(tmp, ruta)
        except OSError as e:
            self.params["_carpeta"] = carpeta_antes
            if not automatico:
                QMessageBox.critical(self, "Guardar case", f"No se pudo guardar {os.path.basename(ruta)}:\n{e}")
            return False
        self._respaldados.add(clave)
        self.herrajes.carpeta = self.params["_carpeta"]
        self.ruta = ruta
        self.lbl_archivo.setText(os.path.basename(ruta))
        self._foto_guardada = self._foto()
        self.ruta_cambiada.emit(ruta)
        self.guardado.emit(automatico)
        return True

    @staticmethod
    def _ruta_sugerida() -> str:
        """Un case nuevo se guarda por defecto en la carpeta de cases (la de «Mis cases»)."""
        from ...taller.proyectos import nombre_libre
        from .proyectos_widget import carpeta_proyectos
        carpeta = carpeta_proyectos()
        try:
            os.makedirs(carpeta, exist_ok=True)
        except OSError:
            return "mi_case.scad"
        return nombre_libre(carpeta, "mi_case")

    def renombrado(self, vieja: str, nueva: str) -> None:
        """El archivo abierto cambió de nombre desde «Mis cases»."""
        if self.ruta and os.path.normcase(os.path.abspath(self.ruta)) == os.path.normcase(os.path.abspath(vieja)):
            self.ruta = nueva
            self.lbl_archivo.setText(os.path.basename(nueva))
            self.ruta_cambiada.emit(nueva)

    def borrado(self, ruta: str) -> None:
        """El archivo abierto se mandó a la papelera: el case queda en la ventana, sin guardar."""
        if self.ruta and os.path.normcase(os.path.abspath(self.ruta)) == os.path.normcase(os.path.abspath(ruta)):
            self.ruta = None
            self.lbl_archivo.setText("Proyecto nuevo (el archivo se borró)")
            self.ruta_cambiada.emit("")

    def _mudar_logos(self, carpeta: str) -> None:
        """Al guardar en otra carpeta, los logos con ruta relativa siguen apuntando al mismo archivo."""
        vieja = self.params.get("_carpeta", "")
        filas = []
        for e in self.params.get("herrajes_manuales") or []:
            if isinstance(e, list) and len(e) > 8 and isinstance(e[8], str) and e[8]:
                absoluta = e[8] if os.path.isabs(e[8]) else os.path.abspath(os.path.join(vieja or carpeta, e[8]))
                try:
                    rel = os.path.relpath(absoluta, carpeta)
                except ValueError:
                    rel = absoluta
                e = list(e)
                e[8] = absoluta if rel.startswith("..") else rel.replace(os.sep, "/")
            filas.append(e)
        if filas:
            self.params["herrajes_manuales"] = filas
        equipos = []
        for e in self.params.get("equipos") or []:   # contornos de espuma (.dxf / .svg) con ruta relativa
            if (isinstance(e, list) and len(e) > 8 and isinstance(e[8], str)
                    and e[8].lower().endswith((".dxf", ".svg"))):
                absoluta = e[8] if os.path.isabs(e[8]) else os.path.abspath(os.path.join(vieja or carpeta, e[8]))
                try:
                    rel = os.path.relpath(absoluta, carpeta)
                except ValueError:
                    rel = absoluta
                e = list(e)
                e[8] = absoluta if rel.startswith("..") else rel.replace(os.sep, "/")
            equipos.append(e)
        if equipos:
            self.params["equipos"] = equipos
        self.params["_carpeta"] = carpeta

    def _listo_para_exportar(self, titulo: str, para_cortar: bool = False) -> bool:
        """Que lo que se exporta sea lo que se ve: si hay un dato mal cargado no se exporta, y si
        un calado se sale de la placa pregunta antes (`para_cortar`)."""
        self._confirmar_edicion()
        if not self._leer_editores() or self._error_calculo:
            self.recalcular()
        if self._error_calculo or self.resultado is None:
            QMessageBox.warning(self, titulo, "No se exportó nada, porque saldría con las medidas anteriores.\n\n"
                                + (self._error_calculo or "Todavía no hay un case calculado."))
            return False
        if para_cortar:
            from ...taller.control import NO_CORTAR, calados_fuera
            fuera = calados_fuera(self.resultado)
            mal = [f"• {a.removeprefix(NO_CORTAR)}" for a in self.resultado.avisos if a.startswith(NO_CORTAR)] if not fuera else []
            if fuera or mal:
                donde = "\n".join(mal or dict.fromkeys(f"• {f.nombre}: {f.tipo}, {fmt(round(f.sale, 1))} mm afuera" for f in fuera))
                que = "Hay calados que se salen de la placa" if fuera else "Este case no se puede cortar así"
                r = QMessageBox.warning(self, titulo, f"{que}:\n{donde}\n\n¿Exportar igual?",
                                        QMessageBox.Yes | QMessageBox.Cancel, QMessageBox.Cancel)
                return r == QMessageBox.Yes
        return True

    def exportar(self, carpeta: Optional[str] = None):
        """El paquete en `carpeta`; sin carpeta, pregunta qué generar y dónde."""
        from ...taller.produccion import Cancelado, exportar
        from .tarea import correr
        partes: Dict[str, bool] = {}
        if not self._listo_para_exportar("Paquete del taller", para_cortar=True):
            return None
        if not carpeta:
            from .exportar_widget import elegir_partes
            elegidas = elegir_partes(self)
            if elegidas is None:
                return None
            partes = elegidas
            base = QFileDialog.getExistingDirectory(self, "Carpeta para el paquete del taller")
            if not base:
                return None
            nombre = os.path.splitext(os.path.basename(self.ruta))[0] if self.ruta else "case"
            carpeta = os.path.join(base, f"salida_{nombre}")
        from .placas_widget import girar_permitido
        res, rotar = self.resultado, girar_permitido()
        try:
            paq = correr(self, "Exportar paquete", lambda av: exportar(res, carpeta, rotar=rotar, avance=av, **partes))
        except Cancelado:
            QMessageBox.information(self, "Paquete del taller", "Exportación cancelada. Los archivos que ya estaban "
                                    f"hechos quedaron en:\n{carpeta}\n\nEl paquete está incompleto.")
            return None
        except Exception as e:
            QMessageBox.critical(self, "Paquete del taller", f"No se pudo generar el paquete:\n{e}")
            return None
        avisos = ("\n\nAvisos:\n" + "\n".join(f"• {a}" for a in paq.avisos)) if paq.avisos else ""
        QMessageBox.information(self, "Paquete del taller",
                                f"Se generaron {len(paq.archivos)} archivos en:\n{carpeta}{avisos}")
        return paq

    def exportar_planos(self, ruta: Optional[str] = None) -> Optional[str]:
        """Sólo planos.pdf (resumen, vistas 3D, cada pieza acotada, placas, perfiles y materiales),
        sin el resto del paquete."""
        import shutil
        import tempfile
        from ...taller.produccion import Cancelado, exportar
        from .placas_widget import girar_permitido
        from .tarea import correr
        if not self._listo_para_exportar("Exportar planos", para_cortar=True):
            return None
        nombre = os.path.splitext(os.path.basename(self.ruta))[0] if self.ruta else "case"
        if not ruta:
            ruta, _ = QFileDialog.getSaveFileName(self, "Exportar planos", f"Planos - {nombre}.pdf", "PDF (*.pdf)")
            if not ruta:
                return None
            if not ruta.lower().endswith(".pdf"):
                ruta += ".pdf"
        res, rotar = self.resultado, girar_permitido()
        try:
            with tempfile.TemporaryDirectory() as tmp:
                salida = os.path.join(tmp, f"salida_{nombre}")
                correr(self, "Exportar planos", lambda av: exportar(res, salida, rotar=rotar, step=False,
                                                                    instructivo=False, etiquetas=False, avance=av))
                shutil.copyfile(os.path.join(salida, "planos.pdf"), ruta)
        except Cancelado:
            return None
        except Exception as e:
            QMessageBox.critical(self, "Exportar planos", f"No se pudieron generar los planos:\n{e}")
            return None
        if self.isVisible():
            QMessageBox.information(self, "Exportar planos", f"Se guardaron los planos en:\n{ruta}")
        return ruta

    def exportar_plantillas(self, ruta: Optional[str] = None) -> Optional[str]:
        """PDF con las piezas elegidas en tamaño real, repartidas en hojas A4."""
        from ...taller.planos.plantillas import generar_plantillas
        from .plantillas_widget import PlantillasDialog
        from .tarea import correr
        if not self._listo_para_exportar("Plantillas 1:1", para_cortar=True):
            return None
        dlg = PlantillasDialog(self, self.resultado)
        if not ruta:
            if not dlg.exec():
                return None
            ruta, _ = QFileDialog.getSaveFileName(self, "Plantillas 1:1", f"Plantillas - {self._nombre_case()}.pdf", "PDF (*.pdf)")
            if not ruta:
                return None
            if not ruta.lower().endswith(".pdf"):
                ruta += ".pdf"
        piezas, trazos, agujeros, nombre, destino = dlg.elegidas(), dlg.trazos, dlg.agujeros(), self._nombre_case(), ruta
        try:
            n = correr(self, "Plantillas 1:1", lambda av: generar_plantillas(destino, piezas, trazos, agujeros, nombre))
        except Exception as e:
            QMessageBox.critical(self, "Plantillas 1:1", f"No se pudieron generar las plantillas:\n{e}")
            return None
        if self.isVisible():
            QMessageBox.information(self, "Plantillas 1:1", f"{n} hojas A4 en:\n{ruta}\n\nImprimilas al 100 %, sin ajustar a la página.")
        return ruta

    def que_medir(self) -> None:
        """Los artículos del catálogo con medidas sin confirmar, para medirlos de a uno."""
        from .medir_widget import MedirDialog
        dlg = MedirDialog(self, self.resultado)
        dlg.exec()
        if dlg.cambiado:
            self.catalogo_cambiado()

    def contorno_desde_foto(self) -> None:
        """El contorno de un equipo desde una foto sobre una hoja, para calar la espuma."""
        from .contorno_widget import ContornoDialog
        ed = self.editores.get("equipos")
        ContornoDialog(self, agregar=(lambda fila: ed.agregar_filas([fila])) if ed is not None else None).exec()

    # --- Varios cases juntos y lo que hay en el taller ---

    def abrir_tanda(self) -> None:
        """La tanda se abre con el case de la ventana, tal como se ve."""
        from .tanda_widget import TandaDialog
        actual = None
        if self.resultado is not None and self._listo_para_exportar("Tanda de taller", para_cortar=True):
            from ...taller.planos.generar import cantidad_cases
            from ...taller.produccion import datos
            from ...taller.tanda import CaseDeTanda
            actual = CaseDeTanda(self._nombre_case(), self.resultado, cantidad_cases(datos(self.resultado)), self.ruta or "")
        TandaDialog(self, actual).exec()

    def abrir_camion(self) -> None:
        """Acomodar los cases en el vehículo: empieza con el case de la ventana."""
        from ...taller import camion
        from .camion_widget import CamionDialog
        actual, cantidad = None, 1
        if self.resultado is not None:
            from ...taller.planos.generar import cantidad_cases
            from ...taller.produccion import datos
            actual = camion.de_resultado(self._nombre_case(), self.resultado)
            cantidad = cantidad_cases(datos(self.resultado))
        CamionDialog(self, actual, cantidad).exec()

    def abrir_stock(self) -> None:
        from .tanda_widget import StockDialog
        StockDialog(self, self.resultado).exec()

    # --- Foto de la vista 3D y hoja del case ---

    def _boton_foto(self) -> None:
        from PySide6.QtWidgets import QMenu, QToolButton
        from .barra_3d import LADO, _icono
        b = QToolButton(self.barra_3d)
        b.setIcon(_icono("camera"))
        b.setIconSize(QSize(LADO, LADO))
        b.setAutoRaise(True)
        b.setToolTip("Foto de la vista 3D: copiarla, guardarla como PNG sin fondo o sacar la hoja del case en PDF")
        b.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        menu = QMenu(b)
        menu.addAction("Copiar imagen", self.copiar_imagen_3d)
        menu.addAction("Guardar imagen PNG (sin fondo)...", lambda: self.guardar_imagen_3d())
        menu.addSeparator()
        menu.addAction("Hoja del case (PDF): vista 3D y cada lado...", lambda: self.exportar_hoja())
        b.setMenu(menu)
        self.barra_3d.botones["foto"] = b
        fila = self.barra_3d.layout()
        fila.insertWidget(fila.count() - 2, b)     # antes del estirador y de los botones de las tapas

    def _nombre_case(self) -> str:
        return os.path.splitext(os.path.basename(self.ruta))[0] if self.ruta else "case"

    def imagen_3d(self, transparente: bool = True):
        """La vista 3D tal como se ve, sin fondo ni ayudas (QImage)."""
        return self.vista_3d.capturar(transparente)

    def copiar_imagen_3d(self) -> bool:
        """Copia la vista 3D al portapapeles: como PNG transparente (Word, PowerPoint, Keynote, GIMP)
        y como imagen sobre blanco para los programas que no entienden la transparencia."""
        from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QMimeData
        img = self.imagen_3d(True)
        if img.isNull():
            return False
        datos = QByteArray()
        buf = QBuffer(datos)
        buf.open(QIODevice.OpenModeFlag.WriteOnly)
        img.save(buf, "PNG")
        buf.close()
        fondo = QImage(img.size(), QImage.Format.Format_RGB32)
        fondo.fill(QColor("#ffffff"))
        p = QPainter(fondo)
        p.drawImage(0, 0, img)
        p.end()
        mime = QMimeData()
        mime.setData("image/png", datos)
        mime.setImageData(fondo)
        QApplication.clipboard().setMimeData(mime)
        self._avisar_estado("Vista 3D copiada: pegala en otro programa con Ctrl+V")
        return True

    def guardar_imagen_3d(self, ruta: Optional[str] = None) -> Optional[str]:
        """Guarda la vista 3D como PNG con fondo transparente."""
        img = self.imagen_3d(True)
        if img.isNull():
            QMessageBox.warning(self, "Guardar imagen", "No hay nada en la vista 3D para guardar.")
            return None
        if not ruta:
            ruta, _ = QFileDialog.getSaveFileName(self, "Guardar la vista 3D", f"{self._nombre_case()}.png",
                                                  "Imagen PNG (*.png)")
            if not ruta:
                return None
            if not ruta.lower().endswith(".png"):
                ruta += ".png"
        if not img.save(ruta, "PNG"):
            QMessageBox.critical(self, "Guardar imagen", f"No se pudo guardar la imagen en:\n{ruta}")
            return None
        self._avisar_estado(f"Imagen guardada en {ruta}")
        return ruta

    def exportar_hoja(self, ruta: Optional[str] = None) -> Optional[str]:
        """Una hoja A4 en PDF con la vista 3D (como se ve ahora) y las seis vistas de los lados acotadas."""
        from ...taller.hoja import generar_hoja
        if not self._listo_para_exportar("Hoja del case"):
            return None
        nombre = self._nombre_case()
        if not ruta:
            ruta, _ = QFileDialog.getSaveFileName(self, "Hoja del case", f"Hoja - {nombre}.pdf", "PDF (*.pdf)")
            if not ruta:
                return None
            if not ruta.lower().endswith(".pdf"):
                ruta += ".pdf"
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            generar_hoja(self.resultado, ruta, nombre, self.imagen_3d(True),
                         self.vista_3d.colores_placa or None)
        except Exception as e:
            QApplication.restoreOverrideCursor()
            QMessageBox.critical(self, "Hoja del case", f"No se pudo generar la hoja:\n{e}")
            return None
        QApplication.restoreOverrideCursor()
        if self.isVisible():
            QMessageBox.information(self, "Hoja del case", f"Se guardó la hoja en:\n{ruta}")
        return ruta

    def _avisar_estado(self, texto: str) -> None:
        """Aviso corto junto al botón de la cámara (la ventana no tiene barra de estado)."""
        from PySide6.QtCore import QPoint
        from PySide6.QtWidgets import QToolTip
        self.ultimo_aviso = texto
        b = self.barra_3d.botones.get("foto")
        if b is not None and b.isVisible():
            QToolTip.showText(b.mapToGlobal(QPoint(0, b.height())), texto, b, b.rect(), 3000)

    def exportar_step(self, ruta: Optional[str] = None):
        """Modelo 3D del case armado (.step) para abrir en Fusion, SolidWorks o FreeCAD."""
        from ...taller.step import exportar_step
        if not self._listo_para_exportar("Exportar STEP"):
            return None
        nombre = os.path.splitext(os.path.basename(self.ruta))[0] if self.ruta else "case"
        if not ruta:
            ruta, _ = QFileDialog.getSaveFileName(self, "Exportar el case a STEP", f"{nombre}.step",
                                                  "Modelo 3D STEP (*.step *.stp)")
            if not ruta:
                return None
            if not ruta.lower().endswith((".step", ".stp")):
                ruta += ".step"
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            st = exportar_step(self.resultado, ruta, nombre)
        except Exception as e:
            QApplication.restoreOverrideCursor()
            QMessageBox.critical(self, "Exportar STEP", f"No se pudo exportar el STEP:\n{e}")
            return None
        QApplication.restoreOverrideCursor()
        avisos = ("\n\nAvisos:\n" + "\n".join(f"• {a}" for a in st.avisos)) if st.avisos else ""
        QMessageBox.information(self, "Exportar STEP",
                                f"Se exportó el case armado ({st.piezas} piezas, {st.cuerpos} cuerpos) a:\n{ruta}{avisos}")
        return st
