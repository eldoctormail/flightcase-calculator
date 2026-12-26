"""Fallas encontradas en la revisión del 26/12/2026: que no vuelvan."""

import math

import pytest

from flightcase.taller import control, estilos, step
from flightcase.taller import modelo as M
from flightcase.taller import produccion as PR
from flightcase.taller.geometria import malla_3d
from flightcase.taller.planos import generar as G
from flightcase.taller.scad import leer_proyecto
from flightcase.taller.vista import EstadoVista, VistaCase

D = M.parametros_por_defecto()
CIERRE = "L905/915Z"
SIN_CIERRE_UNICO = ["rack_inclinado", "rack_mezcladora_2", "funda_rack", "baul_plegable", "base_ruedas_suelta"]


def _estilo(id_, **mas):
    e = next(x for x in estilos.estilos_incluidos() if x.id == id_)
    return dict(estilos.aplicar(dict(D), e, D, con_medidas=True), **mas)


def _taller(params=None):
    from flightcase.ui.widgets.taller_widget import TallerWidget
    t = TallerWidget()
    t.set_params(params or {})
    return t


# ------------------------------------------------------------ vista 3D
@pytest.mark.parametrize("e", estilos.estilos_incluidos(), ids=lambda e: e.id)
def test_todos_los_tipos_tienen_vista_3d_y_abren(e):
    res = M.calcular(estilos.aplicar(dict(D), e, D, con_medidas=True))
    v = VistaCase(malla_3d(res), res)
    cerrado, abierto = v.aplicar(EstadoVista()), v.aplicar(EstadoVista(tapas=[1.0, 1.0]))
    assert len(cerrado.faces) == len(abierto.faces) > 0
    tapas = {p.nombre for p in res.paneles if p.grupo == "tapa"}
    assert bool(v.nombres_tapas) == bool(tapas)
    # al abrir se mueven los paneles de la tapa y ninguno del cuerpo
    paneles = {p.nombre: p.grupo for p in res.paneles}
    antes = {s.nombre: v.malla.faces[s.desde].vertices for s in v.malla.solidos if s.nombre in paneles}
    if res.valores["geo"].get("forma"):
        for so, g in zip(v.malla.solidos, v.grupos):
            if so.nombre in antes:
                assert bool(g.tapa) == (paneles[so.nombre] == "tapa"), so.nombre


def test_la_puerta_slam_gira_sobre_su_bisagra():
    res = M.calcular(_estilo("tapa_slam_adelante"))
    v = VistaCase(malla_3d(res), res)
    so = next(s for s in v.malla.solidos if s.nombre == "Tapa de adelante")
    ab = v.aplicar(EstadoVista(tapas=[1.0, 0.0]))
    pts = [p for f in ab.faces[so.desde:so.hasta] for p in f.vertices]
    alto = max(p.z for p in pts) - min(p.z for p in pts)
    p = next(p for p in res.paneles if p.nombre == "Tapa de adelante")
    assert alto == pytest.approx(p.alto)                       # sigue parada
    assert min(q.y for q in pts) < -0.8 * p.ancho              # y sale hacia adelante


def test_la_tapa_inclinada_mide_su_alto_perpendicular_al_cierre():
    res = M.calcular(_estilo("rack_inclinado"))
    v = VistaCase(malla_3d(res), res)
    cota = next(c for c in v.cotas(EstadoVista()) if "Tapa" in c.label)
    assert "89 mm" in cota.label


@pytest.mark.parametrize("id_", SIN_CIERRE_UNICO)
def test_medidas_exteriores_en_formas_especiales(id_):
    t = _taller(_estilo(id_))
    try:
        t.set_medicion("exterior")
        antes = t._valores_medidas()
        t._medida_editada("ancho", antes["ancho"] + 50)
        assert t._valores_medidas()["ancho"] == pytest.approx(antes["ancho"] + 50, abs=0.1)
        assert t._vista_case is not None and "No se pudo armar" not in t.lbl_avisos.text()
        if id_ in ("rack_inclinado", "baul_plegable"):
            t._medida_editada("tapa", antes["tapa"] + 20)
            assert t._valores_medidas()["tapa"] == pytest.approx(antes["tapa"] + 20, abs=0.1)
            c = t._valores_medidas()["cuerpo"]
            t._medida_editada("cuerpo", c + 30)
            assert t._valores_medidas()["cuerpo"] == pytest.approx(c + 30, abs=0.1)
    finally:
        t.set_medicion("interior")


