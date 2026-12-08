// Guitarra: la guitarra real entra por la Scarlett (entrada 1) a la pista GUITARRA de Live.
// Aquí se elige el sonido (pedales, amplificador y efectos de Live) y se carga en esa pista.

export function cadenaTexto(cadena) {
  return (cadena || []).map(p => p.nombre).join(" → ");
}

export function iniciarGuitarra(ctx) {
  const {H, log, el, pollTrabajo} = ctx;
  const lista = document.getElementById("guitarra-lista");
  const estado = document.getElementById("guitarra-estado");
  let recetas = [], ocupado = false;

  async function pedir(cuerpo, texto) {
    if (ocupado) return;
    ocupado = true;
    lista.querySelectorAll("button").forEach(b => { b.disabled = true; });
    estado.textContent = texto;
    try {
      const resp = await fetch("/api/trabajo", {method: "POST", headers: {...H(), "Content-Type": "application/json"},
        body: JSON.stringify(cuerpo)});
      const r = await resp.json();
      if (!resp.ok) throw new Error(r.error || `Error HTTP ${resp.status}`);
      await pollTrabajo(r.id, false);
      estado.textContent = "Listo: toca la guitarra. (El sonido exacto solo lo puedes juzgar tú.)";
    } catch (e) {
      estado.textContent = "No se cargó: " + e.message;
      log("Guitarra: " + e.message, "error");
    } finally {
      ocupado = false;
      lista.querySelectorAll("button").forEach(b => { b.disabled = false; });
    }
  }

  function pintar() {
    lista.replaceChildren(...recetas.map(r => {
      const usar = el("button", {type: "button", class: "btn primary small"}, "Usar este sonido");
      usar.addEventListener("click", () => pedir({tipo: "guitarra", id: r.id}, `Cargando «${r.artista}» en la pista GUITARRA…`));
      return el("article", {class: "guitarra-tarjeta"},
        el("h3", {}, r.artista),
        el("p", {}, r.idea),
        el("p", {class: "muted"}, cadenaTexto(r.cadena) + " → Erosion → Delay → Reverb"),
        r.falta && r.falta !== "nada importante" ? el("p", {class: "muted"}, "Ojo: " + r.falta) : null,
        usar);
    }));
  }

  document.getElementById("guitarra-original").addEventListener("click",
    () => pedir({tipo: "guitarra_original"}, "Volviendo a la guitarra original…"));

  return {
    async alEntrar() {
      if (recetas.length) return;
      try {
        const resp = await fetch("/api/estado", {headers: H()});
        const datos = await resp.json();
        recetas = datos.guitarra || [];
        pintar();
      } catch (e) {
        estado.textContent = "No se pudieron leer los sonidos de guitarra: " + e.message;
      }
    },
  };
}
