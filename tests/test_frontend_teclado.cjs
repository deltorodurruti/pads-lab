const {test} = require('node:test');
const assert = require('node:assert/strict');
const path = require('node:path');
const {pathToFileURL} = require('node:url');
const {crearDom} = require('./dom_falso.cjs');

const cargar = () => import(pathToFileURL(path.join(__dirname, '../app/teclado-ui.js')).href);

test('test_clic_en_el_borde_queda_dentro_de_37_y_96', async () => {
  const {posicionCorte} = await cargar();
  const ancho = 610;                                          // 36 teclas blancas; las negras encima
  assert.equal(posicionCorte(0, ancho), 37);                  // con 36 la Parte A no tendría teclas
  assert.equal(posicionCorte(5, ancho), 37);                  // sobre la tecla 36
  assert.equal(posicionCorte(-40, ancho), 37);                // fuera por la izquierda
  assert.equal(posicionCorte(ancho, ancho), 96);              // el borde derecho es la tecla 96
  assert.equal(posicionCorte(ancho + 500, ancho), 96);        // fuera por la derecha
  assert.equal(posicionCorte(605, ancho), 96);                // sobre la tecla 96
  assert.equal(posicionCorte(15, ancho), 37);                 // sobre la tecla 37
  assert.equal(posicionCorte(240, ancho), 60);                // sobre el Do 4
  assert.equal(posicionCorte(305, ancho), 66);
  for (let x = -20; x <= ancho + 20; x += 0.5) {              // siempre entero y dentro del rango
    const n = posicionCorte(x, ancho);
    assert.ok(Number.isInteger(n) && n >= 37 && n <= 96, `x=${x} dio ${n}`);
  }
  assert.equal(posicionCorte(30, 61), 66);                    // otro ancho: una tecla por píxel
  assert.equal(posicionCorte(100, 61), 96);                   // y fuera de ese ancho se ajusta
  assert.throws(() => posicionCorte(10, 0), RangeError);      // un ancho nulo no tiene tecla posible
  assert.throws(() => posicionCorte(NaN, 610), RangeError);
});

test('el teclado se dibuja como un piano: 36 blancas y las negras en las junturas', async () => {
  const {bordesTecla} = await cargar();
  assert.deepEqual(bordesTecla(36), [0, 1]);                  // Do 2, la primera blanca
  assert.deepEqual(bordesTecla(37), [0.7, 1.3]);              // Do♯ 2, entre Do y Re
  assert.deepEqual(bordesTecla(41), [3, 4]);                  // Fa 2: después de Mi no hay negra
  assert.deepEqual(bordesTecla(96), [35, 36]);                // Do 7, la última
});

test('test_modo_una_parte_oculta_la_parte_b', async () => {
  const {estadoDesdeUI, pintarParteB} = await cargar();
  const ui = {modo: 'una', corte: 60, forzar: true,
    parteA: {pista: 'PIANO', sonido: 'plugin_vst3_arturia_piano_v3'},
    parteB: {pista: 'BAJO', sonido: 'bajo1'}};
  // el estado que se manda: sin Parte B y sin forzar, aunque la interfaz guarde lo elegido antes
  assert.deepEqual(estadoDesdeUI(ui), {modo: 'una', corte: 60, forzar: false,
    parteA: {pista: 'PIANO', sonido: 'plugin_vst3_arturia_piano_v3'}, parteB: null});
  // la caja de la Parte B se oculta en «Una parte» y vuelve en los otros dos modos
  const {document} = crearDom();
  const caja = document.createElement('div');
  pintarParteB(caja, ui);
  assert.equal(caja.hidden, true);
  assert.equal(caja.getAttribute('aria-hidden'), 'true');
  for (const modo of ['dividir', 'superponer']) {
    pintarParteB(caja, {...ui, modo});
    assert.equal(caja.hidden, false, modo);
    assert.equal(caja.getAttribute('aria-hidden'), null, modo);
    const e = estadoDesdeUI({...ui, modo});
    assert.deepEqual(e.parteB, {pista: 'BAJO', sonido: 'bajo1'}, modo);
    assert.equal(e.forzar, true, modo);
  }
  // lo que sale no comparte objetos con la interfaz
  const e = estadoDesdeUI({...ui, modo: 'dividir'});
  e.parteB.pista = 'otra';
  assert.equal(ui.parteB.pista, 'BAJO');
});

