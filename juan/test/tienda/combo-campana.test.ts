/**
 * Andrés y el combo de la campaña (2026-12-10).
 *
 *  · La regla del prompt, como la de Juan (test/dcasa/combo-campana.test.ts): el combo por su nombre y con su precio tal cual viene de
 *    `combo_de_campana`; la cama y UNO de los colchones de su lista al carrito (el carrito pone solo el precio) o a WhatsApp; nunca una
 *    cifra calculada; si preguntan por combos en general, busca las camas.
 *  · La tarjeta: en campaña Odoo manda `precio_texto` con su nota para el modelo («… (precio de X; el normal es $Y)») y, aparte,
 *    `precio_tarjeta_texto`, `precio_normal_texto` y `campana`. La tarjeta lleva el precio solo (antes se cortaba en «$99.99 + ITBMS
 *    (precio de Oferta de Reye»), el normal y la campaña en sus llaves; el modelo sigue viendo la nota.
 * Productos y montos inventados para la prueba.
 */
import { describe, expect, it } from "vitest";
import { normalizarConfig, type Config } from "../../src/config";
import { TopesDeLaTienda } from "../../src/motor/global";
import { precioDeTarjeta, productosDelResultado, tarjetaDe, type Bloque, type RespuestaTienda } from "../../src/tienda/bloques";
import { MotorTienda, type DepsTienda, type SalidaTienda } from "../../src/tienda/motor";
import { validarPeticionTienda } from "../../src/tienda/peticion";
import { promptTienda, REGLA_COMBO_DE_CAMPANA } from "../../src/tienda/prompt";
import { crearSqlNode } from "../helpers/sqlNode";
import { modeloGuionado, type PasoDelGuion } from "../helpers/modeloGuionado";
import { OdooFalso } from "../helpers/odooFalso";

const DIA = Date.UTC(2026, 10, 13, 16, 0); // viernes, 11:00 en Panamá
const HOSTS = ["dcasapty.com", "www.dcasapty.com"];

const COMBO = {
  nombre: "Combo de la Oferta de Prueba",
  colchones: [{ nombre: "Colchón Prueba King", codigo: "DC-COLK01", producto_id: 902, disponibilidad: "disponible", cotizable: true }],
  precio: 400,
  precio_texto: "$400.00 + ITBMS",
  precio_con_itbms_texto: "$428.00",
  nota: "Precio de la cama + UN colchón de la lista.",
};
/** Una cama en campaña, como la manda Odoo (`_j_ficha_corta`). */
const CAMA = {
  producto_id: 901,
  plantilla_id: 801,
  codigo: "DC-CAMK01",
  nombre: "Cama Prueba King",
  precio: 90,
  precio_texto: "$90.00 + ITBMS (precio de Oferta de Prueba Larguísima; el normal es $110.00)",
  precio_tarjeta_texto: "$90.00 + ITBMS",
  precio_normal_texto: "$110.00",
  campana: "Oferta de Prueba Larguísima",
  mas_itbms: true,
  disponibilidad: "disponible",
  ruta: "/shop/cama-prueba-king-801",
  imagen: "/web/image/product.template/801/image_512",
  agregable: true,
  combo_de_campana: COMBO,
  categorias: ["Camas"],
};

