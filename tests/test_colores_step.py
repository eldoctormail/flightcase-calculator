"""Colores de los modelos STEP: lectura, copia guardada, vista 3D y STEP del case."""

import re
from pathlib import Path

import numpy as np
import pytest

from flightcase.taller import catalogo as C
from flightcase.taller import modelos3d, step_leer

CAJA = Path(__file__).parent / "datos_step" / "caja_agujero_filete.step"
ROJO, AZUL = 0xff0000, 0x0000ff


@pytest.fixture(autouse=True)
def carpeta(tmp_path, monkeypatch):
    monkeypatch.setenv("FLIGHTCASE_DATA_DIR", str(tmp_path / "datos"))
    modelos3d._memoria.clear()


def _pintar(tmp_path, solido=True, cara=True, tipo_cara="STYLED_ITEM"):
    """La caja de prueba, con el sólido rojo y la primera cara plana azul."""
    texto = CAJA.read_text()
    ms = step_leer.leer(str(CAJA))
    sid = next(i for i, e in ms.e.items() if e.tipo == "MANIFOLD_SOLID_BREP")
    plana = next(int(c) for c in ms._caras_de(ms.e[sid]) if ms.ent(ms.ent(c).args[2]).tipo == "PLANE")
    n = max(ms.e) + 1

    def estilo(i, color):
        return (f"#{i}={color};\n#{i + 1}=FILL_AREA_STYLE_COLOUR('',#{i});\n#{i + 2}=FILL_AREA_STYLE('',(#{i + 1}));\n"
                f"#{i + 3}=SURFACE_STYLE_FILL_AREA(#{i + 2});\n#{i + 4}=SURFACE_SIDE_STYLE('',(#{i + 3}));\n"
                f"#{i + 5}=SURFACE_STYLE_USAGE(.BOTH.,#{i + 4});\n"
                # la línea va primero y en verde: no es el color de la cara
                f"#{i + 6}=DRAUGHTING_PRE_DEFINED_COLOUR('green');\n#{i + 7}=CURVE_STYLE('',$,$,#{i + 6});\n"
                f"#{i + 8}=PRESENTATION_STYLE_ASSIGNMENT((#{i + 7},#{i + 5}));\n")
    extra = estilo(n, "COLOUR_RGB('',1.,0.,0.)") + estilo(n + 10, "DRAUGHTING_PRE_DEFINED_COLOUR('blue')")
    if solido:
        extra += f"#{n + 20}=STYLED_ITEM('',(#{n + 8}),#{sid});\n"
    if cara:
        resto = f",#{n + 20}" if tipo_cara.startswith("OVER") else ""
        extra += f"#{n + 21}={tipo_cara}('',(#{n + 18}),#{plana}{resto});\n"
    i = texto.rindex("ENDSEC;")
    r = tmp_path / "pintada.step"
    r.write_text(texto[:i] + extra + texto[i:])
    return str(r)


def _case(ref, **fila):
    from flightcase.taller.geometria import malla_3d
    from flightcase.taller.modelo import calcular
    r = calcular({"herrajes_manuales": [[ref, "frente", 200, 150] + fila.get("resto", [])]})
    return r, malla_3d(r)


def _articulo(archivo, categoria="extra", **datos):
    nombre, _m = modelos3d.importar(archivo, "LOGO")
    C.guardar(C.filas_actuales() + [{"ref": "LOGO", "categoria": categoria, "nombre": "Logo", "verificado": True,
                                     "datos": dict(modelo=nombre, **datos)}])
    return nombre


@pytest.mark.parametrize("tipo", ["STYLED_ITEM", "OVER_RIDING_STYLED_ITEM"])
def test_color_del_solido_y_de_una_cara(tmp_path, tipo):
    m = step_leer.leer(_pintar(tmp_path, tipo_cara=tipo)).malla()
    assert len(m.colores) == len(m.triangulos) and set(m.colores.tolist()) == {ROJO, AZUL}
    azul = m.vertices[m.triangulos[m.colores == AZUL]].reshape(-1, 3)
    assert np.ptp(azul, axis=0).min() == pytest.approx(0, abs=1e-6)      # una sola cara, plana


