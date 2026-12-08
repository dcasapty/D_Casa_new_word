#!/usr/bin/env python3
"""Convierte el diseño (layout_*.py) en el guion JSON «escenas v1» del Calendario, listo para crear_video / editar_escena.

Uso:  python build_json.py <archivo_layout.py> <VARIABLE_DEL_VIDEO> <ids.json> [salida.json]
  ids.json = {nombre_de_pieza: id_en_la_galería}  (lo que devolvió subir_a_galeria/confirmar_subida; ver galeria_ids.json)

Reglas que aplica solo (cada una nació de un error real):
  · pantalla = ""  → con texto en «pantalla» el motor dibuja un título automático encima del tuyo y se duplica.
  · subtítulos apagados, maquetación «exacta», PNG con encuadre «caja» y recorte «contener».
  · la pausa de cada escena sale en 0 salvo la última (ver SKILL.md: la pausa corta la voz en medio de una palabra).
  · máximo 8 capas por escena (el motor las rechaza si son más).
Avisa si falta algún id.
"""
import importlib.util, json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from layout_lib import W

PALETA = {"fondo": "#F7EBDD", "texto": "#15192B", "acento": "#8A5C30", "claro": "#FBF6EE"}


def r(x):
    return round(x, 4)


def capa(c, i, ids, faltan):
    def arch(n):
        if n not in ids:
            faltan.add(n)
        return ids.get(n, "FALTA_" + n)
    if c["k"] == "bg":
        d = {"tipo": "imagen", "id": "bg", "pos": "centro", "tam": 1, "entra": {"s": 0}, "archivo": arch(c["asset"]), "rol": "foto",
             "recorte": "cubrir", "marco": False, "encuadre": "completo", "movimiento": c["mov"]}
        if c["oscurecer"]:
            d["oscurecer"] = c["oscurecer"]
        return d
    if c["k"] == "vid":
        d = {"tipo": "video", "id": "vid", "pos": "centro", "tam": 1, "entra": {"s": 0}, "archivo": arch(c["asset"]), "encuadre": "completo",
             "recorte": "cubrir", "sonido": False, "oscurecer": 0, "desde": c["desde"]}
        if c["hasta"] is not None:
            d["hasta"] = c["hasta"]
        return d
    ent = {"s": c["s"]} if c.get("s") is not None else {"palabra": c["entra"]}
    a = {"entrada": c["anim"]}
    if c.get("bucle") and c["bucle"] != "ninguno":
        a["bucle"] = c["bucle"]
    d = {"tipo": "imagen", "id": f"i{i}", "pos": {"x": r(c["cx"]), "y": r(c["cy"])}, "tam": r(c["w"] / W), "entra": ent,
         "animacion": a, "archivo": arch(c["asset"]), "rol": "foto", "recorte": "contener", "marco": False, "encuadre": "caja"}
    if c.get("sale") is not None:   # sale: un entero = «cuando se dice la palabra n de la escena»; un decimal = segundos
        d["sale"] = {"palabra": c["sale"]} if isinstance(c["sale"], int) else {"s": c["sale"]}
    return d


def video(v, ids):
    faltan, escenas = set(), []
    n = len(v["escenas"])
    for k, e in enumerate(v["escenas"]):
        capas = [capa(c, i, ids, faltan) for i, c in enumerate(e["capas"])]
        if len(capas) > 8:
            raise SystemExit(f'La escena {e["id"]} tiene {len(capas)} capas: el motor admite 8.')
        pausa = e["pausa"] if k == n - 1 else 0
        escenas.append({"id": e["id"], "tipo": e["tipo"], "habla": e["habla"], "pantalla": "", "pausa": pausa,
                        "fondo": {"tipo": "plano", "color": "fondo"}, "transicion": e["transicion"], "capas": capas, **({"camara": e["camara"]} if e.get("camara") else {})})
    j = {"version": 1, "titulo": v["titulo"], "formatos": ["9:16"], "maquetacion": "exacta",
         "estilo": {"paleta": PALETA, "fuentes": {"titular": "kit", "cuerpo": "kit"}, "grano": 0.06, "ritmo": "medio", "vineta": 0},
         "subtitulos": {"activo": False}, "escenas": escenas, "musica": {"estilo": v["musica"], "instrumental": True}}
    return j, faltan


if __name__ == "__main__":
    if len(sys.argv) < 4:
        print(__doc__); sys.exit(1)
    spec = importlib.util.spec_from_file_location("layout_video", sys.argv[1])
    m = importlib.util.module_from_spec(spec)
    sys.path.insert(0, os.path.dirname(os.path.abspath(sys.argv[1])))
    spec.loader.exec_module(m)
    ids = json.load(open(sys.argv[3]))
    j, faltan = video(getattr(m, sys.argv[2]), ids)
    salida = sys.argv[4] if len(sys.argv) > 4 else f"guion_{sys.argv[2]}.json"
    open(salida, "w").write(json.dumps(j, ensure_ascii=False, separators=(",", ":")))
    print(salida, len(json.dumps(j, ensure_ascii=False)), "bytes;", sum(len(e["capas"]) for e in j["escenas"]), "capas")
    if faltan:
        print("FALTAN ids de la galería para:", ", ".join(sorted(faltan)))
        sys.exit(2)