def test_si_falla_la_vista_3d_no_queda_el_case_anterior(monkeypatch):
    from flightcase.taller import geometria
    t = _taller()
    assert t.vista_3d.mesh.faces

    def roto(*a, **k):
        raise RuntimeError("x")
    monkeypatch.setattr(geometria, "malla_3d", roto)
    t.recalcular()
    assert not t.vista_3d.mesh.faces and t.imagen_3d().isNull()


# ------------------------------------------------------------ manijas
@pytest.mark.parametrize("prof", range(380, 621, 10))
def test_dos_manijas_nunca_quedan_debajo_del_angulo(prof):
    res = M.calcular(dict(manijas_n=2, int_prof=prof))
    geo = res.valores["geo"]
    p = next(p for p in res.paneles if p.id == "cuerpo_izq")
    tapado = geo["ala_arista"] - (res.valores["ext_prof"] - p.ancho) / 2
    for c in res.calados:
        if c.tipo == "manija" and c.panel == p.id:
            assert c.cx - c.ancho / 2 >= tapado - 0.01 and c.cx + c.ancho / 2 <= p.ancho - tapado + 0.01


def test_separacion_a_mano_que_deja_la_manija_bajo_el_aluminio_avisa():
    avisos = lambda sep: [a for a in M.calcular(dict(manijas_n=2, int_prof=500, manija_sep=sep)).avisos if "debajo del aluminio" in a]
    assert avisos(320) and not avisos(250)


# ------------------------------------------------------------ perfil híbrido
def test_el_sistema_hibrido_avisa_mientras_las_placas_se_pisen():
    dice = lambda **k: [a for a in M.calcular(dict(sistema="hibrido", **k)).avisos if "No cortes todavía" in a]
    assert "7.5 mm" in dice(placa_esp=9)[0]
    assert not dice(placa_esp=9, hibrido_descuento=10.5)
    assert not [a for a in M.calcular({"cierre_hibrido": True}).avisos if "No cortes todavía" in a]


# ------------------------------------------------------------ avisos de choque
def test_formas_especiales_avisan_si_los_calados_se_pisan():
    pisan = lambda p: [a for a in M.calcular(p).avisos if "se pisan" in a]
    assert any("conector" in a for a in pisan(_estilo("rack_mezcladora_2", ref_cierre=CIERRE)))
    assert not pisan(_estilo("rack_mezcladora_2")) and not pisan(_estilo("rack_inclinado"))


def test_pieza_a_mano_encima_de_la_manija_avisa():
    from flightcase.taller.modelo import catalogo_actual
    asa = next(f["ref"] for f in catalogo_actual().filas
               if f["categoria"] == "manija" and f["datos"].get("tipo") == "superficie")
    base = M.calcular({})
    man = next(c for c in base.calados if c.tipo == "manija" and c.panel == "cuerpo_izq")
    from flightcase.taller import herrajes_manuales as H
    v = base.valores
    cara = next(c for c in H.caras_desde(v["geo"], base.paneles, v["ext_ancho"], v["ext_prof"], v["ext_alto"])
                if c.panel("cuerpo_izq"))
    x, y = next((x, y) for x in range(0, int(cara.ancho), 5) for y in range(0, int(cara.alto), 5)
                if (pc := cara.panel_en(*cara.a_cara(x, y))) and pc.id == "cuerpo_izq"
                and math.dist(cara.cara_a_panel(pc, *cara.a_cara(x, y)), (man.cx, man.cy)) < 5)
    dice = lambda **k: [a for a in M.calcular(dict(herrajes_manuales=[[asa, cara.id, x, y, 0, False]], **k)).avisos
                        if "queda encima de la manija" in a]
    assert dice() and not dice(manijas=False)


def test_patines_sobre_los_bulones_de_las_ruedas():
    dice = lambda **k: any("pisan la placa de las ruedas" in a for a in M.calcular(dict(patines=2, **k)).avisos)
    assert dice(ruedas=4) and not dice(ruedas=0)


# ------------------------------------------------------------ exportación
def test_forro_sin_caras_no_corta_la_exportacion(tmp_path):
    res = M.calcular(dict(_estilo("rack_dos_tapas"), forro=[["piso", "alfombra", 3, ""]]))
    assert res.valores["forro"] is not None and "forro" not in res.info
    paq = PR.exportar(res, str(tmp_path), pdf=False)
    assert paq.archivos
    assert G.parsear_datos(['@@INFO|vacio'])["info"]["vacio"] == ""


