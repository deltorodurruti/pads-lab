// DOM falso mínimo para probar los módulos ES de las pantallas (Sonidos, Teclado) sin navegador.
// Solo implementa lo que esos módulos usan; getElementById crea el nodo la primera vez que se pide.
class Nodo {
  constructor(tag) {
    this.tagName = String(tag).toUpperCase();
    this.children = [];
    this.attrs = {};
    this.eventos = {};
    this.hidden = false;
    this.disabled = false;
    this.checked = false;
    this.value = '';
    this.style = {};
    this.dataset = {};
    this._texto = '';
    const clases = new Set();
    Object.defineProperty(this, 'className', {get: () => [...clases].join(' '), set: v => { clases.clear(); String(v).split(/\s+/).filter(Boolean).forEach(c => clases.add(c)); }});
    this.classList = {
      add: c => clases.add(c),
      remove: c => clases.delete(c),
      contains: c => clases.has(c),
      toggle: (c, on) => ((on ?? !clases.has(c)) ? clases.add(c) : clases.delete(c)),
    };
  }
  setAttribute(k, v) { this.attrs[k] = String(v); }
  getAttribute(k) { return this.attrs[k] ?? null; }
  removeAttribute(k) { delete this.attrs[k]; }
  append(...hijos) { for (const h of hijos) if (h != null) this.children.push(typeof h === 'string' ? {texto: h} : h); }
  replaceChildren(...hijos) { this.children = []; this._texto = ''; this.append(...hijos); }
  addEventListener(tipo, fn) { (this.eventos[tipo] ??= []).push(fn); }
  async disparar(tipo, ev = {}) { for (const fn of this.eventos[tipo] ?? []) await fn({preventDefault() {}, ...ev}); }
  focus() { this.enfocado = true; }
  getBoundingClientRect() { return {left: 0, width: 610}; }
  get textContent() { return this._texto + this.children.map(h => h.texto ?? h.textContent).join(''); }
  set textContent(v) { this._texto = String(v); this.children = []; }
  // recorre el árbol y devuelve los nodos que cumplen el predicado
  buscar(pred, acumulado = []) {
    for (const h of this.children) if (h.tagName) { if (pred(h)) acumulado.push(h); h.buscar(pred, acumulado); }
    return acumulado;
  }
}

function crearDom() {
  const registro = {};
  const document = {
    createElement: tag => new Nodo(tag),
    getElementById: id => (registro[id] ??= new Nodo('div')),
    querySelectorAll: () => [],
    querySelector: () => null,
    addEventListener() {},
  };
  // Igual que el el() de app.js: atributos, eventos on*, hijos (arreglos incluidos).
  const el = (tag, attrs = {}, ...hijos) => {
    const nodo = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs)) {
      if (k === 'class') nodo.className = v;
      else if (k.startsWith('on')) nodo.addEventListener(k.slice(2), v);
      else if (v !== false && v != null) nodo.setAttribute(k, v);
    }
    nodo.append(...hijos.flat());
    return nodo;
  };
  return {document, registro, Nodo, el};
}

// Pone globales (document, fetch, localStorage...) mientras dura fn y los devuelve. node:test corre las pruebas de un archivo una a una.
async function conGlobales(globales, fn) {
  const previos = Object.fromEntries(Object.keys(globales).map(k => [k, Object.getOwnPropertyDescriptor(globalThis, k)]));
  for (const [k, v] of Object.entries(globales)) Object.defineProperty(globalThis, k, {value: v, configurable: true, writable: true});
  try { return await fn(); } finally {
    for (const k of Object.keys(globales)) { if (previos[k]) Object.defineProperty(globalThis, k, previos[k]); else delete globalThis[k]; }
  }
}

module.exports = {crearDom, conGlobales, Nodo};
