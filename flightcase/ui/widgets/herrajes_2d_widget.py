"""Pestaña «Herrajes a mano»: vista 2D de cada cara del case para agregar, mover, girar,
espejar y copiar herrajes, con guías en la junta de cierre de la tapa. Los que ponen las reglas
(en gris) también se mueven y se eliminan (parámetro ``herrajes_auto``, ver herrajes_auto.py).

Las posiciones se guardan en el parámetro ``herrajes_manuales`` (ver
flightcase/taller/herrajes_manuales.py) y el resto (calados, DXF, lista, 3D, planos,
instructivo) sale del modelo del taller.
"""

from __future__ import annotations

import os
from dataclasses import replace
from typing import Any, Dict, List, Optional, Sequence, Tuple

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QKeySequence, QPainter, QPainterPath, QPen, QPolygonF, QShortcut
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QSpinBox,
    QFileDialog,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QMenu,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from ..letra import pixeles
from .flujo import Flujo
from .iconos import aviso, pintar
from ...taller import herrajes_auto as ha
from ...taller import herrajes_manuales as hm
from ...taller.modelo import ResultadoTaller, catalogo_actual, fmt

NOMBRE_CATEGORIA = {"manija": "Manija", "cierre": "Cierre", "bisagra": "Bisagra", "tope": "Tope", "pie": "Pie",
                    "rueda": "Rueda", "rueda_otra": "Rueda", "plato": "Plato de apilado", "escuadra": "Escuadra",
                    "extra": "Extra", "esquinero": "Esquinero", "rack": "Rack",
                    "conector": "Conector"}
PIEZA_PROPIA = "__propia__"

C_FONDO = QColor("#ffffff")
C_CUERPO = QColor("#ead6b0")
C_TAPA = QColor("#dcc79f")
C_BORDE = QColor("#5b4a32")
C_ALU = QColor(176, 184, 194, 150)
C_JUNTA = QColor("#c0392b")
C_AUTO = QColor("#6b7280")
C_MOVIDO = QColor("#0f766e")
C_QUITADO = QColor("#b91c1c")
C_MANUAL = QColor("#1f5fbf")
C_SEL = QColor("#e67e22")
C_GUIA = QColor("#d6336c")
C_COTA = QColor("#1f5fbf")
C_ROJO = "#b03a2e"             # lo que tiene avisos


def _num(minimo: float, maximo: float, decimales: int = 1, sufijo: str = " mm") -> QDoubleSpinBox:
    w = QDoubleSpinBox()
    w.setRange(minimo, maximo)
    w.setDecimals(decimales)
    w.setSuffix(sufijo)
    w.setKeyboardTracking(False)
    return w


MEDIR_DESDE = (("centro", "Centro"), ("herraje", "Borde del herraje"), ("calado", "Borde del calado"))


def punto_medido(f: Dict[str, Any], desde: str) -> Tuple[float, float]:
    """El punto del herraje que se acota: su centro, o la esquina de abajo a la izquierda de la pieza o de su
    calado (si no lleva calado, la de la pieza)."""
    rects = [f["rect"]]
    if desde == "calado":
        rects = [q["rect"] for q in f.get("partes", []) if q["forma"] == "calado"] + f.get("calados", []) or rects
    return (f["x"], f["y"]) if desde == "centro" else (min(r[0] for r in rects), min(r[1] for r in rects))


