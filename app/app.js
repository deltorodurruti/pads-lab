// Pads Lab: la página principal; habla con el servidor local por su API

let TOKEN = window.PADS_TOKEN || null;
const H = () => ({ "X-Token": TOKEN });

// ============ INIT ============
document.addEventListener('DOMContentLoaded', async () => {
  try {
    const tokenMatch = document.documentElement.outerHTML.match(/const TOKEN="([^"]+)"/);
    if (tokenMatch) TOKEN = tokenMatch[1];

    await cargarEstado();

    initTabs();

    initEventListeners();
    window.addEventListener("focus", refrescarLive);   // al volver desde Live, la página se pone al día
    await iniciarModulos();

  } catch (e) {
    console.error("Init failed:", e);
    log("Error de inicialización: " + e.message, "error");
  }
});

async function cargarEstado() {
  try {
    const resp = await fetch("/api/estado", { headers: H() });
    if (!resp.ok) throw new Error("No se pudo cargar estado: " + resp.status);
    const data = await resp.json();

    // Estado de Live: arriba a la derecha, en una línea y sin inventar lo que no se leyó
    const liveConnected = data.live?.conectado === true;
    const detalle = document.getElementById("instrument-source");
    detalle.textContent = detalle.title = !liveConnected ? "Abre Live para tocar desde aquí"
      : [data.live.nombre_set, data.live.piano?.[1] && `Piano: ${data.live.piano[1]}`].filter(Boolean).join(" · ");
    document.getElementById("live-status-txt").textContent = liveConnected ? "Live conectado" : "Live cerrado";
    document.getElementById("live-status-dot").classList.toggle("connected", liveConnected);
    document.getElementById("live-dot").classList.toggle("active", liveConnected);

    log("Estado cargado: " + (liveConnected ? "Live conectado" : "Live desconectado"));
  } catch (e) {
    document.getElementById("instrument-source").textContent = "No se pudo leer Live";
    document.getElementById("live-status-txt").textContent = "No se pudo comprobar Live";
    document.getElementById("live-status-dot").classList.remove("connected");
    document.getElementById("live-dot").classList.remove("active");
    log("Error cargando estado: " + e.message, "error");
  }
}

// Vuelve a leer el estado de Live al volver a la página (como mucho cada 5 s).
let ultimoRefresco = 0;
async function refrescarLive() {
  if (Date.now() - ultimoRefresco < 5000) return;
  ultimoRefresco = Date.now();
  await cargarEstado();
}

// ============ TABS ============
function initTabs() {
  $$(".tab").forEach(a => {
    a.addEventListener("click", e => {
      e.preventDefault();
      const panel = a.dataset.panel;
      if (panel) switchPanel(panel);
    });
  });
}

function switchPanel(panelId) {
  const antes = $(".tab.active")?.dataset.panel;
  if (antes && antes !== panelId) alSalir[antes]?.();
  $$("section[id^='panel-']").forEach(s => s.hidden = true);
  $$(".tab").forEach(a => {
    const activa = a.dataset.panel === panelId;
    a.classList.toggle("active", activa);
    a.setAttribute("aria-selected", String(activa));
    a.removeAttribute("aria-current");
  });
  const target = document.getElementById("panel-" + panelId);
  if (target) { target.hidden = false; }
  const link = document.querySelector(`.tab[data-panel="${panelId}"]`);
  if (link) link.setAttribute("aria-current", "page");
  if (panelId === "ejercicios") cargarEjercicios();
  alEntrar[panelId]?.();
}

// Las pantallas Teclado y Sonidos son módulos ES (sonidos.js, teclado-ui.js). Se cargan con import() dinámico
// porque app.js se prueba como script clásico. Cada pantalla se pinta al abrir su pestaña.
const alEntrar = {};
const alSalir = {};

