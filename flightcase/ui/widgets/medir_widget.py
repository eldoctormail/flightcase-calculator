"""«Qué medir…»: confirmar de a uno los herrajes, perfiles y placas con medidas estimadas."""

from __future__ import annotations

from collections import Counter
from typing import Any, Dict, List, Optional

from PySide6.QtWidgets import (
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from ...taller import catalogo as C
from ...taller import por_medir as M


def usos_de_mis_cases(maximo: int = 60) -> List[Counter]:
    """Los herrajes de los cases guardados (los más nuevos primero)."""
    import os

    from ...taller.proyectos import buscar_scad
    from ...taller.tanda import leer_case
    from .proyectos_widget import carpeta_proyectos
    out = []
    rutas = sorted(buscar_scad(carpeta_proyectos()), key=os.path.getmtime, reverse=True)[:maximo]
    for r in rutas:
        try:
            out.append(M.refs_de(leer_case(r, 1).res))
        except Exception:  # noqa: BLE001  (un .scad que no es del taller no cuenta)
            continue
    return out


class MedirDialog(QDialog):
    def __init__(self, parent: Optional[QWidget] = None, res: Any = None, usos: Optional[List[Counter]] = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Qué medir")
        self.resize(820, 520)
        self.cambiado = False
        self.usos = list(usos if usos is not None else usos_de_mis_cases())
        self.actuales = M.refs_de(res) if res is not None else Counter()
        self.items: List[Dict[str, Any]] = []
        self.campos: Dict[str, tuple] = {}
        lay = QVBoxLayout(self)
        self.lbl = QLabel()
        self.lbl.setWordWrap(True)
        lay.addWidget(self.lbl)
        cuerpo = QHBoxLayout()
        lay.addLayout(cuerpo, 1)
        self.lista = QListWidget()
        self.lista.currentRowChanged.connect(self._mostrar)
        cuerpo.addWidget(self.lista, 1)
        der = QVBoxLayout()
        cuerpo.addLayout(der, 1)
        self.titulo = QLabel()
        self.titulo.setWordWrap(True)
        der.addWidget(self.titulo)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        der.addWidget(self.scroll, 1)
        fila = QHBoxLayout()
        self.btn = QPushButton("Está medido: guardar y seguir")
        self.btn.clicked.connect(self.confirmar)
        cerrar = QPushButton("Cerrar")
        cerrar.setAutoDefault(False)
        cerrar.clicked.connect(self.accept)
        fila.addWidget(self.btn)
        fila.addStretch(1)
        fila.addWidget(cerrar)
        der.addLayout(fila)
        self.recargar()

    def recargar(self, fila: int = 0) -> None:
        todos = M.pendientes(self.usos + ([self.actuales] if self.actuales else []))
        # primero lo del case abierto, que es lo que se va a cortar
        self.items = sorted(todos, key=lambda x: not self.actuales.get(x["fila"]["ref"]))
        usados = sum(1 for x in self.items if x["cases"])
        self.lbl.setText(f"{len(self.items)} artículos tienen medidas sin confirmar; {usados} se usan en el case abierto o en tus cases "
                         "guardados y van primero. Medí la pieza real, corregí lo que haga falta y confirmala: queda en tu catálogo."
                         if self.items else "Todo tu catálogo tiene las medidas confirmadas.")
        self.lista.blockSignals(True)
        self.lista.clear()
        for x in self.items:
            f = x["fila"]
            uso = "en el case abierto" if self.actuales.get(f["ref"]) else (
                f"en {x['cases']} case{'s' if x['cases'] > 1 else ''}" if x["cases"] else "sin usar")
            self.lista.addItem(f"{f['ref']} · {f['nombre']} ({uso})")
        self.lista.blockSignals(False)
        self.lista.setCurrentRow(min(fila, len(self.items) - 1))
        self._mostrar(self.lista.currentRow())

    def _mostrar(self, i: int) -> None:
        self.campos = {}
        pag = QWidget()
        form = QFormLayout(pag)
        hay = 0 <= i < len(self.items)
        self.btn.setEnabled(hay)
        self.titulo.setText("")
        if hay:
            f = self.items[i]["fila"]
            nota = f"<br>{f['nota']}" if f.get("nota") else ""
            self.titulo.setText(f"<b>{f['nombre']}</b> ({f['ref']}){nota}")
            for clave, titulo, tipo, ayuda in M.campos(f):
                ed = QLineEdit(C.texto_valor(f["datos"].get(clave)))
                ed.setPlaceholderText("sin dato")
                ed.setToolTip(ayuda)
                form.addRow(titulo, ed)
                if ayuda:
                    q = QLabel(ayuda)
                    q.setObjectName("nota")
                    q.setWordWrap(True)
                    form.addRow(q)
                self.campos[clave] = (ed, titulo, tipo)
        self.scroll.setWidget(pag)

    def confirmar(self) -> bool:
        i = self.lista.currentRow()
        if not 0 <= i < len(self.items):
            return False
        medidas: Dict[str, Any] = {}
        for clave, (ed, titulo, tipo) in self.campos.items():
            try:
                medidas[clave] = C.valor_texto(ed.text(), tipo)
            except ValueError as e:
                QMessageBox.warning(self, "Qué medir", f"{titulo}: {e}")
                ed.setFocus()
                return False
        try:
            M.confirmar(self.items[i]["fila"]["ref"], medidas)
        except OSError as e:
            QMessageBox.critical(self, "Qué medir", f"No se pudo guardar el catálogo:\n{e}")
            return False
        self.cambiado = True
        self.recargar(i)
        return True
