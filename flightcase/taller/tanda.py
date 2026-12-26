"""Tanda de taller: varios cases cortados juntos.

Junta las piezas de todos por material y las acomoda en las mismas placas, junta los tramos de perfil en
las mismas barras y suma los herrajes. Primero usa lo que hay en el stock (stock.py) y lista sólo lo que
falta comprar."""

from __future__ import annotations

import csv
import os
from collections import OrderedDict
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional

from . import placas as P
from . import stock as S
from .planos import generar as gen
from .produccion import (aplicar_capas, apartar_anteriores, datos, mapa_capas, panel_dxf, piezas_con_extras,
                         trazos_manuales)

DESPUNTE = 20.0      # mm que se pierden en las puntas de una barra (como en el paquete de un case)


@dataclass
class CaseDeTanda:
    nombre: str
    res: Any                    # ResultadoTaller
    cantidad: int = 1
    ruta: str = ""


@dataclass
class Tanda:
    cases: List[CaseDeTanda]
    piezas: List[Dict[str, Any]] = field(default_factory=list)      # con número propio en la tanda y su case
    placas: List[Dict[str, Any]] = field(default_factory=list)      # retazo=True: sale del stock
    barras: List[Dict[str, Any]] = field(default_factory=list)      # perfil, ref, largo, tramos, sobra, retazo
    compras: List[Dict[str, Any]] = field(default_factory=list)     # tipo, ref, material, detalle, necesita, hay, comprar
    avisos: List[str] = field(default_factory=list)
    trazos: Dict[int, List[tuple]] = field(default_factory=dict)
    agujeros: Dict[int, List[tuple]] = field(default_factory=dict)
    capas: Dict[str, tuple] = field(default_factory=dict)
    etiquetas: List[Dict[str, Any]] = field(default_factory=list)


def leer_case(ruta: str, cantidad: Optional[int] = None) -> CaseDeTanda:
    """Un case guardado. Sin `cantidad` toma la del proyecto (cantidad_cases)."""
    from .modelo import calcular
    from .scad import leer_proyecto
    params = leer_proyecto(ruta)
    params["_carpeta"] = os.path.dirname(os.path.abspath(ruta))
    res = calcular(params)
    return CaseDeTanda(os.path.splitext(os.path.basename(ruta))[0], res,
                       cantidad or gen.cantidad_cases(datos(res)), os.path.abspath(ruta))


def _cortar(tramos: List[Dict[str, Any]], barra: float, kerf: float,
            retazos: List[float]) -> List[Dict[str, Any]]:
    """Primer ajuste decreciente: primero en los tramos del stock, del más corto al más largo."""
    pend = sorted(tramos, key=lambda t: t["largo"], reverse=True)
    out: List[Dict[str, Any]] = []
    for largo in sorted(retazos):
        usado, van, quedan = 0.0, [], []
        for t in pend:
            if usado + t["largo"] <= largo + 1e-6:      # un tramo del stock no se despunta
                van.append(t)
                usado += t["largo"] + kerf
            else:
                quedan.append(t)
        if van:
            out.append(dict(largo=largo, tramos=van, sobra=max(largo - usado, 0.0), retazo=True))
        pend = quedan
    nuevas: List[Dict[str, Any]] = []
    util = barra - DESPUNTE
    for t in pend:
        b = next((b for b in nuevas if b["usado"] + t["largo"] <= util + 1e-6), None)
        if b is None:       # uno más largo que la barra va igual en una propia (y se avisa)
            b = dict(largo=barra, tramos=[], usado=0.0, retazo=False)
            nuevas.append(b)
        b["tramos"].append(t)
        b["usado"] += t["largo"] + kerf
    for b in nuevas:
        b["sobra"] = max(util - b.pop("usado"), 0.0)
    return out + nuevas


