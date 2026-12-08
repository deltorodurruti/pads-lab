const {test} = require('node:test');
const assert = require('node:assert/strict');
const path = require('node:path');
const {pathToFileURL} = require('node:url');

const cargar = () => import(pathToFileURL(path.join(__dirname, '../app/sonidos.js')).href);

const CATALOGO = [
  {id: 'p1', nombre: 'Piano V3', modelo: 'Piano V3', tipo: 'Piano', banco: 'Arturia', fabricante: 'Arturia', caracteristicas: ['Piano/Teclado'], artistas_asociados: []},
  {id: 'o1', nombre: 'Órgano de iglesia', modelo: 'B3 Rotary', tipo: 'Órgano', banco: 'Mis sonidos', fabricante: 'Hammond', caracteristicas: ['Rotary'], artistas_asociados: ['Jimmy Smith']},
  {id: 'g1', nombre: 'Meddle · eco sumergido', modelo: 'Meddle', tipo: 'Guitarra', banco: 'Guitarra', fabricante: 'Custom (Usuario)', caracteristicas: ['Delay'], artistas_asociados: ['Pink Floyd']},
  {id: 'p2', nombre: 'Piano - Headroom Yamaha C3', modelo: 'Yamaha C3', tipo: 'Piano', banco: 'Mis sonidos', fabricante: 'Yamaha', caracteristicas: ['Piano/Teclado'], artistas_asociados: []},
  {id: 'pad1', nombre: 'Voces lejanas', modelo: 'Coro de cinta', tipo: 'Pads', banco: 'Pads Lab', fabricante: 'Pads Lab', caracteristicas: ['aire'], artistas_asociados: ['Brian Eno']},
];
const ids = lista => lista.map(i => i.id);

test('test_filtrar_por_texto_y_tipo', async () => {
  const {filtrar} = await cargar();
  assert.deepEqual(ids(filtrar(CATALOGO, {})), ['p1', 'o1', 'g1', 'p2', 'pad1']);                  // filtros vacíos no filtran
  assert.deepEqual(ids(filtrar(CATALOGO, {texto: '', tipo: '', banco: '', fabricante: '', favoritos: []})), ['p1', 'o1', 'g1', 'p2', 'pad1']);
  assert.deepEqual(ids(filtrar(CATALOGO, {texto: 'organo'})), ['o1']);                              // sin tildes
  assert.deepEqual(ids(filtrar(CATALOGO, {texto: 'ÓRGANO'})), ['o1']);                              // ni mayúsculas
  assert.deepEqual(ids(filtrar(CATALOGO, {texto: 'hammond'})), ['o1']);                             // fabricante
  assert.deepEqual(ids(filtrar(CATALOGO, {texto: 'rotary'})), ['o1']);                              // característica (y modelo)
  assert.deepEqual(ids(filtrar(CATALOGO, {texto: 'jimmy'})), ['o1']);                               // artista asociado
  assert.deepEqual(ids(filtrar(CATALOGO, {texto: 'c3 piano'})), ['p2']);                            // palabras en cualquier orden
  assert.deepEqual(ids(filtrar(CATALOGO, {texto: '  yamaha   c3 '})), ['p2']);                      // y espacios de sobra
  assert.deepEqual(ids(filtrar(CATALOGO, {tipo: 'Piano'})), ['p1', 'p2']);
  assert.deepEqual(ids(filtrar(CATALOGO, {tipo: 'Piano', texto: 'yamaha'})), ['p2']);
  assert.deepEqual(ids(filtrar(CATALOGO, {tipo: 'Piano', banco: 'Arturia'})), ['p1']);
  assert.deepEqual(ids(filtrar(CATALOGO, {fabricante: 'Hammond'})), ['o1']);
  assert.deepEqual(ids(filtrar(CATALOGO, {tipo: 'Guitarra', texto: 'piano'})), []);                 // nada coincide
  assert.deepEqual(ids(filtrar(CATALOGO, {texto: 'eno'})), ['pad1']);
});

