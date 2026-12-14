import json, re, sys
from PIL import Image
A = "assets/"
def palabras(h): return re.sub(r"\[[^\]]*\]", "", h).split()
def idx(h, w, n=1):
    k = 0
    for i, p in enumerate(palabras(h)):
        q = re.sub(r"[^\wáéíóúñü]", "", p.lower())
        if q.startswith(w.lower()):
            k += 1
            if k == n: return i
    raise SystemExit(f"no está {w} en {h}")

H = {
 "s1": "[cálido y claro] ¿Y si la cama no te queda? ¿Y si no combina con tu cuarto? Ahora lo ves antes de comprar.",
 "p1": "Es Previsualiza tu cuarto, en de casa pitiguay punto com: eliges la cama, le tomas una foto a tu cuarto, y miras cómo te queda.",
 "r2": "¿Tu cama ya está vieja? Mira el cambio.",
 "r3": "¿La quieres en otro color? Pruebas otra cama con un toque, sin salir de casa.",
 "r4": "Y para el cuarto de los muchachos, también.",
 "t1": "Tu foto se usa solo para esto, y se borra a las veinticuatro horas.",
 "t2": "[cálido] ¿Dudas con las medidas? Andrés te responde a cualquier hora, o escríbenos por WhatsApp. Aquí estamos para ti.",
 "c1": "Pruébalo gratis hoy en de casa pitiguay punto com.",
}
ids = json.load(open("ids.json"))
def I(n): return ids.get(n, "FALTA:" + n)
def tam(n): return round(Image.open(A + n + ".png").width / 1080, 4)
def capa(cid, n, y, entra, anim="golpe", sale=None, bucle="ninguno"):
    c = {"tipo": "imagen", "id": cid, "pos": {"x": 0.5, "y": y}, "tam": tam(n), "entra": entra, "animacion": {"entrada": anim, "bucle": bucle},
         "archivo": I(n), "rol": "foto", "recorte": "contener", "marco": False, "encuadre": "caja"}
    if sale is not None: c["sale"] = sale
    return c
def bg(n, mov="acercar"):
    return {"tipo": "imagen", "id": "bg", "pos": "centro", "tam": 1, "entra": {"s": 0}, "archivo": I(n), "rol": "foto", "recorte": "cubrir", "marco": False, "encuadre": "completo", "movimiento": mov}
def revela(cid, n, entra):
    return {"tipo": "imagen", "id": cid, "pos": "centro", "tam": 1, "entra": entra, "animacion": {"entrada": "mascara", "bucle": "ninguno"},
            "archivo": I(n), "rol": "foto", "recorte": "cubrir", "marco": False, "encuadre": "completo"}
P = lambda h, w, n=1: {"palabra": idx(h, w, n)}
CH = {"tipo": "imagen", "id": "ch", "pos": {"x": 0.5, "y": 0.5}, "tam": 1, "entra": {"s": 0}, "animacion": {"entrada": "fundido", "bucle": "flota"},
      "archivo": "e2db074d-cde7-409b-935d-767ee5acc849", "rol": "foto", "recorte": "contener", "marco": False, "encuadre": "caja"}
NY = 0.735
def esc(i, tipo, tr, capas, pausa=0, cam="deriva"):
    return {"id": i, "tipo": tipo, "habla": H[i], "pantalla": "", "pausa": pausa, "fondo": {"tipo": "plano", "color": "fondo"}, "transicion": tr, "capas": capas, "camara": cam}
