"""Pasar todo a otra computadora: exportar en una carpeta de datos e importar en otra."""
import json
import zipfile

import pytest

from flightcase.taller import traspaso as T
from flightcase.taller.scad import escribir_proyecto, leer_proyecto

SVG = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><path d="M0 0L10 0L10 10Z"/></svg>'


def escribir(ruta, texto):
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(texto, encoding="utf-8")


@pytest.fixture
def compu(tmp_path, monkeypatch):
    def usar(nombre):
        monkeypatch.setenv("FLIGHTCASE_DATA_DIR", str(tmp_path / nombre))
        return tmp_path / nombre
    return usar


@pytest.fixture
def archivo(tmp_path, compu):
    d = compu("vieja")
    escribir(d / "stock.json", json.dumps({"placas": [], "barras": [], "herrajes": [{"nombre": "Ñandú", "cantidad": 3}]}))
    escribir(d / "vehiculos.json", "[]")
    escribir(d / "contornos" / "mixer.svg", SVG)
    escribir(d / "biblioteca_equipos.json", json.dumps([{"nombre": "Mixer", "forma": str(d / "contornos" / "mixer.svg")}]))
    escribir(d / "modelos_3d" / "asa.step", "ISO")
    escribir(d / "modelos_3d" / "asa.step.malla.npz", "cache")
    escribir(d / "miniaturas" / "x.png", "no va")
    cases = tmp_path / "Mis cases"
    escribir(cases / "logo.svg", SVG)
    escribir(tmp_path / "escritorio" / "logo.svg", SVG + "<!-- otro -->")
    escribir(cases / "Rack.scad", escribir_proyecto({
        "int_ancho": 500, "equipos": [["Mixer", 300, 200, 50, 0, "c", "c", 0, str(d / "contornos" / "mixer.svg")]],
        "herrajes_manuales": [["logo", "frente", 1, 2, 0, 0, 90, 0, "logo.svg", "placa"],
                              ["logo", "der", 1, 2, 0, 0, 90, 0, str(tmp_path / "escritorio" / "logo.svg"), "placa"]]}))
    escribir(tmp_path / "otra" / "Rack.scad", escribir_proyecto({"int_ancho": 700}))
    ruta = tmp_path / "todo.zip"
    c = T.exportar(str(ruta), None, [str(cases / "Rack.scad"), str(tmp_path / "otra" / "Rack.scad")])
    assert c.cases == 2 and c.partes == ["catalogo", "biblioteca", "stock", "camion"]
    return ruta


def test_ida_y_vuelta(archivo, tmp_path, compu):
    d = compu("nueva")
    assert str(tmp_path / "vieja") not in "".join(zipfile.ZipFile(archivo).read(n).decode("utf-8", "replace")
                                                  for n in zipfile.ZipFile(archivo).namelist())
    c = T.leer(str(archivo))
    assert (c.partes, c.cases) == (["catalogo", "biblioteca", "stock", "camion"], 2)
    destino = tmp_path / "Documentos" / "Cases"
    out = T.importar(str(archivo), carpeta_cases=str(destino))
    assert out.respaldo == "" and len(out.cases) == 2
    assert json.loads((d / "stock.json").read_text(encoding="utf-8"))["herrajes"][0]["nombre"] == "Ñandú"
    forma = json.loads((d / "biblioteca_equipos.json").read_text())[0]["forma"]
    assert forma == (d / "contornos" / "mixer.svg").as_posix() and (d / "contornos" / "mixer.svg").is_file()
    assert (d / "modelos_3d" / "asa.step").is_file()
    assert not (d / "modelos_3d" / "asa.step.malla.npz").exists() and not (d / "miniaturas").exists()
    p = leer_proyecto(destino / "Mis cases" / "Rack.scad")
    assert p["int_ancho"] == 500 and p["equipos"][0][8] == forma
    logos = [f[8] for f in p["herrajes_manuales"]]
    assert logos == ["logo.svg", "logo 2.svg"]
    assert "otro" in (destino / "Mis cases" / "logo 2.svg").read_text()
    assert leer_proyecto(destino / "otra" / "Rack.scad")["int_ancho"] == 700


