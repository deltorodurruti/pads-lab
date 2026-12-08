const {test} = require('node:test');
const assert = require('node:assert/strict');
const vm = require('node:vm');
const fs = require('node:fs');
const path = require('node:path');
const {pathToFileURL} = require('node:url');

// app.js como script, con un DOM mínimo (solo para lo que sigue viviendo en app.js: los pads).
function page(response = {estado:'listo'}) {
  const calls=[], logs=[], nodos={};
  const nodo=()=>({value:'',textContent:'',classList:{toggle(){},remove(){},add(){}}});
  const ctx=vm.createContext({window:{},document:{addEventListener(){},getElementById:id=>(nodos[id]??=nodo()),querySelectorAll:()=>[]},console, setTimeout,clearTimeout,
    fetch:async(url,options)=>{calls.push({url,body:JSON.parse(options.body)});return {ok:!response.error,status:response.error?400:202,json:async()=>response};}});
  vm.runInContext(fs.readFileSync(path.join(__dirname,'../app/app.js'),'utf8'),ctx);
  ctx.logs=logs;
  vm.runInContext(`log=(s)=>logs.push(s); cargarEstado=async()=>{};`,ctx);
  return {ctx,calls,logs};
}

// Sonidos: la conducta que antes tenía cargarInstrumento (Instrumentos) ahora está repartida.
// Pianos, teclas y pads se mandan a una parte del teclado (pendiente, sin tocar Live);
// solo el preset de guitarra sigue hablando con el servidor desde esa pantalla.
const sonidos = () => import(pathToFileURL(path.join(__dirname,'../app/sonidos.js')).href);
async function conSonidos(response = {estado:'listo'}) {
  const modulo = await sonidos();
  const calls=[], logs=[], hechos=[];
  const previo = globalThis.fetch;
  globalThis.fetch = async(url,options)=>{calls.push({url,body:JSON.parse(options.body)});return {ok:!response.error,status:response.error?400:202,json:async()=>response};};
  const ctx = {H:()=>({'X-Token':'t'}), log:(s,tipo)=>logs.push(tipo==='error'?'ERROR '+s:s),
    pollTrabajo:async(id)=>{hechos.push('poll '+id);return {estado:'listo'};},
    switchPanel:(p)=>hechos.push('panel '+p),
    ponerEnParte:async(parte,id)=>{hechos.push(`parte ${parte} ${id}`);},
    addReciente:(id)=>hechos.push('reciente '+id)};
  return {modulo, ctx, calls, logs, hechos, restaurar:()=>{globalThis.fetch = previo;}};
}

