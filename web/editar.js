'use strict';
/* Pantalla "Editar": reordena, duplica y elimina los acordes de una copia. Nunca escribe sobre el reel original.
   Comparte con app.js el dibujo y el sonido, y con patrones.js la prueba de sonido: mientras E existe, P es la música ya armada de la copia. */
// elegidos: posiciones en E.order, de menor a mayor. No sirven los ids: un bloque duplicado repite el suyo.
let marcha = false, elegidos = [], ancla = 0, hechos = [], rehechos = [], cola = Promise.resolve(), arrastre = null;
let biblio = [], patronElegido = '';
const ANCHO_MIN = 76, PPS_MIN = 28;

/* ---------- biblioteca ---------- */
async function listarCopias() {
  let ds; try { ds = await api('ediciones'); } catch (e) { decir(e.message); return; }
  if ($('#biblioteca').hidden) return;
  $('#copias').hidden = !ds.length;
  $('#listacopias').replaceChildren(...ds.map(d => { const abrir = () => location.hash = 'editar/' + d.id;
    return el('li', {}, el('div', {}, el('button', {class: 'nombre', onclick: abrir}, d.title), el('small', {}, `${d.key ? d.key + ', ' : ''}${Math.round(d.duration)} s`)),
      el('div', {class: 'progresion'}, ...d.chords.map(c => el('span', {}, c))),
      el('div', {class: 'botones'}, el('button', {onclick: abrir}, 'Abrir'), el('button', {'aria-label': 'Quitar ' + d.title, onclick: async () => {
        if (!confirm(`¿Quitar "${d.title}"? El reel original no cambia. La copia queda en ediciones/_papelera, dentro de la carpeta de ReelPiano.`)) return;
        try { await api('ediciones/' + d.id, {method: 'DELETE'}); listarCopias(); } catch (e) { decir(e.message); } }}, 'Quitar')));
  }));
}

/* ---------- abrir y cerrar ---------- */
$('#editar').onclick = async () => {
  const b = $('#editar'), id = info.id; b.disabled = true; pausar();
  try { await guardarYa(); await enVuelo; const r = await api(`proyectos/${id}/copias`, {method: 'POST'}); location.hash = 'editar/' + r.id; }
  catch (e) { decir(e.message, 7000); } finally { b.disabled = false; }
};
async function abrirEdicion(id, vigente) {
  const [d, ps] = await Promise.all([api('ediciones/' + encodeURIComponent(id)), api('patrones')]);
  while (tG) await guardarYa(); // una corrección hecha mientras cargaba va al reel, no a la copia
  if (!vigente()) return;
  pausar(); if ($('#dlg').open) $('#dlg').close();
  biblio = ps; patronElegido = ps[0]?.id || '';
  E = info = d; P = d.project; sel = null; undo = []; bucle = null; ponerBucle(false);
  elegidos = []; hechos = []; rehechos = []; reloj.t = 0;
  $('#biblioteca').hidden = true; $('#taller').hidden = false; $('#taller').classList.add('editando'); clearTimeout(sondeo);
  $('#editor').hidden = false; $('#aviso').hidden = true; $('#titulo').value = d.title; $('#titulo').setAttribute('aria-label', 'Nombre de la copia');
  const todas = d.blocks.flatMap(b => b.notes);
  manos = {D: true, I: true}; $$('[data-mano]').forEach(b => { b.classList.add('on'); b.disabled = !todas.some(n => n.hand === b.dataset.mano); });
  rangos(todas); enlaceMidi(); mostrarEdicion();
}
function cerrarEdicion() {
  if (!E) return;
  pausar(); soltarArrastre(); E = P = null; elegidos = []; bucle = null; ponerBucle(false);
  $('#taller').hidden = true; $('#taller').classList.remove('editando'); $('#editor').hidden = true; $('#titulo').setAttribute('aria-label', 'Nombre del reel');
}

/* ---------- reloj propio: acá no hay audio ni video ---------- */
async function tocarEdicion() {
  const de = E; prepararSonido(); await ctx.resume(); if (E !== de) return;
  reloj.a = reloj.t; reloj.base = performance.now() / 1000; prox = 0; marcha = true; $('#play').textContent = 'Pausar';
}
document.addEventListener('visibilitychange', () => { if (E && document.hidden) pausar(); }); // oculta, la pestaña no puede programar notas