def armar(cases: List[CaseDeTanda], stock: Optional[S.Stock] = None, rotar: bool = True) -> Tanda:
    stock = S.limpiar(stock or S.vacio())
    t = Tanda(cases=list(cases))
    por_placa: "OrderedDict[tuple, List[Dict[str, Any]]]" = OrderedDict()
    refs_placa: Dict[tuple, str] = {}
    por_perfil: "OrderedDict[tuple, List[Dict[str, Any]]]" = OrderedDict()
    herrajes: "OrderedDict[str, Dict[str, Any]]" = OrderedDict()
    mapas = []
    from .planos.etiquetas import armar_etiquetas
    for ic, c in enumerate(cases, 1):
        d = datos(c.res)
        t.avisos += [f"{c.nombre}: {a}" for a in d["avisos"]]
        mapas.append(mapa_capas(d.get("dxf_capas")))
        propias = piezas_con_extras(c.res, d)
        base = len(t.piezas)
        info_pl = d["info"]["placa"]
        kerf, margen = float(info_pl[2]), float(info_pl[3])
        for pz in propias:
            num = base + pz["num"]
            if not pz.get("extra"):
                t.trazos[num] = trazos_manuales(d["manuales"].get(pz["ids"][0], []))
                t.agujeros[num] = pz["agujeros"]
            mat = pz.get("material") or d["info"]["material"]
            L, A, ref = gen.medidas_placa(d, mat)
            k = (mat, L, A, kerf, margen)
            refs_placa.setdefault(k, ref)
            rot = f"{ic}-P{pz['num']}"
            corto = pz["nombre"] if pz.get("extra") else d["paneles"][pz["ids"][0]]["nombre"]
            por_placa.setdefault(k, []).extend(
                dict(num=num, w=pz["w"], h=pz["h"], rotulo=rot, nombre_corto=f"{c.nombre}: {corto}")
                for _ in range(pz["cant"] * c.cantidad))
            t.piezas.append(dict(pz, num=num, rotulo=rot, case=c.nombre, material=mat, total=pz["cant"] * c.cantidad,
                                 dxf=f"{num:03d}_{pz['dxf'].split('_', 1)[1].rsplit('_x', 1)[0]}_x{pz['cant'] * c.cantidad}.dxf"))
        for e in armar_etiquetas(d, propias, c.nombre, c.cantidad):
            t.etiquetas.append(dict(e, dxf=t.piezas[base + e["num"] - 1]["dxf"], num=f"{ic}-P{e['num']}"))
        barra, kb = float(d["info"]["barra"][0]), float(d["info"]["barra"][1])
        for p in d["perfiles"]:
            por_perfil.setdefault((p["perfil"], p["ref"], barra, kb), []).extend(
                dict(largo=p["largo"], case=c.nombre, desc=p["desc"], corte=p["corte"])
                for _ in range(int(p["cant"]) * c.cantidad))
        for h in d["herrajes"]:
            k = S.clave(h["nombre"], h["ref"])
            f = herrajes.setdefault(k, dict(tipo="herraje", ref=h["ref"], material=h["nombre"], detalle=h["nota"],
                                            necesita=0))
            f["necesita"] += int(h["cant"]) * c.cantidad
            if f["detalle"] != h["nota"]:
                f["detalle"] = ""       # distinto en cada case

    # placas: primero los retazos del mismo material
    en_stock = [dict(f) for f in stock["retazos"]]
    for (mat, L, A, kerf, margen), sueltas in por_placa.items():
        mios = [f for f in en_stock if S.clave(f["material"]) == S.clave(mat) and f["cantidad"] > 0]
        pls, no_entran = P.optimizar_con_retazos(
            sueltas, L, A, kerf, margen, rotar, [(f["largo"], f["ancho"]) for f in mios for _ in range(f["cantidad"])])
        for pl in pls:
            pl["material"] = mat
            if pl.get("retazo"):
                next(f for f in mios if (f["largo"], f["ancho"]) == (pl["L"], pl["A"]) and f["cantidad"])["cantidad"] -= 1
        t.placas += pls
        t.avisos += [f"{p['nombre_corto']} ({P._f(p['w'])} x {P._f(p['h'])}) no entra en la placa de "
                     f"{P._f(L)} x {P._f(A)}." for p in no_entran]
        nuevas = sum(1 for pl in pls if not pl.get("retazo"))
        usados = len(pls) - nuevas
        t.compras.append(dict(tipo="placa", ref=refs_placa[(mat, L, A, kerf, margen)], material=f"Placa {mat}",
                              detalle=f"{P._f(L)} x {P._f(A)} mm" + (f", más {usados} retazo{'s' if usados > 1 else ''} del stock"
                                                                    if usados else ""),
                              necesita=nuevas, hay=0, comprar=nuevas))
    # barras
    en_barras = [dict(f) for f in stock["barras"]]
    for (perfil, ref, barra, kb), tramos in por_perfil.items():
        mios = [f for f in en_barras if S.clave(f["perfil"]) == S.clave(perfil) and f["cantidad"] > 0]
        bs = _cortar(tramos, barra, kb, [f["largo"] for f in mios for _ in range(f["cantidad"])])
        for b in bs:
            b.update(perfil=perfil, ref=ref)
            if b["retazo"]:
                next(f for f in mios if f["largo"] == b["largo"] and f["cantidad"])["cantidad"] -= 1
            elif b["tramos"][0]["largo"] > barra:
                t.avisos.append(f"{perfil}: un tramo de {P._f(b['tramos'][0]['largo'])} mm no sale de una barra de {P._f(barra)}.")
        t.barras += bs
        nuevas = sum(1 for b in bs if not b["retazo"])
        usados = len(bs) - nuevas
        t.compras.append(dict(tipo="barra", ref=ref, material=perfil, detalle=f"barras de {P._f(barra)} mm"
                              + (f", más {usados} tramo{'s' if usados > 1 else ''} del stock" if usados else ""),
                              necesita=nuevas, hay=0, comprar=nuevas))
    # herrajes
    hay = {S.clave(f["nombre"], f["ref"]): f["cantidad"] for f in stock["herrajes"]}
    for k, f in herrajes.items():
        f["hay"] = min(hay.get(k, 0), f["necesita"])
        f["comprar"] = f["necesita"] - f["hay"]
        t.compras.append(f)
    t.capas = mapas[0] if mapas else {}
    if any(m != t.capas for m in mapas):
        t.avisos.append("Los cases tienen capas de DXF distintas: en la tanda se usan las del primero.")
    return t


