'use strict';
/* Pantalla "Editar": reordena y elimina los acordes de una copia. Nunca escribe sobre el reel original.
   Comparte con app.js el dibujo y el sonido: mientras E existe, P es la música ya armada de la copia. */
let marcha = false, elegido = null, hechos = [], rehechos = [], cola = Promise.resolve(), arrastre = null;
const ANCHO_MIN = 76, PPS_MIN = 28;
const bloque = id => P.chords.find(c => c.block === id);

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
  const d = await api('ediciones/' + encodeURIComponent(id));
  while (tG) await guardarYa(); // una corrección hecha mientras cargaba va al reel, no a la copia
  if (!vigente()) return;
  pausar(); if ($('#dlg').open) $('#dlg').close();
  E = info = d; P = d.project; sel = null; undo = []; bucle = null; ponerBucle(false);
  elegido = null; hechos = []; rehechos = []; reloj.t = 0;
  $('#biblioteca').hidden = true; $('#taller').hidden = false; $('#taller').classList.add('editando'); clearTimeout(sondeo);
  $('#editor').hidden = false; $('#aviso').hidden = true; $('#titulo').value = d.title; $('#titulo').setAttribute('aria-label', 'Nombre de la copia');
  const todas = d.blocks.flatMap(b => b.notes);
  manos = {D: true, I: true}; $$('[data-mano]').forEach(b => { b.classList.add('on'); b.disabled = !todas.some(n => n.hand === b.dataset.mano); });
  rangos(todas); enlaceMidi(); mostrarEdicion();
}
function cerrarEdicion() {
  if (!E) return;
  pausar(); soltarArrastre(); E = P = null; elegido = null; bucle = null; ponerBucle(false);
  $('#taller').hidden = true; $('#taller').classList.remove('editando'); $('#editor').hidden = true; $('#titulo').setAttribute('aria-label', 'Nombre del reel');
}

/* ---------- reloj propio: acá no hay audio ni video ---------- */
async function tocarEdicion() {
  const de = E; prepararSonido(); await ctx.resume(); if (E !== de) return;
  reloj.a = reloj.t; reloj.base = performance.now() / 1000; prox = 0; marcha = true; $('#play').textContent = 'Pausar';
}
document.addEventListener('visibilitychange', () => { if (E && document.hidden) pausar(); }); // oculta, la pestaña no puede programar notas

/* ---------- cambios de orden ---------- */
// f mira E.order y devuelve {order, sel}, o null si no hay nada que hacer. Van en fila: cada uno parte del anterior ya guardado.
function aplicar(f, alGuardar = antes => { hechos.push(antes); rehechos = []; }) {
  const de = E; if (!de) return;
  pausar();
  cola = cola.then(async () => {
    if (E !== de) return; const c = f(); if (!c) return;
    try {
      const antes = E.order, r = await api(`ediciones/${E.id}/orden`, {method: 'PUT', json: {order: c.order}}); if (E !== de) return;
      const rep = bucle && P.chords.find(x => x.start === bucle[0] && x.end === bucle[1])?.block;
      pausar(); E.order = r.order; P = r.project; alGuardar(antes);
      const b = rep && bloque(rep); bucle = b ? [b.start, b.end] : null; if (!b) ponerBucle(false);
      elegido = bloque(c.sel) ? c.sel : null; ir(elegido ? bloque(elegido).start : reloj.t);
    } catch (e) { if (E === de) decir('No se guardó el cambio, así que el orden queda como estaba. ' + e.message, 7000); }
    if (E === de) mostrarEdicion();
  });
}
function llevar(id, destino) { // destino: posición entre bloques, contada antes de sacar el que se mueve
  aplicar(() => { const o = E.order, i = o.indexOf(id), k = destino(i, o.length); if (i < 0 || k < 0 || k > o.length || k === i || k === i + 1) return null;
    const n = o.filter(x => x !== id); n.splice(k > i ? k - 1 : k, 0, id); return {order: n, sel: id}; });
}
const mover = d => { if (elegido) llevar(elegido, i => d < 0 ? i - 1 : i + 2); };
function eliminar() {
  if (!elegido) return;
  aplicar(() => { const o = E.order, id = elegido, i = o.indexOf(id); if (i < 0) return null; if (o.length === 1) { decir('Tiene que quedar al menos un acorde'); return null; }
    const n = o.filter(x => x !== id); return {order: n, sel: n[Math.min(i, n.length - 1)]}; });
}
function volverA(de, a) { aplicar(() => de.length ? {order: de.at(-1), sel: elegido} : null, antes => { de.pop(); a.push(antes); }); }
const deshacerOrden = () => volverA(hechos, rehechos), rehacerOrden = () => volverA(rehechos, hechos);
const mismo = (a, b) => a.length === b.length && a.every((x, i) => x === b[i]);
$('#moverizq').onclick = () => mover(-1); $('#moverder').onclick = () => mover(1); $('#eliminar').onclick = eliminar;
$('#deshacer').onclick = deshacerOrden; $('#rehacer').onclick = rehacerOrden;
$('#inicial').onclick = () => aplicar(() => mismo(E.order, E.initial) ? null : {order: E.initial, sel: elegido});