/* ---------- cambios de orden ---------- */
// f devuelve el estado nuevo: {order, sel} y, si cambian, applied, bpm y pedal. src dice de qué posición sale cada
// bloque, y con eso viaja su patrón. Devuelve null si no hay nada que hacer.
// Van en fila: cada cambio parte del anterior ya guardado, por eso f lee E y elegidos recién al ejecutarse.
function aplicar(f, alGuardar = antes => { hechos.push(antes); rehechos = []; }) {
  const de = E; if (!de) return;
  pausar();
  cola = cola.then(async () => {
    if (E !== de) return; const c = f(); if (!c) return;
    try {
      const antes = {...estado(), sel: elegidos};
      const nuevo = {order: c.order, applied: c.src ? c.src.map(i => E.applied[i]) : c.applied, bpm: c.bpm ?? E.bpm, pedal: c.pedal ?? E.pedal};
      const r = await api(`ediciones/${E.id}`, {method: 'PUT', json: nuevo}); if (E !== de) return;
      const rep = bucle ? P.chords.findIndex(x => x.start === bucle[0] && x.end === bucle[1]) : -1;
      pausar(); Object.assign(E, {order: r.order, applied: r.applied, bpm: r.bpm, pedal: r.pedal}); P = r.project; alGuardar(antes);
      const k = c.src ? c.src.indexOf(rep) : mismo(antes.order, r.order) ? rep : r.order.indexOf(antes.order[rep]);
      const b = rep < 0 ? null : P.chords[k];
      bucle = b ? [b.start, b.end] : null; if (!b) ponerBucle(false);
      elegidos = c.sel.filter(i => i < r.order.length); ancla = elegidos[0] ?? 0; ir(elegidos.length ? P.chords[ancla].start : reloj.t);
    } catch (e) { if (E === de) decir('No se guardó el cambio, así que todo queda como estaba. ' + e.message, 7000); }
    if (E === de) mostrarEdicion();
  });
}
const estado = () => ({order: E.order, applied: E.applied, bpm: E.bpm, pedal: E.pedal});
const alInicio = () => ({order: E.initial, applied: E.initial.map(() => null), bpm: E.source_bpm, pedal: true});
const distinto = c => JSON.stringify(c) !== JSON.stringify(estado());
const desdeSrc = (src, sel) => ({src, sel, order: src.map(i => E.order[i])});
const posiciones = () => E.order.map((_, i) => i);
const igual = src => src.every((x, i) => x === i);
function correr(d) { // cada elegido avanza un lugar; los que chocan con el borde se quedan
  const src = posiciones(), si = new Set(elegidos), sel = [];
  for (const i of d < 0 ? elegidos : [...elegidos].reverse()) { const j = i + d;
    if (j < 0 || j >= src.length || si.has(j)) { sel.push(i); continue; }
    [src[i], src[j]] = [src[j], src[i]]; si.delete(i); si.add(j); sel.push(j); }
  return igual(src) ? null : desdeSrc(src, sel.sort((a, b) => a - b));
}
function juntarEn(sel, k) { // lleva los elegidos, juntos, a la posición k contada antes de sacarlos
  const resto = posiciones().filter(i => !sel.includes(i)), c = resto.filter(i => i < k).length, src = [...resto.slice(0, c), ...sel, ...resto.slice(c)];
  return igual(src) ? null : desdeSrc(src, sel.map((_, i) => c + i));
}
const mover = d => aplicar(() => correr(d));
const duplicar = () => aplicar(() => { if (!elegidos.length) return null; const k = elegidos.at(-1) + 1, p = posiciones();
  return desdeSrc([...p.slice(0, k), ...elegidos, ...p.slice(k)], elegidos.map((_, i) => k + i)); });
const eliminar = () => aplicar(() => { if (!elegidos.length) return null; const src = posiciones().filter(i => !elegidos.includes(i));
  if (!src.length) { decir('Tiene que quedar al menos un acorde'); return null; }
  return desdeSrc(src, [Math.min(elegidos[0], src.length - 1)]); });
