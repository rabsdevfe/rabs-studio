'use strict';
const $ = s => document.querySelector(s), $$ = s => [...document.querySelectorAll(s)];
const C = {D: '#ffb84d', I: '#6cc4ff', negro: '#0d1513', marfil: '#f3f6f4', fieltro: '#d0303d'};
const BEMOL = ['Do','Reb','Re','Mib','Mi','Fa','Solb','Sol','Lab','La','Sib','Si'], SOST = ['Do','Do#','Re','Re#','Mi','Fa','Fa#','Sol','Sol#','La','La#','Si'];
const CENTRO = {0:.5,2:1.5,4:2.5,5:3.5,7:4.5,9:5.5,11:6.5,1:.93,3:2.08,6:3.9,8:5,10:6.1};
const negra = p => [1,3,6,8,10].includes(p % 12), kx = p => (Math.floor(p / 12) - 4) * 7 + CENTRO[p % 12];
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
let info = null, P = null, E = null, sel = null, undo = [], vel = 1, son = 'reel', manos = {D: true, I: true}, bucle = null, enBucle = false;
const audio = new Audio(); audio.preload = 'auto';
const video = $('#video');

/* ---------- utilidades ---------- */
let tMsg;
function decir(t, ms = 4200) { const m = $('#mensaje'); ($('dialog[open]') || document.body).append(m); m.textContent = t; // un diálogo tapa lo que queda afuera
  m.classList.add('on'); clearTimeout(tMsg); tMsg = setTimeout(() => m.classList.remove('on'), ms); }
async function api(ruta, op = {}) {
  if (op.json) { op.body = JSON.stringify(op.json); op.headers = {'Content-Type': 'application/json'}; }
  let r;
  try { r = await fetch('/api/' + ruta, op); } catch { throw Error('ReelPiano no responde. Fijate que siga abierto en Terminal.'); }
  const d = await r.json().catch(() => ({}));
  if (!r.ok) throw Error(typeof d.detail === 'string' ? d.detail : 'Algo no salió bien (' + r.status + ')');
  return d;
}
const el = (t, a = {}, ...h) => { const e = document.createElement(t); for (const k in a) k.startsWith('on') ? e[k] = a[k] : k === 'class' ? e.className = a[k] : e.setAttribute(k, a[k]); e.append(...h); return e; };
const nombre = p => (P?.key?.sharps ? SOST : BEMOL)[p % 12];
const base = () => (E ? 'ediciones/' : 'proyectos/') + info.id; // E: la copia abierta en Editar (editar.js)
const seg = t => { t = Math.max(0, t); return Math.floor(t / 60) + ':' + (t % 60).toFixed(1).padStart(4, '0'); };

/* ---------- biblioteca ---------- */
let sondeo;
async function biblioteca() {
  clearTimeout(sondeo);
  let ds; try { ds = await api('proyectos'); } catch (e) { decir(e.message); return; }
  if ($('#biblioteca').hidden) return;
  listarCopias(); listarPatrones();
  $('#vacio').hidden = ds.length > 0;
  $('#cuenta').textContent = ds.length ? ds.length + (ds.length === 1 ? ' guardado en esta Mac' : ' guardados en esta Mac') : '';
  $('#lista').replaceChildren(...ds.map(d => {
    const listo = d.status === 'listo', mal = d.status === 'error';
    const foto = listo ? el('img', {src: `/api/proyectos/${d.id}/mini.jpg`, alt: ''}) : el('div', {class: 'sinfoto'});
    const nom = listo ? el('button', {class: 'nombre', onclick: () => location.hash = d.id}, d.title) : el('span', {class: 'nombre'}, d.title);
    const medio = listo ? el('div', {class: 'progresion'}, ...d.chords.map(c => el('span', {}, c)))
      : mal ? el('div', {class: 'fallo'}, d.error)
      : el('div', {}, d.step, (() => { const b = el('div', {class: 'barra'}), i = el('i'); i.style.width = d.progress * 100 + '%'; b.append(i); return b; })());
    const bs = el('div', {class: 'botones'});
    if (listo) bs.append(el('button', {onclick: () => location.hash = d.id}, 'Abrir'));
    if (mal) bs.append(el('button', {onclick: () => api(`proyectos/${d.id}/reintentar`, {method: 'POST'}).then(biblioteca, e => decir(e.message))}, 'Reintentar'));
    if (listo || mal) bs.append(el('button', {'aria-label': 'Quitar ' + d.title, onclick: async () => {
      if (!confirm(`¿Quitar "${d.title}" de la biblioteca? Queda en proyectos/_papelera, dentro de la carpeta de ReelPiano.`)) return;
      try { await api('proyectos/' + d.id, {method: 'DELETE'}); biblioteca(); } catch (e) { decir(e.message); } }}, 'Quitar'));
    return el('li', {}, foto, el('div', {}, nom, el('small', {}, listo ? `${d.key}, ${Math.round(d.duration)} s` : new Date(d.created * 1000).toLocaleDateString('es'))), medio, bs);
  }));
  if (ds.some(d => d.status === 'espera' || d.status === 'trabajando')) sondeo = setTimeout(biblioteca, 1000);
}
$('#entrada').onsubmit = async e => {
  e.preventDefault(); const u = $('#url').value.trim(); if (!u) return $('#url').focus();
  try { const r = await api('links', {method: 'POST', json: {url: u}}); $('#url').value = ''; if (r.existing) { decir('Ese reel ya estaba en tu biblioteca'); location.hash = r.id; } else irBiblioteca(); } catch (x) { decir(x.message, 7000); }
};
async function subir(f) {
  const b = new FormData(); b.append('file', f); decir('Copiando el video…');
  try { await api('archivos', {method: 'POST', body: b}); irBiblioteca(); } catch (e) { decir(e.message, 7000); }
}
$('#subir').onclick = () => $('#archivo').click();
$('#archivo').onchange = e => { if (e.target.files[0]) subir(e.target.files[0]); e.target.value = ''; };
addEventListener('dragover', e => { e.preventDefault(); $('#soltar').hidden = false; });
addEventListener('dragleave', e => { if (!e.relatedTarget) $('#soltar').hidden = true; });
addEventListener('drop', e => { e.preventDefault(); $('#soltar').hidden = true; if (e.dataTransfer.files[0]) subir(e.dataTransfer.files[0]); });
$('#marca').onclick = irBiblioteca;
function irBiblioteca() { if (location.hash) location.hash = ''; else ruta(); }

