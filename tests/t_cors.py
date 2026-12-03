import os, sys, importlib
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.update(DATABASE_URL="postgresql://postgres@/ventas_t?host=/tmp/pg&port=5544", JWT_SECRET="x"*32, CORS_ESTRICTO="1")
from fastapi.testclient import TestClient
fallas = []
def prueba(valor, origen, esperado, nombre):
    os.environ["CORS_ORIGINS"] = valor
    import main; importlib.reload(main)
    r = TestClient(main.app).options("/api/auth/login", headers={"Origin": origen, "Access-Control-Request-Method": "POST", "Access-Control-Request-Headers": "content-type,authorization"})
    bien = (r.status_code == 200) == esperado
    print(("OK   " if bien else "FALLA"), nombre, r.status_code)
    if not bien: fallas.append(nombre)
F = "https://ventas-front-production.up.railway.app"
prueba("*", F, True, "asterisco permite todo")
prueba(F, F, True, "origen exacto")
prueba(F + "/", F, True, "con diagonal final")
prueba(' "' + F + '" ', F, True, "con comillas y espacios")
prueba("https://otro.com," + F, F, True, "lista de varios")
prueba("https://otro.com", F, False, "origen distinto se rechaza")
print("FALLAS:", fallas or "ninguna")
