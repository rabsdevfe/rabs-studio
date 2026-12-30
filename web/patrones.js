'use strict';
/* Patrones: el panel del reel (tempo y patrones detectados), su lista en la biblioteca y el sonido de prueba. */
let PT = null, pedidoPT = 0, tandaPrueba = 0;
const oido = new Audio(); let metro = null, clics = []; // el metrónomo tiene su propio audio: no toca el del reel

/* ---------- sonido de prueba ---------- */
function detenerPrueba() {
  tandaPrueba++; clearInterval(metro); metro = null; oido.pause();
  clics.forEach(o => { try { o.stop(); } catch {} }); clics = [];
  if ($('#metronomo').textContent !== 'Escuchar con metrónomo') $('#metronomo').textContent = 'Escuchar con metrónomo';
}
async function tocarNotas(notas) {
  pausar(); const tanda = tandaPrueba; prepararSonido(); await ctx.resume(); if (tanda !== tandaPrueba) return;
  const t = ctx.currentTime + .06; notas.forEach(n => nota(n, t + n.start, Math.max(.08, n.end - n.start)));
}
// un patrón suelto, con sus alturas de ejemplo; seg = segundos por tiempo del patrón
function notasDe(p, seg) {
  const veces = p.whole ? 1 : Math.max(2, Math.ceil(4 / p.beats));
  return Array.from({length: veces}, (_, v) => p.hits.map(h => { const s = (v * p.beats + h.at) * seg;
    return {pitch: p.example[h.voice] ?? p.example.at(-1), vel: 72, start: s, end: s + h.dur * seg}; })).flat();
}
function clic(cuando) {
  const o = ctx.createOscillator(), g = ctx.createGain(); o.frequency.value = 1760;
  g.gain.setValueAtTime(.5, cuando); g.gain.exponentialRampToValueAtTime(.001, cuando + .05);
  o.connect(g); g.connect(sal); o.start(cuando); o.stop(cuando + .06); clics.push(o); o.onended = () => clics = clics.filter(x => x !== o);
}
async function metronomo() {
  if (metro) return detenerPrueba();
  pausar(); const tanda = tandaPrueba; prepararSonido(); await ctx.resume(); if (tanda !== tandaPrueba) return;
  const t0 = Math.min(...P.notes.filter(n => !n.ghost).map(n => n.start)); let hecho = 0;
  oido.src = audio.src; try { await oido.play(); } catch { return; }
  if (tanda !== tandaPrueba) return oido.pause();
  $('#metronomo').textContent = 'Parar';
  metro = setInterval(() => {
    if (oido.ended) return detenerPrueba();
    const ahora = oido.currentTime, {bpm, k, step} = PT.t, exacto = 60 / (step * k), seg = 60 / (Math.abs(exacto - bpm) <= .5 ? exacto : bpm);
    for (let n = Math.max(0, Math.ceil((hecho - t0) / seg)); t0 + n * seg < ahora + .15; n++)
      if (t0 + n * seg >= ahora - .02) clic(ctx.currentTime + Math.max(0, t0 + n * seg - ahora));
    hecho = ahora + .15;
  }, 25);
}

