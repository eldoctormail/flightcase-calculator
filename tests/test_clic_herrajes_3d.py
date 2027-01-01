"""Clic en un herraje de la vista 3D, agregar uno donde se hizo clic y ocultar una pieza sola."""
import pytest
from PySide6.QtCore import QPointF

from flightcase.taller import modelo as M
from flightcase.taller.geometria import malla_3d
from flightcase.taller.vista import EstadoVista, VistaCase


@pytest.fixture(scope="module")
def qapp():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


@pytest.fixture
def w(qapp):
    from flightcase.ui.widgets.taller_widget import TallerWidget
    w = TallerWidget()
    w.resize(1500, 950)
    w.vista_3d.resize(800, 600)
    return w


def ids(malla):
    return {f.pieza for f in malla.faces}


@pytest.mark.parametrize("P", [
    {"ruedas": 4, "bisagras": 2, "encastres": 1},
    {"ruedas": 4, "base_ruedas": [580, 380, 18]},
    {"pies": 4, "ruedas": 0},
    {"orientacion": "frontal", "tapas": 2, "ruedas": 4, "acceso_lateral": 1},
    {"forma": "inclinado", "ruedas": 4, "bisagras": 2},
    {"forma": "slam", "pies": 4},
    {"forma": "funda", "pies": 4},
])
def test_cada_herraje_de_las_reglas_se_puede_elegir(P):
    res = M.calcular(P)
    quedan = {a.id for a in res.valores["herrajes_auto"].items if not a.quitado}
    assert quedan
    assert quedan <= ids(malla_3d(res)), quedan - ids(malla_3d(res))


def test_herrajes_eliminados_no_corren_los_ids():
    res = M.calcular({"ruedas": 4, "herrajes_auto": [["rueda:1", 0, 0, 1]]})
    dibujados = {p for p in ids(malla_3d(res)) if p.startswith("rueda:")}
    assert dibujados == {"rueda:0", "rueda:2", "rueda:3"}
    centro = lambda m, pid: [sum(getattr(p, e) for f in m.faces if f.pieza == pid for p in f.vertices) /
                             sum(len(f.vertices) for f in m.faces if f.pieza == pid) for e in "xy"]
    todas = malla_3d(M.calcular({"ruedas": 4}))
    for pid in dibujados:
        assert centro(malla_3d(res), pid) == pytest.approx(centro(todas, pid))


def test_herraje_a_mano_con_su_fila():
    res = M.calcular({"herrajes_manuales": [["08-3481", "frente", 200, 150, 0, 0, 0, 0, "", "placa"],
                                            ["Cartel", "trasera", 200, 150, 0, 0, 80, 40, "", "placa"]]})
    assert {"mano:0", "mano:1"} <= ids(malla_3d(res))


def test_ocultar_una_pieza_sola():
    res = M.calcular({})
    vc = VistaCase(malla_3d(res), res)
    todo = vc.aplicar(EstadoVista())
    estado = EstadoVista(piezas_ocultas={"cierre:c1:frente:0": "Cierre 1", "esq_000": "Esquinero"})
    m = vc.aplicar(estado)
    assert ids(todo) - ids(m) == {"cierre:c1:frente:0", "esq_000"}
    assert vc.ocultas(estado) == ["cierre 1", "esquinero"]
    assert all(f.pieza for f in todo.faces)          # todo se puede elegir, aunque sea para ocultarlo
    # cada cara sabe cuál era antes de abrir la tapa
    assert [vc.malla.faces[i].pieza for i in m.origen] == [f.pieza for f in m.faces]


def test_al_ocultar_un_herraje_queda_el_borde_del_calado():
    res = M.calcular({})
    vc = VistaCase(malla_3d(res), res)
    manija = next(a for a in res.valores["herrajes_auto"].items if a.tipo == "manija")
    antes = [s for s in vc.aplicar(EstadoVista()).segments if s.label.endswith(": manija")]
    despues = [s for s in vc.aplicar(EstadoVista(piezas_ocultas={manija.id: "x"})).segments if s.label.endswith(": manija")]
    assert antes and len(antes) == len(despues)


def test_cuadro_del_herraje(w):
    w.set_params({})
    pid = next(a.id for a in w.resultado.valores["herrajes_auto"].items if a.tipo == "manija")
    w.elegir_pieza(pid)
    ph = w.panel_herraje
    assert ph.pieza == pid and not ph.isHidden() and w.panel_pieza.isHidden()
    x = ph.sp_x.value()
    ph.sp_x.setValue(x + 25)
    assert w.params["herrajes_auto"] and ph.pieza == pid
    assert ph.sp_x.value() == pytest.approx(x + 25)
    ph.botones["restaurar"].click()
    assert w.params["herrajes_auto"] == [] and ph.sp_x.value() == pytest.approx(x)
    assert not ph.botones["copiar"].isEnabled()      # una manija sin artículo del catálogo no se copia
    w.set_params({"ref_manija": "08-34082"})
    w.elegir_pieza(pid)
    ph.botones["copiar"].click()
    assert len(w.params["herrajes_manuales"]) == 1 and ph.pieza == "mano:0"
    ph.botones["quitar"].click()
    assert w.params["herrajes_manuales"] == [] and ph.isHidden()