async function iniciarModulos() {
  try {
    const [sonidos, teclado, pads, mezcla] = await Promise.all([import("./sonidos.js"), import("./teclado-ui.js"),
      import("./pads-libres.js"), import("./mezcla.js")]);
    const guitarra = await import("./guitarra.js");
    let pantallaTeclado;
    const base = { H, log, el, pollTrabajo, switchPanel };
    const pantallaSonidos = sonidos.iniciarSonidos({ ...base, toggleFav, addReciente,
      ponerEnParte: (parte, id) => pantallaTeclado.ponerEnParte(parte, id) });
    pantallaTeclado = teclado.iniciarTeclado({ ...base, catalogo: pantallaSonidos.catalogo });
    alEntrar.sonidos = pantallaSonidos.alEntrar;
    alEntrar.teclado = pantallaTeclado.alEntrar;
    const pantallaPads = pads.iniciarPadsLibres(base);
    alSalir.pads = pantallaPads.pararEscucha;
    const pantallaMezcla = mezcla.iniciarMezcla(base);
    alEntrar.knobs = pantallaMezcla.alEntrar;
    alSalir.knobs = pantallaMezcla.alSalir;
    alEntrar.guitarra = guitarra.iniciarGuitarra(base).alEntrar;
    alEntrar[$(".tab.active")?.dataset.panel]?.();   // si ya se abrió una de ellas mientras cargaban
  } catch (e) {
    log("No se pudieron cargar las pantallas Teclado y Sonidos: " + e.message, "error");
  }
}

// ============ EJERCICIOS ============
async function cargarEjercicios() {
  try {
    const resp = await fetch("/api/ejercicios", { headers: H() });
    if (!resp.ok) throw new Error("No se pudo cargar ejercicios");
    const data = await resp.json();

    const instSelect = document.getElementById("ej-instrumento");
    const weekSelect = document.getElementById("ej-week");
    const exerciseSelect = document.getElementById("ej-exercise");

    instSelect.innerHTML = '<option value="piano">Piano (Beyer)</option><option value="guitarra">Guitarra (Alexander + Gypsy)</option>';

    const flatData = [];
    if (data.piano?.semanas) {
      data.piano.semanas.forEach(semana => {
        semana.ejercicios.forEach(ej => {
          flatData.push({ instrumento: "piano", semana: semana.semana, ...ej });
        });
      });
    }
    if (data.guitarra?.semanas) {
      data.guitarra.semanas.forEach(semana => {
        semana.ejercicios.forEach(ej => {
          flatData.push({ instrumento: "guitarra", semana: semana.semana, ...ej });
        });
      });
    }

    weekSelect.innerHTML = "";
    const weeks = [...new Set(flatData.map(e => e.semana))].sort((a,b)=>a-b);
    weeks.forEach(w => {
      const opt = document.createElement("option");
      opt.value = w;
      opt.textContent = `Semana ${w}`;
      weekSelect.appendChild(opt);
    });

    instSelect.onchange = () => actualizarEjercicios(flatData);
    weekSelect.onchange = () => actualizarEjercicios(flatData);
    exerciseSelect.onchange = () => mostrarEjercicio(flatData);

    actualizarEjercicios(flatData);
  } catch (e) {
    log("Error cargando ejercicios: " + e.message, "error");
  }
}

function actualizarEjercicios(flatData) {
  const inst = document.getElementById("ej-instrumento").value;
  const week = parseInt(document.getElementById("ej-week").value);
  const exerciseSelect = document.getElementById("ej-exercise");

  const ejercicios = flatData.filter(e => e.instrumento === inst && e.semana === week);
  exerciseSelect.innerHTML = "";
  ejercicios.forEach(e => {
    const opt = document.createElement("option");
    opt.value = e.num;
    opt.textContent = `Ejercicio ${e.num}: ${e.nombre || ''}`;
    exerciseSelect.appendChild(opt);
  });

  if (ejercicios.length > 0) {
    exerciseSelect.value = ejercicios[0].num;
    mostrarEjercicio(flatData);
  }
}

function mostrarEjercicio(data) {
  const inst = document.getElementById("ej-instrumento").value;
  const week = parseInt(document.getElementById("ej-week").value);
  const ejercicio = parseInt(document.getElementById("ej-exercise").value);

  const e = data.find(x => x.instrumento === inst && x.semana === week && x.num === ejercicio);
  const detail = document.getElementById("exercise-detail");
  const diagram = document.getElementById("exercise-diagram");

  if (e) {
    detail.innerHTML = `
      <strong>${esc(e.nombre || "Ejercicio " + ejercicio)}</strong><br>
      Tempo: ${esc(e.tempo || 60)} BPM<br>
      Compás: ${esc(e.compas || "4/4")}<br>
      ${(e.notas || []).map(n => esc(n)).join(" · ")}
    `;
    diagram.textContent = e.digitaciones ? "Digitación: " + e.digitaciones : "";
    document.getElementById("ej-send-live").hidden = inst !== "piano" || !e.notas?.length;
  } else {
    detail.textContent = "Selecciona un ejercicio";
    diagram.innerHTML = "";
  }
}

