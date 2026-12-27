"""Lo que hace a la app fácil de usar: la rueda, los datos que se muestran, el buscador, el estilo guardado."""

import pytest
from PySide6.QtCore import QPoint, QPointF
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMessageBox

from flightcase.taller import campos
from flightcase.taller.modelo import catalogo_actual
from flightcase.taller.scad import leer_proyecto


@pytest.fixture
def ventana(monkeypatch, tmp_path):
    from flightcase.ui import app as A
    from flightcase.ui.widgets import taller_widget as T
    from PySide6.QtCore import QSettings
    ini = str(tmp_path / "ajustes.ini")
    ajustes = lambda: QSettings(ini, QSettings.Format.IniFormat)  # noqa: E731
    for m in (A, T, A.letra):
        monkeypatch.setattr(m, "_settings", ajustes)
    w = A.FlightCaseMainWindow(restore_settings=False, load_last_project=False)
    yield w
    w.taller_widget._foto_guardada = w.taller_widget._foto()
    w._ya_confirmado = True
    w.close()


def _visible(t, nombre):
    form, renglones = t._filas_datos[nombre]
    return form.isRowVisible(renglones[0])


def test_la_rueda_del_mouse_no_cambia_valores(ventana):
    t = ventana.taller_widget
    t.editores["ruedas"].poner(4)
    t.recalcular()
    ventana.show()
    t.mostrar_grupo("ruedas")
    QApplication.processEvents()
    antes = {n: ed.valor() for n, ed in t.editores.items()}
    barra = t.toolbox.currentWidget().verticalScrollBar()
    for w in (t.editores["rueda_diametro"].widget, t.editores["ref_rueda"].widget, t.editores["ruedas"].widget):
        w.setFocus()
        barra.setValue(0)
        QTest.wheelEvent(ventana.windowHandle(), QPointF(w.mapTo(ventana, QPoint(5, 5))), QPoint(0, -120))
        QApplication.processEvents()
        assert barra.value() > 0            # se movió la página
    assert {n: ed.valor() for n, ed in t.editores.items()} == antes


def test_solo_se_ven_los_datos_que_el_case_usa(ventana):
    t = ventana.taller_widget
    t.editores["ruedas"].poner(0)
    t.recalcular()
    assert not _visible(t, "rueda_diametro") and _visible(t, "ruedas")
    assert "Ver los" in t.botones_ver_todo["ruedas"].text()
    t.ver_todo(True)
    assert _visible(t, "rueda_diametro")
    t.ver_todo(False)
    assert not _visible(t, "rueda_diametro")
    t.ir_al_dato("rueda_diametro")          # el buscador o un aviso lo muestran igual
    assert _visible(t, "rueda_diametro") and t.grupo_actual() == "ruedas"


def test_la_medida_del_articulo_reemplaza_al_campo(ventana):
    t = ventana.taller_widget
    assert "placa_esp" not in campos.segun_catalogo(dict(t.params, ref_placa="no-existe"), catalogo_actual())   # una referencia que no existe no fija nada
    ed = t.editores["ref_esquinero"]
    mano = t.editores["esq_pata"].valor()
    ed.widget.setCurrentIndex(1)
    t.recalcular()
    pata = t.editores["esq_pata"]
    assert pata.widget.isHidden() and "según catálogo" in pata.lbl_catalogo.text()
    assert t.params["esq_pata"] == mano                 # lo escrito a mano no se pierde
    ed.poner("")
    t.recalcular()
    assert not pata.widget.isHidden() and pata.valor() == mano


def test_valores_con_nombre_unidades_y_limites(ventana):
    t = ventana.taller_widget
    ed = t.editores["int_alto_tapa2"]
    ed.poner(-1)
    assert ed.widget.text() == "igual que la primera" and ed.valor() == -1
    rueda = t.editores["rueda_diametro"].widget
    assert rueda.text().endswith(" mm")
    rueda.lineEdit().setText("82,5 mm")
    rueda.interpretText()
    assert rueda.value() == 82.5                        # coma decimal
    rueda.lineEdit().setText("5000")
    rueda.interpretText()
    assert rueda.value() == campos.LIMITES["rueda_diametro"][1]
    t.editores["rueda_diametro"].poner(900)             # lo que trae un archivo no se recorta
    assert t.editores["rueda_diametro"].valor() == 900
    t.editores["orientacion"].poner("verticla")
    assert t.editores["orientacion"].valor() == "verticla" and "no existe" in t.editores["orientacion"].widget.currentText()
    t.editores["orientacion"].poner("frontal")
    assert t.editores["orientacion"].widget.count() == 3