const volverA = (de, a) => aplicar(() => de.at(-1) || null, antes => { de.pop(); a.push(antes); });
const deshacerOrden = () => volverA(hechos, rehechos), rehacerOrden = () => volverA(rehechos, hechos);
const mismo = (a, b) => a.length === b.length && a.every((x, i) => x === b[i]);
$('#moverizq').onclick = () => mover(-1); $('#moverder').onclick = () => mover(1); $('#duplicar').onclick = duplicar; $('#eliminar').onclick = eliminar;
$('#deshacer').onclick = deshacerOrden; $('#rehacer').onclick = rehacerOrden;
$('#inicial').onclick = () => aplicar(() => distinto(alInicio()) ? {...alInicio(), sel: []} : null);

/* ---------- patrones, BPM y pedal ---------- */
// el elegido en la lista: uno de la biblioteca o el que ya tiene la copia, aunque se haya quitado de ahí
const puesto = () => E.applied[elegidos.find(i => E.applied[i]) ?? -1] || null;
const patronDe = v => v === 'puesto' ? puesto() : biblio.find(p => p.id === v) || null;
function sinBpm(p) { if (!p) return p; const {bpm, ...resto} = p; return resto; } // el bpm de la lista es solo para escucharlo
function poner(donde, p) {
  aplicar(() => { const si = donde(); if (!si.length) return null; const applied = E.applied.map((x, i) => si.includes(i) ? p : x);
    const c = {...estado(), applied}; return distinto(c) ? {...c, sel: elegidos} : null; });
}
function listaPatrones() {
  const s = $('#patron'), propio = puesto(), enLista = propio && biblio.some(p => p.id === propio.id);
  const ops = biblio.map(p => el('option', {value: p.id}, p.name));
  if (propio && !enLista) ops.push(el('option', {value: 'puesto'}, `${propio.name} (en la copia)`));
  s.replaceChildren(...(ops.length ? ops : [el('option', {value: ''}, 'No hay patrones guardados')]));
  const quiero = propio ? enLista ? propio.id : 'puesto' : patronElegido;
  s.value = quiero; if (s.selectedIndex < 0) s.selectedIndex = 0;
  s.disabled = !ops.length; botonesPatron();
}
function botonesPatron() {
  const p = patronDe($('#patron').value), m = elegidos.length;
  $('#escucharp').disabled = !p || !m; $('#aplicarp').disabled = !p || !m; $('#atodos').disabled = !p; $('#sinpatron').disabled = !puesto();
}
$('#patron').onchange = e => { if (e.target.value !== 'puesto') patronElegido = e.target.value; botonesPatron(); e.target.blur(); };
$('#aplicarp').onclick = () => poner(() => elegidos, sinBpm(patronDe($('#patron').value)));
$('#atodos').onclick = () => poner(posiciones, sinBpm(patronDe($('#patron').value)));
$('#sinpatron').onclick = () => poner(() => elegidos, null);
$('#escucharp').onclick = async () => {
  const p = patronDe($('#patron').value), de = E; if (!p || !elegidos.length) return;
  pausar(); const tanda = tandaPrueba;
  try {
    await cola; if (E !== de) return;
    const A = await api(`ediciones/${E.id}/prueba`, {method: 'POST', json: {index: elegidos[0], pattern: sinBpm(p), bpm: E.bpm}});
    if (E !== de || tanda !== tandaPrueba) return;
    const suelta = A.pedal.find(x => x[1] === 0 && x[0] > 0)?.[0], pisa = A.pedal.find(x => x[1] >= 64)?.[0];
    tocarNotas(A.notes.map(n => pisa !== undefined && n.end >= pisa && n.end < suelta ? {...n, end: suelta} : n));
  } catch (e) { decir(e.message); }
};
$('#bpm').onchange = e => {
  const v = Number(e.target.value);
  if (!(v >= 30 && v <= 240)) { decir('El BPM va de 30 a 240'); e.target.value = E.bpm; return; }
  aplicar(() => v === E.bpm ? null : {...estado(), bpm: v, sel: elegidos});
};
$('#bpm').onkeydown = e => { if (e.key === 'Enter') e.target.blur(); };
$('#pedalb').onclick = () => aplicar(() => ({...estado(), pedal: !E.pedal, sel: elegidos}));

