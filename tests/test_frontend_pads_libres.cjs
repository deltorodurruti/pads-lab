const {test} = require('node:test');
const assert = require('node:assert/strict');
const path = require('node:path');
const {pathToFileURL} = require('node:url');

const modulo = n => import(pathToFileURL(path.join(__dirname, '../app', n)).href);
const SONIDOS = [
  {id: 'a', nombre: 'Lluvia suave', categoria: 'Fondos', modo: 'bucle', fuente: 'Pads Lab'},
  {id: 'b', nombre: '80s Beat 90 bpm', categoria: 'Ritmos', modo: 'bucle', fuente: 'Ableton'},
  {id: 'c', nombre: 'Kick Árbol', categoria: 'Golpes', modo: 'golpe', fuente: 'Ableton'},
  {id: 'd', nombre: 'ambi drone', categoria: 'Fondos', modo: 'bucle', fuente: 'Descargas'},
];
const ids = l => l.map(s => s.id);

test('los sonidos de los pads se filtran por categoría, fuente y texto sin tildes', async () => {
  const {filtrarSonidos} = await modulo('pads-libres.js');
  assert.deepEqual(ids(filtrarSonidos(SONIDOS)), ['a', 'b', 'c', 'd']);
  assert.deepEqual(ids(filtrarSonidos(SONIDOS, {categoria: 'Fondos'})), ['a', 'd']);
  assert.deepEqual(ids(filtrarSonidos(SONIDOS, {categoria: 'Fondos', fuente: 'Descargas'})), ['d']);
  assert.deepEqual(ids(filtrarSonidos(SONIDOS, {texto: 'arbol'})), ['c']);
  assert.deepEqual(ids(filtrarSonidos(SONIDOS, {texto: '  90   beat '})), ['b']);
  assert.deepEqual(ids(filtrarSonidos(SONIDOS, {categoria: 'Golpes', texto: 'lluvia'})), []);
});

test('las fuentes salen una vez y en el orden de la biblioteca', async () => {
  const {fuentesDe} = await modulo('pads-libres.js');
  assert.deepEqual(fuentesDe(SONIDOS), ['Pads Lab', 'Ableton', 'Descargas']);
});

test('cada categoría tiene su color de pad', async () => {
  const {COLORES} = await modulo('pads-libres.js');
  for (const c of ['Fondos', 'Ritmos', 'Golpes', 'Efectos']) assert.match(COLORES[c], /^\d+,\d+,\d+$/);
});

test('el volumen de un fader se muestra en porcentaje y lo que no es número no se inventa', async () => {
  const {porcentaje} = await modulo('mezcla.js');
  assert.equal(porcentaje(0.85), 85);
  assert.equal(porcentaje(0), 0);
  assert.equal(porcentaje(null), null);
  assert.equal(porcentaje(NaN), null);
});
