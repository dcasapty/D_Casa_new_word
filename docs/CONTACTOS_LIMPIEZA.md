# Limpiar y ordenar los contactos: repetidos, grupos y olas de invitación

Pedido del dueño (12 dic 2026): «Sí, prepárala en la tienda de prueba, sin enviar nada». Hay más de 10,000 contactos que no
son socios. Quiere **quitar repetidos**, **separar** a quienes compraron, cotizaron o solo escribieron, y **invitar por
olas pequeñas** a hacerse socios más adelante.

> **Hoy no se envía ningún mensaje ni correo.** Esta herramienta solo prepara, marca y cuenta. Enviar la invitación (por
> qué canal y con qué texto) es **otra decisión del dueño**: ver [Qué falta decidir](#qué-falta-decidir-con-el-dueño).
> Todo es de **Gerencia y administradores**; las vendedoras no lo ven. Nada sale del sistema: no hay exportaciones ni
> servicios externos.

Dónde está todo: **Socios › Configuración**.

| Pantalla | Para qué |
|---|---|
| **Posibles duplicados** | Fichas que parecen la misma persona, ordenadas de más a menos probables. Botón **Revisar y unir**. |
| **Historial de limpieza de contactos** | Cada vez que Gerencia unió, archivó o dijo «no son la misma persona», con quién y por qué. |
| **Grupos de contactos** | Cuántas fichas hay en cada grupo (solo lectura). Botón **Recalcular ahora**. |
| **Olas de invitación** | Las olas preparadas. Botón **Preparar una ola**. |

Además, en **Contactos** (la lista de siempre) Gerencia tiene filtros y «agrupar por» para Compró, Cotizó, Solo escribió,
Sin contacto real, Socio / No socio, No contactar y Ola de invitación.

## 1. Repetidos

La lista **Posibles duplicados** ya existía para el celular, el correo y el RUC o cédula. Desde el 12 dic también junta las
fichas con un **nombre parecido** (las mismas palabras, sin importar tildes, mayúsculas, signos ni orden: «María Gómez» y
«gomez, maria»). Cada fila dice qué tan probable es:

| Qué tan probable | Cuándo |
|---|---|
| **Casi seguro** | Comparten celular, correo o cédula **y además el nombre es el mismo** («nombre muy parecido + mismo celular»). |
| **Probable** | Comparten celular, correo o cédula pero el nombre es otro (puede ser la misma persona con otro apodo, o dos de la familia con el mismo teléfono); o el mismo nombre y a una de las fichas le falta el celular. |
| **Por revisar** | Solo el mismo nombre, con celulares distintos (puede ser un homónimo). |

* El **celular** se compara sin importar espacios, guiones ni el +507 (`6026-1919`, `507 6026 1919`, `00507-6026-1919` y
  `+507 6026-1919` son el mismo); un número de otro país se compara completo. El **correo** se compara en minúsculas.
* **No cuentan:** las direcciones de entrega, los usuarios del sistema, los empleados y la empresa propia; un nombre de una
  sola palabra («Ana») no identifica a nadie; un nombre muy común con más de 5 fichas («María González») es gente
  distinta, no un repetido. Empresas y personas sí pueden salir juntas (por ejemplo, el mismo correo).
* Una ficha **archivada** con el mismo celular, correo o cédula sí cuenta (el candado la sigue contando); para el nombre,
  solo las activas.

### Revisar y unir (el asistente)

Desde una fila, **Revisar y unir** abre una ventana que muestra, **antes de tocar nada**, una tabla con cada ficha: celular,
correo, código de socio, cuántas facturas, pedidos, oportunidades y conversaciones tiene, y qué pasaría con ella («se queda»
o «se une a la que queda»). Por defecto queda la que ya está en un programa (socio o vendedor) y, si ninguna lo está, la
activa más vieja; se puede cambiar. Con más de 3 fichas se preparan 3 (el tope de Odoo) y se repite con el resto.

Gerencia elige con un clic, y **nada pasa solo ni por lotes**:

* **Unir estas fichas:** usa el **fusionador de contactos de Odoo** (`base.partner.merge.automatic.wizard`) con todas sus
  reglas: nunca dos fichas con código de socio o de vendedor, correos distintos solo el administrador, los datos de
  Socios pasan a la que queda. Es lo único que borra algo: la ficha que se une, **después** de pasarle todo a la que
  queda (así es el fusionador de Odoo). En la ficha que queda sale una nota, y el historial guarda quién, cuándo y qué
  tenía cada una.
* **Archivar las otras (sin unir):** pide un motivo; solo sirve para fichas **vacías** (sin facturas, pedidos,
  oportunidades, conversaciones, puntos ni código de programa). No se borran, quedan archivadas con una nota.
* **No son la misma persona:** pide un motivo y el grupo no vuelve a salir mientras sus fichas sean las mismas. Si aparece
  otra ficha con el mismo dato, el grupo cambia y vuelve a salir.

## 2. Grupos

Cada **ficha** (contacto activo, sin padre, que no es usuario, empleado ni la empresa propia) cae en **un solo grupo**,
por este orden:

1. **Compró:** tiene alguna factura de cliente **pagada** (la misma regla de «ya compró» del seguimiento de Juan).
2. **Cotizó:** tiene una cotización o un pedido (de cualquier estado, también cancelado) o una factura de cliente sin
   pagar, y ninguna compra pagada.
3. **Solo escribió:** tiene una conversación de Juan o de la Zona de Ataque, o una oportunidad del CRM, y nada de lo
   anterior.
4. **Sin contacto real:** solo la ficha; nunca interactuó.

Una dirección de entrega con una conversación cuenta para su cliente. Aparte del grupo, cada ficha es **Socio** (ya entró al
programa: **eligió su PIN**) o **No socio**, y puede tener **No contactar**.

> **Ojo con «socio»:** quien compra recibe su código de socio y sus puntos **solo**, sin hacer nada (así es Socios desde
> siempre). Mientras no elija su PIN no entró al programa: para esta herramienta **todavía no es socio** y es justo a quien
> se invita a «hacerse socio». El tablero los cuenta aparte en «Con puntos sin reclamar». Quien ya eligió su PIN, o está
> suspendido, nunca entra a una ola.

* El grupo y la fecha de la última actividad se **guardan en la ficha** (`dcasa_grupo_contacto`, `dcasa_ultima_actividad`) y
  se ponen al día **cada noche** (3:20 a. m. de Panamá), con el botón **Recalcular ahora** del tablero y siempre antes de
  preparar una ola. No se actualizan al instante: el tablero dice «Calculado» a qué hora fue.
* El **tablero** (Grupos de contactos) es de solo lectura: una fila por grupo y una de total, con cuántas fichas, cuántas
  son socias, cuántas piden «No contactar», cuántas tienen celular y correo, cuántas ya están en una ola y cuántas
  **entrarían hoy** a una ola. Sin nombres, celulares ni correos.
* Brian (y el MCP) lo lee con `grupos_de_contactos`, solo Gerencia, solo cifras.

## 3. Olas de invitación

**Preparar una ola** marca, en una tanda pequeña, a quiénes se invitarán a hacerse socios **más adelante**. **No envía
nada.** Se escribe cuántos (de fábrica **50**; es un ajuste, no una cifra del negocio: se puede guardar otro con «Usar este
tamaño como el de siempre», y el máximo por ola es 1,000 por seguridad) y a qué grupos.

* **Orden:** primero los que **compraron**, luego los que **cotizaron**, luego los que **solo escribieron**; dentro de cada
  grupo, los de actividad más reciente primero.
* **Nunca entran:** quien pidió **«No contactar»** (siempre excluido, sin excepción), quien **ya es socio** (eligió su PIN) o
  está suspendido, quien **ya está en otra ola** (no se repite a nadie), una ficha archivada, quien no tiene celular ni correo (no hay por dónde invitarlo),
  ni el grupo «Sin contacto real».
* **Por defecto tampoco:** las **empresas** (Socios es de personas) y quien **debe una factura vencida**. Las dos reglas se
  sueltan con su casilla al preparar la ola; «No contactar» no se suelta nunca.
* **Deshacer:** una ola preparada se deshace con su motivo; sus fichas quedan libres para otra ola. La ola no se borra
  (queda «Deshecha») y su número no se vuelve a usar.
* La ola dice cuántos «siguen invitables hoy»: si alguien de la ola pidió «No contactar» o se hizo socio después, ya no lo
  está. **Quien algún día envíe tiene que mirar eso en el momento de enviar** (`dcasa.invitacion.ola._invitables`) y
  además la baja de su canal; la marca sola no basta.

## Qué falta decidir con el dueño

Nada de esto envía. Para invitar de verdad falta que el dueño decida **por qué canal y con qué texto**. Lo que ya se sabe
(informe de contactos del 11 dic y `CAMILA.md`, `SEGUIMIENTO_QR.md`, `JUAN_CANALES.md`):

* **Correo (Camila):** solo a quien dio permiso, con baja y «No contactar» respetados y un correo cada 15 días por persona;
  casi solo llega a compradores.
* **WhatsApp oficial:** dentro de las 24 h desde el último mensaje de la persona es gratis; fuera de eso hace falta una
  plantilla aprobada por Meta y pagada (todavía no se envía ninguna).
* **WhatsApp de seguimiento por QR:** no sirve para una invitación masiva (es la línea que cierra ventas de la Zona de
  Ataque y puede bloquearse).
* **Permiso (Ley 81 de 2019):** quien solo escribió por WhatsApp no dijo que sí a recibir publicidad; conviene el visto
  bueno del abogado antes de una invitación masiva. Aquí no se da ningún dictamen.
* El texto lo aprueba el dueño; no se inventan descuentos, puntos ni cifras en el mensaje.

## Rendimiento (más de 10,000 contactos)

Los grupos se calculan con **cuatro sentencias SQL de conjunto** (no un bucle por contacto) y solo se tocan las filas que
cambiaron; la ola se marca con **una sola sentencia** con candado de filas; el tablero y los repetidos son vistas de SQL.
La prueba `test_contactos_rendimiento.py` crea **12,000 fichas sintéticas** (más compras, cotizaciones, conversaciones y
oportunidades) y falla si las consultas crecen. Medido el 12 dic con 12,000 fichas (máquina de pruebas compartida y
cargada; no es una promesa para producción):

| Qué | Consultas | Tiempo |
|---|---|---|
| Recalcular los grupos de las 12,000 fichas (primera vez) | 6 | 2.2 s |
| Recalcular sin cambios | 6 | 0.6 s |
| Tablero de grupos | 1 | 0.01 s |
| Filtrar o agrupar Contactos por grupo | 1 | 0.01 s |
| Lista de posibles repetidos | 1 | 0.13 s |
| Preparar una ola de 50 (incluye recalcular) | 14 | 0.6 s |
| Preparar una ola de 1,000 | 13 | 0.6 s |
| Deshacer la ola | 2 | 0.04 s |

## Permisos y privacidad

* Solo Gerencia (`sales_team.group_sale_manager`) y el administrador: menús, modelos (permisos del CSV), campos
  (`groups=`) y cada botón comprueba el grupo en el servidor antes de leer o escribir con `sudo()`. Las vendedoras no
  ven los campos ni las pantallas; Brian solo se las ofrece a Gerencia.
* Nada se exporta ni se manda a servicios externos. Las listas nuevas no ofrecen «Exportar». El tablero y Brian solo
  muestran números. (La lista de Contactos de Odoo conserva su exportación normal para quien ya la tenía.)
* El historial de limpieza y las olas son libros: no se editan ni se borran.

## Detalles técnicos

* `dcasa_contactos`: `models/parecidas.py` (`dcasa_nombre_llave`, `llave_nombre`), `models/duplicado.py` (la vista de
  SQL con `confianza`), `models/limpieza.py` (el historial), `models/revision.py` (el asistente «Revisar y unir»);
  pruebas `test_repetidos.py` y `test_duplicados.py`.
* `dcasa_conversaciones` (aquí viven «No contactar» y las conversaciones; el módulo de contactos no puede depender de él):
  `models/contacto_grupos.py` (los campos y `_dcasa_recalcular_grupos`, `sql_elegible`), `models/contacto_ola.py` (la ola y
  su asistente), `models/contacto_tablero.py`, `models/herramientas_contactos.py` (Brian); cron
  `data/ir_cron_grupos.xml`; pruebas `test_contactos_grupos.py` y `test_contactos_rendimiento.py`.
* Campos nuevos en `res.partner`: `dcasa_nombre_llave`, `dcasa_grupo_contacto`, `dcasa_ultima_actividad`, `dcasa_es_socio` y
  `dcasa_ola_invitacion`. Ajuste: parámetro `dcasa_conversaciones.ola_tamano`.
* La Guía (`dcasa_guia`) tiene las tareas «Unir clientes que están repetidos», «Ver cuántos contactos compraron, cotizaron
  o solo escribieron» y «Preparar una ola para invitar a hacerse socios».

## Cómo volver atrás

Nada de esto cambia lo que ya hacía el sistema. Para quitarlo: desactivar el cron «Contactos: poner al día los grupos» y
no usar las pantallas; los campos nuevos quedan vacíos o sin uso. Una ola se deshace desde su ficha (con motivo). Lo único
que no tiene vuelta atrás es **unir** dos fichas con el fusionador de Odoo (por eso muestra todo antes y pide confirmar); en
su lugar se puede **archivar**, que sí se puede reactivar.
