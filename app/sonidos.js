// Pantalla Sonidos: una sola lista con pianos, teclas, órganos, guitarras, baterías y pads.
// Elegir un sonido aquí no toca Live: lo deja pendiente en una parte del teclado (pestaña Teclado,
// que lo aplica con su botón) o, si es un preset de guitarra, lo manda a la pista de guitarra.

// Orígenes del catálogo que el teclado sabe cargar en una parte.
export const ORIGENES_TECLADO = ["plugin_auv2", "plugin_vst3", "ableton_user_library", "pad_lazo", "pad_glitch", "piano_otro", "piano_propuesta"];
const PREFIJO_GUITARRA = "preset_guitarra_";
const NOTA_NO_CARGA = "Este sonido todavía no se carga desde aquí";
const NOTA_PALETA = "Este tono de guitarra todavía no se carga desde aquí";
// Una sección por familia, en este orden. Lo de Arturia (de pago) no se muestra: se usa lo de Ableton.
const SECCIONES = [["Piano", "Pianos"], ["Teclas", "Teclas eléctricas"], ["Órgano", "Órganos"], ["Cuerdas y coros", "Cuerdas y coros"],
  ["Vientos", "Vientos"], ["Bajo", "Bajos"], ["Sintetizador", "Sintes"], ["Guitarra", "Guitarras"], ["Percusión", "Percusión"],
  ["Batería", "Baterías"], ["Pads", "Pads y glitch"], ["Mundo", "Mundo"], ["Efectos", "Efectos"], ["Bibliotecas", "Bibliotecas"]];
const OCULTOS = new Set(["Arturia"]);

// Sin tildes ni mayúsculas, para que «organo» encuentre «Órgano».
export function normalizar(texto) {
  return String(texto ?? "").normalize("NFD").replace(/\p{M}/gu, "").toLowerCase();
}

function textoBuscable(inst) {
  return normalizar([inst.nombre, inst.modelo, inst.fabricante, ...(inst.caracteristicas ?? []), ...(inst.artistas_asociados ?? [])].join(" "));
}

// Filtros vacíos no filtran. El texto son palabras sueltas: todas deben aparecer, en cualquier orden.
// Los favoritos (ids) pasan delante; cada grupo conserva el orden del catálogo.
export function filtrar(catalogo, {texto = "", tipo = "", banco = "", fabricante = "", favoritos = []} = {}) {
  const palabras = normalizar(texto).split(/\s+/).filter(Boolean);
  const lista = catalogo.filter(i => (!tipo || i.tipo === tipo) && (!banco || i.banco === banco) && (!fabricante || i.fabricante === fabricante)
    && palabras.every(p => textoBuscable(i).includes(p)));
  const favs = new Set(favoritos ?? []);
  return [...lista.filter(i => favs.has(i.id)), ...lista.filter(i => !favs.has(i.id))];
}

// A dónde se puede mandar un sonido. Sin Parte A/B para lo que el teclado no carga, y sin botón de pads
// (los pads se eligen en la pestaña Pads).
export function accionesDe(inst) {
  if (ORIGENES_TECLADO.includes(inst.origen))
    return {acciones: [{id: "parteA", texto: "Parte A"}, {id: "parteB", texto: "Parte B"}], nota: null};
  if (inst.origen === "preset_guitarra") return {acciones: [{id: "guitarra", texto: "Guitarra"}], nota: null};
  if (inst.origen === "guitarra_paleta") return {acciones: [], nota: NOTA_PALETA};
  return {acciones: [], nota: NOTA_NO_CARGA};
}

// Para los menús de la pestaña Teclado: lo que una parte puede cargar, por familia en el orden de SECCIONES
// (las familias que no están ahí van al final) y por nombre dentro de cada una.
export function familiasDelTeclado(catalogo) {
  const grupos = new Map();
  for (const i of catalogo) {
    if (!ORIGENES_TECLADO.includes(i.origen) || OCULTOS.has(i.banco)) continue;
    if (!grupos.has(i.tipo)) grupos.set(i.tipo, []);
    grupos.get(i.tipo).push({id: i.id, nombre: i.nombre});
  }
  const orden = SECCIONES.map(([t]) => t);
  const lugar = t => orden.includes(t) ? orden.indexOf(t) : orden.length;
  return [...grupos].sort(([a], [b]) => lugar(a) - lugar(b)).map(([tipo, sonidos]) => ({
    tipo, nombre: SECCIONES.find(([t]) => t === tipo)?.[1] ?? tipo,
    sonidos: sonidos.sort((a, b) => a.nombre.localeCompare(b.nombre, "es")),
  }));
}

