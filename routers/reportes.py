import re
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from database import get_db
from models import CatProducto, Meta, ReglaExclusion, Usuario
from auth import usuario_actual
from services import ventas, odoo

router = APIRouter()
RE_PER = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")


async def _contexto(db, periodo, vendedor, u, notas, equipo=None):
    if not RE_PER.match(periodo or ""):
        raise HTTPException(400, "El periodo debe ser AAAA-MM.")
    if u.rol == "vendedor":
        if not u.vendedor_odoo:
            raise HTTPException(403, "Tu usuario no tiene vendedor de Odoo asignado.")
        vendedor = u.vendedor_odoo
    cat = {c.codigo_n: {"marca": c.marca, "division": c.division, "grupo": c.grupo}
           for c in (await db.execute(select(CatProducto))).scalars()}
    reglas = [{"vendedor": r.vendedor, "tipo": r.tipo, "valor": r.valor, "efecto": r.efecto, "activa": bool(r.activa), "nota": r.nota}
              for r in (await db.execute(select(ReglaExclusion).where(ReglaExclusion.activa.is_(True)))).scalars()]
    try:
        lineas = ventas.filtrar_equipo(await ventas.lineas_facturas(periodo, vendedor, notas), None if u.rol == "vendedor" else equipo)
    except PermissionError as e:
        raise HTTPException(500, str(e))
    except Exception as e:
        raise HTTPException(502, f"No se pudo leer Odoo: {e}")
    return vendedor, cat, reglas, lineas


@router.get("/cumplimiento")
async def cumplimiento(periodo: str, vendedor: str = None, equipo: str = None, notas_credito: bool = True,
                       db: AsyncSession = Depends(get_db), u: Usuario = Depends(usuario_actual)):
    vendedor, cat, reglas, lineas = await _contexto(db, periodo, vendedor, u, notas_credito, equipo)
    res = ventas.calcular(lineas, cat, reglas)
    metas = {m.vendedor: float(m.monto) for m in (await db.execute(select(Meta).where(Meta.periodo == periodo))).scalars()}
    filas = []
    for nombre in sorted(set(res["vendedores"]) | ({vendedor} if vendedor else set(metas) if (u.rol != "vendedor" and not equipo) else set())):
        v = res["vendedores"].get(nombre, {"monto": 0.0, "piezas": 0.0, "monto_marcado": 0.0})
        meta = metas.get(nombre)
        filas.append({"vendedor": nombre, "meta": meta, "venta": round(v["monto"], 2), "piezas": round(v["piezas"], 2),
                      "cumplimiento": round(v["monto"] / meta, 4) if meta else None,
                      "monto_marcado": round(v["monto_marcado"], 2),
                      "cumplimiento_sin_marcado": round((v["monto"] - v["monto_marcado"]) / meta, 4) if meta else None,
                      "faltante": round(max(meta - v["monto"], 0), 2) if meta else None})
    # Agrupado por equipo de ventas: la meta del equipo es la suma de las metas de sus vendedores (equipo principal = donde mas vende).
    principal = {}
    for nombre_e, e in res["equipos"].items():
        for nombre_v, d in e["vendedores"].items():
            if nombre_v not in principal or d["monto"] > principal[nombre_v][1]:
                principal[nombre_v] = (nombre_e, d["monto"])
    por_equipo = {}
    for f in filas:
        eq = principal.get(f["vendedor"], (ventas.SIN_EQUIPO, 0))[0]
        por_equipo.setdefault(eq, []).append(f)
    equipos = []
    for nombre_e in sorted(set(res["equipos"]) | set(por_equipo)):
        e = res["equipos"].get(nombre_e, {"monto": 0.0, "piezas": 0.0, "monto_marcado": 0.0})
        mi = por_equipo.get(nombre_e, [])
        meta = sum(f["meta"] or 0 for f in mi) or None
        equipos.append({"equipo": nombre_e, "meta": meta, "venta": round(e["monto"], 2), "piezas": round(e["piezas"], 2),
                        "cumplimiento": round(e["monto"] / meta, 4) if meta else None, "monto_marcado": round(e["monto_marcado"], 2),
                        "cumplimiento_sin_marcado": round((e["monto"] - e["monto_marcado"]) / meta, 4) if meta else None,
                        "faltante": round(max(meta - e["monto"], 0), 2) if meta else None, "vendedores": mi})
    equipos.sort(key=lambda x: -x["venta"])
    return {"periodo": periodo, "equipos": equipos, "criterio": "fecha de factura, subtotal sin IVA, facturas publicadas (sin borrador ni canceladas), sin producto anticipo" + (", con notas de crédito" if notas_credito else ", sin notas de crédito"),
            "filas": filas, "excluido": res["excluido"], "codigos_sin_categoria": res["codigos_sin_categoria"]}