let turno = 0;
async function ruta() {
  const id = location.hash.slice(1), mio = ++turno, vigente = () => mio === turno;
  if ($('#panel').open) $('#panel').close();
  pausar(); if (E) await cola; await guardarYa(); if (!vigente()) return;
  cerrarEdicion();
  if (!id) { P = null; $('#taller').hidden = true; $('#biblioteca').hidden = false; return biblioteca(); }
  try {
    if (id.startsWith('editar/')) return await abrirEdicion(id.slice(7), vigente);
    const d = await api('proyectos/' + id); if (!vigente()) return;
    if (d.status !== 'listo') return irBiblioteca();
    abrir(d);
  } catch (e) { if (vigente()) { decir(e.message); irBiblioteca(); } }
}
addEventListener('hashchange', ruta);

/* ---------- proyecto ---------- */
function abrir(d) {
  info = d; P = d.project; sel = null; undo = []; bucle = null; ponerBucle(false);
  $('#biblioteca').hidden = true; $('#taller').hidden = false; clearTimeout(sondeo);
  const v = '?v=' + Math.round(d.created); audio.src = `/api/proyectos/${d.id}/audio.m4a` + v; video.src = `/api/proyectos/${d.id}/video.mp4` + v;
  $('#titulo').value = d.title; reloj.t = 0;
  const falta = P.keyboard.mode === 'falta', a = $('#aviso'); a.hidden = !falta && !P.warnings.length;
  a.replaceChildren(falta ? 'No encontré el teclado en este video, así que faltan las manos y los dedos. Marcá dos teclas y vuelvo a analizar.' : P.warnings.join('. '));
  if (falta) a.append(el('button', {class: 'fuerte', onclick: abrirAjuste}, 'Marcar teclas'));
  manos = {D: true, I: true}; $$('[data-mano]').forEach(b => { b.classList.add('on'); b.disabled = !P.notes.some(n => n.hand === b.dataset.mano && !n.ghost); });
  rangos(); refrescar(); enlaceMidi();
}
let r0, r1;
function rangos(ns = P.notes) {
  const ps = ns.filter(n => !n.ghost).map(n => n.pitch);
  let a = Math.floor(Math.min(...ps, 60) / 12) * 12, b = Math.ceil((Math.max(...ps, 60) + 1) / 12) * 12;
  if (Math.min(...ps) >= 60) a = Math.floor(Math.min(...ps) / 12) * 12;
  while (b - a < 36) { a -= 12; if (b - a < 36) b += 12; }
  r0 = a; r1 = b;
}
function refrescar() {
  sostener();
  $('#tono').textContent = `${P.key.name}. ${P.notes.filter(n => !n.ghost).length} notas`;
  const D = P.duration;
  $('#acordes').replaceChildren(...P.chords.map(c => { const b = el('button', {title: `${c.name}: clic para ir, doble clic para repetirlo`}, c.name); b.style.left = c.start / D * 100 + '%'; b.style.width = (Math.min(c.end, D) - c.start) / D * 100 + '%';
    b.onclick = () => ir(c.start); b.ondblclick = () => { bucle = [c.start, Math.min(c.end, D)]; ponerBucle(true); ir(c.start); }; return b; }));
  panel();
}
function enlaceMidi() { $('#midi').href = `/api/${base()}/midi?octava=${$('#octava').value}`; }
$('#octava').onchange = enlaceMidi;
$('#midi').onclick = async e => { if (tG || E) { e.preventDefault(); await (E ? cola : guardarYa()); location.href = $('#midi').href; } };
$('#titulo').onchange = e => { const t = e.target.value.trim(); if (!t) return e.target.value = info.title; info.title = t; api(`${base()}/titulo`, {method: 'PUT', json: {title: t}}).catch(x => decir(x.message)); };
$('#titulo').onkeydown = e => { if (e.key === 'Enter') e.target.blur(); };

