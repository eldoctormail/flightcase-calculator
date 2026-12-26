"""Acomodo de los cases en el camión."""

import itertools

import pytest

from flightcase.taller import camion as C
from flightcase.taller.modelo import calcular

FURGON = C.Vehiculo("Furgón", 3000, 1700, 1800, 1200)


def b(nombre="A", w=600, d=500, h=700, kg=40, **kw):
    return C.Bulto(nombre, w, d, h, kg, **kw)


def controlar(c):
    """Nada se pisa ni se sale, todo apoya y cada case se puede entrar en el orden de carga."""
    v = c.vehiculo
    for p in c.puestos:
        x0, y0, z0, x1, y1, z1 = p.caja
        assert x0 >= -0.01 and y0 >= -0.01 and x1 <= v.largo + 0.01 and y1 <= v.ancho + 0.01 and z1 <= v.alto + 0.01
        assert {p.dx, p.dy} == {p.bulto.ancho, p.bulto.prof}
        for q in v.bloques:
            assert x1 <= q[0] + 1 or x0 >= q[3] - 1 or y1 <= q[1] + 1 or y0 >= q[4] - 1 or z0 >= q[5] - 1
    for p, q in itertools.combinations(c.puestos, 2):
        a, d = p.caja, q.caja
        assert any(a[i + 3] <= d[i] + 0.01 or d[i + 3] <= a[i] + 0.01 for i in range(3))
        # q se carga después que p: p no puede estar en su camino desde la puerta
        assert not (a[1] < d[4] - 0.01 and d[1] < a[4] - 0.01 and a[2] < d[5] - 0.01 and d[2] < a[5] - 0.01
                    and a[3] > d[0] + 0.01)
    encima = [0.0] * len(c.puestos)
    for i, p in enumerate(c.puestos):
        if p.z > 0:
            assert p.abajo and all(j < i for j in p.abajo)
            area = sum(max(0, min(p.caja[3], c.puestos[j].caja[3]) - max(p.caja[0], c.puestos[j].caja[0]))
                       * max(0, min(p.caja[4], c.puestos[j].caja[4]) - max(p.caja[1], c.puestos[j].caja[1]))
                       for j in p.abajo)
            assert area >= 0.89 * p.dx * p.dy
            for j in p.abajo:
                encima[j] += p.bulto.peso / len(p.abajo)
    for i, kg in enumerate(encima):
        assert kg <= c.puestos[i].bulto.encima + 0.01


def test_entran_todos_y_apila():
    c = C.acomodar(FURGON, [b(str(i)) for i in range(12)])
    controlar(c)
    assert len(c.puestos) == 12 and not c.afuera
    assert any(p.z > 0 for p in c.puestos)          # sin apilar ocuparían 6 filas
    # 6 pilas de 2: tres por fila de 500 mm de ancho x 2 filas de 600 (más el aire)
    assert c.largo <= 1220
    assert "Entran 12 de 12 cases, 480 kg" in C.resumen(c)


def test_mezcla_grande_es_valida_y_rapida():
    import time
    m = [(1200, 600, 700, 90), (800, 600, 600, 60), (600, 600, 1000, 80), (560, 430, 330, 25), (1000, 400, 400, 35)]
    bs = [b(f"{i}", *m[i % 5], indice=i % 5) for i in range(30)]
    t = time.perf_counter()
    c = C.acomodar(C.Vehiculo("Camión", 6000, 2300, 2300, 3500, rueda_desde=3500, rueda_largo=900, rueda_ancho=200,
                              rueda_alto=250), bs)
    assert time.perf_counter() - t < 25
    controlar(c)
    assert not c.afuera and c.largo < 4300
    otra = C.acomodar(c.vehiculo, bs)
    assert [p.caja for p in otra.puestos] == [p.caja for p in c.puestos]


def test_no_apila_lo_que_no_aguanta():
    c = C.acomodar(FURGON, [b(str(i), encima=0) for i in range(6)])
    controlar(c)
    assert all(p.z == 0 for p in c.puestos)
    c = C.acomodar(C.Vehiculo("x", 700, 700, 1800), [b("pesado", kg=80, encima=100), b("liviano", kg=20, encima=30)])
    controlar(c)
    assert [p.bulto.nombre for p in c.puestos] == ["pesado", "liviano"]


