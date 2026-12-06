# Videos de la plataforma de D'CASA: A (el sitio web) y B (los puntos). Cada escena = clip armado (fondo + celular + grabación)
# + piezas de texto arriba (zona segura) que entran con la palabra que se dice y salen cuando entra la siguiente.
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))
from layout_lib import L, LP, VID, BG, pila, W, H

CY = 0.205          # centro de la zona de títulos: y ≈ 394 px (zona segura desde 259; el celular empieza en 540)


def T(asset, entra, sale=None, anim="golpe"):
    return L(asset, 0.5, CY, entra=entra, anim=anim, sale=sale)


def esc(id, tipo, habla, clip, textos, transicion, pausa=0):
    return dict(id=id, tipo=tipo, habla=habla, transicion=transicion, camara=None, pausa=pausa, pantalla="", capas=[VID(clip)] + textos)


_ca = pila([("p_logo", None, 0), ("a8_web", None, 46), ("p_escribenos", None, 56), ("p_cta", None, 14)], 450)
_cb = pila([("p_logo", None, 0), ("b8_web", None, 46), ("p_escribenos", None, 56), ("p_cta", None, 14)], 450)

VA = dict(
    id="VA", titulo="Sitio web · Tour «Tu casa en tu celular»",
    musica="electrónica cinematográfica y elegante, arpegios de sintetizador, bajo suave y pulso animado, 126 BPM, emotiva y luminosa",
    escenas=[
        esc("w1", "gancho", "[cálido y claro] ¿Y si amueblar tu casa cupiera en tu celular? Entra a de casa pitiguay punto com.", "clip_w1",
            [T("a1_hook", 0, 2.85), T("a1_url", 9)], dict(tipo="corte", dur=0.3)),
        esc("w2", "producto", "[cálido] Explora el catálogo completo, de camas y salas a colchones y zapateras, y agrega al carrito lo que te guste.", "clip_w2",
            [T("a2_tit", 0, 1.59), T("a2_sub1", 4, 4.39), T("a2_sub2", 12)], dict(tipo="empuje", dur=0.4, dir="izq")),
        esc("w3", "solucion", "¿No sabes por dónde empezar? Chatea con Andrés, nuestro asistente: te guía, te sugiere y te ayuda a comprar. A cualquier hora.", "clip_w3",
            [T("a3_k1", 0, 1.65), T("a3_tit", 5, 3.89), T("a3_sub", 10, 6.53), T("a3_hora", 19)], dict(tipo="zoom", dur=0.4)),
        esc("w4", "beneficio", "Crea tu cuenta de socio con tu celular, guarda tus direcciones y calcula tu envío.", "clip_w4",
            [T("a4_t1", 0, 2.12), T("a4_t2", 8, 3.44), T("a4_t3", 12)], dict(tipo="cortina", dur=0.5, dir="izq", color="#15192B")),
        esc("w5", "beneficio", "Paga con tarjeta, con Yapi, o paga y retira en la tienda.", "clip_w5",
            [T("a5_t1", 0, 1.13), T("a5_t2", 3, 2.01), T("a5_t3", 6)], dict(tipo="persiana", dur=0.5, dir="abajo", color="#F7EBDD")),
        esc("w6", "beneficio", "Cada compra te da puntos que canjeas por premios, y las misiones te dan más.", "clip_w6",
            [T("a6_t1", 0, 1.29), T("a6_t2", 5, 2.57), T("a6_t3", 9)], dict(tipo="golpe", dur=0.4, color="#FBF6EE")),
        esc("w7", "beneficio", "[cálido] Estamos conectados para darte soporte, porque nuestra página también es tu casa.", "clip_w7",
            [T("a7_t1", 0, 2.33), T("a7_t2", 5)], dict(tipo="fundido", dur=0.5)),
        dict(id="w8", tipo="cierre", habla="Visítanos en de casa pitiguay punto com, o escríbenos por WhatsApp.", transicion=dict(tipo="zoom", dur=0.5), camara="deriva", pausa=1.0,
             pantalla="", capas=[BG("p_fondo_cierre", "acercar"),
                                 LP(_ca, "p_logo", entra=0, anim="escala"), LP(_ca, "a8_web", entra=1, anim="sube"),
                                 LP(_ca, "p_escribenos", entra=7, anim="sube"), LP(_ca, "p_cta", entra=8, anim="rebote")]),
    ])

VB = dict(
    id="VB", titulo="Puntos · «Cada dólar es un punto»",
    musica="orquesta cinematográfica con electrónica, cuerdas, percusión en crescendo y sintetizador brillante, 109 BPM, épica y emotiva",
    escenas=[
        esc("p1", "gancho", "[cálido y claro] ¿Sabías que cada dólar que pagas en de casa se convierte en un punto?", "clip_p1",
            [T("b1_dolar", 2, 3.17), T("b1_punto", 11)], dict(tipo="corte", dur=0.3)),
        esc("p2", "producto", "[cálido] Te haces socio solo con tu celular y un PIN de seis números.", "clip_p2",
            [T("b2_t1", 0, 1.83), T("b2_t2", 7)], dict(tipo="empuje", dur=0.4, dir="izq")),
        esc("p3", "solucion", "Cada compra que pagas suma puntos a tu cuenta, y ahí los ves.", "clip_p3",
            [T("b3_t1", 0, 2.53), T("b3_sub", 9)], dict(tipo="zoom", dur=0.4)),
        esc("p4", "beneficio", "Las misiones te dan puntos extra: completa tus datos, o deja tu reseña.", "clip_p4",
            [T("b4_t1", 0, 1.97), T("b4_t2", 6, 2.97), T("b4_t3", 9)], dict(tipo="cortina", dur=0.5, dir="izq", color="#15192B")),
        esc("p5", "beneficio", "Tus puntos se canjean por descuentos: con quinientos puntos, cinco dólares. O por productos, como dos almohadas.", "clip_p5",
            [T("b5_t1", 0, 2.04), T("b5_t2", 6, 4.28), T("b5_t3", 11)], dict(tipo="persiana", dur=0.5, dir="abajo", color="#F7EBDD")),
        esc("p6", "beneficio", "Pides tu premio, te damos un código que dura setenta y dos horas, o lo usas directo en tu carrito.", "clip_p6",
            [T("b6_t1", 0, 1.52), T("b6_t2", 6, 3.57), T("b6_t3", 13)], dict(tipo="golpe", dur=0.4, color="#FBF6EE")),
        esc("p7", "beneficio", "[cálido] Todo lo ves dentro de tu cuenta: tu saldo, tus compras y tus premios.", "clip_p7",
            [T("b7_t1", 0, 1.85), T("b7_sub", 7)], dict(tipo="fundido", dur=0.5)),
        dict(id="p8", tipo="cierre", habla="Hazte socio en de casa pitiguay punto com, y que cada compra cuente.", transicion=dict(tipo="zoom", dur=0.5), camara="deriva", pausa=1.0,
             pantalla="", capas=[BG("p_fondo_cierre", "acercar"),
                                 LP(_cb, "p_logo", entra=0, anim="escala"), LP(_cb, "b8_web", entra=1, anim="sube"),
                                 LP(_cb, "p_escribenos", entra=8, anim="sube"), LP(_cb, "p_cta", entra=9, anim="rebote")]),
    ])
