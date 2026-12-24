"""Bugs encontrados en la revisión del 24/12/2026: que no vuelvan."""

import hashlib
import io
import json
import os

import pytest

from flightcase import actualizaciones as act
from flightcase import archivos
from flightcase.taller import biblioteca, catalogo, configuraciones, control, estilos, formulas
from flightcase.taller import modelo as M
from flightcase.taller import produccion as PR
from flightcase.taller.planos import generar as G
from flightcase.taller.scad import literal

D = M.parametros_por_defecto()


def _estilo(e):
    return M.calcular(estilos.aplicar(dict(D), e, D, con_medidas=True))


@pytest.fixture
def datos(tmp_path, monkeypatch):
    monkeypatch.setenv("FLIGHTCASE_DATA_DIR", str(tmp_path / "datos"))
    catalogo._cache["firma"] = None
    yield tmp_path / "datos"
    catalogo._cache["firma"] = None


# ------------------------------------------------------------ calados y agujeros
@pytest.mark.parametrize("e", estilos.estilos_incluidos(), ids=lambda e: e.id)
def test_ningun_tipo_de_case_tiene_calados_fuera_de_la_placa(e):
    res = _estilo(e)
    assert control.calados_fuera(res) == []
    assert not [a for a in res.avisos if a.startswith("NO CORTAR")]


@pytest.mark.parametrize("prof, n", [(700, 2), (260, 1)])
def test_dos_manijas_se_juntan_o_queda_una(prof, n):
    base = dict(orientacion="frontal", tapas=2, manijas_n=2, int_alto_cuerpo=prof)
    res = M.calcular(base)
    man = [c for c in res.calados if c.tipo == "manija" and c.panel == "cuerpo_izq"]
    assert len(man) == n and control.calados_fuera(res) == []
    lista = next(h for h in res.herrajes if "anija" in h.nombre)
    assert lista.cantidad == 2 * n
    assert any("manijas por lado no entran" in a for a in res.avisos) == (n == 1)


def test_pared_baja_gira_la_manija():
    def manijas(alto):
        res = M.calcular({"orientacion": "horizontal", "int_alto_cuerpo": alto})
        assert control.calados_fuera(res) == []
        return [(c.ancho, c.alto) for c in res.calados if c.tipo == "manija"], res.avisos
    assert manijas(400)[0] == [(100, 170)] * 2
    girada, avisos = manijas(160)
    assert girada == [(170, 100)] * 2 and any("girada" in a for a in avisos)


def test_manija_que_se_sale_se_corre():
    res = M.calcular({"int_alto_cuerpo": 120})
    assert [c for c in res.calados if c.tipo == "manija"] and control.calados_fuera(res) == []
    assert any("se corrió" in a for a in res.avisos)


def test_manija_puesta_afuera_avisa():
    res = M.calcular({"manijas_n": 2, "manija_sep": 3000})
    fuera = control.calados_fuera(res)
    assert {f.panel for f in fuera} == {"cuerpo_izq", "cuerpo_der"}
    assert any(a.startswith("NO CORTAR") for a in res.avisos)


def test_cierres_encimados_avisa():
    assert any("encimados" in a for a in M.calcular({"int_ancho": 180, "cierres_frente_n": 2}).avisos)
    assert not any("encimados" in a for a in M.calcular({}).avisos)


def _agrupadas(params):
    d = PR.datos(M.calcular(params))
    return d, G.agrupar_piezas(d)


@pytest.mark.parametrize("params", [
    {},
    {"bisagras": 1, "ref_bisagra": "", "cierres_frente_n": -1},
    {"piezas": [["esq:000", "no"]]},
])
def test_las_piezas_agrupadas_llevan_los_mismos_agujeros(params):
    d, piezas = _agrupadas(params)
    assert sum(p["cant"] for p in piezas) == len(d["paneles"])
    for p in piezas:
        cuentas = {len(d["perforaciones"][i]) for i in p["ids"]}
        assert len(cuentas) == 1, p["nombre"]


def test_piezas_con_otros_agujeros_no_se_agrupan():
    d, antes = _agrupadas({})
    par = next(p for p in antes if p["cant"] > 1)
    otro = par["ids"][1]
    d["perforaciones"][otro] = d["perforaciones"][otro][:-1]
    despues = G.agrupar_piezas(d)
    assert len(despues) == len(antes) + 1
    assert next(p for p in despues if otro in p["ids"])["cant"] == 1