class Lienzo2D(QWidget):
    """Dibujo de una cara: paneles, aluminio, juntas, herrajes automáticos (gris; verde si se movieron) y a mano (azul).

    Un herraje se nombra con su `idx`: el número de fila si es a mano, el id (texto) si es automático."""

    seleccionado = Signal(object)             # idx (-1: ninguno)
    movido = Signal(object, float, float)     # al soltar: idx, x, y (vista)
    moviendo = Signal(object, float, float)   # mientras se arrastra
    doble_clic = Signal(float, float)      # en un lugar vacío: agregar ahí

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.desde = "centro"       # qué punto del herraje se acota (MEDIR_DESDE)
        self.setMinimumSize(320, 240)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setMouseTracking(True)
        self.cara: Optional[hm.Cara] = None
        self.auto: List[Dict[str, Any]] = []          # formas en la vista
        self.manuales: List[Dict[str, Any]] = []      # idx, rect, forma, lineas, nombre, aviso
        self.autos: List[Dict[str, Any]] = []         # idem, más partes, eje, movido y quitado
        self.sel: Any = -1
        self.iman = True
        self.paso = 1.0
        self._arrastre: Optional[Tuple[Any, float, float]] = None   # idx, dx, dy
        self._mov: Optional[Tuple[float, float]] = None
        self._guias: List[Tuple[str, float]] = []

    # --------------------------------------------------------------- datos
    def set_datos(self, cara: Optional[hm.Cara], auto: List[Dict[str, Any]], manuales: List[Dict[str, Any]],
                  sel: Any, autos: Sequence[Dict[str, Any]] = ()) -> None:
        self.cara, self.auto, self.manuales, self.sel = cara, auto, manuales, sel
        self.autos = list(autos)
        self._arrastre = None
        self._mov = None
        self._guias = []
        self.update()

    def _item(self, idx: Any) -> Optional[Dict[str, Any]]:
        return next((f for f in self.manuales + self.autos if f["idx"] == idx), None)

    # --------------------------------------------------------- transformar
    def _escala(self) -> Tuple[float, float, float]:
        c = self.cara
        if c is None:
            return 1.0, 0.0, 0.0
        m = 46.0
        w, h = max(self.width() - 2 * m, 10), max(self.height() - 2 * m, 10)
        k = min(w / max(c.ancho, 1), h / max(c.alto, 1))
        ox = (self.width() - c.ancho * k) / 2
        oy = (self.height() + c.alto * k) / 2
        return k, ox, oy

    def a_pantalla(self, x: float, y: float) -> QPointF:
        k, ox, oy = self._escala()
        return QPointF(ox + x * k, oy - y * k)

    def a_mm(self, p: QPointF) -> Tuple[float, float]:
        k, ox, oy = self._escala()
        return (p.x() - ox) / k, (oy - p.y()) / k

    def _rect(self, r: Sequence[float]) -> QRectF:
        a, b = self.a_pantalla(r[0], r[3]), self.a_pantalla(r[2], r[1])
        return QRectF(a, b).normalized()

    # --------------------------------------------------------------- dibujo
    def paintEvent(self, _ev) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), C_FONDO)
        c = self.cara
        if c is None:
            p.setPen(C_AUTO)
            p.drawText(self.rect(), Qt.AlignCenter, "Sin case calculado")
            return
        k, _, _ = self._escala()
        chico = QFont(self.font())
        chico.setPixelSize(max(pixeles(self.font()) - 2, 9))
        p.setFont(chico)
        def poligono(pts) -> QPolygonF:
            return QPolygonF([self.a_pantalla(*c.a_vista(*q)) for q in pts])
        # paneles
        contorno = None
        for pc in c.paneles:
            r = self._rect(c.rect_a_vista(c.rect_panel(pc)))
            p.setPen(QPen(C_BORDE, 1))
            p.setBrush(C_TAPA if pc.grupo.startswith("tapa") else C_CUERPO)
            if pc.contorno:
                contorno = poligono([c.panel_a_cara(pc, *q) for q in pc.contorno])
                p.drawPolygon(contorno)
            else:
                p.drawRect(r)
        # aluminio
        p.setPen(Qt.NoPen)
        p.setBrush(C_ALU)
        for a in c.aluminio:
            p.drawRect(self._rect(c.rect_a_vista(a)))
        if c.aluminio_oblicuo:
            p.save()
            if contorno is not None:
                recorte = QPainterPath()
                recorte.addPolygon(contorno)
                p.setClipPath(recorte)
            for a in c.aluminio_oblicuo:
                p.drawPolygon(poligono(a))
            p.restore()
        p.setPen(QColor("#6b5838"))
        for pc in c.paneles:
            r = self._rect(c.rect_a_vista(c.rect_panel(pc)))
            p.drawText(r, Qt.AlignCenter, pc.nombre)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(C_BORDE, 1.4))
        if contorno is None:
            p.drawRect(self._rect((0, 0, c.ancho, c.alto)))
        # juntas de cierre
        for j in c.juntas:
            if j["horizontal"]:
                a, b = c.a_vista(0, j["fv"]), c.a_vista(c.W, j["fv"])
            else:
                a, b = c.a_vista(j["fu"], j["v0"]), c.a_vista(j["fu"], j["v1"])
            p.setPen(QPen(C_JUNTA, 1.3, Qt.DashLine))
            pa, pb = self.a_pantalla(*a), self.a_pantalla(*b)
            p.drawLine(pa, pb)
            p.setPen(C_JUNTA)
            izq = pa if pa.x() <= pb.x() else pb
            p.drawText(QPointF(min(pa.x(), pb.x()) + 4, min(pa.y(), pb.y()) - 4) if abs(pa.y() - pb.y()) < 1
                       else QPointF(izq.x() + 4, max(pa.y(), pb.y()) - 4), j["nombre"])
        # ejes de la cara
        p.setPen(QPen(QColor(150, 150, 150), 0.8, Qt.DotLine))
        p.drawLine(self.a_pantalla(c.ancho / 2, 0), self.a_pantalla(c.ancho / 2, c.alto))
        p.drawLine(self.a_pantalla(0, c.alto / 2), self.a_pantalla(c.ancho, c.alto / 2))
        # herrajes automáticos
        for f in self.auto:
            self._forma(p, f, C_AUTO, False)
        for f in self.autos:
            if f["idx"] != self.sel:
                self._automatico(p, f, C_QUITADO if f["quitado"] else C_MOVIDO if f["movido"] else C_AUTO)
        # herrajes a mano
        for f in self.manuales:
            if f["idx"] == self.sel:
                continue
            self._forma(p, self._movida(f), C_MANUAL, True)
        sel = self._item(self.sel)
        if sel is not None:
            fs = self._movida(sel)
            if "partes" in sel:
                self._automatico(p, fs, C_SEL)
            else:
                self._forma(p, fs, C_SEL, True)
            self._cotas(p, fs)
        # guías del imán
        p.setPen(QPen(C_GUIA, 1, Qt.DashLine))
        for eje, v in self._guias:
            if eje == "x":
                p.drawLine(self.a_pantalla(v, -c.alto * 0.03), self.a_pantalla(v, c.alto * 1.03))
            else:
                p.drawLine(self.a_pantalla(-c.ancho * 0.03, v), self.a_pantalla(c.ancho * 1.03, v))
        # rótulo de la vista
        p.setPen(QColor("#555"))
        p.drawText(QRectF(6, 4, self.width() - 12, 18), Qt.AlignLeft,
                   f"{c.nombre}: vista desde afuera, {fmt(c.ancho)} × {fmt(c.alto)} mm")
        p.end()

    def _movida(self, f: Dict[str, Any]) -> Dict[str, Any]:
        if self._mov is None or f["idx"] != self.sel:
            return f
        dx, dy = self._mov[0] - f["x"], self._mov[1] - f["y"]
        r = f["rect"]
        mover = lambda q: (q[0] + dx, q[1] + dy, q[2] + dx, q[3] + dy)
        if "partes" in f:
            f = dict(f, partes=[dict(q, rect=mover(q["rect"])) for q in f["partes"]])
        return dict(f, x=self._mov[0], y=self._mov[1], rect=mover(r),
                    lineas=[[(a + dx, b + dy) for a, b in l] for l in f.get("lineas", [])],
                    agujeros=[mover(a) for a in f.get("agujeros", [])],
                    calados=[mover(a) for a in f.get("calados", [])],
                    interior=[(mover(q), rad) for q, rad in f.get("interior", [])])

    def _automatico(self, p: QPainter, f: Dict[str, Any], color: QColor) -> None:
        """Un herraje de las reglas: sus calados y marcas, o una cruz tenue si se eliminó."""
        elegido = f["idx"] == self.sel
        r = self._rect(f["rect"])
        if f["quitado"]:
            tenue = QColor(color)
            tenue.setAlpha(255 if elegido else 110)
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(tenue, 1.4 if elegido else 1, Qt.DotLine))
            p.drawRect(r)
            p.drawLine(r.topLeft(), r.bottomRight())
            p.drawLine(r.topRight(), r.bottomLeft())
        else:
            for q in f["partes"]:
                self._forma(p, q, color, False)
            if elegido or not f["partes"]:
                p.setBrush(Qt.NoBrush)
                p.setPen(QPen(color, 1.6 if elegido else 1, Qt.DashLine))
                p.drawRect(r)
        if elegido or f["quitado"] or f["movido"] or f.get("aviso"):
            p.setPen(QColor(C_ROJO) if f.get("aviso") else color)
            txt = f["nombre"] + (" (eliminado)" if f["quitado"] else "")
            self._rotulo(p, QRectF(r.left() - 80, r.top() - 17, r.width() + 160, 16), txt, bool(f.get("aviso")))

    @staticmethod
    def _rotulo(p: QPainter, r: QRectF, txt: str, con_aviso: bool) -> None:
        """Nombre del herraje, centrado abajo del rectángulo y con el triángulo adelante si tiene avisos."""
        if con_aviso:
            fm = p.fontMetrics()
            lado = float(fm.ascent())
            ancho = fm.horizontalAdvance(txt)
            x = r.center().x() - (ancho + lado + 3) / 2
            pintar(p, "alert-triangle", QRectF(x, r.bottom() - fm.descent() - lado + 1, lado, lado), C_ROJO)
            r = QRectF(x + lado + 3, r.top(), ancho + 2, r.height())
        p.drawText(r, Qt.AlignHCenter | Qt.AlignBottom, txt)

    def _forma(self, p: QPainter, f: Dict[str, Any], color: QColor, manual: bool) -> None:
        r = self._rect(f["rect"])
        forma = f["forma"]
        relleno = QColor(color)
        relleno.setAlpha(45 if manual else 25)
        p.setBrush(relleno)
        p.setPen(QPen(color, 1.6 if manual else 1, Qt.SolidLine if forma in ("calado", "agujero") else Qt.DashLine))
        if forma in ("pie", "agujero"):
            p.drawEllipse(r)
        elif forma == "cruz":
            c = r.center()
            p.setPen(QPen(color, 1.4))
            p.drawLine(QPointF(c.x() - 6, c.y()), QPointF(c.x() + 6, c.y()))
            p.drawLine(QPointF(c.x(), c.y() - 6), QPointF(c.x(), c.y() + 6))
        else:
            rad = min(f.get("radio", 0) * self._escala()[0], r.width() / 2, r.height() / 2)
            p.drawRoundedRect(r, rad, rad)
        if f.get("lineas"):
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(color, 1.1))
            for l in f["lineas"]:
                camino = QPainterPath(self.a_pantalla(*l[0]))
                for q in l[1:]:
                    camino.lineTo(self.a_pantalla(*q))
                p.drawPath(camino)
        for r_i, rad_i in f.get("interior", []):
            q = self._rect(r_i)
            p.setPen(QPen(color, 1.3))
            p.setBrush(Qt.NoBrush)
            rad = min(rad_i * self._escala()[0], q.width() / 2, q.height() / 2)
            p.drawRoundedRect(q, rad, rad)
        if manual:
            for a in f.get("agujeros", []):
                p.setPen(QPen(color, 1))
                p.drawEllipse(self._rect(a))
            p.setPen(color if not f.get("aviso") else QColor(C_ROJO))
            txt, con_aviso = f["nombre"], bool(f.get("aviso"))
            if forma == "conector":     # van pegados: el nombre corto y que no pise al de al lado
                txt = f["nombre"].split(" ")[0].rstrip(",")
                ancho = r.width() + 4
                txt = p.fontMetrics().elidedText(txt, Qt.ElideRight, int(ancho - (p.fontMetrics().ascent() + 3 if con_aviso else 0)))
                self._rotulo(p, QRectF(r.left() - 2, r.top() - 17, ancho, 16), txt, con_aviso)
                return
            self._rotulo(p, QRectF(r.left() - 60, r.top() - 17, r.width() + 120, 16), txt, con_aviso)

    def _cotas(self, p: QPainter, f: Dict[str, Any]) -> None:
        """Distancias a los bordes izquierdo y de abajo (del centro, o de la esquina elegida en «Medir desde»),
        y del centro a la junta más cercana."""
        c = self.cara
        x, y = punto_medido(f, self.desde)
        p.setPen(QPen(C_COTA, 1))
        a, b = self.a_pantalla(0, y), self.a_pantalla(x, y)
        p.drawLine(a, b)
        p.drawText(QPointF((a.x() + b.x()) / 2 - 14, a.y() - 4), fmt(round(x, 1)))
        a, b = self.a_pantalla(x, 0), self.a_pantalla(x, y)
        p.drawLine(a, b)
        p.drawText(QPointF(a.x() + 4, (a.y() + b.y()) / 2), fmt(round(y, 1)))
        x, y = f["x"], f["y"]
        d = distancia_junta(c, x, y)
        if d is not None and f["forma"] != "junta" and not f.get("eje"):
            dist, (jx, jy) = d
            a, b = self.a_pantalla(x, y), self.a_pantalla(jx, jy)
            p.setPen(QPen(C_JUNTA, 1, Qt.DotLine))
            p.drawLine(a, b)
            p.setPen(C_JUNTA)
            p.drawText(QPointF((a.x() + b.x()) / 2 + 4, (a.y() + b.y()) / 2 - 2), f"{fmt(round(dist, 1))} a la junta")

    # --------------------------------------------------------------- mouse
    def _en(self, x: float, y: float) -> Any:
        candidatos = []
        for f in self.manuales + self.autos:
            r = f["rect"]
            margen = 4 / self._escala()[0]
            if r[0] - margen <= x <= r[2] + margen and r[1] - margen <= y <= r[3] + margen:
                # el más chico; uno eliminado, sólo si no hay otro encima
                candidatos.append((bool(f.get("quitado")), (r[2] - r[0]) * (r[3] - r[1]), f["idx"]))
        return min(candidatos, key=lambda c: c[:2])[2] if candidatos else -1

    def mousePressEvent(self, ev) -> None:  # noqa: N802
        self.setFocus()
        if self.cara is None or ev.button() != Qt.LeftButton:
            return
        x, y = self.a_mm(ev.position())
        idx = self._en(x, y)
        if idx != self.sel:
            self.sel = idx
            self.seleccionado.emit(idx)
        f = self._item(idx)
        if f is not None and not f.get("quitado"):
            self._arrastre = (idx, f["x"] - x, f["y"] - y)
        self.update()

    def mouseMoveEvent(self, ev) -> None:  # noqa: N802
        if self._arrastre is None:
            return
        idx, dx, dy = self._arrastre
        x, y = self.a_mm(ev.position())
        f = self._item(idx)
        if f is None:
            return
        nx, ny = x + dx, y + dy
        if self.iman and not (ev.modifiers() & Qt.AltModifier):
            nx, ny, self._guias = self.imantar(f, nx, ny)
        else:
            self._guias = []
        eje = f.get("eje")          # cierres y bisagras de las reglas: sólo a lo largo de su junta
        if eje:
            nx, ny = (nx, f["y"]) if eje == "x" else (f["x"], ny)
            self._guias = [g for g in self._guias if g[0] == eje]
        self._mov = (nx, ny)
        self.moviendo.emit(idx, nx, ny)
        self.update()

    def mouseReleaseEvent(self, ev) -> None:  # noqa: N802
        if self._arrastre is not None and self._mov is not None:
            idx = self._arrastre[0]
            x, y = self._mov
            self._arrastre = None
            self._guias = []
            self.movido.emit(idx, x, y)
            return
        self._arrastre = None

    def mouseDoubleClickEvent(self, ev) -> None:  # noqa: N802
        if self.cara is None:
            return
        x, y = self.a_mm(ev.position())
        if self._en(x, y) == -1 and 0 <= x <= self.cara.ancho and 0 <= y <= self.cara.alto:
            self.doble_clic.emit(round(x / self.paso) * self.paso, round(y / self.paso) * self.paso)

    # ---------------------------------------------------------------- imán
    def imantar(self, f: Dict[str, Any], x: float, y: float) -> Tuple[float, float, List[Tuple[str, float]]]:
        """Acerca el centro (o un borde) a la guía más cercana: bordes y ejes de la cara, juntas
        de cierre y bordes del aluminio, y los centros de los otros herrajes."""
        c = self.cara
        tol = 8 / self._escala()[0]
        w, h = f["rect"][2] - f["rect"][0], f["rect"][3] - f["rect"][1]
        gx, gy = guias(c, [g for g in self.manuales + self.autos
                                if g["idx"] != f["idx"] and not g.get("quitado")] + self.auto)
        if f.get("calculado"):      # el lugar donde lo pone la regla, para poder volver
            gx.append(f["calculado"][0])
            gy.append(f["calculado"][1])
        guias_v: List[Tuple[str, float]] = []

        def mejor(v: float, mitad: float, lista: List[float]) -> Tuple[float, Optional[float]]:
            opciones = []
            for g in lista:
                for off in (0.0, -mitad, mitad):   # centro, borde de abajo/izq., borde de arriba/der.
                    d = abs(v + off - g)
                    if d <= tol:
                        opciones.append((d, g - off, g))
            if not opciones:
                return v, None
            _, nv, g = min(opciones)
            return nv, g

        nx, g = mejor(x, w / 2, gx)
        if g is None:
            nx = round(x / self.paso) * self.paso
        else:
            guias_v.append(("x", g))
        ny, g = mejor(y, h / 2, gy)
        if g is None:
            ny = round(y / self.paso) * self.paso
        else:
            guias_v.append(("y", g))
        return nx, ny, guias_v

    # -------------------------------------------------------------- teclado
    def keyPressEvent(self, ev) -> None:  # noqa: N802
        if self.sel == -1:
            return super().keyPressEvent(ev)
        paso = 10.0 if ev.modifiers() & Qt.ShiftModifier else max(self.paso, 1.0)
        mov = {Qt.Key_Left: (-paso, 0), Qt.Key_Right: (paso, 0), Qt.Key_Up: (0, paso), Qt.Key_Down: (0, -paso)}
        if ev.key() in mov:
            f = self._item(self.sel)
            if f is not None and not f.get("quitado"):
                dx, dy = mov[ev.key()]
                if f.get("eje") and not (dx if f["eje"] == "x" else dy):
                    return
                self.movido.emit(self.sel, f["x"] + dx, f["y"] + dy)
            return
        super().keyPressEvent(ev)