/* ---------- bloques ---------- */
const botones = () => $$('#bloques button');
function mostrarEdicion() {
  soltarArrastre(); sostener();
  $('#tono').textContent = `${P.key.name ? P.key.name + '. ' : ''}${P.notes.length} notas. Copia de ${E.source.title}`;
  const foco = $('#bloques').contains(document.activeElement);
  $('#bpm').value = E.bpm; $('#pedalb').classList.toggle('on', E.pedal); $('#pedalb').setAttribute('aria-pressed', E.pedal);
  $('#bloques').replaceChildren(...P.chords.map((c, i) => { const d = c.end - c.start, p = E.applied[i];
    const b = el('button', {title: `${c.name}${p ? ', con el patrón ' + p.name : ''}: clic para elegirlo, doble clic para repetirlo, arrastrá para moverlo. Con Shift o Cmd elegís varios`}, c.name || 'Sin nombre');
    if (p) b.append(el('small', {}, p.name));
    b.style.flex = `${d} 0 ${Math.max(ANCHO_MIN, d * PPS_MIN)}px`; return b; }));
  marcarElegidos(); if (elegidos.length) { aLaVista(botones()[elegidos[0]]); if (foco) botones()[elegidos[0]].focus(); }
}
function marcarElegidos() {
  const m = elegidos.length, n = E.order.length;
  botones().forEach((b, i) => { const si = elegidos.includes(i); b.classList.toggle('elegido', si); b.setAttribute('aria-pressed', si); });
  $('#moverizq').disabled = !m || !correr(-1); $('#moverder').disabled = !m || !correr(1); $('#duplicar').disabled = !m; $('#eliminar').disabled = !m || m === n;
  $('#deshacer').disabled = !hechos.length; $('#rehacer').disabled = !rehechos.length; $('#inicial').disabled = !distinto(alInicio()); listaPatrones();
  $('#cuantos').textContent = m > 1 ? `${m} acordes elegidos` : '';
}
function aLaVista(b) { const c = $('#bloques'); if (b.offsetLeft < c.scrollLeft) c.scrollLeft = b.offsetLeft; else if (b.offsetLeft + b.offsetWidth > c.scrollLeft + c.clientWidth) c.scrollLeft = b.offsetLeft + b.offsetWidth - c.clientWidth; }
function marcarSonando(k) { botones().forEach((b, i) => { if (b.classList.contains('on') === (i === k)) return; b.classList.toggle('on', i === k); if (i === k && marcha && !arrastre) aLaVista(b); }); }
function elegirBloques(sel) { elegidos = [...new Set(sel)].sort((a, b) => a - b); if (elegidos.length) ir(P.chords[elegidos[0]].start); marcarElegidos(); }
const tramo = (a, b) => posiciones().slice(Math.min(a, b), Math.max(a, b) + 1);