# ------------------------------------------------------------ exportación
def test_reexportar_aparta_los_dxf_viejos(tmp_path):
    c = str(tmp_path / "salida")
    PR.exportar(M.calcular({}), c, pdf=False, step=False)
    ajeno = tmp_path / "salida" / "dxf" / "mi_dibujo.dxf"
    ajeno.write_text("x")
    paq = PR.exportar(M.calcular({"orientacion": "frontal", "tapas": 2}), c, pdf=False, step=False)
    en_dxf = {f for f in os.listdir(os.path.join(c, "dxf")) if f.endswith(".dxf")}
    assert en_dxf == {os.path.basename(a) for a in paq.archivos if os.path.dirname(a).endswith("dxf")} | {"mi_dibujo.dxf"}
    assert os.listdir(os.path.join(c, "anteriores", "dxf"))
    assert any("exportación anterior" in a for a in paq.avisos)


def test_barra_vertical_y_comillas_en_los_nombres():
    d = PR.datos(M.calcular({"placa_material": 'Placa A|B 1/2"', "piezas_extra": [["Tapa|chica", 100, 90, 9, 2, 'MDF 1"']]}))
    assert d["info"]["material"] == 'Placa A|B 1/2"'
    assert (d["extras"][0]["nombre"], d["extras"][0]["material"]) == ("Tapa|chica", 'MDF 1"')


def test_lineas_de_openscad_siguen_entrando():
    d = G.parsear_datos(['ECHO: "@@PANEL|piso|Piso|cuerpo|600|400"', 'ECHO: "@@AVISO|ojo"'])
    assert d["paneles"]["piso"]["h"] == 400 and d["avisos"] == ["ojo"]


def test_espuma_con_capas_propias_y_cantidad(tmp_path):
    res = M.calcular({"equipos": [["Mixer", 200, 150, 60, 3]], "espumas": [[60]], "cantidad_cases": 3,
                      "dxf_capas": [["0", "CORTE", ""]]})
    PR.exportar(res, str(tmp_path), pdf=False, step=False)
    dxf = next((tmp_path / "dxf" / "espuma").glob("*.dxf")).read_text()
    assert "CORTE" in dxf
    filas = (tmp_path / "espuma.csv").read_text(encoding="utf-8-sig").splitlines()
    assert filas[0].endswith("Total (x3)") and filas[1].endswith(";3")


def test_barra_justa_avisa():
    res = M.calcular({"int_ancho": 1500, "barra_largo": 1530})
    assert any("entra justo" in a for a in res.avisos)


def test_base_suelta_angosta_no_falla():
    res = M.calcular({"base_suelta": True, "ruedas": 4, "int_prof": 120})
    PR.datos(res)
    assert all(p.largo > 0 for p in res.perfiles)


# ------------------------------------------------------------ archivos propios
def test_archivo_danado_se_recupera_de_la_copia(datos):
    estilos.guardar_propio("Uno", {**D, "tapas": 2}, D)
    estilos.guardar_propio("Dos", {**D, "tapas": 2}, D)
    ruta = datos / estilos.ARCHIVO_PROPIOS
    ruta.write_text("{roto", encoding="utf-8")
    estilos.guardar_propio("Tres", {**D, "tapas": 2}, D)
    assert {e.nombre for e in estilos.estilos_propios()} == {"Uno", "Tres"}       # la copia es de antes de «Dos»
    danado = next(datos.glob("*.danado-*"))
    assert danado.read_text(encoding="utf-8") == "{roto"


@pytest.mark.parametrize("mod, vacio", [(catalogo, ([], [])), (biblioteca, []), (configuraciones, [])])
def test_archivo_danado_sin_copia_queda_apartado(datos, mod, vacio):
    datos.mkdir(parents=True)
    ruta = datos / mod.ARCHIVO
    ruta.write_text("[1, 2", encoding="utf-8")
    leer = {catalogo: catalogo.cargar_propio, biblioteca: biblioteca.cargar, configuraciones: configuraciones.todas}[mod]
    assert leer() == vacio
    assert next(datos.glob("*.danado-*")).read_text(encoding="utf-8") == "[1, 2"


def test_no_se_pisa_un_archivo_que_no_se_puede_leer(tmp_path, monkeypatch):
    ruta = tmp_path / "x.json"
    archivos.escribir_json(ruta, [1])

    def falla(*_):
        raise PermissionError("ocupado")
    monkeypatch.setattr(archivos, "_cargar", falla)
    with pytest.raises(OSError):
        archivos.escribir_json(ruta, [2])
    assert json.loads(ruta.read_text(encoding="utf-8")) == [1]