/* ---------- correcciones ---------- */
let tG = null, enVuelo = Promise.resolve();
function cambiar(f) {
  if (E || !sel) return; undo.push(JSON.stringify(P.notes)); if (undo.length > 100) undo.shift();
  f(sel); sel.conf = 1; sel.doubt = false; refrescar(); guardar();
}
function guardar() { clearTimeout(tG); tG = setTimeout(guardarYa, 500); }
async function guardarYa() {
  if (E || !tG || !P) return; clearTimeout(tG); tG = null; const de = P;
  try { const pedido = api(`proyectos/${info.id}/notas`, {method: 'PUT', json: {notes: P.notes}}); enVuelo = pedido.catch(() => {}); const r = await pedido; if (P === de && !tG) { P.chords = r.chords; P.key = r.key; refrescar(); } }
  catch (e) { decir('No se guardó la corrección. ' + e.message, 7000); }
}
function deshacer() { if (E || !undo.length) return; const id = sel?.id; P.notes = JSON.parse(undo.pop()); sel = P.notes.find(n => n.id === id) || null; refrescar(); guardar(); }
const altura = d => cambiar(n => n.pitch = clamp(n.pitch + d, 21, 108));
function siguienteDuda() {
  const q = P.notes.filter(n => n.doubt && !n.ghost); if (!q.length) return;
  const t = sel ? sel.start + sel.id * 1e-6 : -1; const n = q.find(n => n.start + n.id * 1e-6 > t) || q[0]; elegir(n);
}
function elegir(n) { if (E) return; sel = n; pausar(); if (n) ir(n.start + .03); panel(); }
function panel() {
  if (E) return;
  const c = $('#nota'), dudas = P.notes.filter(n => n.doubt && !n.ghost).length, fuera = P.notes.filter(n => n.ghost).length;
  const bDuda = dudas ? el('button', {onclick: siguienteDuda}, sel ? 'Siguiente dudosa' : 'Revisar') : '';
  const bAtras = undo.length ? el('button', {onclick: deshacer}, 'Deshacer') : '';
  if (!sel) {
    const orig = el('button', {onclick: async () => { if (!confirm('¿Volver al análisis original? Se pierden tus correcciones en este reel.')) return; try { clearTimeout(tG); tG = null; const r = await api(`proyectos/${info.id}/restaurar`, {method: 'POST'}); Object.assign(P, r); undo = []; refrescar(); } catch (e) { decir(e.message); } }}, 'Volver al original');
    c.replaceChildren(el('h2', {}, dudas ? `${dudas} ${dudas === 1 ? 'nota tiene' : 'notas tienen'} un dedo dudoso` : 'Sin dudas pendientes'),
      el('p', {}, 'Hacé clic en una nota para corregirla.' + (fuera ? ` ${fuera === 1 ? 'Hay 1 nota descartada, que se ve' : `Hay ${fuera} notas descartadas, que se ven`} en gris.` : '')), el('div', {class: 'linea'}, bDuda, bAtras, orig));
    return;
  }
  const n = sel, g = (ops, act, f) => { const d = el('div', {class: 'grupo'}); ops.forEach(([v, t]) => d.append(el('button', {class: v === act ? 'on' : '', onclick: () => cambiar(x => f(x, v))}, t))); return d; };
  const lin = (t, ...h) => el('div', {class: 'linea'}, el('span', {}, t), ...h);
  c.replaceChildren(el('h2', {}, `${nombre(n.pitch)} ${Math.floor(n.pitch / 12) - 1}, a los ${n.start.toFixed(1).replace('.', ',')} s`),
    n.ghost ? el('p', {}, 'Descartada: suena en el audio, pero no la tocó ningún dedo.') : n.doubt ? el('p', {}, 'No estoy seguro del dedo.') : '',
    lin('Altura', el('button', {onclick: () => altura(-1), 'aria-label': 'Medio tono abajo'}, '−'), el('button', {onclick: () => altura(1), 'aria-label': 'Medio tono arriba'}, '+')),
    lin('Mano', g([['I', 'Izquierda'], ['D', 'Derecha']], n.hand, (x, v) => x.hand = v)),
    lin('Dedo', g([1, 2, 3, 4, 5].map(v => [v, String(v)]), n.finger, (x, v) => x.finger = v)),
    el('div', {class: 'linea'}, n.doubt && !n.ghost ? el('button', {onclick: () => cambiar(() => {})}, 'Está bien') : '',
      el('button', {onclick: () => cambiar(x => x.ghost = !x.ghost)}, n.ghost ? 'Recuperar nota' : 'Borrar nota'), bDuda, bAtras));
}

