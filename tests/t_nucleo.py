import os, sys, asyncio, io
os.environ.update(DATABASE_URL="postgresql://postgres@/ventas_t?host=/tmp/pg&port=5544", JWT_SECRET="x"*32, ADMIN_USUARIOS="procesos", ADMIN_PASSWORD_INICIAL="claveSegura1")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import httpx, openpyxl
from sqlalchemy import text
from main import app
from database import engine
fallas = []
def ok(c, m):
    print(("OK   " if c else "FALLA"), m)
    if not c: fallas.append(m)
def xlsx(filas):
    wb = openpyxl.Workbook(); ws = wb.active
    for f in filas: ws.append(f)
    b = io.BytesIO(); wb.save(b); return b.getvalue()
async def main():
    async with engine.begin() as c:
        await c.execute(text("DROP SCHEMA public CASCADE"))
        await c.execute(text("CREATE SCHEMA public"))
    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t", timeout=120) as c:
            r = await c.post("/api/auth/login", json={"usuario": "procesos", "password": "mala"}); ok(r.status_code == 401, "clave mala: 401")
            r = await c.post("/api/auth/login", json={"usuario": "procesos", "password": "claveSegura1"}); ok(r.status_code == 200 and r.json()["rol"] == "admin", "admin creado desde ADMIN_USUARIOS")
            A = {"Authorization": "Bearer " + r.json()["token"]}
            r = await c.post("/api/auth/usuarios", headers=A, json={"usuario": "edgar", "rol": "vendedor", "password": "corta"}); ok(r.status_code == 400, "clave corta rechazada")
            r = await c.post("/api/auth/usuarios", headers=A, json={"usuario": "edgar", "rol": "vendedor", "password": "edgar2026!"}); ok(r.status_code == 400, "vendedor sin nombre Odoo rechazado")
            r = await c.post("/api/auth/usuarios", headers=A, json={"usuario": "edgar", "rol": "vendedor", "vendedor_odoo": "Edgar Murillo", "password": "edgar2026!"}); ok(r.status_code == 200, "vendedor creado")
            r = await c.post("/api/auth/usuarios", headers=A, json={"usuario": "jefa", "rol": "jefe", "password": "jefa2026!!"}); ok(r.status_code == 200, "jefe creado")
            V = {"Authorization": "Bearer " + (await c.post("/api/auth/login", json={"usuario": "edgar", "password": "edgar2026!"})).json()["token"]}
            J = {"Authorization": "Bearer " + (await c.post("/api/auth/login", json={"usuario": "jefa", "password": "jefa2026!!"})).json()["token"]}
            ok((await c.get("/api/auth/usuarios", headers=V)).status_code == 403, "vendedor no administra usuarios")
            ok((await c.get("/api/metas")).status_code == 401, "sin sesion: 401")
            # catalogo real
            real = open("/home/claude/work/out/DF_CATEGORIAS_limpio.xlsx", "rb").read()
            ok((await c.post("/api/catalogo/cargar", headers=V, files={"archivo": ("c.xlsx", real)})).status_code == 403, "vendedor no carga catalogo")
            r = await c.post("/api/catalogo/cargar", headers=J, files={"archivo": ("c.xlsx", real)}); j = r.json()
            ok(r.status_code == 200 and j["codigos"] == 52117, f"catalogo real: 52,117 codigos {j}")
            r = await c.post("/api/catalogo/cargar", headers=J, files={"archivo": ("c.xlsx", real)}); ok(r.json()["codigos"] == 52117, "recarga idempotente")
            r = (await c.get("/api/catalogo/resumen", headers=V)).json(); ok(r["codigos"] == 52117 and len(r["divisiones"]) >= 7, "resumen por division")
            async with engine.begin() as cn:
                m = (await cn.execute(text("select count(*) from cat_productos where marca='Sin marca'"))).scalar(); ok(m > 10000, f"'Ningun fabricante' -> 'Sin marca' ({m})")
                k = (await cn.execute(text("select codigo from cat_productos where codigo_n='HTA-1221M'"))).scalar(); ok(k == "HTA-1221m", "conserva codigo original con minusculas")
            cnf = xlsx([["CODIGO","DESCRIPCION","TIPO","MARCA","DIVISION","GRUPO"],["X1","a","OTROS","M","AGRICOLA","G1"],["x1 ","a","OTROS","M","AGRICOLA","G2"]])
            r = await c.post("/api/catalogo/cargar", headers=J, files={"archivo": ("c.xlsx", cnf)}); ok(r.status_code == 400 and "conflictos" in r.json()["detail"], "conflicto de categoria rechazado")
            ok((await c.post("/api/catalogo/cargar", headers=J, files={"archivo": ("c.xlsx", xlsx([["CODIGO"],["a"]]))})).status_code == 400, "faltan columnas")
            # metas
            r = await c.get("/api/metas/plantilla", headers=J); ok(r.status_code == 200 and r.content[:2] == b"PK", "plantilla xlsx descargable")
            ok((await c.get("/api/metas/plantilla", headers=V)).status_code == 403, "vendedor no descarga plantilla")
            malas = xlsx([["VENDEDOR","PERIODO","META"],["Edgar Murillo","2026-13",100],["Edgar Murillo","2026-12","abc"]])
            r = await c.post("/api/metas/cargar", headers=J, files={"archivo": ("m.xlsx", malas)}); ok(r.status_code == 400 and len(r.json()["detail"]["errores"]) == 2, "metas con errores: no carga nada")
            buenas = xlsx([["VENDEDOR","PERIODO","META"],["Edgar Murillo","2026-12",1200000],["Ana Lopez","2026-12","$900,000.50"]])
            r = await c.post("/api/metas/cargar", headers=J, files={"archivo": ("m.xlsx", buenas)}); ok(r.json().get("metas") == 2, "metas cargadas")
            await c.post("/api/metas/cargar", headers=J, files={"archivo": ("m.xlsx", xlsx([["VENDEDOR","PERIODO","META"],["Edgar Murillo","2026-12",1300000]]))})
            r = (await c.get("/api/metas?periodo=2026-12", headers=J)).json(); ok(len(r) == 2 and {x["meta"] for x in r} == {1300000.0, 900000.5}, "recarga actualiza sin duplicar")
            r = (await c.get("/api/metas", headers=V)).json(); ok(len(r) == 1 and r[0]["vendedor"] == "Edgar Murillo", "vendedor solo ve su meta")
            # reglas
            ok((await c.post("/api/reglas", headers=V, json={"tipo": "marca", "valor": "EFCO"})).status_code == 403, "vendedor no crea reglas")
            ok((await c.post("/api/reglas", headers=J, json={"tipo": "xx", "valor": "a"})).status_code == 400, "tipo invalido")
            r1 = (await c.post("/api/reglas", headers=J, json={"vendedor": "*", "tipo": "cliente", "valor": "Agroindustrias Raiker"})).json()
            await c.post("/api/reglas", headers=J, json={"vendedor": "Edgar Murillo", "tipo": "codigo", "valor": "FB1", "efecto": "piezas", "nota": "flete"})
            await c.post("/api/reglas", headers=J, json={"vendedor": "Ana Lopez", "tipo": "marca", "valor": "EFCO"})
            r = (await c.get("/api/reglas", headers=V)).json(); ok(len(r) == 2, "vendedor ve reglas globales y las suyas, no las de otros")
            r = (await c.patch(f"/api/reglas/{r1['id']}", headers=J, json={"activa": False})).json(); ok(r["activa"] is False, "regla desactivable")
            async with engine.begin() as cn:
                n = (await cn.execute(text("select count(*) from bitacora"))).scalar(); ok(n >= 8, f"bitacora registra cambios ({n})")
    print("FALLAS:", fallas or "ninguna")
asyncio.run(main())