@router.get("/clientes-zona")
async def clientes_zona(periodo_a: str, periodo_b: str, vendedor: str = None, equipo: str = None, notas_credito: bool = True,
                        db: AsyncSession = Depends(get_db), u: Usuario = Depends(usuario_actual)):
    out, cat_res = {}, {}
    for clave, per in (("a", periodo_a), ("b", periodo_b)):
        vendedor_f, cat, reglas, lineas = await _contexto(db, per, vendedor, u, notas_credito, equipo)
        cat_res[clave] = ventas.calcular(lineas, cat, reglas)
    filas = {}
    for clave in ("a", "b"):
        for v in cat_res[clave]["vendedores"].values():
            for cid, c in v["clientes"].items():
                f = filas.setdefault(cid, {"cliente": c["cliente"], "zona": ventas.zona_de(c["etiquetas"]),
                                           "piezas_a": 0.0, "piezas_b": 0.0, "monto_a": 0.0, "monto_b": 0.0})
                f["piezas_" + clave] += c["piezas"]; f["monto_" + clave] += c["monto"]
    lista = []
    for f in filas.values():
        f["estado"] = "Nuevo" if f["monto_a"] == 0 and f["monto_b"] > 0 else "Sin compra" if f["monto_b"] == 0 and f["monto_a"] > 0 else "Compra en ambos"
        f["dif_monto"] = round(f["monto_b"] - f["monto_a"], 2)
        f["var_monto"] = round(f["monto_b"] / f["monto_a"] - 1, 4) if f["monto_a"] else None
        for k in ("piezas_a", "piezas_b", "monto_a", "monto_b"):
            f[k] = round(f[k], 2)
        lista.append(f)
    lista.sort(key=lambda f: (f["zona"], -f["monto_b"]))
    resumen = {"clientes_a": sum(1 for f in lista if f["monto_a"] > 0), "clientes_b": sum(1 for f in lista if f["monto_b"] > 0),
               "nuevos": sum(1 for f in lista if f["estado"] == "Nuevo"), "sin_compra": sum(1 for f in lista if f["estado"] == "Sin compra")}
    return {"periodo_a": periodo_a, "periodo_b": periodo_b, "resumen": resumen, "filas": lista,
            "excluido_b": cat_res["b"]["excluido"]}


def _estado(a, b):
    return "Nuevo" if a == 0 and b > 0 else "Sin compra" if b == 0 and a > 0 else "Compra en ambos" if a and b else "Sin movimiento"


