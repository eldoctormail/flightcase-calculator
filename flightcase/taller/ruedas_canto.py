"""Ruedas de canto: un par en una arista de abajo, para inclinar el case y llevarlo rodando.

El parámetro ``ruedas_canto`` es una lista de filas ``[lado, ref, distancia, en_esquina]``:

- ``lado``: "trasera", "frente", "izq" o "der": la arista de abajo, con el case parado como se usa.
- ``ref``: rueda del catálogo (categoría "rueda_otra").
- ``distancia``: de la punta de la arista al centro de cada rueda, en mm; 0 = pegada al esquinero.
- ``en_esquina``: 1 = cada rueda va en la punta, en lugar del esquinero (las ruedas de esquina).

Si en «Ruedas» se elige una rueda de canto o de esquina, el case lleva un par adelante y otro atrás.

Las embutidas llevan una muesca en los dos paneles que se juntan en la arista. Su medida sale del
catálogo (``calado``: a lo largo de la arista x cuánto entra en cada cara, desde la cara de afuera).
Sin ese dato no se corta nada y la app avisa. Las de superficie no llevan muesca.

No está en flightcase.scad: OpenSCAD lo guarda y lo ignora.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple

LADOS = {"trasera": (0, 1, 0), "frente": (0, -1, 0), "izq": (-1, 0, 0), "der": (1, 0, 0)}
NOMBRE_LADO = {"trasera": "de atrás", "frente": "de adelante", "izq": "de la izquierda", "der": "de la derecha"}
TIPO = "rueda de canto"      # tipo de los calados
SALE = 8.0                   # mm que asoma la rueda de cada cara en el dibujo (estimado)
CLARO = 8.0                  # aire entre el esquinero y la muesca

Vec = Tuple[float, float, float]


@dataclass
class Resultado:
    calados: List[Any] = field(default_factory=list)
    herrajes: List[list] = field(default_factory=list)       # [nombre, cant, detalle, ref]
    avisos: List[str] = field(default_factory=list)
    geo: List[Dict[str, Any]] = field(default_factory=list)  # para la vista 3D
    pares: List[Dict[str, Any]] = field(default_factory=list)
    remaches: int = 0


def filas(P: Dict[str, Any]) -> List[Tuple[str, str, float, bool]]:
    out = []
    for f in P.get("ruedas_canto") or []:
        if isinstance(f, list) and f and isinstance(f[0], str) and f[0].strip():
            d = f[2] if len(f) > 2 and isinstance(f[2], (int, float)) else 0
            out.append((f[0].strip(), str(f[1] or "").strip() if len(f) > 1 else "", float(d),
                        len(f) > 3 and f[3] in (1, 1.0, True)))
    return out


def esquinas(lado: str, horizontal: bool, frontal: bool) -> List[str]:
    """Los dos esquineros de las puntas de esa arista de abajo ("esq_xyz", como en piezas.py)."""
    from .piezas import ubicador
    ub = ubicador(horizontal, frontal, 1)
    quiere = {"trasera": (1, 1), "frente": (1, 0), "izq": (0, 0), "der": (0, 1)}[lado]
    return [f"esq_{x}{y}{z}" for z in (0, 1) for x in (0, 1) for y in (0, 1)
            if ub((x, y, z))[2] == 0 and ub((x, y, z))[quiere[0]] == quiere[1]]


def preparar(P: Dict[str, Any], cat: Any) -> List[str]:
    """Antes de calcular: las ruedas de canto o de esquina elegidas como ruedas del case pasan a `ruedas_canto`, y
    salen los esquineros que una rueda reemplaza. Cambia `P`; devuelve los avisos."""
    from .formas import es_forma
    avisos: List[str] = []
    ref = str(P.get("ref_rueda") or "")
    if P.get("ruedas") == 4 and cat.existe(ref) and cat.categoria(ref) == "rueda_otra":
        if P.get("base_ruedas") or P.get("base_suelta"):
            avisos.append(f"La rueda {ref} va en la esquina o en la arista del case, no en una base de ruedas: no se pone. "
                          "Sacá la base o elegí una rueda con placa.")
        else:
            punta = 1 if "esquina" in cat.nombre(ref).lower() and not es_forma(P) else 0
            P["ruedas_canto"] = list(P.get("ruedas_canto") or []) + [[lado, ref, 0, punta] for lado in ("frente", "trasera")]
            P["ref_rueda"] = ""
        P["ruedas"] = 0
    sin = set()
    for lado, ref, _d, punta in filas(P):
        if punta and lado in LADOS and cat.existe(ref) and cat.categoria(ref) == "rueda_otra":
            if es_forma(P):
                avisos.append("En este tipo de case las ruedas de esquina no reemplazan al esquinero: van pegadas a él.")
            else:
                o = P.get("orientacion")
                sin |= set(esquinas(lado, o == "horizontal", o == "frontal"))
    if sin:
        P["piezas"] = [f for f in P.get("piezas") or [] if not (isinstance(f, list) and f and f[0] in sin)] + \
            [[pid, "", "", 1] for pid in sorted(sin)]
    P["_esquinas_con_rueda"] = sorted(sin)
    return list(dict.fromkeys(avisos))


def _girar(geo: Dict[str, Any]):
    if geo.get("forma"):
        return lambda n: n
    if geo["horizontal"]:
        return lambda n: (-n[2], n[1], n[0])
    if geo["frontal"]:
        return lambda n: (n[0], -n[2], n[1])
    return lambda n: n


def calcular(P: Dict[str, Any], cat: Any, geo: Dict[str, Any], paneles: Sequence[Any], X: float, Y: float, Z: float,
             marcas: Sequence[Any] = (), calados: Sequence[Any] = ()) -> Resultado:
    from .modelo import Calado, fmt, s
    R = Resultado()
    pedidas = filas(P)
    if not pedidas:
        return R
    if geo.get("forma") == "tabla":
        R.avisos.append("Una base de ruedas suelta no lleva ruedas de canto: no se ponen.")
        return R
    girar = _girar(geo)
    ejes = [tuple(sg if i == k else 0 for i in range(3)) for k in range(3) for sg in (-1, 1)]
    hacia = lambda mundo: next(e for e in ejes if tuple(girar(e)) == mundo)      # dirección del case sin acostar
    tam = (X, Y, Z)
    por_id = {p.id: p for p in paneles}
    abajo = hacia((0, 0, -1))
    dot = lambda a, b: sum(x * y for x, y in zip(a, b))
    cota = lambda d: next(tam[i] if d[i] > 0 else 0.0 for i in range(3) if d[i])
    for lado, ref, dist, punta_ in pedidas:
        if lado not in LADOS:
            R.avisos.append(s("Ruedas de canto: el lado «", lado, "» no existe (", ", ".join(LADOS), ")."))
            continue
        if not cat.existe(ref) or cat.categoria(ref) != "rueda_otra":
            R.avisos.append("Ruedas de canto: elegí una rueda de canto o de esquina del catálogo" +
                            (f" («{ref}» no lo es)." if ref else "."))
            continue
        d = dict(cat.fila(ref)["datos"])
        nombre = cat.nombre(ref)
        costado = hacia(LADOS[lado])
        k = next(i for i in range(3) if not abajo[i] and not costado[i])     # la arista corre por ese eje
        eje = tuple(1.0 if i == k else 0.0 for i in range(3))
        superficie = d.get("montaje") == "superficie"
        corte = d.get("calado")
        en_esquina = punta_ and not geo.get("forma")
        ancho = float((corte or d.get("cuerpo") or [40, 0])[0])
        entra = float(corte[1]) if corte else 0.0
        q = ancho / 2 if en_esquina else dist if dist > 0 else geo["esq_pata"] + CLARO + ancho / 2
        L = tam[k]
        if 2 * q + ancho > L:
            R.avisos.append(s(nombre, ": en la arista ", NOMBRE_LADO[lado], " (", L, " mm) no entran dos a ", q,
                              " mm de cada punta."))
            continue
        if en_esquina:
            entra = 0.0         # el recorte de la punta cambia con cada rueda y el catálogo no lo trae
            if not superficie:
                R.avisos.append(s(nombre, " (", ref, "): va en la esquina, en lugar del esquinero. La app no corta la placa "
                                  "ahí: marcá el recorte con la rueda en la mano."))
        elif q - ancho / 2 < geo["esq_pata"]:
            R.avisos.append(s(nombre, ": a ", q, " mm de la punta pisa el esquinero. Alejala a ",
                              geo["esq_pata"] + ancho / 2 + 1, " mm o más."))
        if not corte and not superficie and not en_esquina:
            R.avisos.append(s(nombre, " (", ref, "): el catálogo no dice qué muesca lleva y no se corta nada. Medila "
                              "con la rueda en la mano y cargala en Catálogo, «Muesca»."))
        punta = tuple(cota(abajo) * abs(abajo[i]) + cota(costado) * abs(costado[i]) for i in range(3))
        for c in (q, L - q):
            for cara, otra in ((abajo, costado), (costado, abajo)):
                if entra <= 0:
                    break
                lugar = _panel(geo, por_id, cara, tuple(punta[i] + eje[i] * c for i in range(3)), eje, otra, ancho, entra)
                if lugar is None:
                    R.avisos.append(s(nombre, ": en la arista ", NOMBRE_LADO[lado], ", a ", round(c, 1), " mm, la muesca cae "
                                      "en una junta o en el borde de un panel. Movela."))
                    continue
                pid, x0, y0, x1, y1, borde = lugar
                R.calados.append(Calado(pid, TIPO, (x0 + x1) / 2, (y0 + y1) / 2, x1 - x0, y1 - y0,
                                        float(d.get("radio", 0) or 0), borde))
                for o in list(marcas) + list(calados):
                    ox, oy = (o.x, o.y) if hasattr(o, "x") else (o.cx, o.cy)
                    if o.panel == pid and o.tipo.split(" ")[0] in ("rueda", "pie", "cazoleta", "manija", "herraje") and \
                            x0 < ox + o.ancho / 2 and ox - o.ancho / 2 < x1 and y0 < oy + o.alto / 2 and oy - o.alto / 2 < y1:
                        R.avisos.append(s(nombre, ": se pisa con ", {"manija": "la manija", "pie": "un pie", "herraje":
                                          "un herraje a mano"}.get(o.tipo.split(" ")[0], "una rueda de abajo"), " en ",
                                          por_id[pid].nombre, ". Cambiá la distancia a la punta."))
                        break
            r = float(d.get("diametro", 50) or 50) / 2
            centro = tuple(punta[i] + eje[i] * c - (abajo[i] + costado[i]) * (r - SALE - (r * 0.6 if superficie else 0))
                           for i in range(3))
            R.geo.append(dict(centro=centro, eje=eje, abajo=tuple(map(float, abajo)), costado=tuple(map(float, costado)),
                              punta=tuple(punta[i] + eje[i] * c for i in range(3)), radio=r,
                              ancho=float(d.get("banda", 0) or 0) or ancho * 0.7, caja=ancho, entra=entra or r))
        donde = (f"arista de abajo {NOMBRE_LADO[lado]}, una en cada punta, en lugar del esquinero" if en_esquina else
                 f"arista de abajo {NOMBRE_LADO[lado]}, a {fmt(round(q, 1))} mm de cada punta")
        detalle = donde + (f"; muesca de {fmt(ancho)} a lo largo x {fmt(entra)} mm en cada cara, y el ángulo cortado "
                           f"{fmt(ancho)} mm en cada una" if entra > 0 else "; de superficie" if superficie else "")
        previo = next((h for h in R.herrajes if h[3] == ref), None)
        if previo:
            previo[1] += 2
            previo[2] += " + " + detalle
        else:
            R.herrajes.append([nombre, 2, detalle, ref])
        R.remaches += 2 * int(d.get("remaches", 4) or 4)
        R.pares.append(dict(nombre=nombre, ref=ref, lado=lado, donde=donde, ancho=ancho, entra=entra,
                            carga=d.get("carga")))
    return R


def _panel(geo: Dict[str, Any], por_id: Dict[str, Any], cara: Vec, p: Vec, eje: Vec, otra: Vec, ancho: float,
           entra: float) -> Optional[tuple]:
    """(panel, x0, y0, x1, y1, borde) de la muesca en el panel de esa cara; None si no entra entera."""
    dot = lambda a, b: sum(x * y for x, y in zip(a, b))
    for col in geo["colocaciones"]:
        pan = por_id.get(col["id"])
        if pan is None or dot(col["n"], cara) > -0.99 or abs(dot([a - b for a, b in zip(p, col["o"])], cara)) > 3:
            continue
        local = []
        for a, h in ((-ancho / 2, 0.0), (ancho / 2, entra)):
            w = [p[i] + eje[i] * a - otra[i] * h - col["o"][i] for i in range(3)]
            local.append((dot(w, col["u"]), dot(w, col["v"])))
        (xa, ya), (xb, yb) = local
        largo_en_u = abs(dot(col["u"], eje)) > 0.5
        x0, x1, y0, y1 = min(xa, xb), max(xa, xb), min(ya, yb), max(ya, yb)
        W, H = pan.ancho, pan.alto
        if largo_en_u:
            if x0 < 1 or x1 > W - 1 or y1 <= 0 or y0 >= H:
                continue
            borde = "y0" if y0 <= 0.01 or ya < yb and ya < H / 2 else "y1"
            # el canto del panel puede quedar adentro de la arista (lo tapa el vecino): la muesca llega hasta él
            y0, y1 = (0.0, y1) if borde == "y0" else (y0, H)
        else:
            if y0 < 1 or y1 > H - 1 or x1 <= 0 or x0 >= W:
                continue
            borde = "x0" if xa < xb else "x1"
            x0, x1 = (0.0, x1) if borde == "x0" else (x0, W)
        if largo_en_u:
            ok = (y1 - y0) > 1 and (min(abs(ya), abs(ya - H)) < 40)
        else:
            ok = (x1 - x0) > 1 and (min(abs(xa), abs(xa - W)) < 40)
        if ok:
            return pan.id, x0, y0, x1, y1, borde
    return None


def aplicar(P: Dict[str, Any], cat: Any, geo: Dict[str, Any], paneles: Sequence[Any], X: float, Y: float, Z: float,
            calados: list, marcas: Sequence[Any], herrajes: list, avisos: list, h_rem: Any) -> Resultado:
    """Suma las ruedas de canto a un case ya calculado (los dos modelos la usan)."""
    import math
    from .modelo import Herraje, s
    R = calcular(P, cat, geo, paneles, X, Y, Z, marcas, calados)
    geo["ruedas_canto"] = R.geo
    calados += R.calados
    avisos += R.avisos
    herrajes += [Herraje(*h) for h in R.herrajes]
    if R.remaches and h_rem is not None:
        h_rem.cantidad += math.ceil(R.remaches * 1.1)
        h_rem.detalle = s(h_rem.detalle, " (incluye ruedas de canto)")
    return R


def avisos_carga(res: Any) -> List[str]:
    """Al inclinar el case, casi todo el peso va sobre el par de ruedas de canto."""
    R, peso = res.valores.get("ruedas_canto"), res.valores.get("peso")
    if R is None or peso is None:
        return []
    out = []
    for p in R.pares:
        if p["carga"] and peso.total > 2 * float(p["carga"]):
            out.append(f"{p['nombre']}: el par aguanta {2 * float(p['carga']):g} kg y el case cargado pesa "
                       f"{peso.total:.0f} kg. Al inclinarlo, casi todo ese peso va sobre las dos.".replace(".0 kg", " kg"))
    return out


def pasos_instructivo(res: Any, piezas: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    R = res.valores.get("ruedas_canto")
    if R is None or not R.pares:
        return []
    num = {i: pz["num"] for pz in piezas for i in pz.get("ids", [])}
    texto = []
    for i, p in enumerate(R.pares, 1):
        t = f"{i}. {p['nombre']} ({p['ref']}): dos, en la {p['donde']}."
        if p["entra"] > 0:
            pids = sorted({num[c.panel] for c in R.calados if c.panel in num})
            t += (f" Entran en las muescas de {' y '.join(f'P{n}' for n in pids)}. Cortá también el ángulo "
                  f"{p['ancho']:g} mm en cada una antes de remacharlo.")
        texto.append(t + " Fijalas con los remaches o bulones que pide el fabricante.")
    camara = "0,0,0,115,0,212,0" if R.pares[0]["lado"] in ("trasera", "izq") else "0,0,0,115,0,32,0"
    return [dict(titulo="Ruedas de canto", vista="ruedas_canto", camara=camara, defs={"paso": 99}, texto=texto)]
