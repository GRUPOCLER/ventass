import os, sys, asyncio, json
os.environ.update(ODOO_URL="http://odoo.test", ODOO_DB="db", ODOO_LOGIN="u@x.com", ODOO_API_KEY="k")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import httpx
from services import odoo
fallas = []
def ok(c, m):
    print(("OK   " if c else "FALLA"), m)
    if not c: fallas.append(m)
llamadas = []
def handler(req):
    p = json.loads(req.content)["params"]; llamadas.append((p["service"], p["method"]))
    if p["service"] == "common" and p["method"] == "version": return httpx.Response(200, json={"result": {"server_version": "19.0"}})
    if p["service"] == "common": return httpx.Response(200, json={"result": 7})
    return httpx.Response(200, json={"result": [{"id": 1, "name": "x"}]})
odoo._TRANSPORT = httpx.MockTransport(handler)
async def main():
    r = await odoo.search_read("account.move", [["move_type", "=", "out_invoice"]], ["name"], limite=5)
    ok(r == [{"id": 1, "name": "x"}], "search_read funciona")
    ok(("common", "login") in llamadas, "autentica una vez")
    await odoo.search_read("res.partner", [], ["name"]); ok(llamadas.count(("common", "login")) == 1, "uid en cache")
    for m in ("write", "create", "unlink", "action_post", "button_cancel"):
        try: await odoo.rpc("account.move", m, [[1], {}]); ok(False, f"{m} NO debio pasar")
        except PermissionError: ok(True, f"{m} bloqueado")
    ok(not any(c[1] in ("write", "create", "unlink") for c in llamadas), "nada de escritura salio a la red")
    e = await odoo.estado(); ok(e["login_ok"] and e["version"] == "19.0" and e["faltan"] == [], "estado: version y login")
    odoo.ODOO_PASSWORD = ""; e = await odoo.estado(); ok(e["faltan"] == ["ODOO_API_KEY"] and not e["login_ok"], "estado detecta variable faltante")
    try: await odoo.rpc("res.partner", "search_read", [[]]); ok(False, "debio avisar variables")
    except Exception as ex: ok("ODOO_API_KEY" in str(ex), "mensaje claro si faltan variables")
asyncio.run(main()); print("FALLAS:", fallas or "ninguna")
