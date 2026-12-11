/**
 * Piloto de la API oficial (2026-12-11): mandar una PLANTILLA aprobada de Meta fuera de la ventana de 24 horas.
 * NINGUNA prueba le habla a Meta: el `fetch` es un doble que anota lo que se le pide.
 */
import { describe, expect, it } from "vitest";
import type { Env } from "../../src/env";
import { crearWhatsappCloud } from "../../src/canales/whatsappCloud";
import { cuerpoDePlantilla, limpiarVariable, rechazoPermanente, validarPlantilla, MAX_LARGO_VARIABLE } from "../../src/canales/plantillas";
import { EnvioRechazadoError } from "../../src/canales/tipos";

const env = { META_APP_SECRET: "s", META_VERIFY_TOKEN: "v", WHATSAPP_CLOUD_TOKEN: "token-cloud-0123456789", WHATSAPP_PHONE_NUMBER_ID: "109876543210" } as unknown as Env;

interface Llamada {
  url: string;
  metodo: string;
  cabeceras: Record<string, string>;
  cuerpo: any;
}

function nubeFalsa(responder: (c: Llamada, n: number) => Response = (_c, n) => Response.json({ messages: [{ id: `wamid.PLANTILLA${n}` }] })) {
  const llamadas: Llamada[] = [];
  const f: typeof fetch = async (recurso, init) => {
    const c = {
      url: String(recurso),
      metodo: init?.method ?? "GET",
      cabeceras: Object.fromEntries(Object.entries((init?.headers ?? {}) as Record<string, string>).map(([k, v]) => [k.toLowerCase(), v])),
      cuerpo: init?.body ? JSON.parse(String(init.body)) : null,
    };
    llamadas.push(c);
    return responder(c, llamadas.length - 1);
  };
  return { llamadas, adaptador: crearWhatsappCloud({ fetch: f, dormir: async () => {}, ahora: () => 1_000_000 }) };
}

const error = (status: number, code: number, message = "falló") => Response.json({ error: { message, code, fbtrace_id: "ABC" } }, { status });
const pedido = { para: "50760261919", nombre: "seguimiento_interes", idioma: "es", variables: ["Karen", "Hillary", "Cama King Roma"] };

describe("lo que el canal dice que puede", () => {
  it("WhatsApp Cloud manda plantillas (y sigue exigiendo la ventana de 24 h para el texto libre)", () => {
    const { adaptador } = nubeFalsa();
    const cap = adaptador.capacidades("whatsapp_cloud");
    expect(cap.plantillas).toBe(true);
    expect(cap.ventana24h).toBe(true);
    expect(typeof adaptador.enviarPlantilla).toBe("function");
  });
});

describe("enviarPlantilla", () => {
  it("manda un mensaje `template` con el nombre, el idioma y las variables en orden, y devuelve el id de Meta", async () => {
    const { adaptador, llamadas } = nubeFalsa();
    const r = await adaptador.enviarPlantilla!("whatsapp_cloud", pedido, env);
    expect(r).toEqual({ ids: ["wamid.PLANTILLA0"] });
    expect(llamadas).toHaveLength(1);
    expect(llamadas[0].metodo).toBe("POST");
    expect(llamadas[0].url).toContain("/109876543210/messages");
    expect(llamadas[0].cabeceras.authorization).toBe("Bearer token-cloud-0123456789");
    expect(llamadas[0].cuerpo).toEqual({
      messaging_product: "whatsapp",
      recipient_type: "individual",
      to: "50760261919",
      type: "template",
      template: { name: "seguimiento_interes", language: { code: "es" }, components: [{ type: "body", parameters: [{ type: "text", text: "Karen" }, { type: "text", text: "Hillary" }, { type: "text", text: "Cama King Roma" }] }] },
    });
  });

  it("sin variables no manda `components`", () => {
    expect(cuerpoDePlantilla({ ...pedido, variables: [] }).template).toEqual({ name: "seguimiento_interes", language: { code: "es" } });
  });

  it("no le manda a Meta lo que no cuadra: nombre, idioma, variables vacías o de más (nada sale a la red)", async () => {
    const { adaptador, llamadas } = nubeFalsa();
    const malos: Partial<typeof pedido>[] = [
      { nombre: "Con Espacios" },
      { nombre: "" },
      { nombre: "../x" },
      { idioma: "español" },
      { idioma: "" },
      { variables: ["Karen", "", "Cama"] },
      { variables: ["Karen", "   ", "Cama"] },
      { variables: Array.from({ length: 11 }, () => "x") },
      { para: "  " },
    ];
    for (const malo of malos) {
      await expect(adaptador.enviarPlantilla!("whatsapp_cloud", { ...pedido, ...malo }, env), JSON.stringify(malo)).rejects.toBeInstanceOf(EnvioRechazadoError);
    }
    expect(llamadas).toEqual([]);
  });

  it("limpia las variables: sin saltos de línea, tabuladores ni espacios de más, y con largo máximo", () => {
    expect(limpiarVariable("Cama\nKing\t Roma   grande")).toBe("Cama King Roma grande");
    expect(limpiarVariable("  Karen  ")).toBe("Karen");
    expect(limpiarVariable("x".repeat(MAX_LARGO_VARIABLE + 50))).toHaveLength(MAX_LARGO_VARIABLE);
    expect(limpiarVariable(5)).toBe("");
    expect(validarPlantilla({ ...pedido, variables: ["Karen\n", "Hillary", "Cama\nKing"] }).variables).toEqual(["Karen", "Hillary", "Cama King"]);
  });

  it("sin el token o sin el número del Worker: un error del momento (no un rechazo), y no sale nada", async () => {
    const { adaptador, llamadas } = nubeFalsa();
    const e = await adaptador.enviarPlantilla!("whatsapp_cloud", pedido, {} as Env).catch((x) => x);
    expect(e).toBeInstanceOf(Error);
    expect(e).not.toBeInstanceOf(EnvioRechazadoError);
    expect(llamadas).toEqual([]);
  });
});

