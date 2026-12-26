"""Exportar por partes, con avance y cancelación, y las etiquetas de las piezas."""

import os

import pytest

from flightcase.taller import produccion as PR
from flightcase.taller.modelo import calcular
from flightcase.taller.planos import etiquetas as ET
from flightcase.taller.planos import generar as gen


def test_solo_dxf_y_etiquetas(tmp_path):
    pasos = []
    paq = PR.exportar(calcular({}), str(tmp_path), planos=False, instructivo=False, step=False, avance=pasos.append)
    nombres = {os.path.basename(a) for a in paq.archivos}
    assert "etiquetas.pdf" in nombres and "lista_cortes.csv" in nombres
    assert not nombres & {"planos.pdf", "instructivo_montaje.pdf", "case_3d.step", "render.png"}
    assert pasos[0].startswith("DXF")


def test_planos_sin_instructivo_llevan_la_vista_explotada(tmp_path, monkeypatch):
    visto = {}
    monkeypatch.setattr(gen, "generar_pdf", lambda ruta, d, pz, pl, b, png, api, explotado, v: visto.update(e=explotado))
    monkeypatch.setattr("flightcase.taller.render.renderizar", lambda *a, **k: True)
    PR.exportar(calcular({}), str(tmp_path), instructivo=False, step=False, etiquetas=False)
    assert visto["e"].endswith("explotado.png")


def test_cancelar_no_mezcla_con_lo_anterior(tmp_path):
    (tmp_path / "dxf").mkdir()
    (tmp_path / "dxf" / "09_viejo_x1.dxf").write_text("x")
    (tmp_path / "planos.pdf").write_text("viejo")

    def avance(texto):
        if texto.startswith("Láminas"):
            raise PR.Cancelado()
    with pytest.raises(PR.Cancelado):
        PR.exportar(calcular({}), str(tmp_path), step=False, avance=avance)
    assert (tmp_path / "anteriores" / "planos.pdf").read_text() == "viejo"
    assert (tmp_path / "anteriores" / "dxf" / "09_viejo_x1.dxf").exists()
    assert list((tmp_path / "dxf").glob("*.dxf")) and not (tmp_path / "planos.pdf").exists()


def test_cancelar_antes_de_empezar_no_toca_nada(tmp_path):
    (tmp_path / "planos.pdf").write_text("viejo")

    def avance(_t):
        raise PR.Cancelado()
    with pytest.raises(PR.Cancelado):
        PR.exportar(calcular({}), str(tmp_path), avance=avance)
    assert (tmp_path / "planos.pdf").exists() and not (tmp_path / "anteriores").exists()


@pytest.mark.parametrize("params", [{}, {"tapas": 2, "orientacion": "horizontal", "ruedas": 4}, {"forma": "inclinado"},
                                    {"cantidad_cases": 2}])
def test_una_etiqueta_por_pieza(tmp_path, params):
    d = PR.datos(calcular(params))
    piezas = gen.agrupar_piezas(d)
    n = gen.cantidad_cases(d)
    ets = ET.armar_etiquetas(d, piezas, "prueba $x_1$", n)
    assert len(ets) == n * sum(p["cant"] for p in piezas)
    assert ET.generar_etiquetas(str(tmp_path / "e.pdf"), ets) == -(-len(ets) // 10)


def test_canto_del_cierre():
    d = PR.datos(calcular({}))
    assert ET.cantos_de_cierre(d, "cuerpo_frente") == ["arriba"]
    assert ET.cantos_de_cierre(d, "cuerpo_izq") == ["arriba"]       # sin cierres: como el frente
    assert ET.cantos_de_cierre(d, "tapa_der") == ["abajo"]
    assert ET.cantos_de_cierre(d, "piso") == []
    d = PR.datos(calcular({"tapas": 2, "orientacion": "horizontal"}))
    assert ET.cantos_de_cierre(d, "cuerpo_izq") == ["arriba", "abajo"]


def test_correr_en_otro_hilo(monkeypatch):
    from PySide6.QtCore import QThread, QTimer
    from PySide6.QtWidgets import QApplication, QWidget

    from flightcase.ui.widgets.tarea import DialogoTarea, correr
    w = QWidget()
    w.show()
    principal = QThread.currentThread()
    assert correr(w, "x", lambda av: (av("uno"), QThread.currentThread() is not principal)[1])
    with pytest.raises(ValueError):
        correr(w, "x", lambda av: int("no"))

    def largo(av):
        for _ in range(500):
            av("paso")
            QThread.msleep(10)

    def cancelar():
        next(d for d in QApplication.topLevelWidgets() if isinstance(d, DialogoTarea) and d.isVisible()).reject()
    QTimer.singleShot(50, cancelar)
    with pytest.raises(PR.Cancelado):
        correr(w, "x", largo)
    w.close()


def test_dialogo_recuerda_lo_elegido():
    from flightcase.ui.widgets.exportar_widget import DialogoExportar, _settings
    try:
        d = DialogoExportar()
        d.casillas["instructivo"].setChecked(False)
        d.accept()
        e = DialogoExportar().elegido()
        assert e["instructivo"] is False and e["planos"] is True
    finally:
        _settings().remove("exportar")