// ---- la pantalla completa, con un DOM falso y un servidor falso
const fs = require('node:fs');
const {conGlobales} = require('./dom_falso.cjs');

const PARTES = {
  estado: {modo: 'una', corte: 60, parteA: {pista: 'PIANO', sonido: 'piano1'}, parteB: null},
  pistas: [
    {indice: 0, nombre: 'PIANO', midi: true, dispositivos: ['Piano V3', 'Pitch'], uso: 'teclas'},
    {indice: 1, nombre: 'PULSO', midi: true, dispositivos: ['Drift'], uso: 'pads'},
    {indice: 2, nombre: 'BAJO', midi: true, dispositivos: [], uso: 'libre'},
    {indice: 3, nombre: '<img src=x onerror=alert(1)>', midi: true, dispositivos: ['<b>x</b>'], uso: 'libre'},
    {indice: 4, nombre: 'AUDIO 1', midi: false, dispositivos: [], uso: 'libre'},
  ],
  live: true, aviso: null, puede_deshacer: false,
};

// Monta la pantalla y le pasa lo que haga falta a fn({api, nodo, pedidos, hechos}).
const CATALOGO = [{id: 'piano1', nombre: 'Piano V3'}, {id: 'bajo1', nombre: 'Bajo suave'}];
async function conPantalla({partes = PARTES, trabajo = {ok: true, cuerpo: {estado: 'listo'}}, catalogo = CATALOGO} = {}, fn) {
  const {iniciarTeclado} = await cargar();
  const dom = crearDom();
  const pedidos = [], hechos = [];
  const servidor = async (url, op = {}) => {
    pedidos.push({url, metodo: op.method ?? 'GET', cuerpo: op.body ? JSON.parse(op.body) : null});
    if (url === '/api/teclado/partes') return {ok: true, status: 200, json: async () => partes};
    return {ok: trabajo.ok, status: trabajo.ok ? 202 : 409, json: async () => trabajo.cuerpo};
  };
  return conGlobales({document: dom.document, fetch: servidor}, async () => {
    const api = iniciarTeclado({H: () => ({'X-Token': 't'}), el: dom.el,
      log: (m, tipo) => hechos.push((tipo === 'error' ? 'ERROR ' : '') + m),
      pollTrabajo: async id => { hechos.push('poll ' + id); return {estado: 'listo'}; },
      switchPanel: p => hechos.push('panel ' + p),
      catalogo: async () => catalogo});
    const nodo = id => dom.registro[id];
    const elegirPista = async (letra, valor) => { const s = nodo('teclado-pista-' + letra); s.value = valor; await s.disparar('change', {target: s}); };
    return fn({api, nodo, pedidos, hechos, elegirPista});
  });
}
const opciones = select => select.children.map(o => o.attrs.value);
const trabajos = pedidos => pedidos.filter(p => p.url === '/api/trabajo');

test('la pantalla lista solo pistas MIDI, pone nombre al sonido y muestra lo que se reemplaza', () =>
  conPantalla({}, async ({api, nodo}) => {
    await api.alEntrar();
    assert.deepEqual(opciones(nodo('teclado-pista-a')), ['', 'PIANO', 'PULSO', 'BAJO', '<img src=x onerror=alert(1)>']);   // sin AUDIO 1
    assert.equal(nodo('teclado-pista-a').value, 'PIANO');
    assert.equal(nodo('teclado-sonido-a').textContent, 'Piano V3');
    assert.match(nodo('teclado-reemplaza-a').textContent, /Piano V3, Pitch/);
    assert.equal(nodo('teclado-parte-b').hidden, true);                   // «Una parte»
    assert.equal(nodo('teclado-aplicar').disabled, false);
    // lo que viene de Live entra como texto: el nombre de la pista no se interpreta como HTML
    assert.equal(nodo('teclado-pista-a').children[4].textContent, '<img src=x onerror=alert(1)>');
  }));