def guias(c: hm.Cara, otros: Sequence[Dict[str, Any]]) -> Tuple[List[float], List[float]]:
    """Coordenadas (vista) donde se imanta un herraje: x y y por separado."""
    gx = [0.0, c.ancho / 2, c.ancho]
    gy = [0.0, c.alto / 2, c.alto]
    for a in c.aluminio:
        r = c.rect_a_vista(a)
        for v in (r[0], r[2]):
            if 0.5 < v < c.ancho - 0.5:
                gx.append(v)
        for v in (r[1], r[3]):
            if 0.5 < v < c.alto - 0.5:
                gy.append(v)
    for j in c.juntas:
        if j["horizontal"]:
            a, b = c.a_vista(0, j["fv"]), c.a_vista(c.W, j["fv"])
        else:
            a, b = c.a_vista(j["fu"], 0), c.a_vista(j["fu"], c.H)
        if abs(a[0] - b[0]) < 0.01:
            gx.append(a[0])
        else:
            gy.append(a[1])
    for o in otros:
        gx.append(o["x"])
        gy.append(o["y"])
    return gx, gy


def distancia_junta(c: Optional[hm.Cara], x: float, y: float) -> Optional[Tuple[float, Tuple[float, float]]]:
    """Distancia (vista) del punto a la junta de cierre más cercana y el pie de esa distancia."""
    if c is None:
        return None
    mejor = None
    fu, fv = c.a_cara(x, y)
    for j in c.juntas:
        if j["horizontal"]:
            d, pie = abs(fv - j["fv"]), c.a_vista(fu, j["fv"])
        else:
            d, pie = abs(fu - j["fu"]), c.a_vista(j["fu"], fv)
        if mejor is None or d < mejor[0]:
            mejor = (d, pie)
    return mejor


def conectores(cat) -> List[Dict[str, Any]]:
    """Conectores del catálogo (para armar un panel de conexiones)."""
    return [f for f in hm.catalogo_colocable(cat) if f["categoria"] == "conector"]


def fila_de_conectores(cat, refs: Sequence[str], x: float, y: float, separacion: float = 6.0,
                       vertical: bool = False) -> List[Tuple[str, float, float]]:
    """(ref, x, y) de cada conector, uno al lado del otro con `separacion` mm entre las bridas
    y el grupo centrado en (x, y)."""
    medidas = []
    for r in refs:
        d = cat.fila(r)["datos"] if cat.existe(r) else {}
        b = d.get("brida") or d.get("corte") or [26, 31]
        medidas.append(float(b[1] if vertical else b[0]))
    total = sum(medidas) + separacion * max(len(medidas) - 1, 0)
    pos, out = -total / 2, []
    for r, m in zip(refs, medidas):
        c = pos + m / 2
        out.append((r, round(x, 2), round(y - c, 2)) if vertical else (r, round(x + c, 2), round(y, 2)))
        pos += m + separacion
    return out