async function cargarGuitarra(inst, ctx) {
  ctx.log(`Cargando ${inst.nombre} en GUITARRA...`);
  try {
    const resp = await fetch("/api/trabajo", {
      method: "POST", headers: {...ctx.H(), "Content-Type": "application/json"},
      body: JSON.stringify({tipo: "guitarra", id: inst.id.substring(PREFIJO_GUITARRA.length)}),
    });
    const datos = await resp.json();
    if (!resp.ok) throw new Error(datos.error || `Error HTTP ${resp.status}`);
    if (datos.estado === "en curso") {
      ctx.log("Procesando...");
      await ctx.pollTrabajo(datos.id);
    } else if (datos.estado === "listo") {
      ctx.log(`Insertado en Live: ${inst.nombre}. Audio y preset sin verificar.`);
    } else {
      throw new Error(datos.resultado?.mensaje || "El servidor devolvió un estado de carga desconocido");
    }
    ctx.addReciente(inst.id);
    return true;
  } catch (e) {
    ctx.log("Error: " + e.message, "error");
    return false;
  }
}

// Ejecuta una de las acciones de accionesDe. Devuelve true si el sonido quedó donde se pidió.
export async function ejecutarAccion(inst, accion, ctx) {
  if (!accionesDe(inst).acciones.some(a => a.id === accion)) {
    ctx.log(`«${inst.nombre}» no se puede mandar a «${accion}»`, "error");
    return false;
  }
  if (accion === "guitarra") return cargarGuitarra(inst, ctx);
  const parte = accion === "parteA" ? "A" : "B";
  await ctx.ponerEnParte(parte, inst.id);
  ctx.addReciente(inst.id);
  ctx.log(`«${inst.nombre}» queda pendiente en la Parte ${parte}; se aplica con «Aplicar al teclado».`);
  ctx.switchPanel("teclado");
  return true;
}

function leerLista(clave) {
  try {
    const valor = JSON.parse(localStorage.getItem(clave) || "[]");
    return Array.isArray(valor) ? valor : [];
  } catch {
    return [];
  }
}

function etiquetasDe(inst) {
  return [...new Set([inst.tipo, inst.banco, ...(inst.caracteristicas ?? []).slice(0, 3)].filter(Boolean))];
}

const unicos = (catalogo, campo) => [...new Set(catalogo.map(i => i[campo]).filter(Boolean))];