/* ---------- reproducción: manda el audio, el video lo sigue con su desfase ---------- */
const reloj = {t: 0, base: 0, a: 0};
const sonando = () => E ? marcha : !audio.paused;
function ahora() {
  if (!sonando()) return reloj.t;
  const n = performance.now() / 1000; let t = reloj.a + (n - reloj.base) * vel;
  if (E) return reloj.t = Math.min(t, P.duration);
  if (Math.abs(t - audio.currentTime) > .06) { reloj.a = t = audio.currentTime; reloj.base = n; }
  return reloj.t = t;
}
function ir(t) {
  reloj.t = clamp(t, 0, P.duration - .05); if (!E) audio.currentTime = reloj.t; reloj.a = reloj.t; reloj.base = performance.now() / 1000;
  callar(); if (E) return; video.currentTime = Math.max(0, reloj.t + P.lag);
}
async function tocar() {
  detenerPrueba();
  if (reloj.t > P.duration - .15) ir(enBucle ? bucle[0] : 0);
  if (enBucle && (reloj.t < bucle[0] - .05 || reloj.t >= bucle[1])) ir(bucle[0]);
  if (E) return tocarEdicion();
  prepararSonido(); audio.playbackRate = video.playbackRate = vel; audio.preservesPitch = true; audio.muted = son !== 'reel';
  try { await audio.play(); } catch { return; }
  reloj.a = audio.currentTime; reloj.base = performance.now() / 1000; prox = 0; video.play().catch(() => {}); $('#play').textContent = 'Pausar';
}
function pausar() { detenerPrueba(); if (E) { ahora(); marcha = false; } if (!audio.paused) { ahora(); audio.pause(); } video.pause(); callar(); $('#play').textContent = 'Reproducir'; }
$('#play').onclick = () => sonando() ? pausar() : tocar();
audio.onended = pausar;
[.25, .5, .75, 1].forEach(v => $('#vel').append(el('button', {class: v === 1 ? 'on' : '', onclick: e => { ahora(); vel = v; reloj.a = reloj.t; reloj.base = performance.now() / 1000; audio.playbackRate = video.playbackRate = v; callar(); $$('#vel button').forEach(b => b.classList.toggle('on', b === e.target)); }}, String(v).replace('.', ',') + '×')));
function ponerSon(s) { son = s; audio.muted = s !== 'reel'; callar(); $$('[data-son]').forEach(b => b.classList.toggle('on', b.dataset.son === s)); }
$$('[data-son]').forEach(b => b.onclick = () => { ponerSon(b.dataset.son); if (son === 'reel' && !(manos.D && manos.I)) { manos = {D: true, I: true}; $$('[data-mano]').forEach(x => x.classList.add('on')); } });
$$('[data-mano]').forEach(b => b.onclick = () => { const m = b.dataset.mano; manos[m] = !manos[m]; b.classList.toggle('on', manos[m]); callar(); if (!E && son === 'reel' && !manos[m]) { ponerSon('midi'); decir('Para silenciar una mano paso a las notas detectadas: en el audio del reel suenan las dos juntas.'); } });
function ponerBucle(v) { enBucle = v; $('#bucle').classList.toggle('on', v); }
$('#bucle').onclick = () => { if (!enBucle && !bucle) { const c = P.chords.find(c => reloj.t >= c.start && reloj.t < c.end); bucle = c ? [c.start, Math.min(c.end, P.duration)] : [0, P.duration]; } ponerBucle(!enBucle); };