def test_listas_sin_corchetes(ventana):
    t = ventana.taller_widget
    placa = t.editores["rueda_placa"]
    placa.poner([100, 85])
    placa.widget.campos[1].setValue(90)
    assert placa.valor() == [100, 90]
    base = t.editores["base_ruedas"]
    base.poner([530, 750])
    assert base.valor() == [530, 750]                   # sin tocarla, queda como estaba en el archivo
    base.widget.campos[2].setValue(15)
    assert base.valor() == [530, 750, 15]
    base.widget.chk.setChecked(False)
    assert base.valor() == []


def test_buscador_lleva_al_dato(ventana):
    t = ventana.taller_widget
    QTest.keyClicks(t.buscador, "freno")
    assert "rueda_frenos" in t.buscador.resultados
    t.buscador.elegido.emit("rueda_frenos")
    assert t.grupo_actual() == "ruedas"
    t.buscador.clear()
    QTest.keyClicks(t.buscador, "ancho")
    assert t.buscador.resultados[0] == "int_ancho"
    ventana.show()
    QTest.keyClicks(t.buscador, " int")
    ventana.hide()
    assert QApplication.activePopupWidget() is None       # con una lista abierta no se autoguarda


def test_el_estilo_se_guarda_con_el_case(ventana, tmp_path):
    t = ventana.taller_widget
    t.aplicar_estilo("baul_bisagras")
    ruta = tmp_path / "a.scad"
    assert t.guardar(str(ruta))
    assert leer_proyecto(ruta)["estilo_app"] == "baul_bisagras"
    t.nuevo(preguntar=False)
    assert t.cmb_estilo.currentData() == ""
    assert t.abrir(str(ruta), preguntar=False)
    assert t.cmb_estilo.currentData() == "baul_bisagras" and not t.hay_cambios()
    t.aplicar_estilo("clamshell")
    t.deshacer()
    assert t.cmb_estilo.currentData() == "baul_bisagras"


def test_una_medida_imposible_avisa_y_pregunta_antes_de_exportar(ventana, monkeypatch):
    t = ventana.taller_widget
    t.editores["ruedas"].poner(0)
    t.editores["manijas"].poner(False)
    t.editores["int_ancho"].poner(60)
    t.recalcular()
    assert "NO CORTAR" in t.lbl_avisos.text()
    textos = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *a, **k: textos.append(a[2]) or QMessageBox.Cancel)
    assert not t._listo_para_exportar("Paquete", para_cortar=True) and textos


def test_el_panel_no_se_corta_y_los_avisos_usan_los_nombres(ventana):
    t = ventana.taller_widget
    t.aplicar_estilo("rack_audio", con_medidas=True)       # dos tapas y parado: los nombres más largos
    for pagina in range(t.toolbox.count()):
        assert t.toolbox.widget(pagina).widget().minimumSizeHint().width() <= t.panel_izq.minimumWidth()
    assert len(t.lbl_estilo.text()) <= t.LARGO_DESCRIPCION
    ventana.resize(1100, 640)
    QApplication.processEvents()
    assert t.lbl_estilo.height() >= t.lbl_estilo.heightForWidth(t.lbl_estilo.width())       # entera, sin cortar
    assert t._con_nombres("activá rack_traseros") == "activá «Rieles traseros»"


def test_botones_de_qt_en_castellano():
    from flightcase.ui import idioma
    app = QApplication.instance()
    idioma.poner_castellano(app)
    try:
        m = QMessageBox(QMessageBox.Icon.Question, "t", "x",
                        QMessageBox.StandardButton.Save | QMessageBox.StandardButton.Discard | QMessageBox.StandardButton.Cancel)
        assert {b.text().replace("&", "") for b in m.buttons()} == {"Guardar", "No guardar", "Cancelar"}
    finally:
        for tr in app._traductores:
            app.removeTranslator(tr)
        app._traductores = []


def test_menu_taller_y_tamano_de_letra(ventana):
    textos = " ".join(a.text().replace("&", "") for a in ventana.taller_menu.actions())
    for x in ("Tanda", "camión", "Stock", "Catálogo", "medir", "Biblioteca", "foto"):
        assert x in textos
    app = QApplication.instance()
    antes = app.styleSheet()
    try:
        ventana.poner_letra("muy_grande")
        assert "font-size: 18px" in app.styleSheet() and ventana.acciones_letra["muy_grande"].isChecked()
    finally:
        ventana.poner_letra("normal")
        app.setStyleSheet(antes)