describe("cuando Meta no la deja salir", () => {
  it("la plantilla no existe, no está aprobada o las variables no cuadran (132xxx): rechazo que NO se reintenta", async () => {
    for (const codigo of [132000, 132001, 132005, 132007, 132012, 132015, 132016]) {
      const { adaptador, llamadas } = nubeFalsa(() => error(400, codigo, "Template name does not exist"));
      const e = await adaptador.enviarPlantilla!("whatsapp_cloud", pedido, env).catch((x) => x);
      expect(e, String(codigo)).toBeInstanceOf(EnvioRechazadoError);
      expect((e as EnvioRechazadoError).codigo).toBe(codigo);
      expect(e.message).toContain(`código ${codigo}`);
      expect(llamadas, String(codigo)).toHaveLength(1);
    }
  });

  it("el cliente no puede recibirla (131026) o Meta la frena por marketing (131049): rechazo definitivo", async () => {
    for (const codigo of [131026, 131049]) {
      const { adaptador } = nubeFalsa(() => error(400, codigo));
      await expect(adaptador.enviarPlantilla!("whatsapp_cloud", pedido, env)).rejects.toBeInstanceOf(EnvioRechazadoError);
    }
  });

  it("un problema de la CUENTA (pago, bloqueo, spam) o del momento (5xx, sin respuesta) NO es un rechazo: Odoo lo reintenta y avisa a Gerencia", async () => {
    for (const [estado, codigo] of [[400, 131042], [403, 131031], [429, 131048], [500, 1], [400, 131070]] as const) {
      const { adaptador } = nubeFalsa(() => error(estado, codigo));
      const e = await adaptador.enviarPlantilla!("whatsapp_cloud", pedido, env).catch((x) => x);
      expect(e, `${estado}/${codigo}`).toBeInstanceOf(Error);
      expect(e, `${estado}/${codigo}`).not.toBeInstanceOf(EnvioRechazadoError);
      // El código queda al final del mensaje (Odoo lo lee para avisar de un problema de cuenta).
      expect(e.message).toContain(`código ${codigo}`);
    }
  });

  it("131070 (otra app controla el chat): Juan pide el control UNA vez y, si Meta se lo da, manda la plantilla otra vez", async () => {
    let n = 0;
    const { adaptador, llamadas } = nubeFalsa((c) => {
      if (c.url.includes("thread_control")) return Response.json({ success: true });
      return n++ === 0 ? error(400, 131070, "another app is controlling this thread now") : Response.json({ messages: [{ id: "wamid.OK" }] });
    });
    const r = await adaptador.enviarPlantilla!("whatsapp_cloud", pedido, env);
    expect(r.ids).toEqual(["wamid.OK"]);
    expect(llamadas.filter((c) => c.url.includes("/messages"))).toHaveLength(2);
    expect(llamadas.filter((c) => c.url.includes("thread_control"))).toHaveLength(1);
  });

  it("`rechazoPermanente` solo mira los 4xx con código de plantilla o de pedido mal hecho", () => {
    expect(rechazoPermanente(400, 132001)).toBe(true);
    expect(rechazoPermanente(400, 100)).toBe(true);
    expect(rechazoPermanente(500, 132001)).toBe(false);
    expect(rechazoPermanente(400, undefined)).toBe(false);
    expect(rechazoPermanente(400, 131042)).toBe(false);
    expect(rechazoPermanente(400, 133000)).toBe(false);
  });
});
