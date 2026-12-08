// Pads: cada pad del KeyLab prende o apaga un sonido propio (fondo, ritmo, golpe o efecto) en la pista PADS de Live.
// Aquí se elige el sonido de cada pad, se escucha antes y se aplica. El teclado toca; la pantalla solo configura.

export const COLORES = {Fondos: "64,190,170", Ritmos: "232,176,72", Golpes: "226,92,84", Efectos: "150,120,230"};
const MODOS = {bucle: "Suena siempre", golpe: "Golpe a cada pulso"};
const TOPE = 150;   // filas visibles de una vez: los golpes de Ableton son más de 2000

// Tonos para afinar los fondos: [valor que entiende el servidor, nombre]. Menores primero (lo más usado en ambient).
const NOTAS = [["do", "Do"], ["do#", "Do♯"], ["re", "Re"], ["mib", "Mi♭"], ["mi", "Mi"], ["fa", "Fa"], ["fa#", "Fa♯"],
  ["sol", "Sol"], ["lab", "La♭"], ["la", "La"], ["sib", "Si♭"], ["si", "Si"]];
export const TONOS = ["menor", "mayor"].flatMap(m => NOTAS.map(([v, n]) => [`${v} ${m}`, `${n} ${m}`]));

export function normalizar(t) {
  return String(t ?? "").normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();
}

export function filtrarSonidos(sonidos, {categoria = "", fuente = "", texto = ""} = {}) {
  const palabras = normalizar(texto).split(/\s+/).filter(Boolean);
  return sonidos.filter(s => (!categoria || s.categoria === categoria) && (!fuente || s.fuente === fuente)
    && palabras.every(p => normalizar(s.nombre).includes(p)));
}

export function fuentesDe(sonidos) {
  return [...new Set(sonidos.map(s => s.fuente))];
}