async function enviarEjercicioALive() {
  const inst = document.getElementById("ej-instrumento").value;
  const week = parseInt(document.getElementById("ej-week").value);
  const ejercicio = parseInt(document.getElementById("ej-exercise").value);


  log(`Enviando ejercicio ${inst} semana ${week} ejercicio ${ejercicio} a Live...`);
  try {
    const resp = await fetch("/api/trabajo", {
      method: "POST",
      headers: { ...H(), "Content-Type": "application/json" },
      body: JSON.stringify({ tipo: "ejercicio", instrumento: inst, semana: week, ejercicio: ejercicio })
    });
    const result = await resp.json();
    if (result.estado === "listo") {
      log("Ejercicio enviado a Live");
    } else if (result.estado === "en curso") {
      log("Procesando...");
      await pollTrabajo(result.id);
    } else {
      throw new Error(result.resultado?.mensaje || result.error || "Live no confirmó el ejercicio");
    }
  } catch (e) {
    log("Error: " + e.message, "error");
  }
}

async function pollTrabajo(id, refrescar = true) {
  if (!id) throw new Error("El servidor no devolvió un identificador de trabajo");
  const limite = Date.now() + 610000;
  while (Date.now() < limite) {
    const resp = await fetch(`/api/trabajo/${encodeURIComponent(id)}`, { headers: H() });
    const data = await resp.json();
    if (!resp.ok) throw new Error(data.error || `Error HTTP ${resp.status}`);
    if (data.estado === "listo") {
      log(data.tipo === "teclas" || data.tipo === "guitarra"
        ? "Insertado en Live. Audio y preset sin verificar."
        : "Completado: " + (data.resultado?.mensaje || "OK"));
      if (refrescar) await cargarEstado();
      return data;
    }
    if (data.estado === "error") throw new Error(data.resultado?.mensaje || data.lineas?.at(-1) || "La carga falló");
    if (data.estado !== "en curso") throw new Error("Estado de trabajo desconocido");
    await new Promise(resolve => setTimeout(resolve, 1000));
  }
  throw new Error("La carga excedió el tiempo de espera; comprueba Live antes de repetirla");
}
// ============ EVENT LISTENERS ============
function initEventListeners() {
  document.getElementById("log-toggle")?.addEventListener("click", () => {
    const panel = document.getElementById("log-panel");
    panel.hidden = !panel.hidden;
    panel.classList.toggle("open", !panel.hidden);
  });

  document.getElementById("log-close")?.addEventListener("click", () => {
    document.getElementById("log-panel").classList.remove("open");
    document.getElementById("log-panel").hidden = true;
  });

  document.getElementById("ej-send-live")?.addEventListener("click", enviarEjercicioALive);
}

function toggleFav(id){
  const favs = JSON.parse(localStorage.getItem("pads_favs")||"[]");
  const i=favs.indexOf(id);
  if(i===-1)favs.push(id);else favs.splice(i,1);
  localStorage.setItem("pads_favs",JSON.stringify(favs));
}

function addReciente(id){
  let recs = JSON.parse(localStorage.getItem("pads_recientes")||"[]");
  recs = [id,...recs.filter(x=>x!==id)].slice(0,8);
  localStorage.setItem("pads_recientes",JSON.stringify(recs));
}


// ============ UTILITIES ============
const $ = (sel) => document.querySelector(sel);
// Los nombres vienen de archivos del disco y de catálogos: van a la página escapados, nunca como HTML.
const esc = (v) => String(v ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const $$ = (sel) => document.querySelectorAll(sel);

function el(tag, attrs={}, ...children) {
  const e=document.createElement(tag);
  Object.entries(attrs).forEach(([k,v])=>{if(k==="class")e.className=v;else if(k.startsWith("on"))e.addEventListener(k.slice(2),v);else if(v!==false&&v!=null)e.setAttribute(k,v)});
  children.flat().forEach(c=>c!=null&&e.append(c));
  return e;
}

function log(msg, type = "info") {
  if (type === "error" || msg.startsWith("Cargando ")) {
    const panel = document.getElementById("log-panel");
    if (panel) { panel.hidden = false; panel.classList.add("open"); }
  }
  const logContent = document.getElementById("log-content");
  if (logContent) {
    const entry = document.createElement("div");
    entry.className = "log-entry log-" + type;
    entry.textContent = `[${new Date().toLocaleTimeString()}] ${msg}`;
    logContent.appendChild(entry);
    logContent.scrollTop = logContent.scrollHeight;
  }
  console.log(`[${type}] ${msg}`);
}