// ctx: {H, log, el, pollTrabajo, switchPanel, toggleFav, addReciente, ponerEnParte}
export function iniciarSonidos(ctx) {
  const {el} = ctx;
  const filtros = {texto: "", tipo: "", banco: "", fabricante: "", soloFavs: false, soloRecientes: false};
  const botonesFav = new Map();
  let promesa = null, catalogo = [], armado = false;

  // El catálogo se pide una vez; el teclado lo usa también para poner nombre a cada sonido.
  function cargarCatalogo() {
    promesa ??= fetch("/api/instrumentos", {headers: ctx.H()})
      .then(async resp => {
        if (!resp.ok) throw new Error("No se pudo cargar el catálogo de sonidos (HTTP " + resp.status + ")");
        return Object.values(await resp.json());
      })
      .catch(e => { promesa = null; throw e; });
    return promesa;
  }

  const nodo = id => document.getElementById(id);
  const mensaje = (texto, error = false) => {
    const caja = nodo("sonidos-mensaje");
    caja.textContent = texto;
    caja.hidden = !texto;
    caja.classList.toggle("error", error);
  };

  function armarSecciones() {
    const cuenta = t => catalogo.filter(i => i.tipo === t).length;
    const presentes = SECCIONES.filter(([t]) => cuenta(t));
    const botones = [["", "Todo", catalogo.length], ...presentes.map(([t, nombre]) => [t, nombre, cuenta(t)])].map(([tipo, nombre, n]) =>
      el("button", {class: "paleta", type: "button", "aria-pressed": String(filtros.tipo === tipo),
        onclick: () => {
          filtros.tipo = tipo;
          for (const b of nodo("sonidos-secciones").children) b.setAttribute("aria-pressed", String(b === boton(tipo)));
          pintar();
        }}, `${nombre} (${n})`));
    const porTipo = new Map(botones.map((b, i) => [i ? presentes[i - 1][0] : "", b]));
    const boton = t => porTipo.get(t);
    nodo("sonidos-secciones").replaceChildren(...botones);
  }

  function llenarSelect(id, valores, ordenar) {
    const select = nodo(id);
    select.replaceChildren(el("option", {value: ""}, "Todos"), ...[...valores].sort(ordenar).map(v => el("option", {value: v}, v)));
  }

  function armarFiltros() {
    armarSecciones();
    llenarSelect("sonidos-banco", unicos(catalogo, "banco"), (a, b) => a.localeCompare(b, "es"));
    llenarSelect("sonidos-fabricante", unicos(catalogo, "fabricante"), (a, b) => a.localeCompare(b, "es"));
    nodo("sonidos-buscar").addEventListener("input", e => { filtros.texto = e.target.value; pintar(); });
    for (const [id, campo] of [["sonidos-banco", "banco"], ["sonidos-fabricante", "fabricante"]])
      nodo(id).addEventListener("change", e => { filtros[campo] = e.target.value; pintar(); });
    for (const [id, campo] of [["sonidos-favs", "soloFavs"], ["sonidos-recientes", "soloRecientes"]])
      nodo(id).addEventListener("click", () => {
        filtros[campo] = !filtros[campo];
        nodo(id).setAttribute("aria-pressed", String(filtros[campo]));
        pintar();
      });
    armado = true;
  }

  function lista() {
    const favs = leerLista("pads_favs");
    let base = catalogo;
    if (filtros.soloRecientes) {                       // de la más reciente a la más antigua
      const porId = new Map(catalogo.map(i => [i.id, i]));
      base = leerLista("pads_recientes").map(id => porId.get(id)).filter(Boolean);
    }
    if (filtros.soloFavs) base = base.filter(i => favs.includes(i.id));
    return filtrar(base, {...filtros, favoritos: filtros.soloRecientes ? [] : favs});
  }

  function tarjeta(inst, favs) {
    const esFav = favs.includes(inst.id);
    const {acciones, nota} = accionesDe(inst);
    const boton = el("button", {class: "fav", type: "button", "aria-pressed": String(esFav),
      "aria-label": esFav ? `Quitar ${inst.nombre} de favoritos` : `Marcar ${inst.nombre} como favorito`,
      onclick: () => { ctx.toggleFav(inst.id); pintar(); botonesFav.get(inst.id)?.focus(); }}, esFav ? "★" : "☆");
    botonesFav.set(inst.id, boton);
    const detalle = [inst.fabricante, inst.modelo && inst.modelo !== inst.nombre ? inst.modelo : null].filter(Boolean).join(" · ");
    return el("article", {class: "tarjeta"},
      el("div", {class: "tarjeta-cabeza"}, el("h3", {class: "tarjeta-nombre", title: inst.nombre}, inst.nombre), boton),
      detalle ? el("p", {class: "tarjeta-sub"}, detalle) : null,
      el("ul", {class: "etiquetas", "aria-label": "Etiquetas"}, etiquetasDe(inst).map(t => el("li", {class: "tag"}, t))),
      el("div", {class: "tarjeta-acciones"},
        acciones.map(a => el("button", {class: "btn small", type: "button",
          "aria-label": a.id === "guitarra" ? `Cargar ${inst.nombre} en la pista de guitarra` : `Poner ${inst.nombre} en la ${a.texto}`,
          onclick: () => ejecutarAccion(inst, a.id, ctx)}, a.texto)),
        nota ? el("p", {class: "tarjeta-nota"}, nota) : null));
  }

  function pintar() {
    const favs = leerLista("pads_favs");
    const visibles = lista();
    botonesFav.clear();
    nodo("sonidos-lista").replaceChildren(...visibles.map(i => tarjeta(i, favs)));
    nodo("sonidos-cuenta").textContent = visibles.length === catalogo.length
      ? `${catalogo.length} sonidos` : `${visibles.length} de ${catalogo.length} sonidos`;
    mensaje(visibles.length ? "" : filtros.soloFavs ? "Todavía no marcaste favoritos con ★ que coincidan." :
      filtros.soloRecientes ? "Todavía no elegiste sonidos que coincidan." : "Ningún sonido coincide con la búsqueda.");
  }

  async function alEntrar() {
    try {
      catalogo = (await cargarCatalogo()).filter(i => !OCULTOS.has(i.banco));
    } catch (e) {
      mensaje(e.message, true);
      ctx.log("Error cargando sonidos: " + e.message, "error");
      return;
    }
    if (!armado) armarFiltros();
    pintar();
  }

  return {alEntrar, catalogo: cargarCatalogo};
}