test('los módulos de pantalla no usan innerHTML: todo texto de Live o del catálogo entra como texto', () => {
  for (const archivo of ['sonidos.js', 'teclado-ui.js'])
    assert.ok(!/innerHTML|insertAdjacentHTML|document\.write/.test(fs.readFileSync(path.join(__dirname, '../app', archivo), 'utf8')), archivo);
});

test('sin Live, Aplicar queda deshabilitado con el motivo y no manda nada', () =>
  conPantalla({partes: {...PARTES, pistas: [], live: false}}, async ({api, nodo, pedidos}) => {
    await api.alEntrar();
    assert.equal(nodo('teclado-aplicar').disabled, true);
    assert.equal(nodo('teclado-motivo').textContent, 'Abre Live con la copia del set');
    assert.equal(nodo('teclado-pista-a').disabled, true);
    assert.equal(nodo('teclado-pista-a').value, 'PIANO');                 // lo guardado se sigue viendo
    await nodo('teclado-aplicar').disparar('click');
    assert.deepEqual(trabajos(pedidos), []);
  }));

test('Aplicar manda el estado completo como trabajo y espera a que termine', () =>
  conPantalla({trabajo: {ok: true, cuerpo: {estado: 'en curso', id: 'j7'}}}, async ({api, nodo, pedidos, hechos, elegirPista}) => {
    await api.alEntrar();
    await nodo('teclado-modo-dividir').disparar('click');
    await elegirPista('b', 'BAJO');
    await api.ponerEnParte('B', 'bajo1');
    assert.equal(nodo('teclado-aplicar').disabled, false);
    await nodo('teclado-aplicar').disparar('click');
    const [envio] = trabajos(pedidos);
    assert.equal(envio.metodo, 'POST');
    assert.deepEqual(envio.cuerpo, {tipo: 'teclado', modo: 'dividir', corte: 60, forzar: false,
      parteA: {pista: 'PIANO', sonido: 'piano1'}, parteB: {pista: 'BAJO', sonido: 'bajo1'}});
    assert.ok(hechos.includes('poll j7'));
    assert.match(nodo('teclado-estado').textContent, /^Aplicado en Live/);
    assert.equal(nodo('panel-teclado').inert, false);                     // el panel vuelve a estar activo
    assert.equal(nodo('teclado-aplicar').disabled, false);
  }));

test('una pista de los pads para la Parte B pide confirmar y manda forzar; otra pista lo borra', () =>
  conPantalla({}, async ({api, nodo, pedidos, elegirPista}) => {
    await api.alEntrar();
    await nodo('teclado-modo-dividir').disparar('click');
    await api.ponerEnParte('B', 'bajo1');
    await elegirPista('b', 'PULSO');
    assert.equal(nodo('teclado-forzar-caja').hidden, false);
    assert.match(nodo('teclado-aviso-b').textContent, /la usan los pads/);
    assert.equal(nodo('teclado-aplicar').disabled, true);
    assert.match(nodo('teclado-motivo').textContent, /Usar igual/);
    nodo('teclado-forzar').checked = true;
    await nodo('teclado-forzar').disparar('change', {target: nodo('teclado-forzar')});
    assert.equal(nodo('teclado-aplicar').disabled, false);
    await nodo('teclado-aplicar').disparar('click');
    assert.equal(trabajos(pedidos)[0].cuerpo.forzar, true);
  }));