/* sonido de las notas detectadas */
let ctx, sal, onda, vivas = [], prox = 0, finPedal = new Map();
function prepararSonido() {
  if (ctx) return ctx.resume(); ctx = new AudioContext(); const c = ctx.createDynamicsCompressor(); sal = ctx.createGain(); sal.gain.value = .5; sal.connect(c); c.connect(ctx.destination);
  const im = new Float32Array([0, 1, .55, .32, .2, .13, .07, .05, .03]); onda = ctx.createPeriodicWave(new Float32Array(im.length), im);
}
function sostener() {
  finPedal = new Map(); const tr = []; let on = null;
  for (const [t, v] of P.pedal) { if (v >= 64 && on === null) on = t; if (v < 64 && on !== null) { tr.push([on, t]); on = null; } } if (on !== null) tr.push([on, P.duration]);
  for (const n of P.notes) { const p = tr.find(p => n.end >= p[0] && n.end < p[1]); finPedal.set(n.id, p ? p[1] : n.end); }
}
function nota(n, cuando, dur) {
  const f = 440 * 2 ** ((n.pitch - 69) / 12), g = ctx.createGain(), lp = ctx.createBiquadFilter(), v = (n.vel / 127) ** 1.5 * .55;
  lp.type = 'lowpass'; lp.frequency.setValueAtTime(Math.min(9000, f * (3 + n.vel / 14)), cuando); lp.frequency.exponentialRampToValueAtTime(Math.max(200, f * 1.6), cuando + 1.6);
  g.gain.setValueAtTime(0, cuando); g.gain.linearRampToValueAtTime(v, cuando + .004); g.gain.setTargetAtTime(v * .35, cuando + .004, .25); g.gain.setTargetAtTime(0, cuando + .6, 1.4); g.gain.setTargetAtTime(0, cuando + dur, .07);
  const os = [-2, 2].map(d => { const o = ctx.createOscillator(); o.setPeriodicWave(onda); o.frequency.value = f; o.detune.value = d; o.connect(lp); o.start(cuando); o.stop(cuando + dur + .6); return o; });
  lp.connect(g); g.connect(sal); const x = {g, os}; vivas.push(x); os[0].onended = () => vivas = vivas.filter(y => y !== x);
}
function callar() { if (ctx) vivas.forEach(x => { x.g.gain.cancelScheduledValues(ctx.currentTime); x.g.gain.setTargetAtTime(0, ctx.currentTime, .015); x.os.forEach(o => { try { o.stop(ctx.currentTime + .1); } catch {} }); }); vivas = []; prox = 0; }
function programar(t) {
  if (!E && son !== 'midi' || !sonando()) return; const hasta = t + .15 * vel, desde = Math.max(t - .03, prox); const tope = enBucle ? bucle[1] : 1e9;
  for (const n of P.notes) if (!n.ghost && manos[n.hand] && n.start >= desde && n.start < hasta && n.start < tope) nota(n, ctx.currentTime + Math.max(0, (n.start - t) / vel), Math.max(.08, (finPedal.get(n.id) - n.start) / vel));
  prox = hasta;
}

