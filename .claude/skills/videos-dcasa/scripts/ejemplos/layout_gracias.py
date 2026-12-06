# Video de gracias del evento del 5 de diciembre: las tomas de la dueña (clip único) cortadas por escena + textos que
# entran con la palabra que se dice + cierre de marca. Los cortes (desde/hasta) salen de los tiempos reales de la voz.
import os, sys, json
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from layout_lib import L, LP, VID, BG, pila, W, H

# cada frase cae con su imagen: s3 «cielo» = los juegos artificiales; s4 «nuestra casa» = el frente de la tienda
CORTES = {"s1": (0.0, 3.78), "s2": (3.23, 6.87), "s3": (10.2, 14.27), "s4": (7.6, 11.03), "s5": (13.7, 18.77)}


def esc(id, tipo, habla, textos, transicion, pausa=0):
    d, h = CORTES[id]
    return dict(id=id, tipo=tipo, habla=habla, transicion=transicion, camara=None, pausa=pausa, pantalla="",
                capas=[VID("clip_gracias", d, h)] + textos)


def T(asset, entra, cy=0.2, sale=None, anim="golpe"):
    return L(asset, 0.5, cy, entra=entra, anim=anim, sale=sale)


_c = pila([("logo", 600, 0), ("g6_tucasa", None, 34), ("cierre_escribenos", None, 70), ("cierre_cta", None, 16), ("g6_web", None, 60)], 450)

VG = dict(
    id="VG", titulo="Gracias · Inauguración de la Navidad",
    musica="electrónica festiva navideña, sintetizadores brillantes, campanas y bajo animado, 124 BPM, alegre y luminosa",
    escenas=[
        esc("s1", "gancho", "[cálido y claro] Gracias por compartir con nosotros estos momentos.",
            [T("g1_gracias", 0, 0.215)], dict(tipo="corte", dur=0.3)),
        esc("s2", "producto", "[cálido] Papá Noel recibió a todos con los brazos abiertos,",
            [T("g2_noel", 0)], dict(tipo="golpe", dur=0.4, color="#FBF6EE")),
        esc("s3", "beneficio", "bajo un cielo lleno de luces y de juegos artificiales,",
            [T("g3_cielo", 0)], dict(tipo="barrido", dur=0.4)),
        esc("s4", "beneficio", "frente a nuestra casa, que se vistió de Navidad.",
            [T("g4_casa", 0)], dict(tipo="zoom", dur=0.4)),
        esc("s5", "beneficio", "[cálido] Gracias por cada sonrisa, y por ser parte de la familia de casa.",
            [T("g5_familia", 5, 0.2)], dict(tipo="empuje", dur=0.4, dir="izq")),
        dict(id="s6", tipo="cierre", habla="De casa es tu casa. Escríbenos por WhatsApp, o visítanos en de casa pitiguay punto com.",
             transicion=dict(tipo="zoom", dur=0.5), camara="deriva", pausa=1.0, pantalla="",
             capas=[BG("bg_crema", "acercar"), L("guirnalda", 0.5, 0.086, entra=0, anim="baja"),
                    L("capa_chispas_bronce", 0.5, 0.5, entra=0, anim="fundido", bucle="flota"),
                    LP(_c, "logo", entra=0, anim="escala"), LP(_c, "g6_tucasa", entra=2, anim="sube"),
                    LP(_c, "cierre_escribenos", entra=5, anim="sube"), LP(_c, "cierre_cta", entra=7, anim="rebote"),
                    LP(_c, "g6_web", entra=8, anim="sube")]),
    ])