test('la confirmación «Usar igual» vale solo para la pista que se vio: al cambiar de pista se borra', () =>
  conPantalla({}, async ({api, nodo, elegirPista}) => {
    await api.alEntrar();
    await nodo('teclado-modo-dividir').disparar('click');
    await api.ponerEnParte('B', 'bajo1');
    await elegirPista('b', 'PULSO');
    nodo('teclado-forzar').checked = true;
    await nodo('teclado-forzar').disparar('change', {target: nodo('teclado-forzar')});
    assert.equal(nodo('teclado-aplicar').disabled, false);
    await elegirPista('b', 'BAJO');                                       // otra pista libre: sin aviso
    assert.equal(nodo('teclado-forzar-caja').hidden, true);
    assert.equal(nodo('teclado-forzar').checked, false);
    await elegirPista('b', 'PIANO');                                      // y una con aviso vuelve a pedir la confirmación
    assert.equal(nodo('teclado-forzar').checked, false);
    assert.equal(nodo('teclado-aplicar').disabled, true);
  }));

test('la misma pista en las dos partes y la pista del piano también piden confirmar', () =>
  conPantalla({}, async ({api, nodo, elegirPista}) => {
    await api.alEntrar();
    await nodo('teclado-modo-superponer').disparar('click');
    await api.ponerEnParte('B', 'bajo1');
    await elegirPista('b', 'PIANO');                                      // misma que la Parte A, y además es la del piano
    assert.match(nodo('teclado-aviso-b').textContent, /misma pista/);
    assert.equal(nodo('teclado-aplicar').disabled, true);
    await elegirPista('a', 'BAJO');                                       // ahora A es BAJO y B es la pista del piano
    assert.match(nodo('teclado-aviso-b').textContent, /la de las teclas/);
    assert.equal(nodo('teclado-aplicar').disabled, true);
  }));

test('las flechas, el clic y Home/End mueven el corte solo en Dividir y dentro de 37 a 96', () =>
  conPantalla({}, async ({api, nodo}) => {
    await api.alEntrar();
    const dibujo = nodo('teclado-dibujo');
    const tecla = async (key, ev = {}) => dibujo.disparar('keydown', {key, ...ev});
    await tecla('ArrowRight');                                            // en «Una parte» no hay corte que mover
    assert.equal(dibujo.getAttribute('aria-valuenow'), '60');
    assert.equal(dibujo.getAttribute('aria-disabled'), 'true');
    await nodo('teclado-modo-dividir').disparar('click');
    assert.equal(dibujo.getAttribute('aria-disabled'), 'false');
    assert.equal(dibujo.getAttribute('tabindex'), '0');
    let impedido = false;
    await tecla('ArrowRight', {preventDefault() { impedido = true; }});
    assert.equal(dibujo.getAttribute('aria-valuenow'), '61');
    assert.equal(impedido, true);
    await tecla('PageDown');
    assert.equal(dibujo.getAttribute('aria-valuenow'), '49');
    await tecla('End');
    assert.equal(dibujo.getAttribute('aria-valuenow'), '96');
    await tecla('ArrowRight');
    assert.equal(dibujo.getAttribute('aria-valuenow'), '96');             // no pasa de 96
    await tecla('Home');
    assert.equal(dibujo.getAttribute('aria-valuenow'), '37');
    await tecla('ArrowLeft');
    assert.equal(dibujo.getAttribute('aria-valuenow'), '37');             // ni baja de 37
    await dibujo.disparar('click', {clientX: 240});                       // el teclado falso mide 610 px
    assert.equal(dibujo.getAttribute('aria-valuenow'), '60');
    assert.equal(dibujo.getAttribute('aria-valuetext'), 'Do 4 (60)');
    assert.match(nodo('teclado-corte').textContent, /Corte en Do 4 \(60\)/);
    assert.equal(nodo('teclado-dibujo').children[0].getAttribute('data-parte'), 'A');
    assert.equal(nodo('teclado-dibujo').children[60 - 36].getAttribute('data-parte'), 'B');
    await nodo('teclado-modo-superponer').disparar('click');
    assert.equal(nodo('teclado-dibujo').children[0].getAttribute('data-parte'), 'AB');   // las dos cubren todo
  }));