/* ---------- dibujo ---------- */
function lienzo(c) { const r = devicePixelRatio || 1, w = c.clientWidth, h = c.clientHeight; if (c.width !== Math.round(w * r) || c.height !== Math.round(h * r)) { c.width = Math.round(w * r); c.height = Math.round(h * r); } const g = c.getContext('2d'); g.setTransform(r, 0, 0, r, 0, 0); g.clearRect(0, 0, w, h); return [g, w, h]; }
const VENT = 3.2; let cajas = [];
const FUENTE = '"Avenir Next",Avenir,"Segoe UI",system-ui,sans-serif';
function dibCaida(t) {
  const [g, w, h] = lienzo($('#caida')); const x0 = Math.floor(r0 / 12 - 4) * 7, n = (r1 - r0) / 12 * 7, u = w / n;
  const ht = clamp(h * .26, 70, 150), yf = h - ht, pps = yf / VENT, X = p => (kx(p) - x0) * u; cajas = [];
  for (let p = r0; p < r1; p++) if (negra(p)) { g.fillStyle = '#ffffff08'; g.fillRect(X(p) - u * .29, 0, u * .58, yf); }
  g.fillStyle = '#ffffff1c'; for (let p = r0; p < r1; p += 12) g.fillRect((kx(p) - .5 - x0) * u, 0, 1, yf);
  g.font = `600 13px ${FUENTE}`;
  for (const c of P.chords) { const y = yf - (c.start - t) * pps; if (y > 0 && y < yf) { g.fillStyle = '#ffffff30'; g.fillRect(0, y, w, 1); g.fillStyle = '#a9c2b9'; g.textAlign = 'left'; g.fillText(c.name, 8, y - 6); } }
  const act = new Map();
  for (const m of P.notes) {
    const ya = yf - (m.start - t) * pps, yb = yf - (Math.max(m.end, m.start + .09) - t) * pps; const suena = m.start <= t && t < Math.max(m.end, m.start + .12);
    if (suena && !m.ghost) act.set(m.pitch, m); if (ya < 0 || yb > yf) continue;
    const an = u * (negra(m.pitch) ? .56 : .82), x = X(m.pitch) - an / 2, y = Math.max(0, yb), al = Math.max(6, Math.min(ya, yf) - y);
    g.globalAlpha = m.ghost ? .35 : manos[m.hand] ? 1 : .22; g.fillStyle = m.ghost ? '#7d8d88' : C[m.hand]; g.beginPath(); g.roundRect(x, y, an, al, 3); g.fill();
    if (m.doubt && !m.ghost) { g.strokeStyle = C.marfil; g.lineWidth = 2; g.setLineDash([4, 3]); g.stroke(); g.setLineDash([]); }
    if (m === sel) { g.globalAlpha = 1; g.strokeStyle = '#fff'; g.lineWidth = 3; g.stroke(); }
    if (m.finger && !m.ghost && ya <= yf + 1 && (al > 18 || yb > 16)) { const corta = al <= 18; g.fillStyle = corta ? C[m.hand] : C.negro; g.textAlign = 'center'; g.font = `700 ${clamp(an * .62, 11, 16)}px ${FUENTE}`; g.fillText(m.finger + (m.doubt ? '?' : ''), x + an / 2, corta ? yb - 4 : ya - 4); }
    g.globalAlpha = 1; cajas.push([x, y, an, al, m]);
  }
  for (const b of [false, true]) for (let p = r0; p < r1; p++) if (negra(p) === b) {
    const an = b ? u * .58 : u, al = b ? ht * .62 : ht, x = X(p) - an / 2, a = act.get(p); g.fillStyle = a ? C[a.hand] : b ? C.negro : C.marfil; g.beginPath(); g.roundRect(x + (b ? 0 : .5), yf, an - (b ? 0 : 1), al, [0, 0, 3, 3]); g.fill();
    if (a?.finger) { g.fillStyle = C.negro; g.textAlign = 'center'; g.font = `700 ${clamp(an * .6, 12, 20)}px ${FUENTE}`; g.fillText(a.finger, x + an / 2, yf + al - 9); }
    else if (!b && p % 12 === 0) { g.fillStyle = '#71827c'; g.textAlign = 'center'; g.font = `12px ${FUENTE}`; g.fillText('Do ' + (p / 12 - 1), x + an / 2, yf + al - 8); }
  }
  g.fillStyle = C.fieltro; g.fillRect(0, yf - 3, w, 6);
}
function dibMapa(t) {
  const [g, w, h] = lienzo($('#mapa')), D = P.duration, X = s => s / D * w; let a = 128, b = 0; for (const n of P.notes) if (!n.ghost) { a = Math.min(a, n.pitch); b = Math.max(b, n.pitch); }
  if (bucle) { g.fillStyle = enBucle ? '#d0303d66' : '#d0303d2e'; g.fillRect(X(bucle[0]), 0, X(bucle[1] - bucle[0]), h); }
  for (const n of P.notes) if (!n.ghost) { g.globalAlpha = manos[n.hand] ? 1 : .25; g.fillStyle = C[n.hand]; g.fillRect(X(n.start), h - 8 - (n.pitch - a) / Math.max(1, b - a) * (h - 14), Math.max(2, X(n.end - n.start)), 3); }
  g.globalAlpha = 1; g.fillStyle = C.fieltro; g.fillRect(X(t) - 1.5, 0, 3, h);
}
function dibDedos(t) {
  const [g, w] = lienzo($('#dedos')); if (!$('#verdedos').checked) return; const s = w / P.width, i = Math.round((t + P.lag) * P.fps); if (i < 0) return; const m = P.tracks[Math.min(i, P.frames - 1)], r = clamp(w * .03, 9, 17);
  for (const n of P.notes) if (!n.ghost && n.finger && n.start <= t && t < Math.max(n.end, n.start + .15) && m[n.hand] && manos[n.hand]) {
    const [x, y] = m[n.hand][n.finger - 1].map(v => v * s); g.fillStyle = C[n.hand]; g.beginPath(); g.arc(x, y, r, 0, 7); g.fill(); g.fillStyle = C.negro; g.textAlign = 'center'; g.font = `700 ${r * 1.25}px ${FUENTE}`; g.fillText(n.finger, x, y + r * .45);
    g.font = `700 ${r * 1.15}px ${FUENTE}`; g.lineWidth = 4; g.strokeStyle = C.negro; g.strokeText(nombre(n.pitch), x, y - r - 5); g.fillStyle = '#fff'; g.fillText(nombre(n.pitch), x, y - r - 5);
  }
}
let actual = -2;
function cuadro() {
  requestAnimationFrame(cuadro); if (!P || $('#taller').hidden) return; let t = ahora();
  if (enBucle && sonando() && t >= bucle[1] - .01) { ir(bucle[0]); t = reloj.t; }
  if (E && marcha) { if (t >= P.duration) pausar(); else programar(t); }
  if (!E && !audio.paused) { programar(t); const o = t + P.lag; if (o >= 0 && video.readyState > 1 && !video.seeking && o < P.duration - .1) { const d = o - video.currentTime; if (Math.abs(d) > .25) video.currentTime = o; else { const r = Math.abs(d) < .02 ? vel : vel * clamp(1 + d * 2, .6, 1.4); if (Math.abs(video.playbackRate - r) > .01) video.playbackRate = r; } } }
  dibCaida(t); dibMapa(t); if (!E) dibDedos(t); $('#reloj').textContent = `${seg(t)} / ${seg(P.duration)}`;
  const k = P.chords.findIndex(c => t >= c.start - .02 && t < c.end); const nm = P.chords[k]?.name || ''; if ($('#acorde').textContent !== nm) $('#acorde').textContent = nm;
  if (E) return marcarSonando(k);
  $$('#acordes button').forEach((b, i) => { if (b.classList.contains('on') !== (i === k)) b.classList.toggle('on', i === k); });
}
$('#caida').onclick = e => { if (E) return; const hit = cajas.filter(([x, y, a, l]) => e.offsetX >= x - 3 && e.offsetX <= x + a + 3 && e.offsetY >= y - 3 && e.offsetY <= y + l + 3).pop(); if (hit) elegir(hit[4]); else { sel = null; panel(); } };
$('#caida').addEventListener('wheel', e => { e.preventDefault(); pausar(); ir(reloj.t - e.deltaY / 260); }, {passive: false});
{ let ini = null; const m = $('#mapa'), T = e => clamp(e.offsetX / m.clientWidth, 0, 1) * P.duration;
  m.onpointerdown = e => { m.setPointerCapture(e.pointerId); ini = {t: T(e), x: e.offsetX, m: false}; };
  m.onpointermove = e => { if (!ini) return; if (Math.abs(e.offsetX - ini.x) > 6) ini.m = true; if (ini.m) { const a = T(e); bucle = [Math.min(a, ini.t), Math.max(a, ini.t)]; } };
  m.onpointerup = e => { if (!ini) return; if (ini.m && bucle[1] - bucle[0] > .2) { ponerBucle(true); ir(bucle[0]); } else { if (!ini.m && enBucle && (ini.t < bucle[0] || ini.t > bucle[1])) ponerBucle(false); ir(ini.t); } ini = null; }; }