h = H
E = [
 esc("s1", "gancho", {"tipo": "corte", "dur": 0.3}, [bg("A0"), capa("i1", "k1a", 0.205, {"palabra": 0}, sale=P(h["s1"], "ahora")),
     revela("i2", "A1", P(h["s1"], "ahora")), capa("i3", "k1b", 0.205, P(h["s1"], "ahora"), anim="golpe"), capa("i4", "n6877", NY, P(h["s1"], "antes"), anim="sube")]),
 esc("p1", "beneficio", {"tipo": "empuje", "dur": 0.4, "dir": "izq"}, [
     {"tipo": "video", "id": "vid", "pos": "centro", "tam": 1, "entra": {"s": 0}, "archivo": I("clip_cuarto"), "encuadre": "completo", "recorte": "cubrir", "sonido": False, "oscurecer": 0, "desde": 0},
     capa("i1", "kp1", 0.185, {"palabra": 0}), capa("i2", "kp2", 0.255, P(h["p1"], "eliges"), anim="sube")], cam=None),
 esc("r2", "producto", {"tipo": "golpe", "dur": 0.4, "color": "#FBF6EE"}, [bg("B0"), capa("i1", "k2a", 0.222, {"palabra": 0}, sale=P(h["r2"], "mira")),
     revela("i2", "B1", P(h["r2"], "mira")), capa("i3", "k2b", 0.205, P(h["r2"], "mira")), capa("i4", "n2002g", NY, P(h["r2"], "cambio"), anim="sube")]),
 esc("r3", "producto", {"tipo": "corte", "dur": 0.3}, [bg("B1", "alejar"), capa("i1", "k3a", 0.19, {"palabra": 0}, anim="desenfoque", sale=P(h["r3"], "pruebas")),
     revela("i2", "B2", P(h["r3"], "pruebas")), capa("i3", "k3b", 0.2, P(h["r3"], "pruebas")), capa("i4", "n2002a", NY, P(h["r3"], "toque"), anim="sube")]),
 esc("r4", "producto", {"tipo": "cortina", "dur": 0.5, "dir": "izq", "color": "#15192B"}, [bg("C0"), revela("i1", "C1", P(h["r4"], "cuarto")),
     capa("i2", "k4", 0.218, {"palabra": 0}, anim="sube"), capa("i3", "n6220", NY, P(h["r4"], "muchachos"), anim="sube")]),
 esc("t1", "beneficio", {"tipo": "persiana", "dur": 0.5, "dir": "abajo", "color": "#F7EBDD"}, [bg("t1_bg", "acercar"),
     capa("i1", "k5a", 0.195, {"palabra": 0}, sale=P(h["t1"], "se", 2)), capa("i2", "k5b", 0.19, P(h["t1"], "se", 2))], cam=None),
 esc("t2", "beneficio", {"tipo": "circulo", "dur": 0.5}, [bg("C1", "acercar"), capa("i1", "k6a", 0.19, {"palabra": 0}, sale=P(h["t2"], "andrés")),
     capa("i2", "k6b", 0.205, P(h["t2"], "andrés"), anim="desenfoque", sale=P(h["t2"], "aquí")), capa("i3", "k6c", 0.725, P(h["t2"], "escríbenos"), anim="escala", bucle="late"),
     capa("i4", "k6d", 0.215, P(h["t2"], "aquí")), CH]),
 esc("c1", "cierre", {"tipo": "zoom", "dur": 0.5}, [
     {**bg("bg_crema"), "archivo": "6d5ada03-4afe-4063-9b67-6a71789fe2ef"},
     {"tipo": "imagen", "id": "i1", "pos": {"x": 0.5, "y": 0.09}, "tam": 1, "entra": {"s": 0}, "animacion": {"entrada": "baja"}, "archivo": "c51af20a-97bd-41cf-84a0-9fe6adb52db0", "rol": "foto", "recorte": "contener", "marco": False, "encuadre": "caja"},
     {"tipo": "imagen", "id": "i2", "pos": {"x": 0.5, "y": 0.27}, "tam": 0.5185, "entra": {"palabra": 0}, "animacion": {"entrada": "escala", "bucle": "late"}, "archivo": "c7b9e55f-d796-4b11-a226-2051d2066052", "rol": "foto", "recorte": "contener", "marco": False, "encuadre": "caja"},
     capa("i3", "kc", 0.44, {"palabra": 1}, anim="sube")], pausa=0.9),
]
G = {"version": 1, "titulo": "Previsualiza tu cuarto · antes y después", "formatos": ["9:16"], "maquetacion": "exacta",
     "estilo": {"paleta": {"fondo": "#F7EBDD", "texto": "#15192B", "acento": "#8A5C30", "claro": "#FBF6EE"}, "fuentes": {"titular": "kit", "cuerpo": "kit"}, "grano": 0.06, "ritmo": "medio", "vineta": 0},
     "subtitulos": {"activo": False}, "escenas": E, "musica": None}
json.dump(G, open("guion.json", "w"), ensure_ascii=False)
s = json.dumps(G, ensure_ascii=False); print("FALTA:", s.count("FALTA"), sorted(set(re.findall(r"FALTA:(\w+)", s))))
print(sum(len(palabras(x)) for x in H.values()), "palabras")