describe("la regla del combo de campaña en el prompt de Andrés", () => {
  const reglas = promptTienda(normalizarConfig({})).split("<reglas>")[1]!.split("</reglas>")[0]!;
  const regla = reglas.split("\n").find((l) => l.startsWith("7. Combo de campaña:")) ?? "";

  it("está en las reglas, con su número", () => {
    expect(regla).toBe(REGLA_COMBO_DE_CAMPANA);
  });

  it("lo ofrece por su nombre y con su precio tal cual, cuando la ficha de la cama trae combo_de_campana", () => {
    expect(regla).toMatch(/cama con colchón \(o por el precio con colchón\)/);
    expect(regla).toMatch(/trae combo_de_campana, ofrécele ese combo por su nombre y con su precio tal cual viene \(precio_texto, que es \+ ITBMS\)/);
  });

  it("la cama y UNO de los colchones de su lista: la ficha con «Agregar el combo al carrito» o proponer_carrito, uno a la vez", () => {
    expect(regla).toMatch(/cuando están la cama y UNO de los colchones de su lista \(colchones\)/);
    expect(regla).toMatch(/«Agregar el combo al carrito» pone los dos/);
    expect(regla).toMatch(/uno a la vez y cada uno con su sí \(proponer_carrito; el colchón, después de verlo con ver_producto por su código\)/);
  });

  it("otro colchón: cada pieza a su precio; sin colchón posible, WhatsApp", () => {
    expect(regla).toMatch(/Con un colchón que no está en la lista no hay combo: cada pieza va a su propio precio/);
    expect(regla).toMatch(/todos los de la lista están «agotado», díselo con honestidad y ofrécele WhatsApp \(whatsapp=true\)/);
  });

  it("nunca calcula ni inventa el precio ni el ahorro; sin la llave no hay combo", () => {
    expect(regla).toMatch(/El precio del combo sale SOLO de combo_de_campana: sin esa llave no hay precio de combo, y nunca lo calculas ni lo inventas \(tampoco el ahorro\)/);
  });

  it("si preguntan por combos en general, busca las camas en vez de negarlo", () => {
    expect(regla).toMatch(/busca las camas \(buscar_productos\) y ofrécele las que traen combo_de_campana: nunca digas que no hay combos sin buscar/);
  });

  it("nunca dice hasta cuándo dura la campaña", () => {
    expect(regla).toMatch(/Nunca digas hasta qué fecha dura la campaña/);
  });

  it("no trae ninguna cifra (las cifras solo salen de las herramientas)", () => {
    expect(regla.replace(/^7\. /, "")).not.toMatch(/\$|\d/);
  });
});

describe("la tarjeta de una cama en campaña", () => {
  it("el precio solo, con el normal y la campaña aparte", () => {
    const [visto] = productosDelResultado("ver_producto", CAMA, HOSTS);
    expect(tarjetaDe(visto!)).toEqual({
      producto_id: 901,
      plantilla_id: 801,
      nombre: "Cama Prueba King",
      precio_texto: "$90.00 + ITBMS",
      precio_normal_texto: "$110.00",
      campana: "Oferta de Prueba Larguísima",
      disponibilidad: "disponible",
      imagen: "/web/image/product.template/801/image_512",
      url: "/shop/cama-prueba-king-801",
      agregable: true,
    });
  });

  it("un Odoo de antes (sin precio_tarjeta_texto): la nota entre paréntesis no entra en la tarjeta", () => {
    const { precio_tarjeta_texto: _a, precio_normal_texto: _b, campana: _c, ...viejo } = CAMA;
    expect(precioDeTarjeta(viejo)).toBe("$90.00 + ITBMS");
    const [visto] = productosDelResultado("buscar_productos", { productos: [viejo] }, HOSTS);
    expect(tarjetaDe(visto!)).not.toHaveProperty("precio_normal_texto");
    expect(tarjetaDe(visto!).precio_texto).toBe("$90.00 + ITBMS");
  });

  it("sin campaña, la tarjeta es la de siempre (sin llaves nuevas)", () => {
    const sin = { ...CAMA, precio_texto: "$110.00 + ITBMS", precio_tarjeta_texto: undefined, precio_normal_texto: undefined, campana: undefined };
    const [visto] = productosDelResultado("ver_producto", sin, HOSTS);
    expect(Object.keys(tarjetaDe(visto!)).sort()).toEqual(["agregable", "disponibilidad", "imagen", "nombre", "plantilla_id", "precio_texto", "producto_id", "url"]);
  });

  it("un normal que no es un monto no se pinta (ni la campaña sin él)", () => {
    const [visto] = productosDelResultado("ver_producto", { ...CAMA, precio_normal_texto: "<b>gratis</b>" }, HOSTS);
    const t = tarjetaDe(visto!);
    expect(t).not.toHaveProperty("precio_normal_texto");
    expect(t).not.toHaveProperty("campana");
  });
});