addEventListener('keydown', e => {
  if (!P || $('dialog[open]') || /INPUT|SELECT|TEXTAREA/.test(e.target.tagName) && e.target.type !== 'checkbox') return;
  if (E && teclaEdicion(e)) return;
  const k = e.key; if ((e.metaKey || e.ctrlKey) && k.toLowerCase() === 'z') { e.preventDefault(); return deshacer(); } if (e.metaKey || e.ctrlKey || e.altKey) return;
  if (k === ' ') { e.preventDefault(); if (document.activeElement?.tagName === 'BUTTON') document.activeElement.blur(); sonando() ? pausar() : tocar(); }
  else if (k === 'ArrowLeft') ir(reloj.t - (e.shiftKey ? 1 : .1)); else if (k === 'ArrowRight') ir(reloj.t + (e.shiftKey ? 1 : .1));
  else if (k === 'r' || k === 'R') $('#bucle').click(); else if (k === 'Escape') { sel = null; panel(); }
  else if (sel) { if (k === 'ArrowUp') { e.preventDefault(); altura(1); } else if (k === 'ArrowDown') { e.preventDefault(); altura(-1); } else if (k >= '1' && k <= '5') cambiar(n => n.finger = +k); else if (k === 'Backspace' || k === 'Delete') cambiar(n => n.ghost = !n.ghost); }
});
addEventListener('beforeunload', e => { if (tG) { guardarYa(); e.preventDefault(); } });