def test_reemplazar_desde_el_3d(w):
    w.set_params({})
    pid = next(a.id for a in w.resultado.valores["herrajes_auto"].items if a.tipo == "manija")
    w.elegir_pieza(pid)
    ph = w.panel_herraje
    i = next(i for i in range(ph.cmb_ref.count()) if i != ph.cmb_ref.currentIndex())
    ref = ph.cmb_ref.itemData(i)
    ph.cmb_ref.setCurrentIndex(i)
    ph.cmb_ref.activated.emit(i)
    assert [f[0] for f in w.params["herrajes_manuales"]] == [ref]
    assert [pid, 0, 0, 1] in w.params["herrajes_auto"]
    assert ph.pieza == "mano:0"


def test_ocultar_y_mostrar(w):
    w.set_params({})
    w.elegir_pieza("esq_001")
    w.panel_pieza.btn_ocultar.click()
    assert "esq_001" not in ids(w.vista_3d.mesh) and w.panel_pieza.isHidden()
    assert not w.btn_mostrar_piezas.isHidden() and "Oculto" in w.lbl_oculto.text()
    w.recalcular()
    assert "esq_001" not in ids(w.vista_3d.mesh)
    w.btn_mostrar_piezas.click()
    assert "esq_001" in ids(w.vista_3d.mesh) and w.btn_mostrar_piezas.isHidden()
    assert w.params.get("piezas") in (None, [])       # es sólo de la vista: el case no cambia


def test_perfil_solo_se_oculta(w):
    w.set_params({})
    pid = next(p for p in ids(w.vista_3d.mesh) if p.startswith("otra:Perfil de cierre"))
    w.elegir_pieza(pid)
    assert w.panel_herraje.caja.isHidden() and w.panel_herraje.lbl_titulo.text() == "Perfil de cierre"
    w.panel_herraje.btn_ocultar.click()
    assert pid not in ids(w.vista_3d.mesh)


@pytest.mark.parametrize("P, abierta", [({}, 0.0), ({}, 0.6), ({"orientacion": "frontal"}, 1.0),
                                        ({"orientacion": "horizontal", "tapas": 2}, 0.0), ({"forma": "inclinado"}, 0.0)])
@pytest.mark.parametrize("perspectiva", [True, False])
def test_punto_del_clic_en_el_panel(w, P, abierta, perspectiva):
    """Se proyecta un punto conocido de un panel y el clic en ese píxel tiene que devolverlo."""
    import numpy as np
    from flightcase.taller.geometria import _girar, _ubicador
    w.set_params(P)
    w.panel_vista.estado.tapas[0] = abierta
    w._aplicar_vista()
    c = w.vista_3d
    # las matrices del último cuadro, armadas a mano (acá no hay OpenGL): vista girada, con o sin perspectiva
    a, b = 0.6, 0.4
    Rz = np.array([[np.cos(a), np.sin(a), 0, 0], [-np.sin(a), np.cos(a), 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]])
    Rx = np.array([[1, 0, 0, 0], [0, np.cos(b), np.sin(b), 0], [0, -np.sin(b), np.cos(b), 0], [0, 0, 0, 1]])
    lejos = np.eye(4)
    lejos[3, 2] = -4000
    pr = np.diag([1 / 900, 1 / 700, -1 / 5000, 1.0])
    if perspectiva:
        pr = np.array([[3, 0, 0, 0], [0, 4, 0, 0], [0, 0, -1.2, -1], [0, 0, -2000, 0]], dtype=float)
    c._matrices = (Rz @ Rx @ lejos, pr)
    probados = 0
    for cara in w.herrajes.caras.values():
        for pc in cara.paneles:
            geo = w.resultado.valores["geo"]
            ubicar, girar = ((lambda p: p), (lambda p: p)) if geo.get("forma") else \
                (_ubicador(geo, w.resultado.valores["ext_alto"]), _girar(geo))
            px, py = pc.ancho * 0.3, pc.alto * 0.6
            fuera = [-a for a in np.cross(girar(pc.u), girar(pc.v))]
            q = np.array(ubicar(pc.o)) + np.array(girar(pc.u)) * px + np.array(girar(pc.v)) * py
            # la cara de afuera del panel en la malla, y su punto ya movido con la tapa
            for i, f in enumerate(c.mesh.faces):
                o = w._vista_case.malla.faces[c.mesh.origen[i]]
                V = np.array([(p.x, p.y, p.z) for p in o.vertices])
                if f.pieza != pc.id or len(V) < 4 or abs(np.dot(o.normal, fuera)) < 0.99 \
                        or abs(np.dot(V[0] - q, o.normal)) > 0.5:
                    continue
                M_ = np.array([(p.x, p.y, p.z) for p in f.vertices])
                A = np.column_stack([V, np.ones(len(V))])
                movido = np.append(q, 1.0) @ np.linalg.lstsq(A, M_, rcond=None)[0]
                pr = c._proyectar_np(np.array([movido]))
                if pr is None:
                    continue
                c.ultimo_clic = (i, QPointF(float(pr[0][0]), float(pr[0][1])))
                donde = w.punto_del_clic(pc.id)
                assert donde[0] == cara.id
                assert donde[1:] == pytest.approx(cara.a_vista(*cara.panel_a_cara(pc, px, py)), abs=0.3)
                probados += 1
                break
    assert probados >= 4


def test_agregar_donde_se_hizo_clic(w):
    w.set_params({})
    w.elegir_pieza("cuerpo_frente")
    pp = w.panel_pieza
    assert not pp.caja_agregar.isHidden() and pp.cmb_agregar.count() > 20
    w.vista_3d.ultimo_clic = None                    # sin clic que sirva: al centro del panel
    pp.btn_agregar.click()
    assert len(w.params["herrajes_manuales"]) == 1 and w.panel_herraje.pieza == "mano:0"