def resumen_tramos(barra: Dict[str, Any], detalle: bool = False) -> List[str]:
    """Los cortes de una barra, juntando los iguales: ["4 × 568 recto", ...]."""
    cuenta: "OrderedDict[tuple, int]" = OrderedDict()
    for x in barra["tramos"]:
        k = (x["largo"], x["corte"]) + ((x["case"], x["desc"]) if detalle else ())
        cuenta[k] = cuenta.get(k, 0) + 1
    return [f"{n} × {P._f(k[0]).replace('.', ',')} {k[1]}" + (f" ({k[2]}: {k[3]})" if detalle else "") for k, n in cuenta.items()]


def exportar(t: Tanda, carpeta: str, pdf: bool = True, avance: Optional[Callable[[str], None]] = None) -> List[str]:
    """DXF por pieza y por placa, compras.csv, placas.csv, barras.csv, etiquetas.pdf y tanda.pdf."""
    avance = avance or (lambda _t: None)
    avance("DXF y listas")
    os.makedirs(os.path.join(carpeta, "dxf"), exist_ok=True)
    rutas = []
    for pz in t.piezas:
        ruta = os.path.join(carpeta, "dxf", pz["dxf"])
        with open(ruta, "w", encoding="utf-8", newline="\n") as f:
            f.write(aplicar_capas(panel_dxf(pz["w"], pz["h"], pz["calados"], t.trazos.get(pz["num"], []),
                                            t.agujeros.get(pz["num"], []), pz.get("contorno")), t.capas))
        rutas.append(ruta)
    rutas += P.escribir_dxf_placas(t.placas, t.piezas, os.path.join(carpeta, "dxf", "placas"), t.trazos, t.agujeros, t.capas)

    def planilla(nombre: str, filas: List[List[Any]]) -> None:
        ruta = os.path.join(carpeta, nombre)
        with open(ruta, "w", newline="", encoding="utf-8-sig") as f:
            csv.writer(f, delimiter=";").writerows(filas)
        rutas.append(ruta)

    planilla("placas.csv", P.filas_csv(t.placas, "dxf/placas/"))
    planilla("piezas.csv", [["Pieza", "Case", "Descripción", "Ancho", "Alto", "Material", "Total", "Archivo"]]
             + [[pz["rotulo"], pz["case"], pz["nombre"], gen.num(pz["w"]), gen.num(pz["h"]), pz["material"], pz["total"], pz["dxf"]]
                for pz in t.piezas])
    planilla("barras.csv", [["Barra", "Perfil", "Ref.", "Largo", "Del stock", "Tramos", "Sobra"]]
             + [[i, b["perfil"], b["ref"], gen.num(b["largo"]), "sí" if b["retazo"] else "",
                 " + ".join(resumen_tramos(b, True)), gen.num(b["sobra"])]
                for i, b in enumerate(t.barras, 1)])
    planilla("compras.csv", [["Ref.", "Material", "Detalle", "Lleva", "Hay", "Comprar"]]
             + [[c["ref"], c["material"], c["detalle"], c["necesita"], c["hay"], c["comprar"]] for c in t.compras])
    if pdf:
        from .planos.etiquetas import generar_etiquetas
        avance("Etiquetas")
        rutas.append(os.path.join(carpeta, "etiquetas.pdf"))
        generar_etiquetas(rutas[-1], t.etiquetas)
        avance("Planos de la tanda")
        rutas.append(os.path.join(carpeta, "tanda.pdf"))
        _pdf(t, rutas[-1])
    apartar_anteriores(carpeta, rutas)
    return rutas


