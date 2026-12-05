"""Importacion de ventas de otro ERP (Excel/CSV a nivel linea de factura) y tabla de equivalencias de vendedor.
Reglas: el archivo reemplaza lo ya cargado de la misma sociedad y mes (se puede resubir sin duplicar).
Las ventas intercompania se guardan marcadas y solo cuentan en los reportes si se pide (?interco=1)."""
import json
from datetime import date
from fastapi import APIRouter, Depends, UploadFile, File, HTTPException
from pydantic import BaseModel
from sqlalchemy import select, delete, func
from sqlalchemy.ext.asyncio import AsyncSession
from database import get_db
from models import VentaExterna, LoteImportacion, EquivalenciaVendedor, Usuario
from auth import jefe_o_admin, bitacora
from routers.catalogo import leer_tabla
from services.ventas import _n

router = APIRouter()
REQ = ["SOCIEDAD", "COD_FACT", "COD_CLIENTE", "NOMBRE DE CLIENTE", "FECHA DE FACTURA", "COD_ARTICULO", "CANTIDAD", "PRECIO TOTAL DE ARTICULO", "NOM_EMPLEADO"]


def _num(v):
    t = str(v or "").strip().replace(",", "").replace("$", "")
    if t in ("", "-"):
        return None
    return float(t)


def _fecha(v):
    t = str(v or "").strip()[:10]
    try:
        if "-" in t:
            return date.fromisoformat(t)
        d, m, a = t.split("/")
        return date(int(a), int(m), int(d))
    except Exception:
        return None


@router.post("/ventas")
async def cargar(archivo: UploadFile = File(...), db: AsyncSession = Depends(get_db), u: Usuario = Depends(jefe_o_admin)):
    filas = leer_tabla(archivo.filename or "", await archivo.read())
    if not filas:
        raise HTTPException(400, "El archivo está vacío.")
    faltan = [c for c in REQ if c not in filas[0]]
    if faltan:
        raise HTTPException(400, "Faltan columnas: " + ", ".join(faltan))
    regs, errores = [], []
    for i, f in enumerate(filas, start=2):
        fe = _fecha(f["FECHA DE FACTURA"])
        try:
            total, cant = _num(f["PRECIO TOTAL DE ARTICULO"]), _num(f["CANTIDAD"])
            costo = _num(f.get("TOTAL COSTO"))
        except ValueError:
            total = cant = costo = None
        if fe is None or total is None or cant is None or not f["SOCIEDAD"]:
            errores.append(f"Fila {i}: fecha, sociedad, cantidad o total inválidos.")
            continue
        interco = "INTERCOMPA" in _n(f.get("TIPO CLIENTE")) or "INTERCOMPA" in _n(f["NOM_EMPLEADO"])
        regs.append({"sociedad": f["SOCIEDAD"].strip().lower()[:40], "periodo": fe.strftime("%Y-%m"), "fecha": fe, "factura": f["COD_FACT"][:40], "cliente_cod": f["COD_CLIENTE"][:40],
                     "cliente": f["NOMBRE DE CLIENTE"][:200], "codigo": f["COD_ARTICULO"][:80], "descripcion": f.get("DESCRIPCION", "")[:300], "cantidad": cant, "total": total, "costo": costo,
                     "vendedor_origen": f["NOM_EMPLEADO"][:150], "fabricante": f.get("FABRICANTE", "")[:80], "grupo": f.get("GRUPO", "")[:80], "tipo_cliente": f.get("TIPO CLIENTE", "")[:40],
                     "estado": f.get("ESTADO", "")[:20], "ciudad": f.get("CIUDAD", "")[:80], "interco": interco})
    if errores:
        raise HTTPException(400, {"mensaje": f"{len(errores)} fila(s) con datos inválidos. No se cargó nada.", "conflictos": errores[:20]})
    detalle, claves = {}, set()
    for r in regs:
        k = (r["sociedad"], r["periodo"]); claves.add(k)
        d = detalle.setdefault(f"{r['sociedad']} {r['periodo']}", {"lineas": 0, "monto": 0.0, "interco": 0.0})
        d["lineas"] += 1; d["monto"] += r["total"]
        if r["interco"]:
            d["interco"] += r["total"]
    reemplazadas = 0
    for soc, per in claves:
        res = await db.execute(delete(VentaExterna).where(VentaExterna.sociedad == soc, VentaExterna.periodo == per))
        reemplazadas += res.rowcount or 0
    lote = LoteImportacion(archivo=(archivo.filename or "")[:200], detalle=json.dumps(detalle), lineas=len(regs), monto=round(sum(r["total"] for r in regs), 2), usuario=u.usuario)
    db.add(lote); await db.flush()
    for i in range(0, len(regs), 1000):
        db.add_all([VentaExterna(**r, lote_id=lote.id) for r in regs[i:i + 1000]])
    await db.commit()
    await bitacora(db, u.usuario, "VENTAS_EXTERNAS_CARGA", f"{len(regs)} líneas; reemplazó {reemplazadas}")
    _limpiar_listas()
    return {"ok": True, "lineas": len(regs), "monto": lote.monto, "reemplazadas": reemplazadas,
            "detalle": [{"clave": k, **{a: round(b, 2) if isinstance(b, float) else b for a, b in v.items()}} for k, v in sorted(detalle.items())],
            "pendientes": await _pendientes(db)}