@router.get("/categorias")
async def categorias(periodo_a: str, periodo_b: str, vendedor: str = None, equipo: str = None, notas_credito: bool = True,
                     db: AsyncSession = Depends(get_db), u: Usuario = Depends(usuario_actual)):
    """Ventas por division, grupo y marca en dos periodos. El flete (efecto 'piezas') suma monto pero no piezas."""
    acum = {"divisiones": {}, "grupos": {}, "marcas": {}}
    excl = {}
    for clave, per in (("a", periodo_a), ("b", periodo_b)):
        _, cat, reglas, lineas = await _contexto(db, per, vendedor, u, notas_credito, equipo)
        res = ventas.calcular(lineas, cat, reglas)
        if clave == "b":
            excl = res["excluido"]
        for v in res["vendedores"].values():
            for tipo in acum:
                for k, d in v[tipo].items():
                    f = acum[tipo].setdefault(k, {"piezas_a": 0.0, "piezas_b": 0.0, "monto_a": 0.0, "monto_b": 0.0})
                    f["piezas_" + clave] += d["piezas"]; f["monto_" + clave] += d["monto"]
    total_b = sum(f["monto_b"] for f in acum["divisiones"].values())

    def fila(k, f):
        a, b = f["monto_a"], f["monto_b"]
        return {"nombre": k if isinstance(k, str) else k[1], "division": k[0] if not isinstance(k, str) else None,
                "piezas_a": round(f["piezas_a"], 2), "piezas_b": round(f["piezas_b"], 2),
                "monto_a": round(a, 2), "monto_b": round(b, 2), "dif_monto": round(b - a, 2),
                "var_monto": round(b / a - 1, 4) if a else None, "estado": _estado(a, b),
                "pct_b": round(b / total_b, 4) if total_b else None}
    out = {t: sorted((fila(k, f) for k, f in acum[t].items()), key=lambda r: (-r["monto_b"], -r["monto_a"])) for t in acum}
    tot = {"piezas_a": round(sum(f["piezas_a"] for f in acum["divisiones"].values()), 2), "piezas_b": round(sum(f["piezas_b"] for f in acum["divisiones"].values()), 2),
           "monto_a": round(sum(f["monto_a"] for f in acum["divisiones"].values()), 2), "monto_b": round(total_b, 2)}
    return {"periodo_a": periodo_a, "periodo_b": periodo_b, "vendedor": vendedor, "total": tot, **out, "excluido_b": excl}


@router.get("/ya-no-asignados")
async def ya_no_asignados(periodo_a: str, periodo_b: str, vendedor: str = None, notas_credito: bool = True,
                          db: AsyncSession = Depends(get_db), u: Usuario = Depends(usuario_actual)):
    """Clientes a los que el vendedor les ha vendido alguna vez y que hoy tienen otro vendedor (o ninguno) en Odoo,
    con su desempeno en los dos periodos sumando TODOS los vendedores."""
    if u.rol == "vendedor":
        vendedor = u.vendedor_odoo
    if not vendedor:
        raise HTTPException(400, "Indica el vendedor.")
    try:
        hist = await ventas.clientes_historicos(vendedor)
    except PermissionError as e:
        raise HTTPException(500, str(e))
    except Exception as e:
        raise HTTPException(502, f"No se pudo leer Odoo: {e}")
    acum = {}
    for clave, per in (("a", periodo_a), ("b", periodo_b)):
        _, cat, reglas, lineas = await _contexto(db, per, None, u if u.rol != "vendedor" else _como_jefe(u), notas_credito)
        res = ventas.calcular(lineas, cat, reglas)
        for nombre_v, v in res["vendedores"].items():
            for cid, c in v["clientes"].items():
                f = acum.setdefault(cid, {"piezas_a": 0.0, "piezas_b": 0.0, "monto_a": 0.0, "monto_b": 0.0, "vendio_a": set(), "vendio_b": set()})
                f["piezas_" + clave] += c["piezas"]; f["monto_" + clave] += c["monto"]
                if c["monto"]:
                    f["vendio_" + clave].add(nombre_v)
    reglas_cli = [r for r in [{"vendedor": r.vendedor, "valor": r.valor} for r in (await db.execute(select(ReglaExclusion).where(
        ReglaExclusion.activa.is_(True), ReglaExclusion.tipo == "cliente", ReglaExclusion.efecto == "todo"))).scalars()] if r["vendedor"] in ("*", vendedor)]
    filas = []
    for cid, h in hist.items():
        if h["actual"] == vendedor or any(_nn(r["valor"]) in _nn(h["cliente"]) for r in reglas_cli):
            continue
        f = acum.get(cid, {"piezas_a": 0.0, "piezas_b": 0.0, "monto_a": 0.0, "monto_b": 0.0, "vendio_a": set(), "vendio_b": set()})
        a, b = f["monto_a"], f["monto_b"]
        filas.append({"cliente": h["cliente"], "zona": ventas.zona_de(h["etiquetas"]), "vendedor_actual": h["actual"],
                      "piezas_a": round(f["piezas_a"], 2), "piezas_b": round(f["piezas_b"], 2), "monto_a": round(a, 2), "monto_b": round(b, 2),
                      "dif_monto": round(b - a, 2), "var_monto": round(b / a - 1, 4) if a else None, "estado": _estado(a, b),
                      "vendio_a": ", ".join(sorted(f["vendio_a"])), "vendio_b": ", ".join(sorted(f["vendio_b"]))})
    filas.sort(key=lambda r: (r["zona"], -r["monto_a"], -r["monto_b"]))
    zonas = {}
    for r in filas:
        z = zonas.setdefault(r["zona"], {"zona": r["zona"], "clientes": 0, "activos_a": 0, "activos_b": 0, "piezas_a": 0.0, "piezas_b": 0.0, "monto_a": 0.0, "monto_b": 0.0})
        z["clientes"] += 1; z["activos_a"] += r["monto_a"] > 0; z["activos_b"] += r["monto_b"] > 0
        for k in ("piezas_a", "piezas_b", "monto_a", "monto_b"):
            z[k] = round(z[k] + r[k], 2)
    return {"periodo_a": periodo_a, "periodo_b": periodo_b, "vendedor": vendedor, "zonas": list(zonas.values()), "filas": filas}


