// Pantalla Teclado: parte el teclado del KeyLab en dos (A a la izquierda, B a la derecha), las superpone o
// deja una sola, y elige qué pista MIDI de Live toca cada parte. La pantalla no toca notas: solo configura Live.
// «Aplicar al teclado» manda el trabajo {tipo:"teclado"}; «Deshacer» manda {tipo:"teclado_deshacer"}.

import {familiasDelTeclado} from "./sonidos.js";

export const RANGO_TECLADO = [36, 96];                       // MIDI de las 61 teclas del KeyLab Essential 61
const CORTE_POR_DEFECTO = 60;
const MODOS = ["una", "dividir", "superponer"];
const NOMBRES_NOTA = ["Do", "Do♯", "Re", "Re♯", "Mi", "Fa", "Fa♯", "Sol", "Sol♯", "La", "La♯", "Si"];
const NEGRAS = new Set([1, 3, 6, 8, 10]);

// 60 → «Do 4 (60)»: nombre de nota (Do central = Do 4) y número MIDI.
export function nombreNota(n) {
  return `${NOMBRES_NOTA[n % 12]} ${Math.floor(n / 12) - 1} (${n})`;
}

const acotar = (n, min, max) => Math.min(max, Math.max(min, n));

const esNegra = n => NEGRAS.has(n % 12);
const ANCHO_NEGRA = 0.6;                                     // en anchos de tecla blanca, centrada en la juntura

// Bordes [izquierdo, derecho] de cada tecla, medidos en teclas blancas desde el Do 2, como en un piano de verdad.
// ANCHO_NEGRA va con el alto de las negras en index.html (.kb-tecla.negra): si cambia uno, mira el otro.
const BORDES = [];
for (let n = RANGO_TECLADO[0], blancas = 0; n <= RANGO_TECLADO[1]; n++) {
  BORDES.push(esNegra(n) ? [blancas - ANCHO_NEGRA / 2, blancas + ANCHO_NEGRA / 2] : [blancas, blancas + 1]);
  if (!esNegra(n)) blancas++;
}
export const bordesTecla = n => BORDES[n - RANGO_TECLADO[0]];
const BLANCAS = bordesTecla(RANGO_TECLADO[1])[1];            // 36 teclas blancas en las 61

// La tecla bajo el clic en el teclado dibujado de 0 a `ancho` (las negras van encima de las blancas). El corte es la
// primera tecla de la Parte B, así que va de 37 a 96: con 36 la Parte A se quedaría sin teclas.
export function posicionCorte(x, ancho) {
  if (!(ancho > 0) || !Number.isFinite(x)) throw new RangeError("posicionCorte necesita un x finito y un ancho mayor que 0");
  const u = x / ancho * BLANCAS;
  let nota = u < 0 ? RANGO_TECLADO[0] : RANGO_TECLADO[1];
  for (let n = RANGO_TECLADO[0]; n <= RANGO_TECLADO[1]; n++) {
    const [izq, der] = bordesTecla(n);
    if (u >= izq && u < der && (esNegra(n) || n === RANGO_TECLADO[1] || !esNegra(n + 1) || u < bordesTecla(n + 1)[0])) { nota = n; break; }
  }
  return acotar(nota, RANGO_TECLADO[0] + 1, RANGO_TECLADO[1]);
}

// Lo que se manda al servidor. En «Una parte» no hay Parte B ni forzar, aunque la interfaz recuerde lo elegido antes.
export function estadoDesdeUI(ui) {
  const parte = p => ({pista: p?.pista ?? null, sonido: p?.sonido ?? null});
  const una = ui.modo === "una";
  return {modo: ui.modo, corte: ui.corte, parteA: parte(ui.parteA),
    parteB: una || !ui.parteB ? null : parte(ui.parteB), forzar: !una && ui.forzar === true};
}

// La Parte B no existe en «Una parte»: su caja se oculta (también para lectores de pantalla).
export function pintarParteB(caja, ui) {
  const oculta = ui.modo === "una";
  caja.hidden = oculta;
  if (oculta) caja.setAttribute("aria-hidden", "true"); else caja.removeAttribute("aria-hidden");
}