test('piano de biblioteca va a una parte del teclado, sin pedir nada a Live',async()=>{
  const t=await conSonidos();
  try {
    const inst={id:'piano_intimo',nombre:'Piano - Intimo (lo-fi)',origen:'ableton_user_library',ruta_carpeta:'07 Pianos y teclados'};
    const {acciones}=t.modulo.accionesDe(inst);
    assert.deepEqual(acciones.map(a=>a.texto),['Parte A','Parte B']);
    await t.modulo.ejecutarAccion(inst,'parteA',t.ctx);
    assert.deepEqual(t.calls,[]);                                    // nada se aplica desde Sonidos
    assert.deepEqual(t.hechos,['parte A piano_intimo','reciente piano_intimo','panel teclado']);
  } finally { t.restaurar(); }
});
test('propuesta va a la Parte B con su id; el servidor resuelve el modelo real',async()=>{
  const t=await conSonidos();
  try {
    const inst={id:'piano_propuesta_niebla',nombre:'A - Niebla: Piano - Intimo (lo-fi)',modelo:'Piano - Intimo (lo-fi)',origen:'piano_propuesta'};
    await t.modulo.ejecutarAccion(inst,'parteB',t.ctx);
    assert.deepEqual(t.calls,[]);
    assert.ok(t.hechos.includes('parte B piano_propuesta_niebla'));
    assert.equal(t.hechos.at(-1),'panel teclado');
  } finally { t.restaurar(); }
});
test('preset de artista carga la receta real en la pista de guitarra',async()=>{
  const t=await conSonidos();
  try {
    const inst={id:'preset_guitarra_bruma',nombre:'Meddle — eco sumergido',origen:'preset_guitarra'};
    assert.deepEqual(t.modulo.accionesDe(inst).acciones.map(a=>a.texto),['Guitarra']);
    await t.modulo.ejecutarAccion(inst,'guitarra',t.ctx);
    assert.equal(t.calls[0]?.url,'/api/trabajo');
    assert.deepEqual(t.calls[0]?.body,{tipo:'guitarra',id:'bruma'});
    assert(t.logs.some(s=>s.includes('GUITARRA')));
    assert.ok(t.hechos.includes('reciente preset_guitarra_bruma'));      // un envío que salió bien entra en recientes
    assert.deepEqual(t.hechos.filter(h=>h.startsWith('parte')||h==='panel teclado'),[]);   // la guitarra no pasa por el teclado
  } finally { t.restaurar(); }
});
test('un error HTTP se muestra y no se anuncia éxito',async()=>{
  const t=await conSonidos({error:'Live espera recuperar el set'});
  try {
    const inst={id:'preset_guitarra_bruma',nombre:'Meddle — eco sumergido',origen:'preset_guitarra'};
    await t.modulo.ejecutarAccion(inst,'guitarra',t.ctx);
    assert(t.logs.some(s=>s.startsWith('ERROR')&&s.includes('Live espera recuperar el set')));
    assert(!t.logs.some(s=>s.startsWith('Cargado:')||s.includes('Insertado')));
    assert(!t.hechos.some(h=>h.startsWith('reciente')),'un envío fallido no entra en recientes');
  } finally { t.restaurar(); }
});
test('Piano V3 en VST3 va a la Parte A con su id del catálogo',async()=>{
  const t=await conSonidos();
  try {
    const inst={id:'plugin_vst3_arturia_piano_v3',nombre:'Piano V3',origen:'plugin_vst3',ruta_plugin:'VST3/Arturia'};
    await t.modulo.ejecutarAccion(inst,'parteA',t.ctx);
    assert.deepEqual(t.calls,[]);
    assert.ok(t.hechos.includes('parte A plugin_vst3_arturia_piano_v3'));
  } finally { t.restaurar(); }
});
test('cada origen del catálogo tiene un destino explícito y los que no cargan no ofrecen botones',async()=>{
  const {accionesDe}=await sonidos();
  const textos=origen=>accionesDe({id:'x',nombre:'x',origen}).acciones.map(a=>a.texto);
  for (const origen of ['plugin_auv2','plugin_vst3','ableton_user_library','pad_lazo','pad_glitch','piano_otro','piano_propuesta'])
    assert.deepEqual(textos(origen),['Parte A','Parte B'],origen);
  assert.deepEqual(textos('preset_guitarra'),['Guitarra']);
  const paleta=accionesDe({id:'x',nombre:'x',origen:'guitarra_paleta'});
  assert.deepEqual(paleta.acciones,[]);
  assert.equal(paleta.nota,'Este tono de guitarra todavía no se carga desde aquí');
  assert.deepEqual(accionesDe({id:'x',nombre:'x',origen:'origen_nuevo'}).acciones,[]);   // lo desconocido no se manda a ningún lado
});
test('app.js ya no trae el panel Instrumentos',()=>{
  const p=page();
  for (const nombre of ['cargarInstrumento','cargarInstrumentos','filtrarInstrumentos','renderInstrumentos','seleccionarInstrumento','mostrarDetalleInstrumento'])
    assert.equal(vm.runInContext(`typeof ${nombre}`,p.ctx),'undefined',nombre);
  assert.equal(p.ctx.window.cargarInstrumento,undefined);
});