def test_lo_que_baja_primero_queda_libre():
    bs = [b(str(i)) for i in range(10)] + [b("consola", 900, 700, 400, 60, primero=True)]
    c = C.acomodar(FURGON, bs)
    controlar(c)
    assert c.puestos[-1].bulto.nombre == "consola"


@pytest.mark.parametrize("bulto, motivo", [(b(h=1900), "más alto que la caja"), (b(w=1800, d=1750), "más ancho que la caja"),
                                           (b(w=3200), "más largo que la caja"), (b(kg=1300), "pesa más")])
def test_lo_que_no_entra_dice_por_que(bulto, motivo):
    c = C.acomodar(FURGON, [bulto, b("ok")])
    assert len(c.puestos) == 1 and motivo in c.afuera[0][1]


def test_puerta_peso_y_avisos():
    chica = C.Vehiculo("x", 3000, 1700, 1800, puerta_alto=650)
    assert "puerta" in C.acomodar(chica, [b()]).afuera[0][1]
    c = C.acomodar(C.Vehiculo("x", 3000, 1700, 1800, 100), [b(str(i)) for i in range(4)])
    assert len(c.puestos) == 2 and "peso" in c.afuera[0][1]
    c = C.acomodar(FURGON, [b(kg=100)])
    assert any("hacia la" in a for a in c.avisos)
    c = C.acomodar(C.Vehiculo("x", 700, 700, 1800), [b(con_ruedas=True), b(con_ruedas=True)])
    assert any("pueden rodar" in a and "n.º 2" in a for a in c.avisos)


def test_medidas_de_un_case_y_pdf(tmp_path, _aplicacion_qt):
    r = calcular(dict(int_ancho=800, int_prof=500, int_alto_cuerpo=400, int_alto_tapa=100, ruedas=4))
    a = C.de_resultado("Baúl", r)
    ext = [float(x) for x in r.info["mundo"]]
    assert ext[0] <= a.ancho < ext[0] + 60 and ext[1] <= a.prof < ext[1] + 60
    assert a.alto > ext[2] and a.con_ruedas and a.peso == pytest.approx(r.valores["peso"].total, abs=0.1)
    c = C.acomodar(FURGON, [a, a, b("enorme", h=5000)])
    ruta = tmp_path / "carga.pdf"
    C.exportar_pdf(str(ruta), c)
    assert ruta.stat().st_size > 3000


def test_vehiculos_guardados(monkeypatch, tmp_path):
    monkeypatch.setattr(C, "user_resource", lambda n: tmp_path / n)
    assert C.cargar_vehiculos() == []
    C.guardar_vehiculos([FURGON])
    assert C.cargar_vehiculos() == [FURGON]
    (tmp_path / C.ARCHIVO).write_text('[{"nombre": "roto"}, 3]')
    assert C.cargar_vehiculos() == []


def test_ventana(monkeypatch, tmp_path, _aplicacion_qt):
    from flightcase.taller.scad import escribir_proyecto
    from flightcase.ui.widgets.camion_widget import CamionDialog
    monkeypatch.setattr(C, "user_resource", lambda n: tmp_path / n)
    dlg = CamionDialog(actual=b("Actual"), cantidad=2)
    assert len(dlg.carga.puestos) == 2
    ruta = tmp_path / "Consola.scad"
    ruta.write_text(escribir_proyecto(dict(int_ancho=700, int_prof=500)), encoding="utf-8")
    dlg.agregar([str(ruta)])
    dlg.agregar_bulto("Tarima; 2000; 1000; 200; 45")
    dlg.recalcular()
    assert [p.bulto.nombre for p in dlg.carga.puestos].count("Consola") == 1 and len(dlg.carga.puestos) == 4
    controlar(dlg.carga)
    assert dlg.lista.rowCount() == 4 and "Entran 4 de 4" in dlg.lbl.text()
    dlg.campos["alto"].setValue(500)
    dlg.recalcular()
    assert "No entran: Actual (2), es más alto que la caja" in dlg.lbl.text()
    dlg.nuevo_vehiculo("Traffic")
    dlg.campos["largo"].setValue(2500)
    dlg.paso.setValue(1)
    dlg.plano.grab()
    dlg.accept()
    assert [(v.nombre, v.largo) for v in C.cargar_vehiculos()] == [("Mi vehículo", 3000), ("Traffic", 2500)]