test('un sonido que llega desde Sonidos queda pendiente: la Parte B pasa el modo a Dividir y no se manda nada', () =>
  conPantalla({}, async ({api, nodo, pedidos}) => {
    await api.ponerEnParte('B', 'bajo1');                                 // aún sin haber abierto la pestaña
    assert.equal(nodo('teclado-parte-b').hidden, false);
    assert.equal(nodo('teclado-modo-dividir').getAttribute('aria-pressed'), 'true');
    assert.equal(nodo('teclado-sonido-b').textContent, 'Bajo suave');
    await api.alEntrar();                                                 // al abrir la pestaña no se pisa lo elegido
    assert.equal(nodo('teclado-sonido-b').textContent, 'Bajo suave');
    assert.equal(nodo('teclado-modo-dividir').getAttribute('aria-pressed'), 'true');
    assert.deepEqual(trabajos(pedidos), []);
  }));

test('si el servidor rechaza el cambio se dice por qué y el panel vuelve a quedar usable', () =>
  conPantalla({trabajo: {ok: false, cuerpo: {error: 'Live espera recuperar el set'}}}, async ({api, nodo, hechos}) => {
    await api.alEntrar();
    await nodo('teclado-aplicar').disparar('click');
    assert.match(nodo('teclado-estado').textContent, /Live espera recuperar el set/);
    assert.ok(hechos.some(h => h.startsWith('ERROR') && h.includes('Live espera recuperar el set')));
    assert.equal(nodo('panel-teclado').inert, false);
    assert.equal(nodo('teclado-aplicar').disabled, false);
    assert.ok(!/^Aplicado/.test(nodo('teclado-estado').textContent));
  }));

test('Deshacer solo aparece si hay algo que deshacer y manda su propio trabajo', () =>
  conPantalla({partes: {...PARTES, puede_deshacer: true}}, async ({api, nodo, pedidos}) => {
    await api.alEntrar();
    assert.equal(nodo('teclado-deshacer').hidden, false);
    await nodo('teclado-deshacer').disparar('click');
    assert.deepEqual(trabajos(pedidos).map(p => p.cuerpo), [{tipo: 'teclado_deshacer'}]);
  }));

test('el botón «Elegir en Sonidos» lleva a la pestaña Sonidos', () =>
  conPantalla({}, async ({nodo, hechos, api}) => {
    await api.alEntrar();
    await nodo('teclado-elegir-a').disparar('click');
    assert.ok(hechos.includes('panel sonidos'));
  }));

test('un teclado dividido guardado se muestra tal cual: modo, corte, Parte B y su sonido', () =>
  conPantalla({partes: {...PARTES, estado: {modo: 'dividir', corte: 72, parteA: {pista: 'PIANO', sonido: 'piano1'}, parteB: {pista: 'BAJO', sonido: 'bajo1'}}}},
    async ({api, nodo}) => {
      await api.alEntrar();
      assert.equal(nodo('teclado-modo-dividir').getAttribute('aria-pressed'), 'true');
      assert.equal(nodo('teclado-modo-una').getAttribute('aria-pressed'), 'false');
      assert.equal(nodo('teclado-parte-b').hidden, false);
      assert.equal(nodo('teclado-pista-b').value, 'BAJO');
      assert.equal(nodo('teclado-sonido-b').textContent, 'Bajo suave');
      assert.equal(nodo('teclado-dibujo').getAttribute('aria-valuetext'), 'Do 5 (72)');
      assert.equal(nodo('teclado-aplicar').disabled, false);
    }));

test('una pista guardada que ya no existe en el set se descarta en vez de mandarse', () =>
  conPantalla({partes: {...PARTES, estado: {modo: 'dividir', corte: 60, parteA: {pista: 'PIANO', sonido: 'piano1'}, parteB: {pista: 'YA NO ESTÁ', sonido: 'bajo1'}}}},
    async ({api, nodo, pedidos}) => {
      await api.alEntrar();
      assert.equal(nodo('teclado-pista-b').value, '');
      assert.equal(nodo('teclado-aplicar').disabled, true);
      assert.match(nodo('teclado-motivo').textContent, /pista de la Parte B/);
      await nodo('teclado-aplicar').disparar('click');
      assert.deepEqual(trabajos(pedidos), []);
    }));