test('test_favoritos_primero', async () => {
  const {filtrar} = await cargar();
  // los favoritos van delante, cada grupo en el orden del catálogo (no en el de la lista de favoritos)
  assert.deepEqual(ids(filtrar(CATALOGO, {favoritos: ['pad1', 'o1']})), ['o1', 'pad1', 'p1', 'g1', 'p2']);
  // un favorito que no pasa el filtro no aparece
  assert.deepEqual(ids(filtrar(CATALOGO, {tipo: 'Piano', favoritos: ['p2', 'g1']})), ['p2', 'p1']);
  // un id de favorito que no existe en el catálogo no rompe nada
  assert.deepEqual(ids(filtrar(CATALOGO, {favoritos: ['no-existe']})), ['p1', 'o1', 'g1', 'p2', 'pad1']);
  // no modifica el catálogo recibido
  assert.deepEqual(ids(CATALOGO), ['p1', 'o1', 'g1', 'p2', 'pad1']);
});

// ---- la pantalla, con DOM falso
const {crearDom, conGlobales} = require('./dom_falso.cjs');

const MUESTRA = {
  p1: CATALOGO[0], o1: CATALOGO[1],
  gp: {id: 'preset_guitarra_bruma', nombre: 'Meddle · eco sumergido', tipo: 'Guitarra', banco: 'Guitarra', fabricante: 'Custom (Usuario)', origen: 'preset_guitarra', caracteristicas: [], artistas_asociados: []},
  gt: {id: 'guitarra_paleta_x', nombre: 'eno: Durutti Column', tipo: 'Guitarra', banco: 'Mis sonidos', fabricante: 'Roland', origen: 'guitarra_paleta', caracteristicas: [], artistas_asociados: []},
  pl: {id: 'pad_lazo_coro', nombre: 'Voces lejanas', modelo: 'Coro de cinta', tipo: 'Pads', banco: 'Pads Lab', fabricante: 'Pads Lab', origen: 'pad_lazo', caracteristicas: ['aire'], artistas_asociados: ['Brian Eno']},
};
MUESTRA.p1 = {...CATALOGO[0], origen: 'plugin_vst3'};
MUESTRA.o1 = {...CATALOGO[1], origen: 'ableton_user_library'};

async function conPantalla(guardado, fn) {
  const {iniciarSonidos} = await cargar();
  const dom = crearDom();
  const hechos = [];
  const almacen = {...guardado};
  const localStorage = {getItem: k => almacen[k] ?? null, setItem: (k, v) => { almacen[k] = v; }};
  const catalogo = Object.fromEntries(Object.values(MUESTRA).map(i => [i.id, i]));
  const peticiones = [];
  const servidor = async url => { peticiones.push(url); return {ok: true, status: 200, json: async () => catalogo}; };
  return conGlobales({document: dom.document, fetch: servidor, localStorage}, async () => {
    const api = iniciarSonidos({H: () => ({'X-Token': 't'}), el: dom.el, log: m => hechos.push(m), pollTrabajo: async () => ({estado: 'listo'}),
      switchPanel: p => hechos.push('panel ' + p), ponerEnParte: async (parte, id) => hechos.push(`parte ${parte} ${id}`),
      toggleFav: id => { const f = JSON.parse(almacen.pads_favs ?? '[]'); const i = f.indexOf(id); i < 0 ? f.push(id) : f.splice(i, 1); almacen.pads_favs = JSON.stringify(f); },
      addReciente: id => { almacen.pads_recientes = JSON.stringify([id, ...JSON.parse(almacen.pads_recientes ?? '[]').filter(x => x !== id)]); }});
    const nodo = id => dom.registro[id];
    const tarjetas = () => nodo('sonidos-lista').children.map(t => ({
      nombre: t.buscar(n => n.tagName === 'H3')[0].textContent,
      botones: t.buscar(n => n.tagName === 'BUTTON' && !n.classList.contains('fav')).map(b => b.textContent),
      nota: t.buscar(n => n.className === 'tarjeta-nota')[0]?.textContent ?? null,
      tarjeta: t}));
    return fn({api, nodo, tarjetas, hechos, almacen, peticiones});
  });
}

