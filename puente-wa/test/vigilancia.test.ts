import { describe, expect, it } from "vitest";
import { LATIDOS_ANTES_DE_REINICIAR, LATIDOS_MAX_ENTRE_REINICIOS, latidosParaReiniciar, veredictoDeSalud } from "../src/comun";
import { aplicarVigilancia, diarioNuevo, normalizarDiario, resumirEstado } from "../src/vigilancia";

const T0 = 1_800_000_000_000;
const MIN = 60_000;

describe("aplicarVigilancia: qué hacer en cada latido", () => {
  it("sano: todo al día, nada que hacer", () => {
    const { diario, accion } = aplicarVigilancia(diarioNuevo(), "sano", T0);
    expect(accion).toBe("nada");
    expect(diario).toMatchObject({ desconectadoSeguidos: 0, sinConexionDesde: null });
    expect(diario.ultimaConexionVista).toBe(new Date(T0).toISOString());
  });

  it("caído: primero se pide reconectar (lo barato) y se anota desde cuándo no hay conexión", () => {
    const r = aplicarVigilancia(diarioNuevo(), "caido", T0);
    expect(r.accion).toBe("pedir_reconexion");
    expect(r.diario).toMatchObject({ desconectadoSeguidos: 1, sinConexionDesde: T0 });
    // «desde cuándo» no se pisa en los latidos siguientes
    const r2 = aplicarVigilancia(r.diario, "caido", T0 + 30_000);
    expect(r2.diario.sinConexionDesde).toBe(T0);
    expect(r2.diario.desconectadoSeguidos).toBe(2);
  });

  it(`tras ${LATIDOS_ANTES_DE_REINICIAR} latidos caídos seguidos, el martillo (y la cuenta vuelve a cero)`, () => {
    let d = diarioNuevo();
    const acciones: string[] = [];
    for (let i = 0; i < LATIDOS_ANTES_DE_REINICIAR; i++) {
      const r = aplicarVigilancia(d, "caido", T0 + i * 30_000);
      acciones.push(r.accion);
      d = r.diario;
    }
    expect(acciones.slice(0, -1).every((a) => a === "pedir_reconexion")).toBe(true);
    expect(acciones.at(-1)).toBe("reiniciar");
    expect(d).toMatchObject({ reiniciosForzados: 1, desconectadoSeguidos: 0 });
  });

  it("un latido sano en medio corta la racha", () => {
    let d = diarioNuevo();
    for (let i = 0; i < LATIDOS_ANTES_DE_REINICIAR - 1; i++) d = aplicarVigilancia(d, "caido", T0).diario;
    d = aplicarVigilancia(d, "sano", T0).diario;
    expect(d.desconectadoSeguidos).toBe(0);
    expect(aplicarVigilancia(d, "caido", T0).accion).toBe("pedir_reconexion");
  });

  it("esperando a una persona (QR / desvinculado): NUNCA se reinicia (tumbaría el QR que está mirando)", () => {
    let d = diarioNuevo();
    for (let i = 0; i < 50; i++) {
      const r = aplicarVigilancia(d, "esperando-a-una-persona", T0 + i * 30_000);
      expect(r.accion).toBe("nada");
      d = r.diario;
    }
    expect(d.reiniciosForzados).toBe(0);
    expect(d.sinConexionDesde).toBe(T0); // pero sí cuenta como «sin conexión» para el estado y el aviso
  });

  it("no muta el diario que recibe", () => {
    const original = diarioNuevo();
    const copia = structuredClone(original);
    aplicarVigilancia(original, "caido", T0);
    expect(original).toEqual(copia);
  });
});

describe("normalizarDiario", () => {
  it("un diario viejo sin los campos nuevos no produce NaN", () => {
    const d = normalizarDiario({ latidos: 5 } as any);
    expect(d.latidos).toBe(5);
    expect(d.desconectadoSeguidos).toBe(0);
    expect(d.reiniciosForzados).toBe(0);
    expect(d.sinConexionDesde).toBe(null);
    expect(d.avisoActivo).toBe(false);
    const r = aplicarVigilancia(d, "caido", T0);
    expect(Number.isNaN(r.diario.desconectadoSeguidos)).toBe(false);
  });

  it("sin nada guardado, un diario nuevo", () => {
    expect(normalizarDiario(undefined)).toMatchObject({ latidos: 0, ultimoLatidoEn: null });
    expect(normalizarDiario(null)).toMatchObject({ latidos: 0 });
  });
});