test('tras aplicar, la pantalla vuelve a leer lo guardado y deja de tener cambios pendientes', () => {
  const partes = JSON.parse(JSON.stringify(PARTES));
  return conPantalla({partes}, async ({api, nodo}) => {
    await api.alEntrar();
    await nodo('teclado-modo-dividir').disparar('click');
    await api.ponerEnParte('B', 'bajo1');
    await nodo('teclado-pista-b').disparar('change', {target: {value: 'BAJO'}});
    // el servidor guarda lo aplicado (y que ahora se puede deshacer) y la pantalla lo recoge
    partes.estado = {modo: 'dividir', corte: 72, parteA: {pista: 'PIANO', sonido: 'piano1'}, parteB: {pista: 'BAJO', sonido: 'bajo1'}};
    partes.puede_deshacer = true;
    await nodo('teclado-aplicar').disparar('click');
    assert.equal(nodo('teclado-dibujo').getAttribute('aria-valuetext'), 'Do 5 (72)');
    assert.equal(nodo('teclado-deshacer').hidden, false);
    // sin cambios pendientes, lo que cambie el servidor (otra sesión, otro set) se adopta al volver a la pestaña
    partes.estado = {...partes.estado, modo: 'una', parteB: null};
    await api.alEntrar();
    assert.equal(nodo('teclado-modo-una').getAttribute('aria-pressed'), 'true');
    assert.equal(nodo('teclado-parte-b').hidden, true);
  });
});

test('cada parte elige familia y sonido en la misma pantalla, sin ir a Sonidos', () =>
  conPantalla({catalogo: [
    {id: 'piano1', nombre: 'Steinway', tipo: 'Piano', origen: 'ableton_user_library'},
    {id: 'piano2', nombre: 'Bösendorfer', tipo: 'Piano', origen: 'piano_otro'},
    {id: 'org1', nombre: 'Órgano de iglesia', tipo: 'Órgano', origen: 'ableton_user_library'},
    {id: 'fl1', nombre: 'Flauta', tipo: 'Vientos', origen: 'ableton_user_library'},
  ]}, async ({api, nodo, pedidos}) => {
    await api.alEntrar();
    const familia = nodo('teclado-familia-a'), sonido = nodo('teclado-elegir-sonido-a');
    assert.deepEqual(opciones(familia), ['Piano', 'Órgano', 'Vientos']);
    assert.deepEqual(familia.children.map(o => o.textContent), ['Pianos (2)', 'Órganos (1)', 'Vientos (1)']);
    assert.equal(familia.value, 'Piano');                        // la familia del sonido que ya tiene la parte
    assert.deepEqual(opciones(sonido), ['', 'piano2', 'piano1']);
    assert.equal(sonido.value, 'piano1');
    familia.value = 'Órgano';
    await familia.disparar('change', {target: familia});
    assert.deepEqual(opciones(sonido), ['', 'org1']);
    assert.equal(sonido.value, '');                              // cambiar de familia no cambia el sonido todavía
    assert.equal(nodo('teclado-sonido-a').textContent, 'Steinway');
    sonido.value = 'org1';
    await sonido.disparar('change', {target: sonido});
    assert.equal(nodo('teclado-sonido-a').textContent, 'Órgano de iglesia');
    assert.equal(trabajos(pedidos).length, 0);                   // elegir no toca Live
    await nodo('teclado-aplicar').disparar('click');
    assert.deepEqual(trabajos(pedidos)[0].cuerpo.parteA, {pista: 'PIANO', sonido: 'org1'});
    await api.ponerEnParte('A', 'fl1');                          // elegido desde la pestaña Sonidos
    assert.equal(familia.value, 'Vientos');
    assert.equal(sonido.value, 'fl1');
  }));