def _pdf(t: Tanda, ruta: str) -> None:
    """Compras, cada placa con sus piezas y el corte de cada barra, en A4 apaisado."""
    import textwrap

    import matplotlib
    matplotlib.use("Agg")
    from matplotlib import patches
    from matplotlib.backends.backend_pdf import PdfPages
    from matplotlib.figure import Figure

    def hoja(titulo: str):
        fig = Figure(figsize=(11.69, 8.27))
        fig.text(0.04, 0.95, titulo, fontsize=15, weight="bold", va="top", parse_math=False)
        return fig

    def listado(pdf, titulo, cabeza, filas, xs):
        por = 34
        for i in range(0, max(len(filas), 1), por):
            fig = hoja(titulo + (" (sigue)" if i else ""))
            for x, c in zip(xs, cabeza):
                fig.text(x, 0.885, c, fontsize=9, weight="bold")
            for k, fila in enumerate(filas[i:i + por]):
                for j, (x, v) in enumerate(zip(xs, fila)):
                    ancho = int(((xs[j + 1] if j + 1 < len(xs) else 0.97) - x) * 190)
                    fig.text(x, 0.86 - k * 0.0245, textwrap.shorten(str(v), max(ancho, 6), placeholder="…"), fontsize=8,
                             parse_math=False)
            pdf.savefig(fig)

    with PdfPages(ruta) as pdf:
        cases = ", ".join(f"{i}. {c.nombre} (x{c.cantidad})" for i, c in enumerate(t.cases, 1))
        listado(pdf, "Tanda: qué comprar", ("Ref.", "Material", "Detalle", "Lleva", "Hay", "Comprar"),
                [["", "Cases: " + cases, "", "", "", ""]] +
                [[c["ref"], c["material"], c["detalle"], c["necesita"], c["hay"], c["comprar"]] for c in t.compras],
                (0.04, 0.16, 0.48, 0.80, 0.86, 0.91))
        for i, pl in enumerate(t.placas, 1):
            fig = hoja(f"{'Retazo del stock' if pl.get('retazo') else 'Placa'} {i} de {len(t.placas)} · {pl['material']} · "
                       f"{P._f(pl['L'])} × {P._f(pl['A'])} mm")
            ax = fig.add_axes((0.04, 0.05, 0.92, 0.84))
            ax.set_aspect("equal")
            ax.axis("off")
            ax.set_xlim(-5, pl["L"] + 5)
            ax.set_ylim(-5, pl["A"] + 5)
            ax.add_patch(patches.Rectangle((0, 0), pl["L"], pl["A"], fc="#fbf8f0", ec="black", lw=1.2))
            for p in pl["piezas"]:
                ax.add_patch(patches.Rectangle((p["x"], p["y"]), p["dw"], p["dh"], fc="#e8c99b", ec="black", lw=0.7))
                ax.text(p["x"] + p["dw"] / 2, p["y"] + p["dh"] / 2,
                        f"{p['rotulo']}\n{P._f(p['dw'])} × {P._f(p['dh'])}", ha="center", va="center", parse_math=False,
                        fontsize=max(4.5, min(10, min(p["dw"], p["dh"]) / 25)), rotation=90 if p["dh"] > 1.6 * p["dw"] else 0)
            pdf.savefig(fig)
        listado(pdf, "Corte de los perfiles", ("N.º", "Perfil", "Barra", "Tramos", "Sobra"),
                [[i, b["perfil"], f"{P._f(b['largo'])}{' (stock)' if b['retazo'] else ''}",
                  tr, P._f(b["sobra"]) if j == 0 else ""]
                 for i, b in enumerate(t.barras, 1)
                 for j, tr in enumerate(textwrap.wrap(" + ".join(resumen_tramos(b)), 95))],
                (0.04, 0.08, 0.28, 0.39, 0.91))