export function iniciarPadsLibres(ctx) {
  const {H, log, el, pollTrabajo} = ctx;
  const panel = document.getElementById("panel-pads");
  let datos = null, eleccion = [], aplicada = "", elegido = 0, filtro = {categoria: "", fuente: "", texto: ""}, verMas = 1;
  let escucha = null, tempo = null;
  let tono = localStorage.getItem("pads_tono") || "re menor";
  let tonoAplicado = localStorage.getItem("pads_tono_aplicado") || "re menor";
  let fijos = new Set(JSON.parse(localStorage.getItem("pads_fijos") || "[]"));   // pads que un estilo no cambia
  const guardarFijos = () => localStorage.setItem("pads_fijos", JSON.stringify([...fijos]));   // tempo: el del último estilo elegido, se aplica junto con los pads

  const porId = id => datos.sonidos.find(s => s.id === id);
  const pendiente = () => JSON.stringify(eleccion) !== aplicada || tono !== tonoAplicado;

  function pararEscucha() {
    if (!escucha) return;
    escucha.audio.pause();
    URL.revokeObjectURL(escucha.url);
    escucha = null;
    pintarLista();
  }

  async function escuchar(id) {
    const mismo = escucha?.id === id;
    pararEscucha();
    if (mismo) return;
    try {
      const resp = await fetch(`/api/pads/escuchar?id=${encodeURIComponent(id)}`, {headers: H()});
      if (!resp.ok) throw new Error((await resp.json()).error || `Error HTTP ${resp.status}`);
      const url = URL.createObjectURL(await resp.blob());
      const audio = new Audio(url);
      audio.loop = porId(id)?.modo === "bucle";
      escucha = {id, audio, url};
      audio.addEventListener("ended", pararEscucha);
      await audio.play();
      pintarLista();
    } catch (e) {
      log("No se pudo escuchar: " + e.message, "error");
    }
  }

  function pintarEstilos() {
    const caja = panel.querySelector("#pads-estilos");
    caja.replaceChildren(el("span", {class: "muted"}, "Estilos:"), ...(datos.estilos || []).map(e => {
      const b = el("button", {type: "button", class: "paleta", title: `Llena los 8 pads y pone el tempo en ${e.tempo}`}, e.nombre);
      b.addEventListener("click", () => {
        eleccion = e.pads.map((p, i) => fijos.has(i) ? eleccion[i] : {...p});
        tempo = e.tempo;
        pintarPads();
        pintarInspector();
      });
      return b;
    }));
  }

  function pintarPads() {
    const grid = panel.querySelector("#pads-grid");
    grid.replaceChildren(...eleccion.map((pad, i) => {
      const s = porId(pad.id);
      const boton = el("button", {type: "button", class: "pad-musical" + (i === elegido ? " selected" : ""),
        "aria-pressed": String(i === elegido), "aria-label": `Pad ${i + 1}: ${s?.nombre ?? "sin sonido"}`});
      boton.style.setProperty("--pad-rgb", COLORES[s?.categoria] ?? "127,127,127");
      boton.append(el("span", {class: "pad-cara"},
        el("span", {class: "pad-num"}, `${i + 1} · ${s?.categoria ?? ""}`),
        el("span", {class: "pad-nombre"}, s?.nombre ?? "Sin sonido"),
        el("span", {class: "pad-modo"}, (fijos.has(i) ? "Fijado · " : "") + (MODOS[pad.modo] ?? ""))));
      boton.addEventListener("click", () => { elegido = i; pintarPads(); pintarInspector(); });
      return boton;
    }));
    const estado = panel.querySelector("#pad-status");
    estado.textContent = pendiente() ? `Hay cambios sin aplicar${tempo ? ` (tempo ${tempo})` : ""}: pulsa «Aplicar a los pads».`
      : "Esto es lo último que aplicaste. Si abriste otro set en Live, pulsa «Aplicar a los pads» para ponerlo ahí.";
    estado.classList.toggle("pendiente", pendiente());
    panel.querySelector("#apply-pads-live").classList.toggle("pendiente", pendiente());
  }

  function fila(s) {
    const actual = eleccion[elegido]?.id === s.id;
    const sonando = escucha?.id === s.id;
    const play = el("button", {type: "button", class: "son-play", "aria-label": (sonando ? "Parar " : "Escuchar ") + s.nombre}, sonando ? "■" : "▶");
    play.addEventListener("click", () => escuchar(s.id));
    const usar = el("button", {type: "button", class: "son-usar"},
      el("span", {class: "son-nombre"}, s.nombre),
      el("span", {class: "son-desc"}, `${s.categoria} · ${s.fuente}`));
    usar.addEventListener("click", () => {
      eleccion[elegido] = {id: s.id, modo: s.modo};
      pintarPads();
      pintarInspector();
    });
    return el("div", {class: "son", "aria-current": String(actual)}, play, usar, el("span"));
  }

  function pintarLista() {
    const lista = panel.querySelector("#pads-lista");
    if (!lista || !datos) return;
    const todos = filtrarSonidos(datos.sonidos, filtro);
    const vistos = todos.slice(0, TOPE * verMas);
    lista.replaceChildren(...vistos.map(fila));
    if (todos.length > vistos.length) {
      const mas = el("button", {type: "button", class: "btn small"}, `Mostrar más (${todos.length - vistos.length})`);
      mas.addEventListener("click", () => { verMas++; pintarLista(); });
      lista.append(mas);
    }
    if (!todos.length) lista.append(el("p", {class: "muted", style: "padding:12px"}, "Nada con ese nombre."));
    panel.querySelector("#pads-cuenta").textContent = `${todos.length} sonidos`;
  }

  function pintarInspector() {
    const insp = panel.querySelector("#pad-inspector");
    const pad = eleccion[elegido];
    const s = porId(pad.id);
    const cat = (c, t) => {
      const b = el("button", {type: "button", class: "paleta", "aria-pressed": String(filtro.categoria === c)}, t);
      b.addEventListener("click", () => { filtro.categoria = c; verMas = 1; pintarInspector(); });
      return b;
    };
    const modo = m => {
      const b = el("button", {type: "button", class: "paleta", "aria-pressed": String(pad.modo === m)}, MODOS[m]);
      b.addEventListener("click", () => { pad.modo = m; pintarPads(); pintarInspector(); });
      return b;
    };
    const buscar = el("input", {type: "search", class: "search-input", placeholder: "Buscar: lluvia, beat, piano…", "aria-label": "Buscar sonidos", value: filtro.texto});
    buscar.addEventListener("input", () => { filtro.texto = buscar.value; verMas = 1; pintarLista(); });
    const fuente = el("select", {"aria-label": "De dónde viene"},
      el("option", {value: ""}, "Todas las fuentes"), ...fuentesDe(datos.sonidos).map(f => el("option", {value: f}, f)));
    fuente.value = filtro.fuente;
    fuente.addEventListener("change", () => { filtro.fuente = fuente.value; verMas = 1; pintarLista(); });
    const fijar = el("button", {type: "button", class: "paleta", "aria-pressed": String(fijos.has(elegido)),
      title: "Un pad fijado no cambia al elegir un estilo"}, fijos.has(elegido) ? "Fijado" : "Fijar");
    fijar.addEventListener("click", () => {
      fijos.has(elegido) ? fijos.delete(elegido) : fijos.add(elegido);
      guardarFijos();
      pintarPads();
      pintarInspector();
    });
    const escuchaActual = el("button", {type: "button", class: "btn small"}, "▶ Escuchar");
    escuchaActual.addEventListener("click", () => escuchar(pad.id));
    insp.replaceChildren(
      el("div", {class: "insp-cabeza"},
        el("div", {class: "insp-pad"}, `Pad ${elegido + 1}`),
        el("h2", {}, s?.nombre ?? "Sin sonido"),
        el("p", {}, s ? `${s.categoria} · ${s.fuente}` : ""),
        el("div", {class: "insp-acciones"}, modo("bucle"), modo("golpe"), escuchaActual, fijar)),
      el("div", {class: "pads-filtros"},
        el("div", {class: "modos"}, cat("", "Todo"), ...datos.categorias.map(c => cat(c, c))),
        buscar, fuente, el("span", {class: "muted", id: "pads-cuenta", style: "font-size:12px"})),
      el("div", {class: "sonidos", id: "pads-lista"}));
    pintarLista();
  }

  async function aplicar() {
    const boton = panel.querySelector("#apply-pads-live");
    boton.disabled = true;
    boton.textContent = "Aplicando…";
    try {
      const resp = await fetch("/api/trabajo", {method: "POST", headers: {...H(), "Content-Type": "application/json"},
        body: JSON.stringify(tempo ? {tipo: "pads_libres", pads: eleccion, tempo, tono} : {tipo: "pads_libres", pads: eleccion, tono})});
      const r = await resp.json();
      if (!resp.ok) throw new Error(r.error || `Error HTTP ${resp.status}`);
      await pollTrabajo(r.id, false);
      aplicada = JSON.stringify(eleccion);
      tonoAplicado = tono;
      localStorage.setItem("pads_tono_aplicado", tono);
      tempo = null;
      log("Pads aplicados en Live.");
    } catch (e) {
      log("No se aplicaron los pads: " + e.message, "error");
    } finally {
      boton.textContent = "Aplicar a los pads";
      boton.disabled = false;
      pintarPads();
    }
  }

  async function cargar() {
    try {
      const resp = await fetch("/api/pads/biblioteca", {headers: H()});
      datos = await resp.json();
      if (!resp.ok) throw new Error(datos.error || `Error HTTP ${resp.status}`);
      eleccion = datos.eleccion.map(p => ({id: p.id, modo: p.modo || porId(p.id)?.modo || "bucle"}));
      aplicada = JSON.stringify(eleccion);
      pintarEstilos();
      pintarPads();
      pintarInspector();
    } catch (e) {
      panel.querySelector("#pad-status").textContent = "No se pudo leer la biblioteca de sonidos: " + e.message;
    }
  }

  const selTono = panel.querySelector("#pads-tono");
  selTono.replaceChildren(...TONOS.map(([v, n]) => el("option", {value: v}, n)));
  selTono.value = TONOS.some(([v]) => v === tono) ? tono : "re menor";
  tono = selTono.value;
  selTono.addEventListener("change", () => {
    tono = selTono.value;
    localStorage.setItem("pads_tono", tono);
    if (datos) pintarPads();
  });
  panel.querySelector("#apply-pads-live").addEventListener("click", aplicar);
  cargar();
  return {pararEscucha};
}