def _limpiar_listas():
    from routers import reportes
    reportes._FILTROS.clear()


async def _pendientes(db):
    eq = {e for (e,) in (await db.execute(select(EquivalenciaVendedor.origen_n))).all()}
    filas = (await db.execute(select(VentaExterna.vendedor_origen, func.count(), func.sum(VentaExterna.total)).group_by(VentaExterna.vendedor_origen))).all()
    p = [{"origen": o, "lineas": n, "monto": round(float(m or 0), 2)} for o, n, m in filas if _n(o) not in eq]
    return sorted(p, key=lambda x: -abs(x["monto"]))


@router.get("/resumen")
async def resumen(db: AsyncSession = Depends(get_db), u: Usuario = Depends(jefe_o_admin)):
    cargas = (await db.execute(select(VentaExterna.sociedad, VentaExterna.periodo, func.count(), func.sum(VentaExterna.total),
                                      func.sum(func.coalesce(VentaExterna.total, 0)).filter(VentaExterna.interco.is_(True)), func.sum(VentaExterna.costo))
                               .group_by(VentaExterna.sociedad, VentaExterna.periodo).order_by(VentaExterna.periodo.desc(), VentaExterna.sociedad))).all()
    lotes = (await db.execute(select(LoteImportacion).order_by(LoteImportacion.id.desc()).limit(10))).scalars().all()
    return {"cargas": [{"sociedad": s, "periodo": p, "lineas": n, "monto": round(float(m or 0), 2), "interco": round(float(i or 0), 2), "costo": round(float(c or 0), 2)} for s, p, n, m, i, c in cargas],
            "lotes": [{"id": l.id, "archivo": l.archivo, "lineas": l.lineas, "monto": float(l.monto or 0), "usuario": l.usuario, "fecha": l.creado_en.isoformat() if l.creado_en else None} for l in lotes]}


@router.delete("/ventas")
async def borrar(sociedad: str, periodo: str, db: AsyncSession = Depends(get_db), u: Usuario = Depends(jefe_o_admin)):
    r = await db.execute(delete(VentaExterna).where(VentaExterna.sociedad == sociedad.lower(), VentaExterna.periodo == periodo))
    await db.commit()
    await bitacora(db, u.usuario, "VENTAS_EXTERNAS_BORRAR", f"{sociedad} {periodo}: {r.rowcount}")
    _limpiar_listas()
    return {"ok": True, "borradas": r.rowcount}


@router.get("/vendedores")
async def vendedores(db: AsyncSession = Depends(get_db), u: Usuario = Depends(jefe_o_admin)):
    eq = (await db.execute(select(EquivalenciaVendedor).order_by(EquivalenciaVendedor.origen))).scalars().all()
    return {"equivalencias": [{"origen": e.origen, "vendedor": e.vendedor, "equipo": e.equipo or ""} for e in eq], "pendientes": await _pendientes(db)}


class Equiv(BaseModel):
    origen: str
    vendedor: str = ""
    equipo: str = ""


@router.put("/vendedores")
async def guardar(b: Equiv, db: AsyncSession = Depends(get_db), u: Usuario = Depends(jefe_o_admin)):
    k = _n(b.origen)
    if not k:
        raise HTTPException(400, "Falta el nombre de origen.")
    e = await db.get(EquivalenciaVendedor, k)
    if not b.vendedor.strip():
        if e:
            await db.delete(e)
    elif e:
        e.vendedor, e.equipo, e.actualizado_por = b.vendedor.strip()[:150], b.equipo.strip()[:120], u.usuario
    else:
        db.add(EquivalenciaVendedor(origen_n=k, origen=b.origen.strip()[:150], vendedor=b.vendedor.strip()[:150], equipo=b.equipo.strip()[:120], actualizado_por=u.usuario))
    await db.commit()
    await bitacora(db, u.usuario, "EQUIV_VENDEDOR", f"{b.origen} -> {b.vendedor} / {b.equipo}")
    _limpiar_listas()
    return {"ok": True}