/* ---------- panel del reel ---------- */
const confirmado = () => { const s = PT.guardado, t = PT.t; return !!s && s.bpm === t.bpm && s.k === t.k && Math.abs(s.step - t.step) < 1e-6; };
async function pedirPatrones(paso) {
  const de = PT, mio = ++pedidoPT;
  const d = await api(`proyectos/${de.pid}/patrones` + (paso ? '?paso=' + paso : ''));
  if (PT !== de || mio !== pedidoPT) return false;
  de.d = d; de.t = {bpm: d.tempo.bpm, k: d.tempo.k, step: d.tempo.step};
  if (d.tempo.confirmed) de.guardado = {...de.t};
  return true;
}
$('#verpatrones').onclick = async () => {
  if (E || !info) return; pausar(); const b = $('#verpatrones'); b.disabled = true;
  try {
    await guardarYa(); await enVuelo; const de = PT = {pid: info.id, nombres: {}, guardados: new Set(), guardado: null};
    if (await pedirPatrones() && location.hash.slice(1) === de.pid) {
      if (!de.d.tempo.step) return decir('Este reel no tiene notas para buscar patrones');
      pintarPanel(); $('#panel').showModal();
    }
  } catch (e) { decir(e.message, 7000); } finally { b.disabled = false; }
};
function ponerTempo(bpm, k) { PT.t = {...PT.t, bpm, k}; pintarPanel(); }
const bpmDe = k => Math.round(60 / (PT.t.step * k)), enRango = b => b >= 30 && b <= 240;
function pintarPanel() {
  const {d, t} = PT, foco = $('#panel').contains(document.activeElement) ? document.activeElement.id : '';
  const pasos = d.pulses.some(p => Math.abs(p - t.step) < 1e-6) ? d.pulses : [...d.pulses, t.step];
  $('#pulso').replaceChildren(...pasos.map(p => el('option', {value: p}, `${Math.round(p * 1000)} ms${p === d.pulses[0] ? ' (automático)' : ''}`)));
  $('#pulso').value = pasos.find(p => Math.abs(p - t.step) < 1e-6);
  $('#tbpm').value = t.bpm; $('#mitad').disabled = t.k * 2 > 4 || !enRango(t.bpm / 2); $('#doble').disabled = t.k % 2 !== 0 || !enRango(t.bpm * 2);
  $('#notask').replaceChildren(...[1, 2, 3, 4].map(k => { const b = el('button', {id: 'k' + k, class: k === t.k ? 'on' : '', 'aria-pressed': k === t.k, onclick: () => ponerTempo(bpmDe(k), k)}, String(k)); b.disabled = !enRango(bpmDe(k)); return b; }));
  const dif = Math.round((t.bpm * t.k * t.step / 60 - 1) * 100), ok = confirmado();
  $('#estado').textContent = (ok ? 'Tempo confirmado.' : 'Falta confirmar el tempo para guardar un patrón.') +
    (Math.abs(dif) > 2 ? ` A este tempo los patrones suenan un ${Math.abs(dif)} % más ${dif > 0 ? 'rápido' : 'lento'} que el reel.` : '');
  $('#confirmar').disabled = ok;
  $('#detectados').replaceChildren(...d.patterns.map(tarjeta));
  const fuera = d.skipped.map(s => s.name || 'sin nombre');
  $('#ignorados').textContent = fuera.length ? `Sin usar, por muy cortos o con pocas notas: ${fuera.join(', ')}.` : '';
  if (foco) document.getElementById(foco)?.focus();
}
// voces (la aguda arriba) por pasos; el color es la mano y el tono suave, lo que sigue sonando
function grilla(p, k) {
  const g = el('div', {class: 'grilla', role: 'img', 'aria-label': `${p.voices} voces por ${p.cell} pasos`});
  g.style.gridTemplateColumns = `repeat(${p.cell}, 16px)`;
  const celdas = Array.from({length: p.voices * p.cell}, () => el('i'));
  for (const h of p.hits) {
    const col = Math.round(h.at * k * p.sub), fila = p.voices - 1 - h.voice, dura = Math.max(1, Math.round(h.dur * k * p.sub));
    for (let j = col; j < Math.min(p.cell, col + dura); j++) { const c = celdas[fila * p.cell + j];
      if (j === col) c.className = 'golpe ' + h.hand; else if (!c.className) c.className = 'sigue ' + h.hand; }
  }
  g.append(...celdas); return g;
}
function tarjeta(p, i) {
  const clave = p.chord.index, n = p.chords.length, {d, t} = PT;
  const nombre = el('input', {id: 'nom' + clave, maxlength: 80, 'aria-label': 'Nombre del patrón'});
  nombre.value = PT.nombres[clave] ?? `Patrón ${i + 1} de ${info.title}`.slice(0, 80);
  nombre.oninput = () => PT.nombres[clave] = nombre.value;
  const guardar = el('button', {class: 'fuerte'}, PT.guardados.has(clave) ? 'Guardar otra vez' : 'Guardar patrón'); guardar.disabled = !confirmado();
  guardar.onclick = async () => {
    const nom = nombre.value.trim(); if (!nom) return nombre.focus(); guardar.disabled = true;
    try { await api('patrones', {method: 'POST', json: {pid: PT.pid, chord: clave, name: nom}}); PT.guardados.add(clave); decir(`Guardado: ${nom}`); }
    catch (e) { decir(e.message, 7000); }
    pintarPanel();
  };
  return el('li', {}, grilla(p, d.tempo.k), el('div', {class: 'detalle'},
    el('p', {}, `En ${n === 1 ? 'un acorde' : n + ' acordes'}: ${p.chords.map(c => c.name || 'sin nombre').join(', ')}.${p.whole ? ' No se repite: es el gesto completo.' : ''}`),
    el('div', {class: 'linea'}, el('button', {onclick: () => tocarNotas(notasDe(p, d.tempo.k * 60 / (t.bpm * t.k)))}, 'Escuchar'), nombre, guardar)));
}
$('#pulso').onchange = async e => {
  const paso = +e.target.value; detenerPrueba();
  try { PT.guardados.clear(); PT.nombres = {}; if (await pedirPatrones(paso)) pintarPanel(); } catch (x) { decir(x.message, 7000); pintarPanel(); }
};
$('#tbpm').onchange = e => {
  const v = Number(e.target.value);
  if (!enRango(v)) { decir('El BPM va de 30 a 240'); return pintarPanel(); }
  // un BPM escrito a mano elige las notas por tiempo que mejor calzan con el pulso
  const lejos = k => Math.abs(Math.log(v * k * PT.t.step / 60));
  ponerTempo(v, [1, 2, 3, 4].reduce((a, b) => lejos(b) < lejos(a) ? b : a));
};
$('#mitad').onclick = () => ponerTempo(Math.round(PT.t.bpm / 2), PT.t.k * 2);
$('#doble').onclick = () => ponerTempo(PT.t.bpm * 2, PT.t.k / 2);
$('#metronomo').onclick = metronomo;
$('#confirmar').onclick = async () => {
  const de = PT, t = {...de.t};
  try { await api(`proyectos/${de.pid}/tempo`, {method: 'PUT', json: t}); if (PT !== de) return; de.guardado = t; if (await pedirPatrones()) pintarPanel(); }
  catch (e) { decir('No se guardó el tempo. ' + e.message, 7000); }
};
$('#cerrarpanel').onclick = () => $('#panel').close();
$('#panel').onclose = () => { detenerPrueba(); callar(); };