// Aviso sobre la pista elegida para la Parte B, o null si no hace falta. Con aviso hay que marcar «Usar igual».
export function avisoParteB(ui) {
  if (ui.modo === "una" || !ui.parteB?.pista) return null;
  if (ui.parteB.pista === ui.parteA?.pista) return "Es la misma pista que la Parte A: la Parte B pisaría su sonido.";
  const uso = (ui.pistas ?? []).find(p => p.nombre === ui.parteB.pista)?.uso;
  if (uso === "pads") return "Esta pista la usan los pads: si la usas aquí, el sonido de esos pads cambia.";
  if (uso === "teclas") return "Esta pista es la de las teclas (el piano): la Parte B pisaría ese piano.";
  return null;
}

// Por qué «Aplicar al teclado» no puede pulsarse todavía, o null si puede.
export function motivoNoAplicable(ui) {
  if (!ui.live) return "Abre Live con la copia del set";
  if (!ui.parteA?.pista) return "Elige la pista de la Parte A";
  if (!ui.parteA.sonido) return "Elige el sonido de la Parte A";
  if (ui.modo !== "una") {
    if (!ui.parteB?.pista) return "Elige la pista de la Parte B";
    if (!ui.parteB.sonido) return "Elige el sonido de la Parte B";
    if (avisoParteB(ui) && !ui.forzar) return "Marca «Usar igual» para confirmar la pista de la Parte B";
  }
  return null;
}

const EXPLICACION = {
  una: "Todo el teclado toca la Parte A.",
  dividir: "La Parte A suena a la izquierda y la Parte B desde el corte hacia la derecha. Haz clic en una tecla (o usa las flechas) para mover el corte.",
  superponer: "Las dos partes suenan juntas en todo el teclado.",
};

function textoCorte(ui) {
  const [primera, ultima] = RANGO_TECLADO;
  if (ui.modo === "una") return `La Parte A cubre de ${nombreNota(primera)} a ${nombreNota(ultima)}.`;
  if (ui.modo === "superponer") return `Las dos partes cubren de ${nombreNota(primera)} a ${nombreNota(ultima)}.`;
  return `Corte en ${nombreNota(ui.corte)}. Parte A: de ${nombreNota(primera)} a ${nombreNota(ui.corte - 1)}. Parte B: de ${nombreNota(ui.corte)} a ${nombreNota(ultima)}.`;
}

// Tramos de colores sobre el teclado: una fila por parte que cubre todo, o una fila con los dos tramos del corte.
function filasDeBandas(ui) {
  const [primera, ultima] = RANGO_TECLADO;
  if (ui.modo === "superponer") return [[{parte: "A", desde: primera, hasta: ultima}], [{parte: "B", desde: primera, hasta: ultima}]];
  if (ui.modo === "dividir")
    return [[{parte: "A", desde: primera, hasta: ui.corte - 1}, {parte: "B", desde: ui.corte, hasta: ultima}]];
  return [[{parte: "A", desde: primera, hasta: ultima}]];
}

const porcentaje = u => `${(u / BLANCAS * 100).toFixed(3)}%`;     // u: en teclas blancas

const vacio = () => ({pista: null, sonido: null});