def _nn(s) -> str:
    return " ".join(str(s or "").split()).upper()


def _como_jefe(u):
    """El vendedor consulta a todos los vendedores solo para sus propios clientes ya no asignados: se usa un usuario neutro para _contexto."""
    class _J:
        rol = "jefe"; vendedor_odoo = None
    return _J()


_FILTROS: dict = {}


@router.get("/filtros")
async def filtros(db: AsyncSession = Depends(get_db), u: Usuario = Depends(usuario_actual)):
    """Listas para los filtros: vendedores (con su equipo principal) y equipos de ventas. Sale de las facturas de los ultimos 3 meses,
    de las metas y de los usuarios, para no depender de otro modelo de Odoo."""
    import time
    from datetime import datetime
    from zoneinfo import ZoneInfo
    if u.rol == "vendedor":
        return {"vendedores": [{"nombre": u.vendedor_odoo or "", "equipo": ""}], "equipos": []}
    hit = _FILTROS.get("v")
    if hit and time.time() - hit[0] < 3600:
        return hit[1]
    hoy = datetime.now(ZoneInfo("America/Mexico_City"))
    pers = [f"{(hoy.year * 12 + hoy.month - 1 - k) // 12:04d}-{(hoy.year * 12 + hoy.month - 1 - k) % 12 + 1:02d}" for k in range(3)]
    monto = {}
    try:
        for per in pers:
            for l in await ventas.lineas_facturas(per, None, True):
                d = monto.setdefault(l["vendedor"], {})
                d[l["equipo"]] = d.get(l["equipo"], 0.0) + l["subtotal"]
    except PermissionError as e:
        raise HTTPException(500, str(e))
    except Exception as e:
        raise HTTPException(502, f"No se pudo leer Odoo: {e}")
    extra = {m for (m,) in (await db.execute(select(Meta.vendedor).distinct())).all()} | {v for (v,) in (await db.execute(
        select(Usuario.vendedor_odoo).where(Usuario.vendedor_odoo.is_not(None)))).all() if v}
    nombres = sorted((set(monto) | extra) - {"SIN VENDEDOR"}, key=str.lower)
    vend = [{"nombre": n, "equipo": max(monto[n], key=monto[n].get) if n in monto else ""} for n in nombres]
    equipos = sorted({v["equipo"] for v in vend if v["equipo"]})
    out = {"vendedores": vend, "equipos": equipos, "periodos": pers}
    _FILTROS["v"] = (time.time(), out)
    return out