/* ---------- biblioteca ---------- */
async function listarPatrones() {
  let ds; try { ds = await api('patrones'); } catch (e) { decir(e.message); return; }
  if ($('#biblioteca').hidden) return;
  $('#patrones').hidden = !ds.length;
  $('#listapatrones').replaceChildren(...ds.map(p => {
    const nombre = el('input', {class: 'nombre', maxlength: 80, 'aria-label': 'Nombre del patrón'}); nombre.value = p.name;
    nombre.onchange = async () => { const v = nombre.value.trim(); if (!v) return nombre.value = p.name;
      try { await api('patrones/' + p.id, {method: 'PUT', json: {name: v}}); p.name = v; } catch (e) { nombre.value = p.name; decir(e.message); } };
    nombre.onkeydown = e => { if (e.key === 'Enter') nombre.blur(); };
    return el('li', {}, el('div', {}, nombre, el('small', {}, `${p.voices} voces, ${String(Math.round(p.beats * 100) / 100).replace('.', ',')} ${p.beats === 1 ? 'tiempo' : 'tiempos'}. De ${p.source.title} (${p.source.chord || 'sin nombre'})`)),
      el('div', {class: 'botones'}, el('button', {onclick: () => tocarNotas(notasDe(p, 60 / p.bpm))}, 'Escuchar'), el('button', {onclick: () => { nombre.focus(); nombre.select(); }}, 'Renombrar'), el('button', {'aria-label': 'Quitar ' + p.name, onclick: async () => {
        if (!confirm(`¿Quitar "${p.name}"? Las copias que ya lo usan no cambian. Queda en patrones/_papelera, dentro de la carpeta de ReelPiano.`)) return;
        try { await api('patrones/' + p.id, {method: 'DELETE'}); listarPatrones(); } catch (e) { decir(e.message); } }}, 'Quitar')));
  }));
}