def test_step_no_perfora_un_calado_encima_de_una_muesca():
    res = M.calcular(_estilo("anvil_tablero_absen", ref_cierre=CIERRE, ref_manija="", manijas_n=2))
    avisos = []
    lista = step.cuerpos(malla_3d(res), avisos)
    assert any("dos calados se pisan" in a for a in avisos)
    assert lista and all(c.cerrado for c in lista)            # ninguna placa queda abierta


def test_piezas_extra_mal_escritas_se_explican_en_castellano():
    with pytest.raises(ValueError, match="Piezas extra: tiene que ser una lista"):
        M.calcular({"piezas_extra": 5})


def test_instructivo_sin_palabras_repetidas():
    from flightcase.taller import formas
    for id_ in ("baul_plegable", "funda_rack", "rack_inclinado", "base_ruedas_suelta"):
        d = PR.datos(M.calcular(_estilo(id_)))
        texto = " ".join(x for p in formas.pasos_instructivo(d, G.agrupar_piezas(d)) for x in p.get("texto", [])).lower()
        for palabra in ("base", "techo", "piso", "tabla"):
            assert f"{palabra} {palabra}" not in texto


# ------------------------------------------------------------ archivos y cambios sin guardar
@pytest.mark.parametrize("texto", [b"", b"\n\n", b"hola que tal", b"\x00\xff\xfe\x81basura"])
def test_un_archivo_que_no_es_un_case_no_se_abre(tmp_path, monkeypatch, texto):
    from PySide6.QtWidgets import QMessageBox
    malo = tmp_path / "malo.scad"
    malo.write_bytes(texto)
    with pytest.raises(ValueError):
        leer_proyecto(malo)
    t = _taller({"int_ancho": 777})
    dicho = []
    monkeypatch.setattr(QMessageBox, "critical", lambda *a: dicho.append(a[2]))
    assert not t.abrir(str(malo), preguntar=False)
    assert dicho and t.params["int_ancho"] == 777 and t.ruta is None


def test_un_dato_invalido_deja_el_case_que_estaba(tmp_path, monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    bueno, malo = tmp_path / "bueno.scad", tmp_path / "malo.scad"
    bueno.write_text("int_ancho = 640;\nflightcase();\n", encoding="utf-8")
    malo.write_text('int_ancho = "ancho";\nint_prof = 999;\nflightcase();\n', encoding="utf-8")
    monkeypatch.setattr(QMessageBox, "critical", lambda *a: None)
    t = _taller()
    assert t.abrir(str(bueno), preguntar=False)
    t.editores["int_prof"].poner(450)
    t.recalcular()
    assert not t.abrir(str(malo), preguntar=False)
    assert (t.params["int_ancho"], t.params["int_prof"], t.ruta) == (640, 450, str(bueno))
    assert t.hay_cambios() and t.lbl_archivo.text() == "bueno.scad"
    t.deshacer()
    assert t.params["int_prof"] == D["int_prof"]


def test_un_case_con_todo_por_defecto_se_abre(tmp_path):
    t = _taller()
    assert t.guardar(str(tmp_path / "x.scad")) and t.abrir(str(tmp_path / "x.scad"), preguntar=False)


def test_un_dato_en_rojo_pregunta_antes_de_cerrar(monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    t = _taller()
    preguntas = []
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: (preguntas.append(a[2]), QMessageBox.Cancel)[1])
    assert t.confirmar_cambios("Salir", "salir") and not preguntas
    monkeypatch.setattr(t, "_leer_editores", lambda: False)
    assert not t.confirmar_cambios("Salir", "salir")
    assert "en rojo" in preguntas[0]


def test_editar_el_catalogo_no_cierra_el_case(tmp_path):
    t = _taller()
    t.set_params({"int_ancho": 987}, str(tmp_path / "x.scad"))
    t.editores["int_prof"].poner(456)
    t.recalcular()
    t.catalogo_cambiado()
    assert (t.params["int_ancho"], t.params["int_prof"], t.ruta) == (987, 456, str(tmp_path / "x.scad"))
    assert t.hay_cambios() and t._deshacer


def test_control_exporta_la_regla_de_choques():
    assert control.avisos_se_pisan([], {}, "") == []