/* Arrastrar un bloque lo mueve, junto con los demás elegidos. Arrastrar por la franja de arriba elige varios. */
{ const caja = $('#bloques'); let movido = false;
  const cual = e => botones().indexOf(e.target.closest('#bloques button'));
  const dentro = () => arrastre.x - caja.getBoundingClientRect().left + caja.scrollLeft;
  const ubicar = () => { // entre qué bloques cae
    const x = dentro(), bs = botones(); let k = bs.findIndex(b => x < b.offsetLeft + b.offsetWidth / 2); if (k < 0) k = bs.length; arrastre.k = k;
    const m = arrastre.marca; m.style.left = Math.max(0, (k < bs.length ? bs[k].offsetLeft : bs.at(-1).offsetLeft + bs.at(-1).offsetWidth) - 3) + 'px';
    m.classList.toggle('igual', !juntarEn(arrastre.sel, k));
  };
  const abarcar = () => { // qué bloques toca el tramo marcado
    const x = dentro(), a = Math.min(x, arrastre.desde), b = Math.max(x, arrastre.desde);
    Object.assign(arrastre.marca.style, {left: a + 'px', width: b - a + 'px'});
    elegidos = [...new Set([...arrastre.previos, ...botones().flatMap((q, i) => q.offsetLeft < b && q.offsetLeft + q.offsetWidth > a ? [i] : [])])].sort((p, q) => p - q); marcarElegidos();
  };
  caja.onpointerdown = e => {
    movido = false; if (e.button) return; const i = cual(e);
    if (i < 0 && e.clientY - caja.getBoundingClientRect().top > 20) return; // la barra de scroll
    (i < 0 ? caja : botones()[i]).setPointerCapture(e.pointerId);
    arrastre = {i, x0: e.clientX, x: e.clientX, antes: elegidos}; arrastre.desde = dentro(); arrastre.previos = e.shiftKey || e.metaKey ? elegidos : [];
  };
  caja.onpointermove = e => {
    if (!arrastre) return; arrastre.x = e.clientX; const mueve = arrastre.i >= 0, seguir = mueve ? ubicar : abarcar;
    if (!arrastre.marca) {
      if (Math.abs(e.clientX - arrastre.x0) < 6) return;
      movido = true; pausar(); caja.append(arrastre.marca = el('i', {class: mueve ? 'marca' : 'lazo'}));
      if (mueve) { arrastre.sel = elegidos.includes(arrastre.i) ? elegidos : [arrastre.i]; arrastre.sel.forEach(i => botones()[i].classList.add('arrastrado')); }
      arrastre.reloj = setInterval(() => { const r = caja.getBoundingClientRect(), d = arrastre.x < r.left + 40 ? -14 : arrastre.x > r.right - 40 ? 14 : 0, s = caja.scrollLeft; if (d) { caja.scrollLeft += d; if (caja.scrollLeft !== s) seguir(); } }, 16);
    }
    seguir();
  };
  caja.onpointerup = () => { if (!arrastre) return; const {i, marca, k, sel} = arrastre; soltarArrastre();
    if (i < 0) elegirBloques(marca ? elegidos : []); else if (marca) { elegirBloques(sel); aplicar(() => juntarEn(sel, k)); } };
  caja.onpointercancel = () => cancelarArrastre();
  caja.onclick = e => { const i = cual(e); if (movido) { movido = false; return; } if (i < 0) return;
    if (e.shiftKey && elegidos.length) return elegirBloques(tramo(ancla, i));
    ancla = i; elegirBloques(e.metaKey ? elegidos.includes(i) ? elegidos.filter(x => x !== i) : [...elegidos, i] : [i]); };
  caja.ondblclick = e => { const i = cual(e); if (i < 0 || e.shiftKey || e.metaKey) return; const c = P.chords[i]; bucle = [c.start, c.end]; ponerBucle(true); ir(c.start); };
}
function soltarArrastre() { if (!arrastre) return; clearInterval(arrastre.reloj); arrastre.marca?.remove(); botones().forEach(b => b.classList.remove('arrastrado')); arrastre = null; }
function cancelarArrastre() { if (!arrastre) return; elegidos = arrastre.antes; soltarArrastre(); marcarElegidos(); }

/* ---------- atajos propios; devuelve true si ya atendió la tecla ---------- */
function teclaEdicion(e) {
  const k = e.key, cmd = e.metaKey || e.ctrlKey, l = k.toLowerCase();
  if (arrastre) { if (k === 'Escape') cancelarArrastre(); e.preventDefault(); return true; }
  if (cmd) {
    if (l === 'z') { e.preventDefault(); e.shiftKey ? rehacerOrden() : deshacerOrden(); }
    else if (l === 'd') { e.preventDefault(); if (!e.repeat) duplicar(); }
    else if (l === 'a') { e.preventDefault(); elegirBloques(posiciones()); }
    return true;
  }
  if (e.altKey) { if (k === 'ArrowLeft' || k === 'ArrowRight') { e.preventDefault(); mover(k === 'ArrowLeft' ? -1 : 1); } return true; }
  if (k === 'Backspace' || k === 'Delete') { e.preventDefault(); if (!e.repeat) eliminar(); return true; }
  if (k === 'Escape') { elegirBloques([]); return true; }
  return false;
}