/* ---------- ajuste manual del teclado ---------- */
let pts, arr = null; const NEG = [1, 3, 6, 8, 10];
function abrirAjuste() {
  pausar(); const m = $('#momento'); m.max = P.duration - .05; m.value = clamp(reloj.t + P.lag, 0, P.duration); video.currentTime = +m.value;
  $('#ka').replaceChildren(...NEG.map(c => el('option', {value: 48 + c}, `${SOST[c]} (${BEMOL[c]})`))); derechas(); pts = [[.25, .35], [.25, .5], [.75, .5], [.75, .35]]; desdeDetectado(); $('#dlg').showModal(); pintar();
}
function desdeDetectado() {
  if (!P.homographies) return; const h = P.homographies[clamp(Math.round(+$('#momento').value * P.fps), 0, P.frames - 1)];
  const f = (x, y) => { const w = h[2][0] * x + h[2][1] * y + h[2][2]; return w > .05 ? [(h[0][0] * x + h[0][1] * y + h[0][2]) / w / P.width, (h[1][0] * x + h[1][1] * y + h[1][2]) / w / P.height] : [9, 9]; };
  const ok = q => q[0] > .03 && q[0] < .97 && q[1] > .03 && q[1] < .97, vis = []; for (let p = 21; p < 109; p++) if (negra(p) && ok(f(kx(p), 0)) && ok(f(kx(p), 1))) vis.push(p);
  if (vis.length < 3) return; const a = vis[0], b = vis[Math.min(vis.length - 1, 19)]; $('#ka').value = 48 + a % 12; derechas(); $('#kb').value = 48 + a % 12 + b - a; pts = [f(kx(a), 0), f(kx(a), 1), f(kx(b), 1), f(kx(b), 0)];
}
function derechas() { const a = +$('#ka').value, prev = $('#kb').selectedIndex; const o = []; for (let p = a + 1, i = 1; p < a + 49; p++) if (negra(p)) o.push(el('option', {value: p}, `${SOST[p % 12]}, ${i++} ${i === 2 ? 'negra' : 'negras'} más a la derecha`)); $('#kb').replaceChildren(...o); $('#kb').selectedIndex = prev < 0 ? 4 : prev; }
function homografia(a, b) { // a->b con cuatro puntos
  const M = []; a.forEach(([x, y], i) => { const [u, v] = b[i]; M.push([x, y, 1, 0, 0, 0, -u * x, -u * y, u], [0, 0, 0, x, y, 1, -v * x, -v * y, v]); });
  for (let c = 0; c < 8; c++) { let p = c; for (let r = c; r < 8; r++) if (Math.abs(M[r][c]) > Math.abs(M[p][c])) p = r; if (Math.abs(M[p][c]) < 1e-9) return null; [M[c], M[p]] = [M[p], M[c]]; for (let r = 0; r < 8; r++) if (r !== c) { const f = M[r][c] / M[c][c]; for (let k = c; k < 9; k++) M[r][k] -= f * M[c][k]; } }
  const h = M.map((r, i) => r[8] / r[i]); return (x, y) => { const w = h[6] * x + h[7] * y + 1; return w > .05 ? [(h[0] * x + h[1] * y + h[2]) / w, (h[3] * x + h[4] * y + h[5]) / w] : null; };
}
function pintar() {
  if (!$('#dlg').open) return; const c = $('#lienzo'), W = video.videoWidth || 720, H = video.videoHeight || 1280; if (c.width !== W) c.width = W; if (c.height !== H) c.height = H; const g = c.getContext('2d'); g.drawImage(video, 0, 0, W, H);
  const a = +$('#ka').value, b = +$('#kb').value, q = pts.map(([x, y]) => [x * W, y * H]), f = homografia([[kx(a), 0], [kx(a), 1], [kx(b), 1], [kx(b), 0]], q);
  g.textAlign = 'center'; g.font = `700 ${W * .026}px ${FUENTE}`; g.lineWidth = 4;
  if (f) for (let p = 12; p < 120; p++) { const z = f(kx(p), negra(p) ? .55 : 1.25); if (!z || z[0] < 0 || z[0] > W || z[1] < 0 || z[1] > H) continue; if (negra(p)) { g.fillStyle = C.D; g.beginPath(); g.arc(...z, W * .007, 0, 7); g.fill(); } else { g.strokeStyle = '#fff'; g.strokeText(BEMOL[p % 12], ...z); g.fillStyle = '#b01525'; g.fillText(BEMOL[p % 12], ...z); } }
  g.strokeStyle = C.fieltro; g.lineWidth = 3; g.beginPath(); g.moveTo(...q[0]); g.lineTo(...q[1]); g.moveTo(...q[3]); g.lineTo(...q[2]); g.stroke();
  q.forEach(z => { g.beginPath(); g.arc(...z, W * .02, 0, 7); g.fillStyle = '#d0303d55'; g.fill(); g.strokeStyle = '#fff'; g.stroke(); });
}
{ const c = $('#lienzo'), pos = e => [clamp(e.offsetX / c.clientWidth, 0, 1), clamp(e.offsetY / c.clientHeight, 0, 1)];
  c.onpointerdown = e => { const p = pos(e); let d = 1e9; pts.forEach((q, i) => { const k = Math.hypot(q[0] - p[0], (q[1] - p[1]) * c.height / c.width); if (k < d) { d = k; arr = i; } }); if (d > .09) arr = null; else c.setPointerCapture(e.pointerId); };
  c.onpointermove = e => { if (arr !== null) { pts[arr] = pos(e); pintar(); } }; c.onpointerup = () => arr = null; }
$('#momento').oninput = e => video.currentTime = +e.target.value; video.addEventListener('seeked', pintar);
$('#ka').onchange = () => { derechas(); pintar(); }; $('#kb').onchange = pintar; $('#calibrar').onclick = abrirAjuste; $('#dlgno').onclick = () => $('#dlg').close();
$('#dlg').onclose = () => { if (P) ir(reloj.t); };
$('#dlgsi').onclick = async () => {
  if (undo.length && !confirm('Volver a analizar reemplaza tus correcciones en este reel. ¿Seguir?')) return; const a = +$('#ka').value, b = +$('#kb').value, e = ['fondo', 'punta', 'punta', 'fondo'];
  try { clearTimeout(tG); tG = null; await api(`proyectos/${info.id}/teclado`, {method: 'POST', json: {time: +$('#momento').value, points: pts.map(([x, y], i) => ({pitch: i < 2 ? a : b, end: e[i], x, y}))}}); $('#dlg').close(); irBiblioteca(); } catch (x) { decir(x.message, 7000); }
};

addEventListener('DOMContentLoaded', () => { requestAnimationFrame(cuadro); ruta(); }); // espera a editar.js
