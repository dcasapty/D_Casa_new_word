"""¿Este texto es una orden para el sistema (Brian, Odoo) o una nota del equipo, y no un mensaje para un cliente?

Lo usa la consola de Telegram (``telegram_consola.py``). Quien responde a un aviso de «cliente que espera» escribe el
mensaje PARA EL CLIENTE, y el único freno era el segundo toque en «Enviar». En Baby Caleb alguien escribió ahí una
orden para el sistema («crea la factura…»), pulsó «Enviar» y le llegó a la clienta (auditoría de 2026-12-10, punto 3).

Es una función pura, sin base de datos y sin red: decide por la forma del texto, no por lo que sabe de nadie. Prefiere
frenar un mensaje bueno (se le explica a la persona cómo escribirlo) a dejar pasar una orden. Lo que reconoce:

* una orden al inicio de una frase: un verbo de acción sobre el dinero o los documentos («crea», «valida», «registra»,
  «confirma», «marca», «genera», «anula», «concilia», «aplica», «factura»…) seguido de lo que se hace
  («la factura», «el pago», «el pedido», «como pagada», un número de venta como S00065…). Con «tu pedido» o «su pago»
  ya habla con el cliente y pasa;
* nombrar a Brian o a Odoo («Brian, …»): un cliente no sabe quiénes son, salvo que el cliente se llame Brian;
* una nota del equipo («Nota interna: …», «[No responder: …]», «Uso interno…»).
"""
import re
import unicodedata

# Verbos de orden (mandato de «tú» e infinitivo). Quedan fuera los que sí se le dicen a un cliente: «cancela el saldo»
# (en Panamá «cancelar» es pagar), «paga», «cobra», «manda», «envía», «mándame», «confírmame».
_VERBOS = frozenset({
    'crea', 'crear', 'genera', 'generar', 'emite', 'emitir', 'valida', 'validar', 'registra', 'registrar',
    'confirma', 'confirmar', 'marca', 'marcar', 'anula', 'anular', 'concilia', 'conciliar', 'aplica', 'aplicar',
    'facturar', 'publica', 'publicar', 'elimina', 'eliminar', 'borra', 'borrar'})
# «factura» sola es un sustantivo («Factura adjunta»): es una orden solo con pronombre o con lo que se factura.
_FACTURA_ORDEN = frozenset({'la', 'el', 'lo', 'los', 'las', 'esta', 'este', 'ese', 'esa', 'eso', 'todo', 'todos'})
_PRONOMBRES = ('las', 'los', 'la', 'lo', 'les', 'le')
# Lo que se hace con esos verbos.
_OBJETOS = frozenset({
    'factura', 'facturas', 'pago', 'pagos', 'cobro', 'cobros', 'pedido', 'pedidos', 'cotizacion', 'cotizaciones',
    'venta', 'ventas', 'orden', 'ordenes', 'comprobante', 'comprobantes', 'abono', 'abonos', 'pagada', 'pagado',
    'cobrada', 'cobrado', 'facturada', 'facturado', 'confirmada', 'confirmado', 'entregada', 'entregado'})
# Con estas palabras de por medio ya le habla al cliente («confirma tu pedido»).
_DE_UN_CLIENTE = frozenset({'tu', 'tus', 'su', 'sus', 'mi', 'mis', 'nuestro', 'nuestra', 'nuestros', 'nuestras'})
_SALUDOS = frozenset({'hola', 'oye', 'ok', 'okey', 'brian', 'odoo'})
_NUMERO_DE_VENTA = re.compile(r'^(?:s|inv|fac|ped)\d{3,}$')
_CORTES = re.compile(r'[.;!?¡¿\n]+|\s+y\s+|\s+luego\s+|\s+despues\s+')
_PALABRA = re.compile(r'[a-z0-9]+')
_NOTA_DEL_EQUIPO = re.compile(
    r'^[\s\[\(\*_#>\-]*(?:nota\s+interna|notas\s+internas|uso\s+interno|solo\s+interno|interno|no\s+enviar|'
    r'no\s+responder|no\s+mandar|sin\s+respuesta)\b')
# «Cuántas palabras después del verbo» se busca lo que se hace.
_ALCANCE = 6


def _limpio(texto):
    """En minúscula y sin tildes (``regístrala`` → ``registrala``)."""
    descompuesto = unicodedata.normalize('NFD', (texto or '').lower())
    return ''.join(c for c in descompuesto if unicodedata.category(c) != 'Mn')


def _sin_pronombre(palabra):
    """``('registra', True)`` para ``registrala``; ``(palabra, False)`` si no lleva pronombre pegado."""
    if palabra in _VERBOS or palabra == 'factura':
        return palabra, False
    for pronombre in _PRONOMBRES:
        if palabra.endswith(pronombre) and len(palabra) > len(pronombre):
            return palabra[:-len(pronombre)], True
    return palabra, False


def _frase_es_orden(palabras):
    """¿Esta frase (palabras ya limpias) empieza como una orden para el sistema?"""
    while palabras and palabras[0] in _SALUDOS:
        palabras = palabras[1:]
    if not palabras:
        return False
    raiz, con_pronombre = _sin_pronombre(palabras[0])
    resto = palabras[1:]
    if raiz == 'factura':
        # «factúralo» es una orden; «factura la venta» también; «Factura adjunta» es un sustantivo.
        return con_pronombre or bool(resto and resto[0] in _FACTURA_ORDEN)
    if raiz not in _VERBOS:
        return False
    for palabra in resto[:_ALCANCE]:
        if palabra in _DE_UN_CLIENTE:
            return False
        if palabra in _OBJETOS or _NUMERO_DE_VENTA.match(palabra):
            return True
    return False


def parece_orden_interna(texto, cliente=''):
    """``True`` si ``texto`` parece una orden para Brian/Odoo o una nota del equipo y no un mensaje para el cliente.

    ``cliente``: cómo se llama el cliente (si se llama Brian, hablarle a «Brian» es hablarle a él)."""
    limpio = _limpio(texto).strip()
    if not limpio:
        return False
    if _NOTA_DEL_EQUIPO.match(limpio):
        return True
    # Brian y Odoo son del equipo: un cliente no sabe quiénes son. Salvo que el cliente se llame así.
    nombrados = {'brian', 'odoo'} & set(_PALABRA.findall(limpio))
    if nombrados - set(_PALABRA.findall(_limpio(cliente))):
        return True
    return any(_frase_es_orden(_PALABRA.findall(frase)) for frase in _CORTES.split(limpio))