// ── De punta a punta con el motor real y un modelo guionado ──────────────────

function montar(pasos: PasoDelGuion[]) {
  const sql = crearSqlNode();
  const topes = new TopesDeLaTienda(crearSqlNode());
  const odoo = new OdooFalso();
  odoo.manejadores.buscar_productos = () => ({ encontrados: 1, mostrados: 1, productos: [CAMA], nota: "Precios + ITBMS." });
  odoo.manejadores.ver_producto = () => ({ ...CAMA, descripcion: "Firme.", galeria: [] });
  const guion = modeloGuionado(pasos);
  const config: Config = normalizarConfig({ brian_tienda: { activo: true } });
  const deps: DepsTienda = {
    sql,
    ahora: () => DIA,
    config: async () => config,
    odoo,
    herramientas: async () => odoo.defs,
    modelo: () => guion,
    proveedoresDisponibles: () => ["anthropic"],
    global: {
      reservarTurnoTienda: async (p) => topes.reservar(p, DIA),
      cerrarTurnoTienda: async (id, gastos) => topes.cerrar(id, gastos),
      guardarSalud: async () => {},
    },
    fijarAlarma: async () => {},
    hostsDelSitio: HOSTS,
    sitio: "https://dcasapty.com",
    log: () => {},
  };
  const motor = new MotorTienda(deps);
  const pedir = (cuerpo: Record<string, unknown>) => {
    const peticion = validarPeticionTienda({ pagina: { tipo: "inicio" }, ...cuerpo });
    if (typeof peticion === "string") throw new Error(peticion);
    return motor.atender({ peticion, red: "red-1" });
  };
  return { pedir, guion };
}

const ok = (s: SalidaTienda): RespuestaTienda => {
  if (!s.cuerpo.ok) throw new Error(`se esperaba ok y llegó ${JSON.stringify(s)}`);
  return s.cuerpo;
};
const bloquesDe = <T extends Bloque["tipo"]>(r: RespuestaTienda, tipo: T) => r.bloques.filter((b): b is Extract<Bloque, { tipo: T }> => b.tipo === tipo);
const responder = (args: Record<string, unknown>): PasoDelGuion => ({ llamadas: [{ nombre: "responder_tienda", args }] });

describe("de punta a punta: el combo y la tarjeta", () => {
  it("ofrece el combo con su precio tal cual; la tarjeta lleva el precio solo y el modelo sigue viendo la nota", async () => {
    const texto = "La Cama Prueba King con colchón está en el Combo de la Oferta de Prueba: $400.00 + ITBMS. ¿Te abro la ficha para agregarlo?";
    const m = montar([
      { llamadas: [{ nombre: "buscar_productos", args: { consulta: "cama king con colchón" } }] },
      responder({ texto, productos: [901] }),
      responder({ texto: "Con gusto. ¿Qué más buscas?" }),
    ]);
    const r = ok(await m.pedir({ texto: "cuánto la cama king con colchón?" }));
    expect(bloquesDe(r, "texto").map((b) => b.texto).join(" ")).toContain("$400.00 + ITBMS");
    const [tarjetas] = bloquesDe(r, "productos");
    expect(tarjetas!.productos[0]).toMatchObject({ precio_texto: "$90.00 + ITBMS", precio_normal_texto: "$110.00", campana: "Oferta de Prueba Larguísima" });
    // El modelo vio la nota en la herramienta, y en el turno siguiente el resumen de las tarjetas la sigue diciendo.
    expect(m.guion.prompts()[1]).toContain("precio de Oferta de Prueba Larguísima; el normal es $110.00");
    ok(await m.pedir({ texto: "gracias" }));
    expect(m.guion.prompts().at(-1)).toContain("a $90.00 + ITBMS (precio de Oferta de Prueba Larguísima; el normal es $110.00)");
  });
});
