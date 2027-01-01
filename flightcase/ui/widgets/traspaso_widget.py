"""Archivo → Pasar todo a otra computadora: guardar los datos y los cases en un archivo, y traerlos de uno."""

from __future__ import annotations

import os
import time
from pathlib import Path
from typing import Dict, List, Optional, Sequence

from PySide6.QtWidgets import QCheckBox, QDialog, QDialogButtonBox, QFileDialog, QLabel, QMessageBox, QVBoxLayout, QWidget

from ...taller import traspaso as T
from ...taller.produccion import Cancelado
from .proyectos_widget import carpeta_proyectos
from .tarea import correr

FILTRO = "Datos de LBD Flightcase Maker (*.zip)"


class DialogoPartes(QDialog):
    """Qué se lleva o qué se trae."""

    def __init__(self, titulo: str, texto: str, partes: Sequence[str], cases: int, boton: str,
                 parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(titulo)
        self.setMinimumWidth(460)
        lay = QVBoxLayout(self)
        lbl = QLabel(texto)
        lbl.setWordWrap(True)
        lay.addWidget(lbl)
        self.casillas: Dict[str, QCheckBox] = {}
        filas = [(p.clave, p.nombre) for p in T.PARTES if p.clave in partes]
        if cases:
            filas.append((T.CASES, f"{cases} case{'s' if cases != 1 else ''} guardado{'s' if cases != 1 else ''}"))
        for clave, nombre in filas:
            c = QCheckBox(nombre)
            c.setChecked(True)
            c.toggled.connect(self._revisar)
            self.casillas[clave] = c
            lay.addWidget(c)
        self.botones = QDialogButtonBox()
        self.btn = self.botones.addButton(boton, QDialogButtonBox.ButtonRole.AcceptRole)
        self.botones.addButton("Cancelar", QDialogButtonBox.ButtonRole.RejectRole)
        self.botones.accepted.connect(self.accept)
        self.botones.rejected.connect(self.reject)
        lay.addWidget(self.botones)

    def _revisar(self) -> None:
        self.btn.setEnabled(bool(self.elegidas()))

    def elegidas(self) -> List[str]:
        return [k for k, c in self.casillas.items() if c.isChecked()]


def exportar(ventana: QWidget, cases: Sequence[str], ruta: str = "", preguntar: bool = True) -> Optional[str]:
    """Guarda los datos y esos cases en un archivo; devuelve su ruta (None si no se hizo)."""
    titulo = "Guardar todo para otra computadora"
    partes = T.disponibles()
    if not partes and not cases:
        QMessageBox.information(ventana, titulo, "Todavía no hay nada guardado para llevar.")
        return None
    elegidas = partes + [T.CASES]
    if preguntar:
        dlg = DialogoPartes(titulo, "Todo va en un solo archivo. En la otra computadora se abre con "
                            "Archivo → Traer todo de otra computadora. El case abierto va como se guardó por última vez.",
                            partes, len(cases), "Guardar…", ventana)
        if not dlg.exec():
            return None
        elegidas = dlg.elegidas()
    if not ruta:
        inicial = Path.home() / f"LBD Flightcase Maker {time.strftime('%Y-%m-%d')}.zip"
        ruta, _ = QFileDialog.getSaveFileName(ventana, titulo, str(inicial), FILTRO)
        if not ruta:
            return None
        if not ruta.lower().endswith(".zip"):
            ruta += ".zip"
    try:
        correr(ventana, titulo, lambda avance: T.exportar(
            ruta, [p for p in elegidas if p != T.CASES], list(cases) if T.CASES in elegidas else [], avance))
    except Cancelado:
        return None
    except (OSError, ValueError) as e:
        QMessageBox.critical(ventana, titulo, f"No se pudo guardar:\n{e}")
        return None
    if preguntar:
        QMessageBox.information(ventana, titulo, f"Quedó en {ruta}\n\nCopialo a la otra computadora y abrilo con "
                                "Archivo → Traer todo de otra computadora.")
    return ruta


def importar(ventana: QWidget, ruta: str = "", preguntar: bool = True) -> Optional[T.Importado]:
    """Trae lo de un archivo guardado con `exportar` (None si no se hizo)."""
    titulo = "Traer todo de otra computadora"
    if not ruta:
        ruta, _ = QFileDialog.getOpenFileName(ventana, titulo, str(Path.home()), FILTRO)
        if not ruta:
            return None
    try:
        c = T.leer(ruta)
        elegidas = c.partes + [T.CASES]
        if preguntar:
            dlg = DialogoPartes(titulo, f"Guardado el {c.fecha}. Lo que elijas reemplaza lo que haya en esta computadora "
                                "(antes se guarda una copia). Los cases se agregan en "
                                f"{carpeta_proyectos()}, sin pisar los que ya están.", c.partes, c.cases, "Traer", ventana)
            if not dlg.exec():
                return None
            elegidas = dlg.elegidas()
        out = correr(ventana, titulo, lambda avance: T.importar(
            ruta, [p for p in elegidas if p != T.CASES],
            carpeta_proyectos() if T.CASES in elegidas and c.cases else None, avance))
    except Cancelado:
        return None
    except (OSError, ValueError) as e:
        QMessageBox.critical(ventana, titulo, f"No se pudo traer:\n{e}")
        return None
    if preguntar:
        nombres = [p.nombre for p in T.PARTES if p.clave in out.partes]
        texto = ("Listo: " + "; ".join(nombres) + ".") if nombres else "Listo."
        if c.cases and T.CASES in elegidas:
            texto += f"\n\nCases nuevos: {len(out.cases)}." + (f" Ya estaban: {out.iguales}." if out.iguales else "")
        if out.respaldo:
            texto += f"\n\nLo que había quedó en {out.respaldo}. Para volver atrás, traé ese archivo de la misma manera."
        QMessageBox.information(ventana, titulo, texto)
    return out
