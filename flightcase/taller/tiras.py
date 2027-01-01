"""Tiras de madera por fuera de una cara, para atornillar las ruedas o reforzarla (hasta 3 por cara).

El parámetro ``tiras`` es una lista de filas ``[cara, cantidad, ancho, espesor, sentido, distancia, material]``:

- ``cara``: "abajo", "trasera", "frente", "izq", "der" o "arriba", con el case parado como se usa.
- ``cantidad``: 1 a 3. Con 2 o 3, las de las puntas van debajo de las ruedas de esa cara, si hay.
- ``ancho``: 0 = la placa de la rueda más 20 mm (100 si no hay ruedas en esa cara).
- ``sentido``: "largo" (a lo largo del lado más largo de la placa) o "corto".
- ``distancia``: del borde de la placa al centro de las tiras de las puntas; 0 = automática.

Cada tira llega hasta el aluminio. Sale en la lista de corte, con sus tornillos y su marca en la placa. Una
rueda que queda entera sobre una tira se corre lo que mide la tira. No está en flightcase.scad.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple

CARAS = {"abajo": (0, 0, -1), "arriba": (0, 0, 1), "trasera": (0, 1, 0), "frente": (0, -1, 0), "izq": (-1, 0, 0),
         "der": (1, 0, 0)}
NOMBRE_CARA = {"abajo": "de abajo", "arriba": "de arriba", "trasera": "de atrás", "frente": "de adelante",
               "izq": "de la izquierda", "der": "de la derecha"}
SENTIDOS = ("largo", "corto")
MAXIMO = 3
LUZ = 2.0               # aire entre la tira y el aluminio
PASO_TORNILLOS = 300.0
LARGO_MINIMO = 100.0


@dataclass
class Resultado:
    extras: List[list] = field(default_factory=list)        # [nombre, largo, ancho, esp, cant, material]
    herrajes: List[list] = field(default_factory=list)
    calados: List[Any] = field(default_factory=list)
    marcas: List[Any] = field(default_factory=list)
    avisos: List[str] = field(default_factory=list)
    espesores: Dict[str, float] = field(default_factory=dict)   # panel -> espesor de sus tiras
    ruedas: Dict[str, float] = field(default_factory=dict)      # rueda ("rueda:0", "mano:3") -> espesor de su tira


def _num(v: Any, defecto: float) -> float:
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else defecto


def filas(P: Dict[str, Any]) -> List[Tuple[str, int, float, float, str, float, str]]:
    out = []
    for f in P.get("tiras") or []:
        if isinstance(f, list) and f and isinstance(f[0], str) and f[0].strip():
            f = list(f) + [None] * (7 - len(f))
            out.append((f[0].strip(), int(_num(f[1], 2)), _num(f[2], 0), _num(f[3], 18), str(f[4] or "largo").strip(),
                        _num(f[5], 0), str(f[6] or "").strip()))
    return out


def _libre(a: float, b: float, tapados: Sequence[Tuple[float, float]]) -> Tuple[float, float]:
    """El tramo más largo de [a, b] que no tapa nada."""
    mejor, desde = (a, a), a
    for x0, x1 in sorted(tapados) + [(b, b)]:
        if min(x0, b) - desde > mejor[1] - mejor[0]:
            mejor = (desde, min(x0, b))
        desde = max(desde, x1)
    return mejor


def calcular(P: Dict[str, Any], geo: Dict[str, Any], paneles: Sequence[Any], X: float, Y: float, Z: float, auto: Any,
             manuales: Any, placa_esp: float, placa_material: str) -> Resultado:
    from . import herrajes_auto as ha
    from . import herrajes_manuales as hm
    from .modelo import Calado, Marca, fmt, s
    from .ruedas_canto import _girar
    R = Resultado()
    pedidas = filas(P)
    if not pedidas:
        return R
    girar = _girar(geo)
    caras = hm.caras_de(geo, paneles, X, Y, Z)
    normal = {c["id"]: tuple(girar(tuple(-v for v in c["n"]))) for c in geo["colocaciones"]}
    hechas: set = set()
    tornillos: Dict[int, int] = {}
    for clave, n, ancho, esp, sentido, dist, material in pedidas:
        donde = NOMBRE_CARA.get(clave, "")
        if clave not in CARAS:
            R.avisos.append(s("Tiras de madera: la cara «", clave, "» no existe (", ", ".join(CARAS), ")."))
            continue
        if clave in hechas:
            R.avisos.append(s("Tiras de madera: la cara ", donde, " está dos veces; vale la primera fila."))
            continue
        if esp <= 0 or ancho < 0 or n < 1:
            R.avisos.append(s("Tiras de madera de la cara ", donde, ": cantidad y espesor tienen que ser mayores que 0."))
            continue
        if n > MAXIMO:
            R.avisos.append(s("Tiras de madera: van hasta ", MAXIMO, " por cara; en la ", donde, " pusiste ", n, "."))
            n = MAXIMO
        if clave == "abajo" and geo.get("base"):
            R.avisos.append("El case lleva base de ruedas: las tiras de madera de abajo no se ponen.")
            continue
        apunta = [(c, p) for c in caras for p in c.paneles
                  if sum(a * b for a, b in zip(normal.get(p.id, (0, 0, 0)), CARAS[clave])) > 0.99]
        if not apunta:
            R.avisos.append(s("Este case no tiene una placa derecha en la cara ", donde, ": no lleva tiras de madera."))
            continue
        hechas.add(clave)
        cara, p = max(apunta, key=lambda q: q[1].ancho * q[1].alto)
        r = cara.rect_panel(p)
        i = 0 if (r[2] - r[0] >= r[3] - r[1]) == (sentido != "corto") else 1      # eje a lo largo de la tira
        if sentido not in SENTIDOS:
            R.avisos.append(s("Tiras de madera: el sentido «", sentido, "» no existe (largo o corto); uso largo."))
        j = 1 - i
        # ---- ruedas y demás herrajes de esa placa ----
        ruedas: Dict[str, tuple] = {}
        otros: List[Tuple[str, tuple]] = []
        for a in auto.items if auto is not None else []:
            if a.panel == p.id and not a.quitado:
                q = ha._rect_cara(cara, p, a)
                if a.tipo == "rueda":
                    ruedas[a.id] = q
                elif a.tipo not in ("cierre", "bisagra", "cierre_acceso"):
                    otros.append((a.nombre.lower(), q))
        for c in manuales.colocados if manuales is not None else []:
            if c.panel == p.id:
                a_, b_ = (cara.panel_a_cara(p, c.px + k * c.pw / 2, c.py + k * c.ph / 2) for k in (-1, 1))
                q = (min(a_[0], b_[0]), min(a_[1], b_[1]), max(a_[0], b_[0]), max(a_[1], b_[1]))
                if c.forma == "rueda":
                    ruedas[f"mano:{c.indice}"] = q
                else:
                    otros.append((c.nombre, q))
        if not ancho:
            ancho = math.ceil(max(q[j + 2] - q[j] for q in ruedas.values()) + 20) if ruedas else 100.0
        # ---- dónde va cada una ----
        lineas = [(q[j] + q[j + 2]) / 2 for q in ruedas.values()]
        if dist > 0:
            lo, hi = r[j] + dist, r[j + 2] - dist
        elif lineas and max(lineas) - min(lineas) >= ancho:
            lo, hi = min(lineas), max(lineas)
        else:
            m = min(geo["esq_pata"] + 10 + ancho / 2, (r[j + 2] - r[j]) / 2)
            lo, hi = r[j] + m, r[j + 2] - m
        medio = (r[j] + r[j + 2]) / 2
        centros = ([lo if dist > 0 else medio] if n == 1 else [lo, hi] if n == 2 else [lo, (lo + hi) / 2, hi])
        if n > 1 and (hi - lo) / (n - 1) < ancho - 0.01:
            R.avisos.append(s("En la cara ", donde, " no entran ", n, " tiras de madera de ", fmt(round(ancho, 1)),
                              " mm: hacelas más angostas o poné menos."))
            continue
        puestas = []
        for c in centros:
            c0, c1 = c - ancho / 2, c + ancho / 2
            tapados = [(q[i], q[i + 2]) for q in cara.aluminio if q[j] < c1 - 0.5 and q[j + 2] > c0 + 0.5]
            a0, a1 = _libre(r[i], r[i + 2], tapados)
            a0, a1 = a0 + LUZ, a1 - LUZ
            if c0 < r[j] - 0.01 or c1 > r[j + 2] + 0.01 or a1 - a0 < LARGO_MINIMO:
                R.avisos.append(s("Una tira de madera de la cara ", donde, " no entra entre el aluminio: cambiá el ancho, "
                                  "el sentido o la distancia al borde."))
                continue
            puestas.append((a0, c0, a1, c1) if i == 0 else (c0, a0, c1, a1))
        for t in puestas:
            (xa, ya), (xb, yb) = cara.cara_a_panel(p, t[0], t[1]), cara.cara_a_panel(p, t[2], t[3])
            R.marcas.append(Marca(p.id, "tira", (xa + xb) / 2, (ya + yb) / 2, abs(xb - xa), abs(yb - ya), "tira de madera"))
            R.espesores[p.id] = esp
            largo, centro = t[i + 2] - t[i], (t[j] + t[j + 2]) / 2
            n_t = max(2, math.ceil(largo / PASO_TORNILLOS) + 1)
            for k in range(n_t):
                x = t[i] + 25 + k * (largo - 50) / (n_t - 1)
                if any(q[i] - 8 < x < q[i + 2] + 8 and q[j] - 8 < centro < q[j + 2] + 8 for q in ruedas.values()):
                    continue            # ahí ya la sujetan los bulones de la rueda
                px, py = cara.cara_a_panel(p, *((x, centro) if i == 0 else (centro, x)))
                R.calados.append(Calado(p.id, "agujero a mano", px, py, 5.0, 5.0, 2.5))
                lt = 5 * math.ceil((placa_esp + 0.7 * esp) / 5)
                tornillos[lt] = tornillos.get(lt, 0) + 1
            for nombre, q in otros:
                if hm._solapa(t, q):
                    R.avisos.append(s("Una tira de madera de la cara ", donde, " pisa ", nombre, ". Cambiá su lugar o el de "
                                      "la tira."))
            for id_, q in ruedas.items():
                if hm._dentro(q, t, 0.5):
                    R.ruedas[id_] = esp
                elif hm._solapa(q, t):
                    R.avisos.append(s("Una rueda de la cara ", donde, " queda a medias sobre una tira de madera: la tira tiene "
                                      "que ser más ancha que la placa de la rueda, o correrse."))
            mat = material or (placa_material if abs(esp - placa_esp) < 0.01 else s("Multilaminado ", esp, " mm"))
            fila = ["Tira de madera", round(largo, 1), round(ancho, 1), esp, 1, mat]
            igual = next((e for e in R.extras if e[:4] + e[5:] == fila[:4] + fila[5:]), None)
            if igual:
                igual[4] += 1
            else:
                R.extras.append(fila)
        sobre = [id_ in R.ruedas for id_ in ruedas]
        if any(sobre) and not all(sobre):
            R.avisos.append(s("En la cara ", donde, " hay ruedas sobre las tiras de madera y otras directo en la placa: "
                              "quedan a distinta altura."))
    for lt, n in tornillos.items():
        R.herrajes.append(["Tornillo para madera Ø5", n, s(lt, " mm, de adentro del case hacia las tiras de madera"), ""])
    return R


def aplicar(P: Dict[str, Any], geo: Dict[str, Any], paneles: Sequence[Any], mundo: Sequence[float], auto: Any, manuales: Any,
            placa_esp: float, placa_material: str, *, calados: list, marcas: list, herrajes: list, extras: list,
            info: Dict[str, List[str]], avisos: list) -> Resultado:
    """Suma las tiras a un case ya calculado (los dos modelos la usan)."""
    from .modelo import Herraje, fmt, s
    R = calcular(P, geo, paneles, *mundo, auto, manuales, placa_esp, placa_material)
    geo["tiras"], geo["rueda_tira"] = R.espesores, R.ruedas
    calados += R.calados
    marcas += R.marcas
    extras += R.extras
    avisos += R.avisos
    herrajes += [Herraje(*h) for h in R.herrajes]
    de_reglas = [e for id_, e in R.ruedas.items() if id_.startswith("rueda:")]
    if de_reglas:
        info["ruedas"][1] = fmt(round(float(info["ruedas"][1]) + max(de_reglas), 1))
        for h in herrajes:          # los bulones atraviesan también la tira
            m = re.search(r"largo ≥ (\d+(?:\.\d+)?) mm", h.detalle or "")
            if m and h.nombre.lower().startswith("bulón"):
                h.detalle = h.detalle.replace(m.group(0), s("largo ≥ ", round(float(m.group(1)) + max(de_reglas), 1),
                                                            " mm (con la tira de madera)"))
    return R