// ctx: {H, log, el, pollTrabajo, switchPanel, catalogo}. Devuelve {alEntrar, ponerEnParte}.
export function iniciarTeclado(ctx) {
  const {el} = ctx;
  const nodo = id => document.getElementById(id);
  const ui = {modo: "una", corte: CORTE_POR_DEFECTO, parteA: vacio(), parteB: vacio(), forzar: false,
    live: false, pistas: [], aviso: null, puedeDeshacer: false, ocupado: false, cargado: false, sucio: false};
  let nombres = new Map();                                    // id del catálogo → nombre
  let familias = [];                                          // [{tipo, nombre, sonidos: [{id, nombre}]}]
  const familiaVista = {a: null, b: null};                    // familia abierta en el menú de cada parte
  let lectura = null;
  const teclas = [];

  // ---- teclado dibujado como un piano: blancas de un ancho y negras encima, en el orden de las notas
  const dibujo = nodo("teclado-dibujo");
  const marca = el("div", {class: "kb-corte", "aria-hidden": "true"});
  for (let n = RANGO_TECLADO[0]; n <= RANGO_TECLADO[1]; n++) {
    const tecla = el("div", {class: "kb-tecla" + (esNegra(n) ? " negra" : ""), "aria-hidden": "true"});
    const [izq, der] = bordesTecla(n);
    tecla.style.left = porcentaje(izq);
    tecla.style.width = porcentaje(der - izq);
    teclas.push(tecla);
  }
  dibujo.replaceChildren(...teclas, marca);
  nodo("teclado-escala").replaceChildren(...[0, 1, 2, 3, 4, 5].map(i => {
    const n = RANGO_TECLADO[0] + 12 * i;
    const etiqueta = el("span", {class: "kb-nota"}, nombreNota(n));
    etiqueta.style.left = porcentaje(bordesTecla(n)[0]);
    return etiqueta;
  }));

  const estado = (texto, error = false) => {
    const caja = nodo("teclado-estado");
    caja.textContent = texto;
    caja.classList.toggle("error", error);
  };

  function pintarTeclado() {
    const dividir = ui.modo === "dividir";
    teclas.forEach((tecla, i) => {
      const n = RANGO_TECLADO[0] + i;
      tecla.setAttribute("data-parte", ui.modo === "superponer" ? "AB" : dividir && n >= ui.corte ? "B" : "A");
    });
    marca.hidden = !dividir;
    marca.style.left = porcentaje(bordesTecla(ui.corte)[0]);
    dibujo.setAttribute("aria-valuenow", String(ui.corte));
    dibujo.setAttribute("aria-valuetext", nombreNota(ui.corte));
    dibujo.setAttribute("aria-disabled", String(!dividir));
    dibujo.setAttribute("tabindex", dividir ? "0" : "-1");
    nodo("teclado-bandas").replaceChildren(...filasDeBandas(ui).map(fila => {
      const caja = el("div", {class: "kb-fila"}, fila.map(b => {
        const banda = el("div", {class: "kb-banda", "data-parte": b.parte}, `Parte ${b.parte}`);
        banda.style.left = porcentaje(bordesTecla(b.desde)[0]);
        banda.style.width = porcentaje(bordesTecla(b.hasta)[1] - bordesTecla(b.desde)[0]);
        return banda;
      }));
      return caja;
    }));
    nodo("teclado-corte").textContent = textoCorte(ui);
    nodo("teclado-explica").textContent = EXPLICACION[ui.modo];
    nodo("teclado-lado-a").textContent = {una: "todo el teclado", dividir: "izquierda", superponer: "todo el teclado"}[ui.modo];
    nodo("teclado-lado-b").textContent = ui.modo === "dividir" ? "derecha" : "todo el teclado";
    for (const modo of MODOS) nodo("teclado-modo-" + modo).setAttribute("aria-pressed", String(ui.modo === modo));
  }

  function pintarPista(letra, parte) {
    const select = nodo("teclado-pista-" + letra);
    const midi = ui.pistas.filter(p => p.midi);
    const etiqueta = p => p.nombre + (p.uso === "pads" ? " (pads)" : p.uso === "teclas" ? " (teclas)" : "");
    const opciones = ui.live
      ? midi.map(p => el("option", {value: p.nombre}, etiqueta(p)))
      : parte.pista ? [el("option", {value: parte.pista}, parte.pista)] : [];       // sin Live: lo guardado, sin poder cambiarlo
    select.replaceChildren(el("option", {value: ""}, "Elige una pista"), ...opciones);
    select.value = parte.pista ?? "";
    select.disabled = ui.ocupado || !ui.live;
    const pista = ui.pistas.find(p => p.nombre === parte.pista);
    nodo("teclado-reemplaza-" + letra).textContent = !ui.live || !pista ? "" :
      pista.dispositivos.length ? `Se va a reemplazar lo que hay en la pista: ${pista.dispositivos.join(", ")}.` : "La pista no tiene dispositivos.";
    nodo("teclado-sonido-" + letra).textContent = parte.sonido ? (nombres.get(parte.sonido) ?? parte.sonido) : "Ninguno todavía";
    pintarMenus(letra, parte);
  }

  // Familia y Sonido: la familia abierta es la que se eligió en el menú o, si no, la del sonido de la parte.
  function pintarMenus(letra, parte) {
    const delSonido = familias.find(f => f.sonidos.some(s => s.id === parte.sonido));
    const abierta = familias.find(f => f.tipo === familiaVista[letra]) ?? delSonido ?? familias[0];
    const menuFamilia = nodo("teclado-familia-" + letra);
    menuFamilia.replaceChildren(...familias.map(f => el("option", {value: f.tipo}, `${f.nombre} (${f.sonidos.length})`)));
    menuFamilia.value = abierta?.tipo ?? "";
    const menuSonido = nodo("teclado-elegir-sonido-" + letra);
    menuSonido.replaceChildren(el("option", {value: ""}, abierta ? "Elige un sonido" : "Sin sonidos"),
      ...(abierta?.sonidos ?? []).map(s => el("option", {value: s.id}, s.nombre)));
    menuSonido.value = abierta?.sonidos.some(s => s.id === parte.sonido) ? parte.sonido : "";
    menuFamilia.disabled = menuSonido.disabled = ui.ocupado || !familias.length;
  }

  function pintarPartes() {
    pintarPista("a", ui.parteA);
    pintarPista("b", ui.parteB);
    pintarParteB(nodo("teclado-parte-b"), ui);
    const aviso = avisoParteB(ui);
    nodo("teclado-aviso-b").textContent = aviso ?? "";
    nodo("teclado-forzar-caja").hidden = !aviso;
    nodo("teclado-forzar").checked = ui.forzar;
  }

  function pintarAcciones() {
    const motivo = motivoNoAplicable(ui);
    const aplicar = nodo("teclado-aplicar");
    aplicar.disabled = ui.ocupado || motivo !== null;
    aplicar.textContent = ui.ocupado ? "Aplicando…" : "Aplicar al teclado";
    nodo("teclado-motivo").textContent = ui.ocupado ? "" : motivo ?? "";
    const deshacer = nodo("teclado-deshacer");
    deshacer.hidden = !ui.puedeDeshacer;
    deshacer.disabled = ui.ocupado || !ui.live;
    nodo("teclado-aviso").textContent = ui.aviso ?? "";
    nodo("teclado-aviso").hidden = !ui.aviso;
  }

  const pintar = () => { pintarTeclado(); pintarPartes(); pintarAcciones(); };

  // ---- estado
  function quitarPistasQueYaNoExisten() {
    if (!ui.live) return;
    const midi = ui.pistas.filter(p => p.midi).map(p => p.nombre);
    for (const parte of [ui.parteA, ui.parteB]) if (parte.pista && !midi.includes(parte.pista)) parte.pista = null;
  }

  // Lo de Live (pistas, si está abierto) se refresca siempre; lo elegido en pantalla solo se sustituye si no hay cambios sin aplicar.
  function adoptar(datos) {
    ui.pistas = datos.pistas ?? [];
    ui.live = datos.live === true;
    ui.aviso = datos.aviso ?? null;
    ui.puedeDeshacer = datos.puede_deshacer === true;
    if (!ui.sucio) {
      const e = datos.estado ?? {};
      ui.modo = MODOS.includes(e.modo) ? e.modo : "una";
      ui.corte = Number.isInteger(e.corte) && e.corte > RANGO_TECLADO[0] && e.corte <= RANGO_TECLADO[1] ? e.corte : CORTE_POR_DEFECTO;
      ui.parteA = {pista: e.parteA?.pista ?? null, sonido: e.parteA?.sonido ?? null};
      if (e.parteB) ui.parteB = {pista: e.parteB.pista ?? null, sonido: e.parteB.sonido ?? null};   // sin Parte B guardada se conserva lo elegido
      ui.forzar = false;
    }
    quitarPistasQueYaNoExisten();
  }

  async function leer() {
    const resp = await fetch("/api/teclado/partes", {headers: ctx.H()});
    const datos = await resp.json();
    if (!resp.ok) throw new Error(datos.error || `HTTP ${resp.status}`);
    try {
      const catalogo = await ctx.catalogo();
      nombres = new Map(catalogo.map(i => [i.id, i.nombre]));
      familias = familiasDelTeclado(catalogo);
    } catch {
      nombres = new Map();                                    // sin catálogo se muestra el id
      familias = [];
    }
    adoptar(datos);
    ui.cargado = true;
    pintar();
  }

  // Una sola lectura a la vez; si ya hay una en curso, se espera esa.
  function cargar() {
    lectura ??= leer()
      .catch(e => { estado("No se pudo leer el teclado: " + e.message, true); ctx.log("Error leyendo el teclado: " + e.message, "error"); pintar(); })
      .finally(() => { lectura = null; });
    return lectura;
  }

  const cambiar = () => { ui.sucio = true; pintar(); };

  // Lo llama la pantalla Sonidos: deja el sonido pendiente en la parte, sin aplicar nada.
  async function ponerEnParte(letra, id) {
    if (!ui.cargado) await cargar();
    ui["parte" + letra].sonido = id;
    familiaVista[letra.toLowerCase()] = null;                  // los menús muestran la familia del sonido nuevo
    if (letra === "B" && ui.modo === "una") ui.modo = "dividir";    // la Parte B no se vería en «Una parte»
    estado(`«${nombres.get(id) ?? id}» queda en la Parte ${letra}. Falta pulsar «Aplicar al teclado».`);
    cambiar();
  }

  function moverCorte(n) {
    ui.corte = acotar(n, RANGO_TECLADO[0] + 1, RANGO_TECLADO[1]);
    cambiar();
  }

  // ---- trabajos en Live
  async function correr(cuerpo, enCurso, listo) {
    ui.ocupado = true;
    nodo("panel-teclado").inert = true;
    estado(enCurso);
    pintar();
    try {
      const resp = await fetch("/api/trabajo", {method: "POST", headers: {...ctx.H(), "Content-Type": "application/json"}, body: JSON.stringify(cuerpo)});
      const datos = await resp.json();
      if (!resp.ok) throw new Error(datos.error || `HTTP ${resp.status}`);
      const trabajo = datos.estado === "en curso" ? await ctx.pollTrabajo(datos.id) : datos;
      if (trabajo.estado !== "listo") throw new Error(trabajo.resultado?.mensaje || "Live no terminó el cambio");
      ui.sucio = false;
      const releido = await leer().then(() => true, () => false);
      estado(listo + (releido ? "" : " No se pudo releer el estado desde el servidor."));
    } catch (e) {
      estado("No se pudo: " + e.message, true);
      ctx.log("Error en el teclado: " + e.message, "error");
    } finally {
      ui.ocupado = false;
      nodo("panel-teclado").inert = false;
      pintar();
      nodo(cuerpo.tipo === "teclado" ? "teclado-aplicar" : "teclado-deshacer").focus?.();
    }
  }

  const aplicar = () => ui.ocupado || motivoNoAplicable(ui) ? undefined :
    correr({tipo: "teclado", ...estadoDesdeUI(ui)}, "Aplicando al teclado…", "Aplicado en Live. El sonido no se oye desde aquí: compruébalo tocando el teclado.");
  const deshacer = () => ui.ocupado || !ui.live ? undefined :
    correr({tipo: "teclado_deshacer"}, "Deshaciendo…", "Deshecho: Live volvió a como estaba antes del último «Aplicar». La pantalla conserva lo que habías elegido; pulsa «Aplicar al teclado» para repetirlo.");

  // ---- eventos
  for (const modo of MODOS)
    nodo("teclado-modo-" + modo).addEventListener("click", () => { ui.modo = modo; cambiar(); });
  dibujo.addEventListener("click", e => {
    const caja = dibujo.getBoundingClientRect();
    if (ui.modo !== "dividir" || !(caja.width > 0) || !Number.isFinite(e.clientX)) return;
    moverCorte(posicionCorte(e.clientX - caja.left, caja.width));
    dibujo.focus();
  });
  dibujo.addEventListener("keydown", e => {
    const destino = {ArrowRight: ui.corte + 1, ArrowUp: ui.corte + 1, ArrowLeft: ui.corte - 1, ArrowDown: ui.corte - 1,
      PageUp: ui.corte + 12, PageDown: ui.corte - 12, Home: RANGO_TECLADO[0] + 1, End: RANGO_TECLADO[1]}[e.key];
    if (ui.modo !== "dividir" || destino === undefined) return;
    e.preventDefault();
    moverCorte(destino);
  });
  for (const letra of ["a", "b"]) {
    nodo("teclado-pista-" + letra).addEventListener("change", e => {
      ui["parte" + letra.toUpperCase()].pista = e.target.value || null;   // se busca al cambiar: adoptar() renueva los objetos
      ui.forzar = false;                                      // la confirmación vale para la pista que se vio, no para otra
      cambiar();
    });
    nodo("teclado-elegir-" + letra).addEventListener("click", () => ctx.switchPanel("sonidos"));
    nodo("teclado-familia-" + letra).addEventListener("change", e => { familiaVista[letra] = e.target.value; pintar(); });
    nodo("teclado-elegir-sonido-" + letra).addEventListener("change", e => {
      if (!e.target.value) return;
      ui["parte" + letra.toUpperCase()].sonido = e.target.value;
      cambiar();
    });
  }
  nodo("teclado-forzar").addEventListener("change", e => { ui.forzar = e.target.checked; pintar(); });
  nodo("teclado-aplicar").addEventListener("click", aplicar);
  nodo("teclado-deshacer").addEventListener("click", deshacer);
  nodo("teclado-releer").addEventListener("click", cargar);

  pintar();
  return {alEntrar: cargar, ponerEnParte};
}