test('la pantalla pone los favoritos primero, pide el catálogo una vez y muestra el destino de cada sonido', () =>
  conPantalla({pads_favs: JSON.stringify(['pad_lazo_coro'])}, async ({api, nodo, tarjetas, peticiones}) => {
    await api.alEntrar();
    await api.alEntrar();
    assert.deepEqual(peticiones, ['/api/instrumentos']);
    const lista = tarjetas();
    assert.equal(lista[0].nombre, 'Voces lejanas');                                   // el favorito, primero
    assert.equal(nodo('sonidos-cuenta').textContent, '4 sonidos');
    assert.ok(!lista.some(t => t.nombre === 'Piano V3'));                              // Arturia de pago: fuera
    const por = n => lista.find(t => t.nombre === n);
    assert.deepEqual(por('Voces lejanas').botones, ['Parte A', 'Parte B']);            // los pads son un sonido más del teclado
    assert.deepEqual(por('Meddle · eco sumergido').botones, ['Guitarra']);
    assert.deepEqual(por('eno: Durutti Column').botones, []);                          // sin botones…
    assert.equal(por('eno: Durutti Column').nota, 'Este tono de guitarra todavía no se carga desde aquí');   // …y con su línea
    assert.ok(lista.every(t => !t.botones.includes('Pad 1')));                          // y ninguno manda a un pad
    // una sección por familia, en orden y con cuántos sonidos tiene; «Todo» primero
    assert.deepEqual(nodo('sonidos-secciones').children.map(b => b.textContent), ['Todo (4)', 'Órganos (1)', 'Guitarras (2)', 'Pads y glitch (1)']);
    assert.equal(nodo('sonidos-secciones').children[0].getAttribute('aria-pressed'), 'true');
  }));

test('buscar, filtrar por tipo y los chips Favoritos y Recientes cambian la lista', () =>
  conPantalla({pads_favs: JSON.stringify(['preset_guitarra_bruma']), pads_recientes: JSON.stringify(['pad_lazo_coro', 'p1', 'pad_lazo_coro_no_esta', 'tono'])},
    async ({api, nodo, tarjetas}) => {
      await api.alEntrar();
      const buscar = nodo('sonidos-buscar');
      await buscar.disparar('input', {target: {value: 'ORGANO'}});
      assert.deepEqual(tarjetas().map(t => t.nombre), ['Órgano de iglesia']);
      assert.equal(nodo('sonidos-cuenta').textContent, '1 de 4 sonidos');
      await buscar.disparar('input', {target: {value: 'zzz'}});
      assert.equal(nodo('sonidos-lista').children.length, 0);
      assert.equal(nodo('sonidos-mensaje').hidden, false);
      assert.match(nodo('sonidos-mensaje').textContent, /Ningún sonido coincide/);
      await buscar.disparar('input', {target: {value: ''}});
      assert.equal(nodo('sonidos-mensaje').hidden, true);
      const seccion = nombre => nodo('sonidos-secciones').children.find(b => b.textContent.startsWith(nombre));
      await seccion('Pads y glitch').disparar('click');
      assert.deepEqual(tarjetas().map(t => t.nombre), ['Voces lejanas']);
      assert.equal(seccion('Pads y glitch').getAttribute('aria-pressed'), 'true');
      assert.equal(seccion('Todo').getAttribute('aria-pressed'), 'false');
      await seccion('Todo').disparar('click');
      await nodo('sonidos-favs').disparar('click');                                  // solo favoritos
      assert.equal(nodo('sonidos-favs').getAttribute('aria-pressed'), 'true');
      assert.deepEqual(tarjetas().map(t => t.nombre), ['Meddle · eco sumergido']);
      await nodo('sonidos-favs').disparar('click');
      await nodo('sonidos-recientes').disparar('click');                             // los recientes que existen, del más nuevo al más viejo
      assert.deepEqual(tarjetas().map(t => t.nombre), ['Voces lejanas']);
    }));