def test_no_pisa_cases_y_deja_volver_atras(archivo, tmp_path, compu):
    d = compu("nueva")
    escribir(d / "stock.json", json.dumps({"placas": [], "barras": [], "herrajes": []}))
    escribir(d / "taller_estilos_propios.json", "[]")
    destino = tmp_path / "Mis cases nuevos" / "Mis cases"
    escribir(destino / "Rack.scad", escribir_proyecto({"int_ancho": 111}))
    escribir(destino / "logo.svg", "<svg/>")
    out = T.importar(str(archivo), carpeta_cases=str(destino))
    assert leer_proyecto(destino / "Rack.scad")["int_ancho"] == 111 and (destino / "logo.svg").read_text() == "<svg/>"
    p = leer_proyecto(destino / "Rack (importado).scad")
    assert p["herrajes_manuales"][0][8] == "logo (importado).svg" and (destino / "logo (importado).svg").is_file()
    assert (d / "taller_estilos_propios.json").is_file()        # lo que el archivo no trae queda como estaba
    otra = T.importar(str(archivo), carpeta_cases=str(destino))
    assert otra.cases == [] and otra.iguales == 2
    T.importar(out.respaldo)
    assert json.loads((d / "stock.json").read_text())["herrajes"] == []


def test_elegir_partes(archivo, compu):
    d = compu("nueva")
    out = T.importar(str(archivo), ["stock"])
    assert out.partes == ["stock"] and [p.name for p in d.iterdir()] == ["stock.json"]


def _zip(ruta, **archivos):
    with zipfile.ZipFile(ruta, "w") as z:
        for n, t in archivos.items():
            z.writestr(n, t)


def test_archivos_que_no_sirven(tmp_path, compu):
    d = compu("nueva")
    escribir(tmp_path / "x.zip", "no soy un zip")
    with pytest.raises(ValueError, match="dañado"):
        T.leer(str(tmp_path / "x.zip"))
    _zip(tmp_path / "y.zip", **{"datos/stock.json": "{}"})
    with pytest.raises(ValueError, match="No es un archivo"):
        T.leer(str(tmp_path / "y.zip"))
    _zip(tmp_path / "z.zip", **{T.INDICE: '{"formato": 99}'})
    with pytest.raises(ValueError, match="más nueva"):
        T.leer(str(tmp_path / "z.zip"))
    # una lista dañada: no se toca nada, tampoco las que estaban bien
    escribir(d / "stock.json", '{"placas": [1]}')
    _zip(tmp_path / "w.zip", **{T.INDICE: '{"formato": 1}', "datos/stock.json": "{}", "datos/vehiculos.json": "[roto"})
    with pytest.raises(ValueError, match="no se importó nada"):
        T.importar(str(tmp_path / "w.zip"))
    assert (d / "stock.json").read_text() == '{"placas": [1]}'


def test_no_escribe_fuera_de_su_lugar(tmp_path, compu):
    d = compu("nueva")
    malos = ["../fuera.scad", "cases/../../fuera.scad", "/tmp/fuera.scad", "datos/modelos_3d/../../x.step", "datos/modelos_3d/a.npz",
             "datos/otro.json", "cases/a/b.py", "cases/a/.oculto.scad", "cases\\a\\b.scad", "C:/cases/a.scad"]
    assert [T._permitidos(n) for n in malos] == [None] * len(malos)
    _zip(tmp_path / "m.zip", **{T.INDICE: '{"formato": 1}'}, **{n: "x" for n in malos})
    out = T.importar(str(tmp_path / "m.zip"), carpeta_cases=str(tmp_path / "cases"))
    assert out.cases == [] and not (tmp_path / "fuera.scad").exists() and not d.exists()


def test_rutas_de_windows():
    texto = 'a = "C:\\\\Datos\\\\x.svg"; // "nota"\nb = "ñ \\"q\\"";\n'
    visto = []
    assert T._en_scad(texto, lambda t: visto.append(t) or t) == texto
    assert visto == ["C:\\Datos\\x.svg", "nota", 'ñ "q"']


def test_desde_el_menu(archivo, tmp_path, compu, monkeypatch):
    from flightcase.ui.app import FlightCaseMainWindow
    from flightcase.ui.widgets import traspaso_widget as W
    compu("nueva")
    monkeypatch.setattr(W, "carpeta_proyectos", lambda: str(tmp_path / "destino"))
    v = FlightCaseMainWindow()
    out = v.traer_todo(str(archivo), preguntar=False)
    assert len(out.cases) == 2
    monkeypatch.setattr("flightcase.ui.widgets.proyectos_widget.carpeta_proyectos", lambda: str(tmp_path / "destino"))
    monkeypatch.setattr(v, "_get_recent_files", lambda: [])
    ruta = v.pasar_todo(str(tmp_path / "de_vuelta.zip"), preguntar=False)
    assert T.leer(ruta).cases == 2
    dlg = W.DialogoPartes("t", "x", ["stock"], 1, "Traer", v)
    assert dlg.elegidas() == ["stock", "cases"] and dlg.casillas["cases"].text() == "1 case guardado"
    for c in dlg.casillas.values():
        c.setChecked(False)
    assert not dlg.btn.isEnabled()