describe("resumirEstado (lo que ve Juan en /api/estado)", () => {
  const base = { activo: true, vinculadoAlgunaVez: true, sinConexionDesde: null, ahora: T0 };

  it("conectado", () => {
    expect(resumirEstado({ ...base, conexion: "conectada" })).toEqual({ estado: "conectado", conectado: true, desconectadoMin: null });
  });

  it("necesita QR (sin vincular, esperando el código, o desvinculado desde el teléfono)", () => {
    expect(resumirEstado({ ...base, conexion: "esperando-qr", vinculadoAlgunaVez: false })).toMatchObject({ estado: "necesita_qr", conectado: false });
    expect(resumirEstado({ ...base, conexion: "desvinculada", sinConexionDesde: T0 - 7 * MIN })).toEqual({
      estado: "necesita_qr",
      conectado: false,
      desconectadoMin: 7,
    });
  });

  it("desconectado desde hace N min", () => {
    expect(resumirEstado({ ...base, conexion: "cerrada", sinConexionDesde: T0 - 12 * MIN - 5000 })).toEqual({
      estado: "desconectado",
      conectado: false,
      desconectadoMin: 12,
    });
    // El contenedor ni contesta: también es «desconectado» si antes estuvo vinculado.
    expect(resumirEstado({ ...base, conexion: null, sinConexionDesde: T0 - 3 * MIN })).toMatchObject({ estado: "desconectado", desconectadoMin: 3 });
  });

  it("iniciando: recién encendido, nunca estuvo vinculado", () => {
    expect(resumirEstado({ ...base, conexion: "arrancando", vinculadoAlgunaVez: false })).toMatchObject({ estado: "iniciando" });
    expect(resumirEstado({ ...base, conexion: null, vinculadoAlgunaVez: false, sinConexionDesde: T0 })).toMatchObject({ estado: "iniciando" });
  });

  it("apagado", () => {
    expect(resumirEstado({ ...base, activo: false, conexion: "conectada" })).toEqual({ estado: "apagado", conectado: false, desconectadoMin: null });
  });
});

describe("blindaje: el martillo no entra en ciclo", () => {
  it("cada reinicio forzado sin recuperar la conexión dobla la espera del siguiente, con tope de 1 hora", () => {
    expect([0, 1, 2, 3, 4, 5, 9, 50].map(latidosParaReiniciar)).toEqual([5, 10, 20, 40, 80, 120, 120, 120]);
    expect(latidosParaReiniciar(Number.NaN)).toBe(LATIDOS_ANTES_DE_REINICIAR);
    expect(LATIDOS_MAX_ENTRE_REINICIOS * 30).toBe(3600); // segundos

    let d = diarioNuevo();
    const reiniciosEn: number[] = [];
    for (let i = 1; i <= 200; i++) {
      const r = aplicarVigilancia(d, "caido", T0 + i * 30_000);
      d = r.diario;
      if (r.accion === "reiniciar") reiniciosEn.push(i);
    }
    // Antes: uno cada 5 latidos (40 reinicios en 200 latidos). Ahora: a los 5, 15, 35, 75 y 155.
    expect(reiniciosEn).toEqual([5, 15, 35, 75, 155]);
    expect(d).toMatchObject({ reiniciosForzados: 5, reiniciosSeguidos: 5 });
  });

  it("al volver la conexión la espera vuelve al principio; esperar a una persona no la toca", () => {
    let d = { ...diarioNuevo(), reiniciosSeguidos: 3, desconectadoSeguidos: 7 };
    d = aplicarVigilancia(d, "esperando-a-una-persona", T0).diario;
    expect(d).toMatchObject({ reiniciosSeguidos: 3, desconectadoSeguidos: 0 });
    d = aplicarVigilancia(d, "sano", T0 + 30_000).diario;
    expect(d.reiniciosSeguidos).toBe(0);
  });

  it("un diario guardado por una versión anterior (sin el campo nuevo) no da NaN", () => {
    const viejo = { ...diarioNuevo() } as any;
    delete viejo.reiniciosSeguidos;
    const d = normalizarDiario(viejo);
    expect(d.reiniciosSeguidos).toBe(0);
    expect(aplicarVigilancia(d, "caido", T0).accion).toBe("pedir_reconexion");
  });
});

describe("blindaje: el veredicto", () => {
  it("«bloqueada» espera a una persona: nunca se le pide reconectar ni se reinicia", () => {
    expect(veredictoDeSalud("bloqueada")).toBe("esperando-a-una-persona");
    expect(aplicarVigilancia(diarioNuevo(), veredictoDeSalud("bloqueada"), T0).accion).toBe("nada");
  });

  it("«vinculando» también, aunque el contenedor diga cerrada o arrancando; un contenedor mudo sigue siendo caído", () => {
    expect(veredictoDeSalud("cerrada", true)).toBe("esperando-a-una-persona");
    expect(veredictoDeSalud("arrancando", true)).toBe("esperando-a-una-persona");
    expect(veredictoDeSalud("cerrada", false)).toBe("caido");
    expect(veredictoDeSalud(null, true)).toBe("caido"); // no contestó: «vinculando» no se puede creer
    expect(veredictoDeSalud("conectada", true)).toBe("sano");
  });

  it("el estado público: «bloqueado», y «necesita QR» mientras se vincula", () => {
    const base = { activo: true, vinculadoAlgunaVez: true, sinConexionDesde: T0 - 3 * MIN, ahora: T0 };
    expect(resumirEstado({ ...base, conexion: "bloqueada" })).toEqual({ estado: "bloqueado", conectado: false, desconectadoMin: 3 });
    expect(resumirEstado({ ...base, conexion: "cerrada", vinculando: true }).estado).toBe("necesita_qr");
    expect(resumirEstado({ ...base, conexion: "cerrada" }).estado).toBe("desconectado");
    expect(resumirEstado({ ...base, conexion: undefined, vinculando: true }).estado).toBe("desconectado");
  });
});