def test_sin_colores_y_color_parcial(tmp_path):
    assert set(step_leer.leer(str(CAJA)).malla().colores.tolist()) == {-1}
    assert set(step_leer.leer(_pintar(tmp_path, solido=False)).malla().colores.tolist()) == {-1, AZUL}


def test_la_copia_guardada_los_lleva_y_la_vieja_se_rehace(tmp_path):
    nombre, mod = modelos3d.importar(_pintar(tmp_path), "LOGO")
    modelos3d._memoria.clear()
    assert np.array_equal(modelos3d.cargar(nombre).malla.colores, mod.malla.colores)
    # una copia de antes de los colores: sirve igual, y se vuelve a leer sólo si hacen falta
    r = modelos3d.ruta(nombre)
    mod.malla.colores, colores = None, mod.malla.colores
    modelos3d._guardar_cache(r, mod.malla, modelos3d._firma(r))
    modelos3d._memoria.clear()
    assert modelos3d.cargar(nombre).malla.colores is None
    assert np.array_equal(modelos3d.cargar(nombre, colores=True).malla.colores, colores)


@pytest.mark.parametrize("categoria,elegido,esperado", [
    ("extra", None, True), ("extra", "de la app", False), ("conector", None, False), ("conector", "del modelo", True)])
def test_cuando_se_usan_en_la_vista_3d(tmp_path, categoria, elegido, esperado):
    _articulo(_pintar(tmp_path), categoria, **({"modelo_color": elegido} if elegido else {}))
    _r, m = _case("LOGO")
    assert {f.color for f in m.faces if not f.contorno} == ({"#ff0000", "#0000ff"} if esperado else {""})


def test_herraje_de_las_reglas_con_los_colores_del_modelo(tmp_path):
    from flightcase.taller.geometria import malla_3d
    from flightcase.taller.modelo import calcular
    nombre, _m = modelos3d.importar(_pintar(tmp_path), "PIE")
    filas = C.filas_actuales()
    pie = next(f for f in filas if f["categoria"] == "pie")
    for color, esperado in (("", {""}), ("del modelo", {"#ff0000", "#0000ff"})):
        pie["datos"].update(modelo=nombre, modelo_color=color)
        C.guardar(filas)
        m = malla_3d(calcular({"pies": 4, "ref_pie": pie["ref"]}))
        caras = [f for f in m.faces if not f.contorno and f.label == pie["nombre"]]
        assert caras and {f.color for f in caras} == esperado


def test_el_step_del_case_lleva_los_colores(tmp_path):
    from flightcase.taller.step import exportar_step
    _articulo(_pintar(tmp_path))
    r, _m = _case("LOGO")
    assert not exportar_step(r, str(tmp_path / "case.step")).avisos
    texto = (tmp_path / "case.step").read_text(encoding="ascii")
    assert "COLOUR_RGB('#ff0000',1.,0.,0.)" in texto and texto.count("OVER_RIDING_STYLED_ITEM(") == 1
    ids = set(re.findall(r"^#(\d+)=", texto, re.M))
    assert set(re.findall(r"#(\d+)", re.sub(r"'(?:[^']|'')*'", "", texto))) <= ids
    # leído de nuevo, el logo sale con los mismos colores
    ms = step_leer.leer(str(tmp_path / "case.step"))
    con_cara = [i for i, e in ms.e.items() if e.tipo == "MANIFOLD_SOLID_BREP" and ms._colores_caras(e)]
    assert len(con_cara) == 1 and ms.color_solido(con_cara[0]) == ROJO
    assert list(ms._colores_caras(ms.e[con_cara[0]]).values()) == [AZUL]


@pytest.mark.parametrize("elegido", ["", "de la app"])
def test_los_dibujos_de_los_planos_los_muestran(tmp_path, elegido):
    from flightcase.taller import render
    _articulo(_pintar(tmp_path, cara=False), modelo_color=elegido)
    img = render.imagen(_case("LOGO")[1], tam="500,400")
    rojos = sum(1 for x in range(0, img.width(), 2) for y in range(0, img.height(), 2)
                if (c := img.pixelColor(x, y)).red() > 90 and c.green() < 30 and c.blue() < 30)
    assert (rojos > 10) == (not elegido)