class DialogoPanelConexiones(QDialog):
    """Elegir cuántos de cada conector van juntos en un panel de conexiones."""

    def __init__(self, cat, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Panel de conexiones")
        lay = QVBoxLayout(self)
        nota = QLabel("Cuántos de cada conector van en la cara. Se ponen en fila, centrados donde está el "
                      "herraje elegido (o en el centro de la cara), y después se mueven uno por uno.")
        nota.setWordWrap(True)
        lay.addWidget(nota)
        form = QFormLayout()
        self.cantidades: Dict[str, QSpinBox] = {}
        for f in conectores(cat):
            sp = QSpinBox()
            sp.setRange(0, 24)
            self.cantidades[f["ref"]] = sp
            form.addRow(f["nombre"], sp)
        self.sp_sep = _num(0, 200)
        self.sp_sep.setValue(6)
        self.sp_sep.setToolTip("Distancia entre las bridas de dos conectores vecinos")
        form.addRow("Separación", self.sp_sep)
        self.cmb_dir = QComboBox()
        self.cmb_dir.addItems(["En fila (horizontal)", "En columna (vertical)"])
        form.addRow("Ubicación", self.cmb_dir)
        lay.addLayout(form)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    def refs(self) -> List[str]:
        return [r for r, sp in self.cantidades.items() for _ in range(sp.value())]


class HerrajesManualesWidget(QWidget):
    """Editor de ``herrajes_manuales`` y ``herrajes_auto`` sobre la vista 2D de cada cara."""

    cambiado = Signal(list, list)    # las listas nuevas: herrajes_manuales y herrajes_auto

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.cat = catalogo_actual()
        self.filas: List[hm.Fila] = []
        self.filas_auto: List[list] = []        # herrajes_auto: los de las reglas movidos o eliminados
        self.res: Optional[ResultadoTaller] = None
        self.caras: Dict[str, hm.Cara] = {}
        self.sel: Any = -1         # fila de `filas`, o el id de un herraje automático
        self.carpeta = ""          # carpeta del .scad (para guardar el logo con ruta relativa)
        self._init_ui()

    def _llenar_refs(self) -> None:
        from ...taller import catalogo as C
        elegido = self.cmb_ref.currentData()
        colocables = hm.catalogo_colocable(self.cat)
        marca = self.cmb_marca.currentData() or ""
        self.cmb_marca.blockSignals(True)
        self.cmb_marca.clear()
        self.cmb_marca.addItem("Todas las marcas", "")
        for m in C.marcas(colocables):
            self.cmb_marca.addItem(m, m)
        self.cmb_marca.setCurrentIndex(max(self.cmb_marca.findData(marca), 0))
        self.cmb_marca.blockSignals(False)
        marca = self.cmb_marca.currentData() or ""
        self.cmb_ref.blockSignals(True)
        self.cmb_ref.clear()
        for fila in colocables:
            if not C.es_de_marca(fila, marca):
                continue
            self.cmb_ref.addItem(f"{NOMBRE_CATEGORIA.get(fila['categoria'], fila['categoria'])} · {fila['nombre']} "
                                 f"({fila['ref']})", fila["ref"])
        self.cmb_ref.addItem("Pieza propia (nombre y medida)…", PIEZA_PROPIA)
        i = self.cmb_ref.findData(elegido) if elegido is not None else -1
        self.cmb_ref.setCurrentIndex(max(i, 0))
        self.cmb_ref.blockSignals(False)

    def catalogo_cambiado(self) -> None:
        """Se editó el catálogo: la lista de herrajes y sus medidas, al día."""
        self.cat = catalogo_actual()
        self._llenar_refs()

    # ------------------------------------------------------------------ UI
    def _init_ui(self) -> None:
        raiz = QVBoxLayout(self)
        raiz.setContentsMargins(0, 0, 0, 0)

        f1 = QHBoxLayout()
        f1.addWidget(QLabel("Cara:"))
        self.cmb_cara = QComboBox()
        self.cmb_cara.currentIndexChanged.connect(lambda *_: self._refrescar(cambio_cara=True))
        f1.addWidget(self.cmb_cara)
        f1.addWidget(QLabel("Herraje:"))
        self.cmb_marca = QComboBox()
        self.cmb_marca.setToolTip("Mostrar sólo los herrajes de una marca")
        self.cmb_marca.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.cmb_marca.setMinimumContentsLength(12)
        self.cmb_marca.currentIndexChanged.connect(lambda *_: self._llenar_refs())
        f1.addWidget(self.cmb_marca)
        self.cmb_ref = QComboBox()
        self.cmb_ref.setMinimumContentsLength(14)
        self.cmb_ref.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self._llenar_refs()
        f1.addWidget(self.cmb_ref, 1)
        raiz.addLayout(f1)
        f1 = Flujo()
        self.btn_agregar = QPushButton("Agregar")
        self.btn_agregar.setToolTip("Agrega el herraje elegido en el centro de la cara (o hacé doble clic en la cara)")
        self.btn_agregar.clicked.connect(lambda: self.agregar())
        f1.addWidget(self.btn_agregar)
        self.btn_logo = QPushButton("Logo…")
        self.btn_logo.setToolTip("Placa de logo a partir de un dibujo .svg o .dxf")
        self.btn_logo.clicked.connect(lambda: self.agregar_logo())
        f1.addWidget(self.btn_logo)
        self.btn_conexiones = QPushButton("Panel de conexiones…")
        self.btn_conexiones.setToolTip("Varios conectores juntos (powerCON, XLR, etherCON, IEC, Schuko, pasacables) "
                                       "en fila sobre esta cara")
        self.btn_conexiones.clicked.connect(lambda: self.panel_conexiones())
        f1.addWidget(self.btn_conexiones)
        raiz.addLayout(f1)

        f2 = QHBoxLayout()
        self.sp_x, self.sp_y = _num(-10000, 10000), _num(-10000, 10000)
        self.sp_x.setToolTip("Desde el borde izquierdo de la cara, vista desde afuera, hasta lo que dice «Medir desde»")
        self.sp_y.setToolTip("Desde el borde de abajo de la cara, vista desde afuera, hasta lo que dice «Medir desde»")
        self.cmb_desde = QComboBox()
        for clave, texto in MEDIR_DESDE:
            self.cmb_desde.addItem(texto, clave)
        self.cmb_desde.setToolTip("Qué punto del herraje ubican X e Y: su centro, o el borde izquierdo y el de abajo "
                                  "de la pieza o de su calado")
        self.cmb_desde.currentIndexChanged.connect(self._desde_elegido)
        self.cmb_giro = QComboBox()
        self.cmb_giro.addItems(["0°", "90°", "180°", "270°"])
        self.chk_espejo = QCheckBox("Volteado")
        self.sp_ancho, self.sp_alto = _num(0, 5000), _num(0, 5000)
        self.sp_ancho.setToolTip("Ancho de la pieza (logos, extras y piezas propias)")
        self.sp_alto.setToolTip("Alto de la pieza (0 en un logo: según la proporción del dibujo)")
        self.cmb_modo = QComboBox()
        self.cmb_modo.addItems(["placa", "grabado"])
        self.cmb_modo.setToolTip("Logo: placa remachada o grabado sobre la madera (capa GRABADO del DXF)")
        f2b = QHBoxLayout()      # en dos filas, así entra en una pantalla de notebook
        for fila, etiqueta, w in ((f2, "Medir desde", self.cmb_desde), (f2, "X", self.sp_x), (f2, "Y", self.sp_y), (f2, "Giro", self.cmb_giro),
                                  (f2, "", self.chk_espejo), (f2b, "Ancho", self.sp_ancho), (f2b, "Alto", self.sp_alto),
                                  (f2b, "", self.cmb_modo)):
            if etiqueta:
                fila.addWidget(QLabel(etiqueta))
            fila.addWidget(w)
        f2.addStretch(1)
        f2b.addStretch(1)
        raiz.addLayout(f2)
        raiz.addLayout(f2b)
        self.sp_x.valueChanged.connect(self._editado)
        self.sp_y.valueChanged.connect(self._editado)
        self.cmb_giro.currentIndexChanged.connect(self._editado)
        self.chk_espejo.toggled.connect(self._editado)
        self.sp_ancho.valueChanged.connect(self._editado)
        self.sp_alto.valueChanged.connect(self._editado)
        self.cmb_modo.currentIndexChanged.connect(self._editado)

        f3 = Flujo()
        self.botones: Dict[str, QPushButton] = {}
        for clave, texto, ayuda, slot in (
                ("copiar", "Copiar", "Duplica el herraje al lado (Ctrl+D)", self.copiar),
                ("espejar", "Espejar", "Pone el mismo herraje, simétrico, en la cara de enfrente. En uno automático, "
                 "hace el mismo cambio (mover, girar o eliminar) en su par de enfrente",
                 self.espejar),
                ("girar", "Girar", "Gira el herraje 90° (R)", self.girar),
                ("reemplazar", "Reemplazar", "Cambia el herraje por el elegido arriba, en el mismo lugar",
                 self.reemplazar),
                ("quitar", "Quitar", "Quita el herraje, puesto a mano o automático (Supr)", self.quitar),
                ("restaurar", "Volver a lo calculado", "Deja el herraje automático elegido donde lo pone la app",
                 self.restaurar),
                ("restaurar_todos", "Restaurar todos", "Vuelve a poner todos los herrajes automáticos del case en su "
                 "posición calculada, también los eliminados", self.restaurar_todos)):
            b = QPushButton(texto)
            b.setToolTip(ayuda)
            b.clicked.connect(slot)
            f3.addWidget(b)
            self.botones[clave] = b
        self.btn_alinear = QPushButton("Alinear")
        self.btn_alinear.setToolTip("Centra el herraje elegido en su placa, lo pone a la altura de otro o reparte "
                                    "parejo los de su clase")
        self.menu_alinear = QMenu(self.btn_alinear)
        self.menu_alinear.aboutToShow.connect(self._llenar_alinear)
        self.btn_alinear.setMenu(self.menu_alinear)
        f2b.insertWidget(f2b.count() - 1, self.btn_alinear)
        self.btn_espejar_cara = QPushButton("Espejar la cara entera")
        self.btn_espejar_cara.setToolTip("Deja la cara de enfrente igual a ésta, simétrica: los herrajes a mano que "
                                         "tenga se reemplazan por los de ésta, y los de la app se corren o eliminan "
                                         "igual que sus pares. Se puede deshacer")
        self.btn_espejar_cara.clicked.connect(self.espejar_cara)
        f2b.insertWidget(f2b.count() - 1, self.btn_espejar_cara)
        self.chk_iman = QCheckBox("Imán")
        self.chk_iman.setChecked(True)
        self.chk_iman.setToolTip("Al arrastrar, se pega a la junta de cierre, al aluminio, a los ejes de la cara y a "
                                 "los otros herrajes (Alt lo suelta)")
        self.chk_iman.toggled.connect(lambda v: setattr(self.lienzo, "iman", v))
        f3.addWidget(self.chk_iman)
        f3.addWidget(QLabel("Paso"))
        self.sp_paso = _num(0.5, 100, 1)
        self.sp_paso.setValue(1)
        self.sp_paso.valueChanged.connect(lambda v: setattr(self.lienzo, "paso", v))
        f3.addWidget(self.sp_paso)
        raiz.addLayout(f3)

        self.lienzo = Lienzo2D(self)
        self.lienzo.seleccionado.connect(self._seleccionar)
        self.lienzo.movido.connect(self._movido)
        self.lienzo.moviendo.connect(self._moviendo)
        self.lienzo.doble_clic.connect(lambda x, y: self.agregar(x, y))
        raiz.addWidget(self.lienzo, 1)
        self.lbl_info = QLabel()
        self.lbl_info.setWordWrap(True)
        raiz.addWidget(self.lbl_info)

        for tecla, slot in (("Delete", self.quitar), ("Backspace", self.quitar), ("Ctrl+D", self.copiar),
                            ("R", self.girar)):
            atajo = QShortcut(QKeySequence(tecla), self.lienzo)
            atajo.setContext(Qt.WidgetShortcut)
            atajo.activated.connect(slot)
        self._mostrar_seleccion()

    # ------------------------------------------------------------ entrada
    def set_resultado(self, res: Optional[ResultadoTaller], filas: Sequence[Any], carpeta: str = "",
                      autos: Sequence[Any] = ()) -> None:
        """Lo llama la pestaña Taller después de cada cálculo."""
        self.filas_auto = [c.fila() for c in ha.cambios({"herrajes_auto": list(autos or [])}).values()]
        self.res = res
        self.carpeta = carpeta
        nuevas = [hm.Fila.de(e) for e in (filas or [])]
        self.filas = [f for f in nuevas if f is not None]
        if len(self.filas) != len(nuevas):   # filas mal escritas a mano en el .scad: se descartan
            from PySide6.QtCore import QTimer
            QTimer.singleShot(0, self._emitir)
        if self._fila() is None and self._auto() is None:
            self.sel = -1
        actual = self.cmb_cara.currentData()
        self.caras = {c.id: c for c in hm.caras(res)} if res is not None else {}
        self.cmb_cara.blockSignals(True)
        self.cmb_cara.clear()
        for cid, c in self.caras.items():
            n = sum(1 for f in self.filas if f.cara == cid)
            self.cmb_cara.addItem(c.nombre + (f"  ({n})" if n else ""), cid)
        i = self.cmb_cara.findData(actual) if actual else 0
        self.cmb_cara.setCurrentIndex(max(i, 0))
        self.cmb_cara.blockSignals(False)
        self._refrescar()

    def cara_actual(self) -> Optional[hm.Cara]:
        return self.caras.get(self.cmb_cara.currentData())

    def set_cara(self, cid: str) -> None:
        i = self.cmb_cara.findData(cid)
        if i >= 0:
            self.cmb_cara.setCurrentIndex(i)

    # ------------------------------------------------------------ dibujo
    def _formas_auto(self, c: hm.Cara, de_reglas: bool = False) -> List[Dict[str, Any]]:
        """Calados y marcas que no son de un herraje a mano: los de los herrajes que se pueden mover
        (`de_reglas`, cada uno con su id en "auto") o el resto."""
        res = self.res
        man = res.valores.get("manuales")
        propias = {id(x) for x in (man.calados + man.marcas)} if man is not None else set()
        ids = {p.id: p for p in c.paneles}
        out = []

        def rect_vista(pc, x0, y0, x1, y1):
            a = c.a_vista(*c.panel_a_cara(pc, x0, y0))
            b = c.a_vista(*c.panel_a_cara(pc, x1, y1))
            return (min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]), max(a[1], b[1]))

        for k in res.calados:
            pc = ids.get(k.panel)
            if pc is None or id(k) in propias or k.tipo == "rebaje" or bool(k.auto) != de_reglas:
                continue
            r = rect_vista(pc, k.cx - k.ancho / 2, k.cy - k.alto / 2, k.cx + k.ancho / 2, k.cy + k.alto / 2)
            out.append(dict(forma="agujero" if k.tipo.startswith("agujero") else "calado", rect=r, radio=k.radio,
                            x=(r[0] + r[2]) / 2, y=(r[1] + r[3]) / 2, nombre=k.tipo, auto=k.auto))
        for m in res.marcas:
            pc = ids.get(m.panel)
            if pc is None or id(m) in propias or bool(m.auto) != de_reglas:
                continue
            w, h = (m.ancho or 12), (m.alto or 12)
            if m.tipo in ("cierre", "bisagra", "cierre_acceso"):
                w = h = 12
            r = rect_vista(pc, m.x - w / 2, m.y - h / 2, m.x + w / 2, m.y + h / 2)
            forma = "pie" if m.tipo == "pie" else ("cruz" if w == 12 and h == 12 else "superficie")
            out.append(dict(forma=forma, rect=r, x=(r[0] + r[2]) / 2, y=(r[1] + r[3]) / 2, nombre=m.tipo, auto=m.auto))
        return out

    def _automaticos(self, c: hm.Cara) -> List[Dict[str, Any]]:
        """Los herrajes de las reglas de esta cara, para moverlos o eliminarlos."""
        reg = self.res.valores.get("herrajes_auto") if self.res is not None else None
        if reg is None:
            return []
        partes: Dict[str, List[Dict[str, Any]]] = {}
        for f in self._formas_auto(c, True):
            partes.setdefault(f["auto"], []).append(f)
        out = []
        for a in reg.items:
            p = c.panel(a.panel)
            if p is None:
                continue
            x, y = ha.en_vista(c, p, a)
            w, h = (a.h, a.w) if c.giro % 2 else (a.w, a.h)
            out.append(dict(idx=a.id, x=x, y=y, rect=(x - w / 2, y - h / 2, x + w / 2, y + h / 2), forma="auto",
                            nombre=a.nombre, partes=partes.get(a.id, []), eje=self._eje_vista(c, a), movido=a.movido,
                            calculado=ha.en_vista(c, p, a, True),
                            quitado=a.quitado, aviso=" ".join(reg.avisos.get(a.id, []))))
        return out

    @staticmethod
    def _eje_vista(c: hm.Cara, a: ha.Auto) -> str:
        """El sentido en que se corre, en la vista: "x", "y" o "" (libre)."""
        return {"x": "y", "y": "x"}.get(a.eje, "") if c.giro % 2 else a.eje

    def _formas_manuales(self, c: hm.Cara) -> List[Dict[str, Any]]:
        man = self.res.valores.get("manuales") if self.res is not None else None
        if man is None:
            return []
        out = []
        for col in man.colocados:
            if col.cara != c.id:
                continue
            agujeros, interior = [], []
            for k in col.calados:
                if (k.tipo.startswith("agujero") or k.tipo.startswith("conector")) and col.panel:
                    pc = c.panel(col.panel)
                    a = c.a_vista(*c.panel_a_cara(pc, k.cx - k.ancho / 2, k.cy - k.alto / 2))
                    b = c.a_vista(*c.panel_a_cara(pc, k.cx + k.ancho / 2, k.cy + k.alto / 2))
                    r = (min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]), max(a[1], b[1]))
                    if k.tipo.startswith("agujero"):
                        agujeros.append(r)
                    else:       # calado del conector, dentro de su brida
                        interior.append((r, k.radio))
            calados = []
            for k in col.calados:
                pc = None if k.tipo.startswith("agujero") else c.panel(k.panel)
                if pc is not None:
                    a = c.a_vista(*c.panel_a_cara(pc, k.cx - k.ancho / 2, k.cy - k.alto / 2))
                    b = c.a_vista(*c.panel_a_cara(pc, k.cx + k.ancho / 2, k.cy + k.alto / 2))
                    calados.append((min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]), max(a[1], b[1])))
            out.append(dict(idx=col.indice, x=col.x, y=col.y, rect=col.rect_vista, forma=col.forma, calados=calados,
                            lineas=col.lineas, nombre=col.nombre, aviso=" ".join(col.avisos), agujeros=agujeros,
                            interior=interior,
                            radio=float(col.datos.get("radio", 0)) if col.forma == "calado" else 0))
        return out

    def _refrescar(self, cambio_cara: bool = False) -> None:
        c = self.cara_actual()
        if cambio_cara:
            f, a = self._fila(), self._auto()
            if not (c is not None and (f.cara == c.id if f is not None else a is not None and c.panel(a.panel) is not None)):
                self.sel = -1
        if c is None or self.res is None:
            self.lienzo.set_datos(None, [], [], -1)
        else:
            self.lienzo.set_datos(c, self._formas_auto(c), self._formas_manuales(c), self.sel, self._automaticos(c))
        enfrente = self.caras.get(hm.opuesta(c.id) or "") if c is not None else None
        self.btn_espejar_cara.setEnabled(enfrente is not None)
        self._mostrar_seleccion()

    def _corrimiento(self) -> Tuple[float, float]:
        """De lo que muestran X e Y al centro del herraje elegido."""
        f = self.lienzo._item(self.sel)
        if f is None:
            return 0.0, 0.0
        x, y = punto_medido(f, self.cmb_desde.currentData())
        return f["x"] - x, f["y"] - y

    def _desde_elegido(self, _i: int = 0) -> None:
        self.lienzo.desde = self.cmb_desde.currentData()
        self.lienzo.update()
        self._mostrar_seleccion()

    def _mostrar_seleccion(self) -> None:
        f, a = self._fila(), self._auto()
        self.btn_alinear.setEnabled(f is not None or (a is not None and not a.quitado))
        for w in (self.sp_x, self.sp_y, self.cmb_giro, self.chk_espejo, self.sp_ancho, self.sp_alto, self.cmb_modo):
            w.blockSignals(True)
        try:
            for b in self.botones.values():
                b.setEnabled(f is not None)
            for w in (self.sp_x, self.sp_y, self.cmb_giro, self.chk_espejo, self.sp_ancho, self.sp_alto, self.cmb_modo):
                w.setEnabled(f is not None)
            self.botones["restaurar"].setEnabled(a is not None and a.tocado)
            self.botones["restaurar_todos"].setEnabled(bool(self.filas_auto))
            if a is not None:
                self._mostrar_auto(a)
                return
            col = self._colocado(self.sel)
            if f is None:
                n = len([x for x in self.filas if x.cara == self.cmb_cara.currentData()])
                self.lbl_info.setText(
                    "Elegí un herraje y tocá «Agregar» (o doble clic en la cara). Arrastralo para moverlo: se pega a "
                    "la junta de cierre, al borde del aluminio y a los otros herrajes. Flechas: 1 mm (Mayús: 10 mm). "
                    "Los que pone la app (en gris) también se arrastran, y se eliminan con Supr."
                    + (f" Cambiados en este case: {len(self.filas_auto)}." if self.filas_auto else "")
                    + (f" En esta cara hay {n} a mano." if n else ""))
                return
            x, y = (col.x, col.y) if col is not None else (f.x, f.y)
            cx, cy = self._corrimiento()
            self.sp_x.setValue(x - cx)
            self.sp_y.setValue(y - cy)
            self.cmb_giro.setCurrentIndex(f.giro // 90)
            self.chk_espejo.setChecked(f.espejo)
            self.sp_ancho.setValue(f.ancho if f.ancho else (col.ancho if col is not None and f.giro % 180 == 0 else
                                                           (col.alto if col is not None else 0)))
            self.sp_alto.setValue(f.alto)
            self.cmb_modo.setCurrentText(f.modo)
            libre = col is not None and col.forma in ("logo", "superficie", "manija_sup")
            self.sp_ancho.setEnabled(libre)
            self.sp_alto.setEnabled(libre)
            self.cmb_modo.setEnabled(f.ref == "logo")
            self.chk_espejo.setEnabled(f.ref == "logo")
            if col is not None and col.forma == "junta":
                # se mueve sólo a lo largo de la junta (en un rack la junta se ve vertical)
                c = self.caras.get(f.cara)
                (self.sp_x if c is not None and c.giro % 2 else self.sp_y).setEnabled(False)
                self.cmb_giro.setEnabled(False)
            self.lbl_info.setText(self._texto_info(f, col, x, y))
        finally:
            for w in (self.sp_x, self.sp_y, self.cmb_giro, self.chk_espejo, self.sp_ancho, self.sp_alto, self.cmb_modo):
                w.blockSignals(False)

    def _mostrar_auto(self, a: ha.Auto) -> None:
        """Los datos y botones de un herraje de las reglas."""
        c = self.cara_actual()
        p = c.panel(a.panel) if c is not None else None
        if p is None:
            return
        x, y = ha.en_vista(c, p, a)
        cx, cy = self._corrimiento()
        self.sp_x.setValue(x - cx)
        self.sp_y.setValue(y - cy)
        eje = self._eje_vista(c, a)
        self.sp_x.setEnabled(not a.quitado and eje != "y")
        self.sp_y.setEnabled(not a.quitado and eje != "x")
        self.cmb_giro.setCurrentIndex(1 if a.girado else 0)
        self.chk_espejo.setChecked(False)
        w, h = (a.h, a.w) if c.giro % 2 else (a.w, a.h)
        self.sp_ancho.setValue(w)
        self.sp_alto.setValue(h)
        propio = a.copiable and self.cat.existe(a.ref)
        par = ha.igualar_enfrente(list(self.caras.values()), a, self.res.valores["herrajes_auto"].items) is not None
        for clave, ok in (("copiar", propio and not a.quitado), ("espejar", par),
                          ("girar", a.tipo == "manija" and not a.quitado),
                          ("reemplazar", a.copiable and not a.quitado), ("quitar", not a.quitado)):
            self.botones[clave].setEnabled(ok)
        self.lbl_info.setText(self._texto_auto(a, c, p, x, y))

    def _texto_auto(self, a: ha.Auto, c: hm.Cara, p: Any, x: float, y: float) -> str:
        nombre = self.cat.nombre(a.ref) if self.cat.existe(a.ref) else ""
        partes = [f"<b>{a.nombre}</b>" + (f" · {nombre}" if nombre else "") + " (lo pone la app)"]
        if a.quitado:
            partes.append("eliminado: no va en el case. «Volver a lo calculado» lo pone de nuevo")
            return " · ".join(partes)
        partes.append(f"centro a {fmt(round(x, 1))} mm de la izquierda y {fmt(round(y, 1))} mm de abajo")
        x0, y0 = ha.en_vista(c, p, a, True)
        if abs(x - x0) >= 0.05 or abs(y - y0) >= 0.05:
            partes.append(f"corrido {fmt(round(x - x0, 1))} mm a lo ancho y {fmt(round(y - y0, 1))} mm a lo alto de "
                          "su posición calculada; si cambia la medida del case, conserva ese corrimiento")
        if a.eje:
            partes.append("se corre sólo a lo largo de su junta")
        txt = " · ".join(partes)
        avisos = self.res.valores["herrajes_auto"].avisos.get(a.id, [])
        if avisos:
            txt += f"<br><span style='color:{C_ROJO}'>" + "<br>".join(aviso(a, C_ROJO) for a in avisos) + "</span>"
        return txt

    def _texto_info(self, f: hm.Fila, col, x: float, y: float) -> str:
        c = self.cara_actual()
        partes = [f"<b>{col.nombre if col is not None else f.ref}</b>"]
        if c is not None:
            partes.append(f"centro a {fmt(round(x, 1))} mm de la izquierda y {fmt(round(y, 1))} mm de abajo "
                          f"(a {fmt(round(c.ancho - x, 1))} de la derecha, {fmt(round(c.alto - y, 1))} de arriba)")
            d = distancia_junta(c, x, y)
            if d is not None and (col is None or col.forma != "junta"):
                partes.append(f"a {fmt(round(d[0], 1))} mm de la junta de cierre")
        if col is not None and col.forma == "junta":
            partes.append("centrado en la junta de cierre (va en el cuerpo y en la tapa)")
        if col is not None and col.panel:
            nombre = next((p.nombre for p in self.res.paneles if p.id == col.panel), col.panel)
            partes.append(f"en {nombre}: {fmt(round(col.px, 1))}, {fmt(round(col.py, 1))} desde su esquina")
        txt = " · ".join(partes)
        if col is not None and col.avisos:
            txt += f"<br><span style='color:{C_ROJO}'>" + "<br>".join(aviso(a, C_ROJO) for a in col.avisos) + "</span>"
        return txt

    def _fila(self) -> Optional[hm.Fila]:
        """La fila elegida, si es un herraje a mano."""
        return self.filas[self.sel] if isinstance(self.sel, int) and 0 <= self.sel < len(self.filas) else None

    def _auto(self, idx: Any = None) -> Optional[ha.Auto]:
        """El herraje de las reglas elegido (o el de ese id)."""
        reg = self.res.valores.get("herrajes_auto") if self.res is not None else None
        idx = self.sel if idx is None else idx
        return reg.item(idx) if reg is not None and isinstance(idx, str) else None

    def _colocado(self, idx: Any):
        man = self.res.valores.get("manuales") if self.res is not None else None
        if man is None or not isinstance(idx, int) or idx < 0:
            return None
        return next((c for c in man.colocados if c.indice == idx), None)

    # ----------------------------------------------------------- acciones
    def _emitir(self) -> None:
        self.cambiado.emit([f.lista() for f in self.filas], [list(f) for f in self.filas_auto])

    def _cambiar_auto(self, cambio: ha.Cambio) -> None:
        self.filas_auto = ha.poner(self.filas_auto, cambio)

    def _fila_desde(self, a: ha.Auto, ref: str) -> Optional[hm.Fila]:
        """Un herraje a mano con ese artículo, en el lugar y la posición del automático."""
        c = self.cara_actual()
        p = c.panel(a.panel) if c is not None else None
        if p is None:
            return None
        x, y = ha.en_vista(c, p, a)
        f = hm.Fila(ref, c.id, round(x, 2), round(y, 2))
        if a.tipo == "manija":      # parada o acostada, como está
            _, w0, h0, _ = hm._medidas(self.cat, f, self.cat.categoria(ref))
            w, h = (a.h, a.w) if c.giro % 2 else (a.w, a.h)
            if abs(w0 - h0) > 1 and abs(w - h) > 1 and (w0 > h0) != (w > h):
                f.giro = 90
        return f

    def _seleccionar(self, idx: Any) -> None:
        self.sel = idx
        self._mostrar_seleccion()

    def _moviendo(self, idx: Any, x: float, y: float) -> None:
        a = self._auto(idx)
        if a is not None:
            c = self.cara_actual()
            self.lbl_info.setText(self._texto_auto(a, c, c.panel(a.panel), x, y))
            return
        f = self.filas[idx] if 0 <= idx < len(self.filas) else None
        if f is not None:
            self.lbl_info.setText(self._texto_info(f, None, x, y))

    def _movido(self, idx: Any, x: float, y: float) -> None:
        if self._auto(idx) is not None or 0 <= idx < len(self.filas):
            self.sel = idx
            self._mover(idx, x, y)
            self._emitir()

    def _mover(self, idx: Any, x: float, y: float) -> None:
        a = self._auto(idx)
        if a is not None:
            c = self.cara_actual()
            self._cambiar_auto(ha.cambio_para(c, c.panel(a.panel), a, x, y))
        else:
            self.filas[idx] = replace(self.filas[idx], x=round(x, 2), y=round(y, 2))

    # --------------------------------------------------- alinear y espejar todo
    def _de_la_cara(self) -> List[Dict[str, Any]]:
        """Los herrajes de la cara actual, a mano y de la app (sin los eliminados)."""
        return [f for f in self.lienzo.autos + self.lienzo.manuales if not f.get("quitado")]

    def _clase(self, idx: Any) -> str:
        a = self._auto(idx)
        if a is not None:
            return "cierre" if a.tipo == "cierre_acceso" else a.tipo
        col = self._colocado(idx)
        return col.categoria if col is not None and col.categoria not in ("", "otro") else f"fila:{self.filas[idx].ref}"

    def iguales(self) -> List[Dict[str, Any]]:
        """Los herrajes de esta cara de la misma clase que el elegido."""
        if not self.elegido:
            return []
        clase = self._clase(self.sel)
        return [f for f in self._de_la_cara() if self._clase(f["idx"]) == clase]

    def _llenar_alinear(self) -> None:
        m = self.menu_alinear
        m.clear()
        for eje, texto in (("x", "Centrar en la placa, a lo ancho"), ("y", "Centrar en la placa, a lo alto")):
            m.addAction(texto, lambda e=eje: self.centrar(e))
        otros = [f for f in self._de_la_cara() if f["idx"] != self.sel]
        for eje, texto in (("y", "A la misma altura que"), ("x", "En la misma vertical que")):
            sub = m.addMenu(texto)
            sub.setEnabled(bool(otros))
            for f in otros:
                sub.addAction(f"{f['nombre']} ({fmt(round(f['x'], 1))}; {fmt(round(f['y'], 1))})",
                              lambda e=eje, i=f["idx"]: self.alinear_con(i, e))
        n = len(self.iguales())
        for eje, texto in (("x", "a lo ancho"), ("y", "a lo alto")):
            a = m.addAction(f"Repartir parejo {texto} los {n} de su clase" if n > 2 else f"Repartir parejo {texto}",
                            lambda e=eje: self.repartir(e))
            a.setEnabled(n > 2)
            a.setToolTip("Los de las puntas quedan donde están y los del medio se reparten con la misma distancia")

    def centrar(self, eje: str) -> None:
        """Lleva el herraje elegido al medio de su placa ("x": a lo ancho, "y": a lo alto)."""
        c, f = self.cara_actual(), self.lienzo._item(self.sel)
        if c is None or f is None:
            return
        a = self._auto()
        p = c.panel(a.panel) if a is not None else c.panel_en(*c.a_cara(f["x"], f["y"]))
        r = c.rect_a_vista(c.rect_panel(p)) if p is not None else (0, 0, c.ancho, c.alto)
        medio = ((r[0] + r[2]) / 2, (r[1] + r[3]) / 2)
        self._movido(self.sel, medio[0] if eje == "x" else f["x"], medio[1] if eje == "y" else f["y"])

    def alinear_con(self, idx: Any, eje: str) -> None:
        """Pone el herraje elegido a la altura de otro (eje "y") o en su misma vertical (eje "x")."""
        f, g = self.lienzo._item(self.sel), self.lienzo._item(idx)
        if f is not None and g is not None:
            self._movido(self.sel, g["x"] if eje == "x" else f["x"], g["y"] if eje == "y" else f["y"])

    def repartir(self, eje: str) -> None:
        """Reparte parejo los de la misma clase que el elegido, entre los dos de las puntas."""
        fs = sorted(self.iguales(), key=lambda f: f[eje])
        if len(fs) < 3:
            return
        v0, paso = fs[0][eje], (fs[-1][eje] - fs[0][eje]) / (len(fs) - 1)
        for i, f in enumerate(fs[1:-1], 1):
            v = v0 + paso * i
            self._mover(f["idx"], v if eje == "x" else f["x"], v if eje == "y" else f["y"])
        self._emitir()

    def espejar_cara(self) -> None:
        """Deja la cara de enfrente simétrica a ésta: los herrajes a mano y los cambios en los de la app."""
        c = self.cara_actual()
        enfrente = hm.opuesta(c.id) if c is not None else None
        if enfrente not in self.caras:
            return
        propias = [f for f in self.filas if f.cara == c.id]
        self.filas = [f for f in self.filas if f.cara != enfrente] + [hm.espejar(f, c) for f in propias]
        items = self.res.valores["herrajes_auto"].items if "herrajes_auto" in self.res.valores else []
        for a in items:
            if c.panel(a.panel) is not None:
                cambio = ha.igualar_enfrente(list(self.caras.values()), a, items)
                if cambio is not None:
                    self._cambiar_auto(cambio)
        self.sel = -1
        self._emitir()
        self.set_cara(enfrente)

    def _editado(self, *_args) -> None:
        cx, cy = self._corrimiento()
        x, y = self.sp_x.value() + cx, self.sp_y.value() + cy
        if self._auto() is not None:
            self._movido(self.sel, x, y)
            return
        f = self._fila()
        if f is None:
            return
        col = self._colocado(self.sel)
        libre = col is not None and col.forma in ("logo", "superficie", "manija_sup")
        self.filas[self.sel] = replace(
            f, x=f.x if abs(x - f.x) < 0.051 else round(x, 2), y=f.y if abs(y - f.y) < 0.051 else round(y, 2), giro=self.cmb_giro.currentIndex() * 90,
            espejo=self.chk_espejo.isChecked(), ancho=self.sp_ancho.value() if libre else f.ancho,
            alto=self.sp_alto.value() if libre else f.alto, modo=self.cmb_modo.currentText())
        self._emitir()

    def agregar(self, x: Optional[float] = None, y: Optional[float] = None, ref: Optional[str] = None) -> None:
        c = self.cara_actual()
        if c is None:
            return
        ref = ref or self.cmb_ref.currentData()
        ancho = alto = 0.0
        if ref == PIEZA_PROPIA:
            nombre, ok = QInputDialog.getText(self, "Pieza propia", "Nombre de la pieza (va a la lista de materiales):")
            if not ok or not nombre.strip():
                return
            ref, ancho, alto = nombre.strip(), 50.0, 50.0
        x = c.ancho / 2 if x is None else x
        y = c.alto / 2 if y is None else y
        self.filas.append(hm.Fila(ref, c.id, round(x, 2), round(y, 2), ancho=ancho, alto=alto))
        self.sel = len(self.filas) - 1
        self._emitir()

    def panel_conexiones(self, refs: Optional[Sequence[str]] = None, separacion: float = 6.0,
                         vertical: bool = False) -> int:
        """Agrega varios conectores en fila (con el diálogo si no se pasan `refs`); devuelve cuántos."""
        c = self.cara_actual()
        if c is None:
            return 0
        if refs is None:
            if not conectores(self.cat):
                self.lbl_info.setText("No hay conectores en el catálogo (categoría «Conectores y energía»).")
                return 0
            dlg = DialogoPanelConexiones(self.cat, self)
            if dlg.exec() != QDialog.Accepted:
                return 0
            refs, separacion, vertical = dlg.refs(), dlg.sp_sep.value(), dlg.cmb_dir.currentIndex() == 1
        if not refs:
            return 0
        f = self._fila()
        if f is not None and f.cara != c.id:
            f = None
        x, y = (f.x, f.y) if f is not None else (c.ancho / 2, c.alto / 2)
        for ref, cx, cy in fila_de_conectores(self.cat, refs, x, y, separacion, vertical):
            self.filas.append(hm.Fila(ref, c.id, cx, cy))
        self.sel = len(self.filas) - 1
        self._emitir()
        return len(refs)

    def agregar_logo(self, ruta: Optional[str] = None, ancho: float = 150.0) -> None:
        c = self.cara_actual()
        if c is None:
            return
        if not ruta:
            ruta, _ = QFileDialog.getOpenFileName(self, "Dibujo del logo", self.carpeta,
                                                  "Dibujos vectoriales (*.svg *.dxf)")
        if not ruta:
            return
        guardar = ruta
        if self.carpeta:
            try:
                rel = os.path.relpath(ruta, self.carpeta)
                if not rel.startswith(".."):
                    guardar = rel.replace(os.sep, "/")
            except ValueError:   # otra unidad en Windows
                pass
        self.filas.append(hm.Fila("logo", c.id, round(c.ancho / 2, 2), round(c.alto / 2, 2), ancho=ancho,
                                  archivo=guardar))
        self.sel = len(self.filas) - 1
        self._emitir()

    def copiar(self) -> None:
        a = self._auto()
        if a is not None:           # la copia es un herraje a mano
            f = self._fila_desde(a, a.ref) if a.copiable and not a.quitado and self.cat.existe(a.ref) else None
            if f is not None:
                c = self.cara_actual()
                w, h = (a.h, a.w) if c.giro % 2 else (a.w, a.h)
                if self._eje_vista(c, a) == "y":
                    f.y = round(f.y + h + 20 if f.y + h + 20 < c.alto else f.y - h - 20, 2)
                else:
                    f.x = round(f.x + w + 20 if f.x + w + 20 < c.ancho else f.x - w - 20, 2)
                self.filas.append(f)
                self.sel = len(self.filas) - 1
                self._emitir()
            return
        f = self._fila()
        if f is None:
            return
        c = self.caras.get(f.cara)
        col = self._colocado(self.sel)
        if col is not None and col.forma == "junta" and c is not None and c.giro % 2:
            paso = col.alto + 20     # junta vertical en la vista: se copia hacia arriba o abajo
            y = col.y + paso if col.y + paso < c.alto else col.y - paso
            self.filas.append(replace(f, x=round(col.x, 2), y=round(y, 2)))
        else:
            paso = (col.ancho if col is not None else 40) + 20
            x = f.x + paso if c is None or f.x + paso < c.ancho else f.x - paso
            self.filas.append(replace(f, x=round(x, 2)))
        self.sel = len(self.filas) - 1
        self._emitir()

    def espejar(self) -> None:
        a = self._auto()
        if a is not None:           # el mismo cambio en el de la cara de enfrente
            cambio = ha.igualar_enfrente(list(self.caras.values()), a, self.res.valores["herrajes_auto"].items)
            if cambio is not None:
                self._cambiar_auto(cambio)
                self._emitir()
            return
        f = self._fila()
        if f is None:
            return
        c = self.caras.get(f.cara)
        if c is None:
            return
        nueva = hm.espejar(f, c)
        self.filas.append(nueva)
        self.sel = len(self.filas) - 1
        self._emitir()
        self.set_cara(nueva.cara)

    def girar(self) -> None:
        a = self._auto()
        if a is not None:
            if a.tipo == "manija" and not a.quitado:
                self._cambiar_auto(ha.Cambio(a.id, a.dx, a.dy, girar=not a.girado))
                self._emitir()
            return
        f = self._fila()
        if f is not None:
            self.filas[self.sel] = replace(f, giro=(f.giro + 90) % 360)
            self._emitir()

    def elegir(self, pid: str) -> bool:
        """Elige un herraje por su id de la vista 3D (el de herrajes_auto.py o "mano:<fila>") y va a su cara."""
        idx: Any = pid
        if pid.startswith("mano:"):
            idx = int(pid[5:])
            col = self._colocado(idx)
            if col is None or not 0 <= idx < len(self.filas):
                return False
            cara = col.cara
        else:
            a = self._auto(pid)
            c, _p = ha.cara_de(list(self.caras.values()), a) if a is not None else (None, None)
            if c is None:
                return False
            cara = c.id
        self.sel = idx
        self.set_cara(cara)
        self._refrescar()
        return True

    @property
    def elegido(self) -> str:
        """El id, para la vista 3D, del herraje elegido ("" = ninguno)."""
        if self._auto() is not None:
            return self.sel
        return f"mano:{self.sel}" if self._fila() is not None else ""

    def mover_a(self, x: float, y: float) -> None:
        """Lugar nuevo del herraje elegido en la vista de su cara (del punto que dice «Medir desde»)."""
        if self.elegido:
            cx, cy = self._corrimiento()
            self._movido(self.sel, x + cx, y + cy)

    def opciones_reemplazo(self) -> Tuple[str, List[Tuple[str, str]]]:
        """(artículo del herraje elegido, los del catálogo de su misma clase)."""
        a, f = self._auto(), self._fila()
        ref = a.ref if a is not None else (f.ref if f is not None else "")
        if self.cat.existe(ref):
            cats = {self.cat.categoria(ref)}
        else:
            cats = {{"cierre_acceso": "cierre"}.get(a.tipo, a.tipo)} if a is not None else set()
        filas = [x for x in hm.catalogo_colocable(self.cat) if not cats or x["categoria"] in cats]
        return ref, [(x["ref"], f"{x['nombre']} ({x['ref']})") for x in filas]

    def reemplazar(self, ref: str = "") -> None:
        ref = ref or self.cmb_ref.currentData()
        a = self._auto()
        if a is not None and ref != PIEZA_PROPIA:       # sale el automático y va el otro, a mano, en su lugar
            nueva = self._fila_desde(a, ref) if a.copiable and not a.quitado else None
            if nueva is not None:
                self._cambiar_auto(ha.Cambio(a.id, quitar=True))
                self.filas.append(nueva)
                self.sel = len(self.filas) - 1
                self._emitir()
            return
        f = self._fila()
        if f is None or ref == PIEZA_PROPIA:
            return
        self.filas[self.sel] = replace(f, ref=ref, ancho=0.0, alto=0.0, archivo="", modo="placa")
        self._emitir()

    def quitar(self) -> None:
        a = self._auto()
        if a is not None:           # queda elegido, para poder volver atrás
            if not a.quitado:
                self._cambiar_auto(ha.Cambio(a.id, quitar=True))
                self._emitir()
            return
        if self._fila() is not None:
            del self.filas[self.sel]
            self.sel = -1
            self._emitir()

    def restaurar(self) -> None:
        a = self._auto()
        if a is not None and a.tocado:
            self._cambiar_auto(ha.Cambio(a.id))
            self._emitir()

    def restaurar_todos(self) -> None:
        if self.filas_auto:
            self.filas_auto = []
            self._emitir()
