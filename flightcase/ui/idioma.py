"""Los botones y menús que pone Qt (Guardar, Cancelar, Copiar…), en castellano."""

from __future__ import annotations

from PySide6.QtCore import QLibraryInfo, QTranslator

BOTONES = {"OK": "Aceptar", "Save": "Guardar", "Save All": "Guardar todo", "Open": "Abrir", "&Yes": "&Sí",
           "Yes to &All": "Sí a &todo", "&No": "&No", "N&o to All": "N&o a todo", "Abort": "Abortar", "Retry": "Reintentar",
           "Ignore": "Ignorar", "Close": "Cerrar", "Cancel": "Cancelar", "Discard": "No guardar", "Help": "Ayuda",
           "Apply": "Aplicar", "Reset": "Restablecer", "Restore Defaults": "Volver a los valores de fábrica",
           "Don't Save": "No guardar"}


class _Botones(QTranslator):
    """Por encima de la traducción de Qt: «Discard» en «Guardar / Discard / Cancelar» es «No guardar»."""

    def translate(self, contexto, texto, aclaracion=None, n=-1):  # noqa: ARG002 (firma de Qt)
        return BOTONES.get(texto) if contexto == "QPlatformTheme" else None

    def isEmpty(self) -> bool:  # noqa: N802 (nombre de Qt)
        return False


def poner_castellano(app) -> None:
    if getattr(app, "_traductores", None):
        return
    app._traductores = []
    de_qt = QTranslator(app)
    if de_qt.load("qtbase_es", QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)):
        app.installTranslator(de_qt)
        app._traductores.append(de_qt)
    botones = _Botones(app)
    app.installTranslator(botones)
    app._traductores.append(botones)