def test_nombres_parecidos_no_se_pisan(datos):
    a = estilos.guardar_propio("Rack 1", {**D, "tapas": 2}, D)
    b = estilos.guardar_propio("rack-1", {**D, "tapas": 2}, D)
    assert a.id != b.id and len(estilos.estilos_propios()) == 2
    assert estilos.guardar_propio("RACK 1", dict(D), D).id == a.id and len(estilos.estilos_propios()) == 2
    s = next(iter(configuraciones.secciones()))
    assert configuraciones.guardar("Rack 1", s, D).id != configuraciones.guardar("rack-1", s, D).id


# ------------------------------------------------------------ datos cargados a mano
@pytest.mark.parametrize("texto, vale", [
    ("min(600,800)", 600), ("max(600,800,900)", 900), ("round(612.4,0)", 612), ("2,5 * 2", 5),
    ("max(2,5, 1)", 2.5), ("ceil(2,5)", 3), ("max(min(600,800), 10)", 600), ("round(612,4)", 612)])
def test_comas_en_formulas(texto, vale):
    P = {**D, "formulas": [["x", texto]]}
    R = formulas.aplicar(P, D)
    assert R.avisos == [] and R.variables["x"] == vale


@pytest.mark.parametrize("texto", ["9^9^9", "10.0**400", "10**400", "bandejas > 3", "(-8)**0.5 > 1", "-bandejas",
                                   "min(int_ancho,2,5)", "2**-(9**9**9)"])
def test_formulas_malas_avisan_sin_cortar(texto):
    res = M.calcular({"formulas": [["x", texto]]})
    assert any("No se aplica" in a for a in res.avisos) and res.paneles


@pytest.mark.parametrize("texto, tipo, vale", [
    ("2.440 x 1.220", "par", [2440, 1220]), ("1.525 x 3.050", "par", [1525, 3050]), ("2.440", "num", 2440),
    ("3.175", "num", 3.175), ("9,6", "num", 9.6), ("1.250,5", "num", 1250.5), ("0.120", "num", 0.12),
    ("100 x 85", "par", [100, 85])])
def test_medidas_de_la_planilla(texto, tipo, vale):
    assert catalogo.valor_texto(texto, tipo) == vale


def test_par_en_una_medida_simple_es_error():
    with pytest.raises(ValueError):
        catalogo.valor_texto("30 x 30", "num")


@pytest.mark.parametrize("params, dice", [
    ({"piezas_extra": [["A", 1, 2, 9], ["Tapa", 100]]}, "Piezas extra, fila 2: falta alto, espesor"),
    ({"bandejas": [[100, 100]]}, "Bandejas, fila 1: falta altura"),
    ({"bandejas": [[100, "x", 50]]}, "Bandejas, fila 1: fondo")])
def test_fila_incompleta_dice_cual(params, dice):
    with pytest.raises(ValueError, match=dice):
        M.calcular(params)


def test_peso_del_forro():
    def partes(mat):
        return M.calcular({"forro": [["todo", mat, 10]]}).valores["peso"].partes
    sin = M.calcular({}).valores["peso"].partes
    espuma = partes("espuma")
    assert 0.1 < espuma["Espuma"] < 1.0
    assert espuma["Placas"] < sin["Placas"] * 1.15          # sólo lo que crece el case
    assert partes("alfombra")["Espuma"] > espuma["Espuma"]


def test_literal_no_pierde_cifras():
    assert literal(1234.567) == "1234.567" and literal(2.5) == "2.5" and literal(0.0000001) == "1e-07"


# ------------------------------------------------------------ actualización
@pytest.mark.parametrize("bien", [True, False])
def test_huella_del_instalador(tmp_path, monkeypatch, bien):
    datos_ = b"instalador"
    digest = "sha256:" + hashlib.sha256(datos_ if bien else b"otro").hexdigest()
    n = act.novedad_desde_release({"tag_name": "v9", "assets": [dict(
        name="App-Windows-Instalador.exe", browser_download_url="http://x", size=len(datos_), digest=digest)]}, "win32")

    class Resp(io.BytesIO):
        headers = {}
    monkeypatch.setattr(act, "_abrir", lambda *_: Resp(datos_))
    if bien:
        assert act.descargar(n, tmp_path).read_bytes() == datos_
    else:
        with pytest.raises(act.ErrorActualizacion, match="no coincide"):
            act.descargar(n, tmp_path)
        assert list(tmp_path.iterdir()) == []