/* ---------- bloques ---------- */
function mostrarEdicion() {
  soltarArrastre(); sostener();
  $('#tono').textContent = `${P.key.name ? P.key.name + '. ' : ''}${P.notes.length} notas. Copia de ${E.source.title}`;
  const foco = $('#bloques').contains(document.activeElement);
  $('#bloques').replaceChildren(...P.chords.map(c => { const d = c.end - c.start;
    const b = el('button', {'data-id': c.block, title: `${c.name}: clic para elegirlo, doble clic para repetirlo, arrastrá para moverlo`}, c.name || 'Sin nombre');
    b.style.flex = `${d} 0 ${Math.max(ANCHO_MIN, d * PPS_MIN)}px`; return b; }));
  marcarElegido(); if (foco && elegido) boton(elegido).focus();
}
const boton = id => $(`#bloques [data-id="${id}"]`);
function marcarElegido() {
  $$('#bloques button').forEach(b => { const si = b.dataset.id === elegido; b.classList.toggle('elegido', si); b.setAttribute('aria-pressed', si); });
  const i = E.order.indexOf(elegido), n = E.order.length;
  $('#moverizq').disabled = i < 1; $('#moverder').disabled = i < 0 || i === n - 1; $('#eliminar').disabled = i < 0 || n === 1;
  $('#deshacer').disabled = !hechos.length; $('#rehacer').disabled = !rehechos.length; $('#inicial').disabled = mismo(E.order, E.initial);
  if (elegido) aLaVista(boton(elegido));
}
function aLaVista(b) { const c = $('#bloques'); if (b.offsetLeft < c.scrollLeft) c.scrollLeft = b.offsetLeft; else if (b.offsetLeft + b.offsetWidth > c.scrollLeft + c.clientWidth) c.scrollLeft = b.offsetLeft + b.offsetWidth - c.clientWidth; }
function marcarSonando(k) { $$('#bloques button').forEach((b, i) => { if (b.classList.contains('on') === (i === k)) return; b.classList.toggle('on', i === k); if (i === k && marcha && !arrastre) aLaVista(b); }); }
function elegirBloque(id) { elegido = id; if (id) ir(bloque(id).start); marcarElegido(); }

{ const caja = $('#bloques'); let movido = false;
  const de = e => e.target.closest('#bloques button');
  const ubicar = () => { // entre qué bloques cae
    const r = caja.getBoundingClientRect(), x = arrastre.x - r.left + caja.scrollLeft, bs = $$('#bloques button');
    let k = bs.findIndex(b => x < b.offsetLeft + b.offsetWidth / 2); if (k < 0) k = bs.length; arrastre.k = k;
    const m = arrastre.marca; m.style.left = Math.max(0, (k < bs.length ? bs[k].offsetLeft : bs.at(-1).offsetLeft + bs.at(-1).offsetWidth) - 3) + 'px';
    const i = E.order.indexOf(arrastre.id); m.classList.toggle('igual', k === i || k === i + 1);
  };
  caja.onpointerdown = e => { movido = false; const b = de(e); if (!b || e.button) return; b.setPointerCapture(e.pointerId); arrastre = {id: b.dataset.id, b, x0: e.clientX, x: e.clientX}; };
  caja.onpointermove = e => {
    if (!arrastre) return; arrastre.x = e.clientX;
    if (!arrastre.marca) {
      if (Math.abs(e.clientX - arrastre.x0) < 6) return;
      movido = true; pausar(); arrastre.b.classList.add('arrastrado'); caja.append(arrastre.marca = el('i', {class: 'marca'}));
      arrastre.reloj = setInterval(() => { const r = caja.getBoundingClientRect(), d = arrastre.x < r.left + 40 ? -14 : arrastre.x > r.right - 40 ? 14 : 0; if (d) { caja.scrollLeft += d; ubicar(); } }, 16);
    }
    ubicar();
  };
  caja.onpointerup = () => { if (!arrastre) return; const {id, marca, k} = arrastre; soltarArrastre(); if (marca) { elegirBloque(id); llevar(id, () => k); } };
  caja.onpointercancel = () => soltarArrastre();
  caja.onclick = e => { const b = de(e); if (movido) { movido = false; return; } if (b) elegirBloque(b.dataset.id); };
  caja.ondblclick = e => { const b = de(e); if (!b) return; const c = bloque(b.dataset.id); bucle = [c.start, c.end]; ponerBucle(true); ir(c.start); };
}
function soltarArrastre() { if (!arrastre) return; clearInterval(arrastre.reloj); arrastre.marca?.remove(); arrastre.b.classList.remove('arrastrado'); arrastre = null; }

/* ---------- atajos propios; devuelve true si ya atendió la tecla ---------- */
function teclaEdicion(e) {
  const k = e.key, cmd = e.metaKey || e.ctrlKey;
  if (arrastre) { if (k === 'Escape') soltarArrastre(); e.preventDefault(); return true; }
  if (cmd && k.toLowerCase() === 'z') { e.preventDefault(); e.shiftKey ? rehacerOrden() : deshacerOrden(); return true; }
  if (cmd) return true;
  if (e.altKey) { if (k === 'ArrowLeft' || k === 'ArrowRight') { e.preventDefault(); mover(k === 'ArrowLeft' ? -1 : 1); } return true; }
  if (k === 'Backspace' || k === 'Delete') { e.preventDefault(); if (!e.repeat) eliminar(); return true; }
  if (k === 'Escape') { elegirBloque(null); return true; }
  return false;
}