test('la estrella marca un favorito en pads_favs, lo sube a la primera fila y no pierde el foco', () =>
  conPantalla({}, async ({api, tarjetas, almacen}) => {
    await api.alEntrar();
    const antes = tarjetas();
    assert.equal(antes[0].nombre, 'Órgano de iglesia');
    const estrella = antes.find(t => t.nombre === 'Voces lejanas').tarjeta.buscar(n => n.classList.contains('fav'))[0];
    assert.equal(estrella.getAttribute('aria-pressed'), 'false');
    await estrella.disparar('click');
    assert.deepEqual(JSON.parse(almacen.pads_favs), ['pad_lazo_coro']);
    const despues = tarjetas();
    assert.equal(despues[0].nombre, 'Voces lejanas');
    const nueva = despues[0].tarjeta.buscar(n => n.classList.contains('fav'))[0];
    assert.equal(nueva.getAttribute('aria-pressed'), 'true');
    assert.equal(nueva.enfocado, true);
  }));

test('el botón Parte B deja el sonido pendiente en la parte, lo anota en recientes y lleva a Teclado', () =>
  conPantalla({}, async ({api, tarjetas, hechos, almacen}) => {
    await api.alEntrar();
    const organo = tarjetas().find(t => t.nombre === 'Órgano de iglesia').tarjeta;
    const parteB = organo.buscar(n => n.tagName === 'BUTTON' && n.textContent === 'Parte B')[0];
    assert.equal(parteB.getAttribute('aria-label'), 'Poner Órgano de iglesia en la Parte B');
    await parteB.disparar('click');
    assert.deepEqual(hechos.filter(h => h.startsWith('parte ') || h.startsWith('panel')), ['parte B o1', 'panel teclado']);
    assert.deepEqual(JSON.parse(almacen.pads_recientes), ['o1']);
  }));

test('si el catálogo no carga, la pantalla lo dice y se puede reintentar', async () => {
  const {iniciarSonidos} = await cargar();
  const dom = crearDom();
  let pedidos = 0;
  await conGlobales({document: dom.document, fetch: async () => { pedidos++; return {ok: false, status: 500, json: async () => ({})}; }, localStorage: {getItem: () => null, setItem() {}}}, async () => {
    const hechos = [];
    const api = iniciarSonidos({H: () => ({}), el: dom.el, log: (m, t) => hechos.push(t + ' ' + m)});
    await api.alEntrar();
    assert.match(dom.registro['sonidos-mensaje'].textContent, /No se pudo cargar el catálogo/);
    assert.equal(dom.registro['sonidos-mensaje'].classList.contains('error'), true);
    await api.alEntrar();
    assert.equal(pedidos, 2);                                                        // un fallo no se queda guardado
  });
});

test('familiasDelTeclado agrupa por familia, en orden, solo lo que el teclado carga y sin Arturia', async () => {
  const {familiasDelTeclado} = await cargar();
  const cat = [
    {id: 'o1', nombre: 'Órgano B3', tipo: 'Órgano', origen: 'ableton_user_library'},
    {id: 'p2', nombre: 'Rhodes', tipo: 'Piano', origen: 'ableton_user_library'},
    {id: 'p1', nombre: 'Bösendorfer', tipo: 'Piano', origen: 'piano_otro'},
    {id: 'pa', nombre: 'Piano V3', tipo: 'Piano', origen: 'plugin_vst3', banco: 'Arturia'},
    {id: 'g1', nombre: 'Bruma', tipo: 'Guitarra', origen: 'preset_guitarra'},
    {id: 'v1', nombre: 'Flauta', tipo: 'Vientos', origen: 'ableton_user_library'},
    {id: 'x1', nombre: 'Raro', tipo: 'Otro', origen: 'ableton_user_library'},
  ];
  assert.deepEqual(familiasDelTeclado(cat), [
    {tipo: 'Piano', nombre: 'Pianos', sonidos: [{id: 'p1', nombre: 'Bösendorfer'}, {id: 'p2', nombre: 'Rhodes'}]},
    {tipo: 'Órgano', nombre: 'Órganos', sonidos: [{id: 'o1', nombre: 'Órgano B3'}]},
    {tipo: 'Vientos', nombre: 'Vientos', sonidos: [{id: 'v1', nombre: 'Flauta'}]},
    {tipo: 'Otro', nombre: 'Otro', sonidos: [{id: 'x1', nombre: 'Raro'}]},
  ]);
});
