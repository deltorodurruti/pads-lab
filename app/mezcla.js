// Mezcla: los 9 faders del KeyLab tal como están en el teclado. Cada uno mueve el volumen de una pista de Live;
// aquí se ve cuál, se cambia la pista que mueve y se sigue en vivo cuando mueves el fader físico.

export const PERIODO = 1500;   // ms entre lecturas mientras la pestaña está abierta

export function porcentaje(valor) {
  return typeof valor === "number" && Number.isFinite(valor) ? Math.round(valor * 100) : null;
}

export function iniciarMezcla(ctx) {
  const {H, log, el} = ctx;
  const caja = document.getElementById("faders");
  const aviso = document.getElementById("faders-aviso");
  let timer = null, arrastrando = null, columnas = [];

  const enVuelo = {};      // un envío por fader a la vez: al arrastrar solo viaja el último valor
  async function mover(indice, valor) {
    if (enVuelo[indice]) { enVuelo[indice].siguiente = valor; return; }
    enVuelo[indice] = {siguiente: null};
    try {
      const resp = await fetch("/api/control", {method: "POST", headers: {...H(), "Content-Type": "application/json"},
        body: JSON.stringify({tipo: "fader", indice, valor})});
      const r = await resp.json();
      if (!resp.ok) throw new Error(r.error || `Error HTTP ${resp.status}`);
    } catch (e) {
      log(`Fader ${indice + 1}: ${e.message}`, "error");
    }
    const {siguiente} = enVuelo[indice];
    delete enVuelo[indice];
    if (siguiente !== null) await mover(indice, siguiente);
  }

  async function asignar(indice, pista) {
    try {
      const resp = await fetch("/api/faders", {method: "POST", headers: {...H(), "Content-Type": "application/json"},
        body: JSON.stringify({indice, pista: pista || null})});
      const r = await resp.json();
      if (!resp.ok) throw new Error(r.error || `Error HTTP ${resp.status}`);
      log(`Fader ${indice + 1} ahora mueve ${pista || "nada"}.`);
      await leer();
    } catch (e) {
      log(`No se cambió el fader ${indice + 1}: ${e.message}`, "error");
    }
  }

  function construir(datos) {
    columnas = datos.faders.map(f => {
      const slider = el("input", {type: "range", min: "0", max: "1", step: "0.01", class: "fader-barra",
        "aria-label": `Fader ${f.indice + 1}`, orient: "vertical"});
      slider.addEventListener("pointerdown", () => { arrastrando = f.indice; });
      slider.addEventListener("pointerup", () => { arrastrando = null; });
      slider.addEventListener("input", () => {
        valorTxt.textContent = `${porcentaje(Number(slider.value))}%`;
        mover(f.indice, Number(slider.value));
      });
      const valorTxt = el("span", {class: "fader-valor"});
      let pista;
      if (f.fijo) {
        pista = el("span", {class: "fader-pista fijo"}, "Volumen general");
      } else {
        pista = el("select", {class: "fader-pista", "aria-label": `Pista del fader ${f.indice + 1}`},
          el("option", {value: ""}, "— nada —"), ...datos.pistas.map(p => el("option", {value: p}, p)));
        pista.addEventListener("change", () => asignar(f.indice, pista.value));
      }
      const col = el("div", {class: "fader"}, el("span", {class: "fader-num"}, f.fijo ? "9" : String(f.indice + 1)),
        valorTxt, slider, pista);
      return {col, slider, valorTxt, pista};
    });
    caja.replaceChildren(...columnas.map(c => c.col));
  }

  function actualizar(datos) {
    if (columnas.length !== datos.faders.length) construir(datos);
    datos.faders.forEach((f, i) => {
      const c = columnas[i];
      if (c.pista.tagName === "SELECT" && document.activeElement !== c.pista) {
        if (f.pista && ![...c.pista.options].some(o => o.value === f.pista))
          c.pista.append(el("option", {value: f.pista}, f.ok ? f.pista : `${f.pista} (no se puede leer)`));
        c.pista.value = f.pista || "";
      }
      c.slider.disabled = !f.ok;
      if (arrastrando !== i && f.ok) c.slider.value = String(f.valor);
      c.valorTxt.textContent = f.ok ? `${porcentaje(f.valor)}%` : "—";
      c.col.classList.toggle("sin-pista", !f.ok);
    });
  }

  async function leer() {
    try {
      const resp = await fetch("/api/faders", {headers: H()});
      const datos = await resp.json();
      if (!resp.ok) throw new Error(datos.error || `Error HTTP ${resp.status}`);
      aviso.hidden = true;
      actualizar(datos);
    } catch (e) {
      aviso.hidden = false;
      aviso.textContent = e.message.startsWith("Live") ? e.message : "No se pudo leer Live: " + e.message;
    }
  }

  return {
    alEntrar() { leer(); clearInterval(timer); timer = setInterval(leer, PERIODO); },
    alSalir() { clearInterval(timer); timer = null; },
  };
}