# ------------------------------------------------------------ ventana
@pytest.fixture
def ventana(datos, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QApplication, QMessageBox

    from flightcase.ui.app import FlightCaseMainWindow
    app = QApplication.instance() or QApplication([])
    preguntas = []

    def responder(*a, **_k):
        preguntas.append(a[2])
        return QMessageBox.Cancel
    for f in ("question", "warning", "information", "critical"):
        monkeypatch.setattr(QMessageBox, f, responder)
    v = FlightCaseMainWindow(restore_settings=False, load_last_project=False)
    v.preguntas = preguntas
    yield v
    v._ya_confirmado = True
    v.close()
    app.processEvents()


def _cambiar(w, valor):
    w.editores["int_ancho"].poner(valor)
    w.recalcular()


def test_no_se_pierden_cambios_sin_preguntar(ventana, tmp_path):
    w, ruta = ventana.taller_widget, str(tmp_path / "a.scad")
    w.set_params({"int_ancho": 600})
    w.guardar(ruta)
    _cambiar(w, 700)
    w.guardar(ruta)
    _cambiar(w, 888)
    ventana.abrir(ruta)
    assert w.params["int_ancho"] == 888 and len(ventana.preguntas) == 1
    assert w.asistente() is False and len(ventana.preguntas) == 2

    from flightcase.ui.widgets import versiones_widget as VW
    VW_exec = VW.VersionesDialog.exec
    try:
        VW.VersionesDialog.exec = lambda self: self.restaurar_elegida()
        ventana.versiones()
    finally:
        VW.VersionesDialog.exec = VW_exec
    assert w.params["int_ancho"] == 888 and len(ventana.preguntas) == 3


def test_no_exporta_ni_guarda_callado_con_un_dato_mal(ventana, tmp_path, monkeypatch):
    w = ventana.taller_widget
    w.set_params({"int_ancho": 600})
    ed = w.editores["int_ancho"]

    def malo():
        raise ValueError("mal")
    monkeypatch.setattr(ed, "valor", malo)
    salida = tmp_path / "salida"
    assert w.exportar(str(salida)) is None and not salida.exists()
    assert w.exportar_step(str(tmp_path / "c.step")) is None
    assert w.exportar_planos(str(tmp_path / "p.pdf")) is None
    assert w.exportar_hoja(str(tmp_path / "h.pdf")) is None
    assert w.guardar(str(tmp_path / "b.scad")) is False
    assert w.vista_placas.guardar(str(tmp_path / "pl")) == []
    assert len(ventana.preguntas) == 6 and not list(tmp_path.glob("*.*"))


def test_placas_aparta_las_de_antes(ventana, tmp_path):
    vieja = tmp_path / "placas" / "placa_09_vieja.dxf"
    vieja.parent.mkdir()
    vieja.write_text("x")
    assert ventana.taller_widget.vista_placas.guardar(str(tmp_path))
    assert not vieja.exists() and (tmp_path / "anteriores" / "placas" / vieja.name).exists()


def test_exportar_pregunta_si_un_calado_queda_afuera(ventana, tmp_path):
    w = ventana.taller_widget
    w.set_params({"manijas_n": 2, "manija_sep": 3000})
    assert w.exportar(str(tmp_path / "s")) is None
    assert "se salen de la placa" in ventana.preguntas[-1]


def test_deshacer_con_formulas(ventana):
    w = ventana.taller_widget
    w.set_params({"int_ancho": 600, "formulas": [["int_prof", "int_ancho / 2"]]})
    _cambiar(w, 800)
    assert w.params["int_prof"] == 400 and len(w._deshacer) == 1
    w.recalcular()
    assert len(w._deshacer) == 1
    w.deshacer()
    w.recalcular()
    assert (w.params["int_ancho"], w.params["int_prof"]) == (600, 300)
    assert len(w._rehacer) == 1 and not w._deshacer
    w.rehacer()
    assert w.params["int_prof"] == 400


def test_doble_clic_no_muestra_la_pantalla_de_inicio(ventana, tmp_path, monkeypatch):
    w, ruta = ventana.taller_widget, str(tmp_path / "a.scad")
    w.guardar(ruta)
    vistas = []
    monkeypatch.setattr(ventana, "pantalla_inicio", lambda **k: vistas.append(k))
    monkeypatch.setattr(ventana, "ofrecer_recuperacion", lambda: False)
    ventana.al_abrir()
    ventana.abrir_del_sistema(ruta)
    ventana.al_abrir()
    assert len(vistas) == 1
