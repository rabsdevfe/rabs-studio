"""Servidor local de ReelPiano. Solo escucha en esta computadora."""
import json
import queue
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import traceback
import uuid
from pathlib import Path
from urllib.parse import quote

from fastapi import FastAPI, File, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, model_validator

from . import chords, edicion, engine, patrones

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / 'proyectos'
TRASH = DATA / '_papelera'
EDITS = ROOT / 'ediciones'
EDITS_TRASH = EDITS / '_papelera'
PATRONES = ROOT / 'patrones'
PORT = 8377
LINK = re.compile(r'^https?://(?:www\.)?instagram\.com/(?:[\w.]+/)?(?:p|reel|reels|tv)/([\w-]+)/?(?:\?.*)?$')
DATA.mkdir(exist_ok=True)
EDITS.mkdir(exist_ok=True)

app = FastAPI()
jobs: 'queue.Queue' = queue.Queue()
state = {}  # id -> {estado, paso, avance, error}
lock = threading.Lock()


@app.middleware('http')
async def solo_local(req: Request, call_next):
    """Ninguna otra página abierta en el navegador puede usar la app."""
    ok = {f'localhost:{PORT}', f'127.0.0.1:{PORT}'}
    origin = req.headers.get('origin')
    if req.headers.get('host') not in ok or (origin and origin.split('://')[-1] not in ok):
        return JSONResponse({'detail': 'Pedido no permitido'}, 403)
    r = await call_next(req)
    ruta = req.url.path
    if not ruta.startswith('/api/proyectos/') or ruta.count('/') == 3 or ruta.endswith('/patrones'):
        r.headers['Cache-Control'] = 'no-store'
    return r


def folder(pid):
    if not re.fullmatch(r'[\w-]{4,40}', pid) or not (DATA / pid / 'info.json').exists():
        raise HTTPException(404, 'Ese reel no está en la biblioteca')
    return DATA / pid


def read(p):
    return json.loads(p.read_text())


def write(p, d):
    t = p.with_suffix('.tmp')
    t.write_text(json.dumps(d))
    t.replace(p)


def create(title, link=None):
    pid = time.strftime('%Y%m%d-%H%M%S-') + uuid.uuid4().hex[:4]
    (DATA / pid).mkdir()
    write(DATA / pid / 'info.json', dict(id=pid, title=title, link=link, created=time.time()))
    return pid


def enqueue(pid, **kw):
    state[pid] = dict(status='espera', step='En espera', progress=0., error=None)
    jobs.put((pid, kw))


class Fail(Exception):
    pass


def download(link, out):
    exe = shutil.which('yt-dlp')
    cmd = [exe] if exe else [sys.executable, '-m', 'yt_dlp']
    r = subprocess.run(cmd + ['--no-playlist', '-S', 'ext:mp4', '--merge-output-format', 'mp4', '--write-info-json',
                              '--max-filesize', '300M', '-o', str(out / 'original.%(ext)s'), '--', link],
                       capture_output=True, text=True, timeout=300)
    vids = [p for p in out.glob('original.*') if p.suffix in ('.mp4', '.mov', '.webm', '.mkv')]
    if r.returncode or not vids:
        err = next((l for l in r.stderr.splitlines() if 'ERROR' in l), 'sin detalle')
        if re.search('login|rate-limit|cookies', err, re.I):
            raise Fail('Instagram pidió iniciar sesión para este reel. Descargalo desde Instagram y arrastrá el archivo acá.')
        raise Fail('No se pudo descargar el reel. Probá de nuevo o arrastrá el archivo. Detalle: ' + err.replace('ERROR: ', '').split('; please report')[0][:160])
    info = {}
    for p in out.glob('original*.info.json'):
        d = json.loads(p.read_text())
        info = dict(author=d.get('channel') or d.get('uploader') or '', caption=(d.get('description') or '')[:300])
        p.unlink()
    return vids[0], info


def prepare(src, out):
    """Versión liviana para la pantalla: salta rápido a cualquier punto y la abre cualquier navegador."""
    run = lambda *a: subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', str(src), *a], check=True, capture_output=True)
    run('-an', '-vf', "fps=30,scale='if(gt(iw,ih),-2,720)':'if(gt(iw,ih),720,-2)'", '-c:v', 'libx264', '-crf', '21',
        '-preset', 'veryfast', '-g', '10', '-pix_fmt', 'yuv420p', '-movflags', '+faststart', str(out / 'video.mp4'))
    run('-vn', '-c:a', 'aac', '-b:a', '192k', '-movflags', '+faststart', str(out / 'audio.m4a'))
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-ss', '1', '-i', str(out / 'video.mp4'), '-frames:v', '1',
                    '-vf', 'scale=240:-2', str(out / 'mini.jpg')], capture_output=True)


def work():
    while True:
        pid, kw = jobs.get()
        out = DATA / pid
        s = state[pid]
        def show(label, x):
            s.update(status='trabajando', step=label, progress=round(x, 3))
        try:
            info = read(out / 'info.json')
            src = next((p for p in out.glob('original.*') if p.suffix != '.json'), None)
            if src is None:
                show('Descargando el reel', .01)
                src, extra = download(info['link'], out)
                if extra.get('author'):
                    info['title'] = extra['author']
                info.update(extra)
                write(out / 'info.json', info)
            if not (out / 'audio.m4a').exists():
                show('Preparando el video', .03)
                try:
                    prepare(src, out)
                except subprocess.CalledProcessError:
                    raise Fail('No se pudo leer el video o no tiene sonido.')
            P = engine.analyze(src, out, progress=lambda l, x: show(l, .05 + .95 * x), **kw)
            write(out / 'inicial.json', dict(notes=P['notes']))
            s.update(status='listo', step='Listo', progress=1.)
        except Exception as e:
            traceback.print_exc()
            msg = str(e) if isinstance(e, (Fail, RuntimeError)) else 'El análisis falló. Detalle: ' + str(e)[:200]
            s.update(status='error', error=msg)
            info = read(out / 'info.json')
            write(out / 'info.json', dict(info, error=msg))
        else:
            info = read(out / 'info.json')
            info.pop('error', None)
            write(out / 'info.json', info)


def summary(out):
    info = read(out / 'info.json')
    st = state.get(info['id'])
    if not st:
        done = (out / 'proyecto.json').exists()
        st = dict(status='listo' if done else 'error', step='', progress=1., error=None if done else info.get('error') or 'El análisis quedó a medias.')
    d = dict(info, **st)
    if st['status'] == 'listo':
        P = read(out / 'proyecto.json')
        d.update(chords=[c['name'] for c in P['chords']], duration=P['duration'], key=P['key']['name'])
    return d


class Link(BaseModel):
    url: str


@app.get('/api/proyectos')
def lista():
    ds = [summary(p.parent) for p in DATA.glob('*/info.json') if p.parent != TRASH]
    return sorted(ds, key=lambda d: -d['created'])


@app.post('/api/links')
def por_link(b: Link):
    m = LINK.match(b.url.strip())
    if not m:
        raise HTTPException(400, 'Ese link no es de un reel de Instagram. Tiene que ser como instagram.com/reel/…')
    link = f'https://www.instagram.com/reel/{m[1]}/'
    for p in DATA.glob('*/info.json'):
        i = read(p)
        if i.get('link') == link and (p.parent / 'proyecto.json').exists():
            return dict(id=i['id'], existing=True)
    pid = create('Reel ' + m[1], link)
    enqueue(pid)
    return dict(id=pid)


@app.post('/api/archivos')
def por_archivo(file: UploadFile = File(...)):
    ext = Path(file.filename or '').suffix.lower()
    if ext not in ('.mp4', '.mov', '.webm', '.mkv', '.m4v'):
        raise HTTPException(400, 'Ese archivo no es un video. Sirven .mp4, .mov, .webm y .mkv')
    pid = create(Path(file.filename).stem[:80])
    with open(DATA / pid / ('original' + ('.mp4' if ext == '.m4v' else ext)), 'wb') as f:
        shutil.copyfileobj(file.file, f)
    enqueue(pid)
    return dict(id=pid)


@app.get('/api/proyectos/{pid}')
def ver(pid: str):
    out = folder(pid)
    d = summary(out)
    if d['status'] == 'listo':
        d['project'] = read(out / 'proyecto.json')
    return d


class Note(BaseModel):
    id: int
    start: float = Field(ge=0)
    end: float
    pitch: int = Field(ge=21, le=108)
    vel: int = Field(ge=1, le=127)
    hand: str = Field(pattern='^[DI]$')
    finger: int | None = Field(None, ge=1, le=5)
    conf: float = 0
    doubt: bool = False
    ghost: bool = False


class Edit(BaseModel):
    notes: list[Note]


def save(out, notes):
    with lock:
        P = read(out / 'proyecto.json')
        P['notes'] = notes
        chords.describe(P)
        write(out / 'proyecto.json', P)
        engine.write_midi(P, out / 'reel.mid')
    return dict(chords=P['chords'], key=P['key'], notes=P['notes'])


@app.put('/api/proyectos/{pid}/notas')
def corregir(pid: str, b: Edit):
    return save(folder(pid), [n.model_dump() for n in b.notes])


@app.post('/api/proyectos/{pid}/restaurar')
def restaurar(pid: str):
    out = folder(pid)
    return save(out, read(out / 'inicial.json')['notes'])


class Title(BaseModel):
    title: str = Field(min_length=1, max_length=80)


@app.put('/api/proyectos/{pid}/titulo')
def renombrar(pid: str, b: Title):
    out = folder(pid)
    write(out / 'info.json', dict(read(out / 'info.json'), title=b.title))
    return {}


class Point(BaseModel):
    pitch: int
    end: str = Field(pattern='^(punta|fondo)$')
    x: float  # de 0 a 1
    y: float


class Calib(BaseModel):
    time: float
    points: list[Point] = Field(min_length=4)


@app.post('/api/proyectos/{pid}/teclado')
def teclado(pid: str, b: Calib):
    out = folder(pid)
    P = read(out / 'proyecto.json')
    f = max(0, min(P['frames'] - 1, round(b.time * P['fps'])))
    enqueue(pid, points=[(p.pitch, p.end, p.x * P['width'], p.y * P['height']) for p in b.points], point_frame=f)
    return {}


@app.post('/api/proyectos/{pid}/reintentar')
def reintentar(pid: str):
    folder(pid)
    enqueue(pid)
    return {}


@app.delete('/api/proyectos/{pid}')
def quitar(pid: str):
    out = folder(pid)
    if state.get(pid, {}).get('status') in ('espera', 'trabajando'):
        raise HTTPException(409, 'Esperá a que termine el análisis para quitarlo')
    TRASH.mkdir(exist_ok=True)
    shutil.move(str(out), str(TRASH / pid))
    state.pop(pid, None)
    return {}


def midi_response(data, title):
    nm = re.sub(r'[^\w -]', '', title).strip() or 'reel'
    return Response(data, media_type='audio/midi',
                    headers={'Content-Disposition': f"attachment; filename*=UTF-8''{quote(nm)}.mid"})


@app.get('/api/proyectos/{pid}/midi')
def midi(pid: str, octava: int = 0):
    out = folder(pid)
    P = read(out / 'proyecto.json')
    tmp = out / 'descarga.mid'
    engine.write_midi(P, tmp, max(-3, min(3, octava)))
    return midi_response(tmp.read_bytes(), read(out / 'info.json')['title'])


def analizado(pid):
    out = folder(pid)
    if summary(out)['status'] != 'listo':
        raise HTTPException(409, 'Esperá a que termine el análisis de este reel')
    return out


def confirmado(out):
    p = out / 'tempo.json'
    return read(p) if p.exists() else None


def detectar(out, paso=None):
    """Patrones del reel con el tempo confirmado, si lo hay y no se pide otro pulso."""
    P, T = read(out / 'proyecto.json'), confirmado(out)
    detectar = lambda paso, k: patrones.detectar(P['notes'], P['chords'], k=k, paso=paso)
    if T and paso is not None:
        guardado = T.get('step') or detectar(None, None)['step']
        if abs(paso - guardado) > 1e-6:
            T = None
    D = detectar(T.get('step') if T else paso, T['k'] if T else None)
    tempo = dict(bpm=T['bpm'] if T else D['bpm'], k=D['k'], step=D['step'], confirmed=bool(T))
    return dict(tempo=tempo, pulses=D['pulses'], patterns=D['patterns'], skipped=D['skipped'])


def bpm_del_reel(pid):
    """BPM confirmado del reel o, si falta, el propuesto. None si el reel ya no está."""
    out = DATA / pid
    if not (out / 'proyecto.json').exists():
        return None
    T = confirmado(out)
    return T['bpm'] if T else detectar(out)['tempo']['bpm'] or 90


@app.get('/api/proyectos/{pid}/patrones')
def ver_patrones(pid: str, paso: float | None = Query(None, ge=.1, le=1)):
    return detectar(analizado(pid), paso)


class Tempo(BaseModel):
    bpm: float = Field(ge=edicion.BPM[0], le=edicion.BPM[1])
    k: int = Field(ge=1, le=4)
    step: float | None = Field(None, ge=.1, le=1)


@app.put('/api/proyectos/{pid}/tempo')
def confirmar_tempo(pid: str, b: Tempo):
    out = analizado(pid)
    with lock:
        write(out / 'tempo.json', b.model_dump(exclude_none=True))
    return {}


def pattern_file(mid):
    if not re.fullmatch(r'[\w-]{4,40}', mid) or not (PATRONES / f'{mid}.json').is_file():
        raise HTTPException(404, 'Ese patrón no está en la biblioteca')
    return PATRONES / f'{mid}.json'


@app.get('/api/patrones')
def biblioteca_patrones():
    ds = [read(p) for p in PATRONES.glob('*.json')]
    for d in ds:  # para escucharlo al tempo de su reel; no se guarda
        T = confirmado(DATA / d['source']['pid'])
        d['bpm'] = T['bpm'] if T else 90
    return sorted(ds, key=lambda d: -d['created'])


class NewPattern(BaseModel):
    pid: str
    chord: int  # posición del primer acorde del patrón, como la da la detección
    name: str = Field(min_length=1, max_length=80)


@app.post('/api/patrones')
def guardar_patron(b: NewPattern):
    out = analizado(b.pid)
    if not confirmado(out):
        raise HTTPException(409, 'Confirmá el tempo del reel antes de guardar un patrón')
    p = next((p for p in detectar(out)['patterns'] if p['chord']['index'] == b.chord), None)
    if not p:
        raise HTTPException(404, 'Ese patrón ya no está en el reel')
    mid = time.strftime('%Y%m%d-%H%M%S-') + uuid.uuid4().hex[:4]
    d = dict(version=1, id=mid, name=b.name, created=time.time(),
             source=dict(pid=b.pid, title=read(out / 'info.json')['title'], chord=p['chord']['name']),
             **{k: p[k] for k in ('voices', 'beats', 'hits', 'example')})
    with lock:
        PATRONES.mkdir(exist_ok=True)
        write(PATRONES / f'{mid}.json', d)
    return d


class Name(BaseModel):
    name: str = Field(min_length=1, max_length=80)


@app.put('/api/patrones/{mid}')
def renombrar_patron(mid: str, b: Name):
    with lock:
        p = pattern_file(mid)
        write(p, dict(read(p), name=b.name))
    return {}


@app.delete('/api/patrones/{mid}')
def quitar_patron(mid: str):
    with lock:
        p = pattern_file(mid)
        trash = PATRONES / '_papelera'
        trash.mkdir(exist_ok=True)
        shutil.move(str(p), str(trash / p.name))
    return {}


@app.get('/api/proyectos/{pid}/{f}')
def archivo(pid: str, f: str):
    if f not in ('video.mp4', 'audio.m4a', 'mini.jpg') or not (folder(pid) / f).exists():
        raise HTTPException(404)
    return FileResponse(DATA / pid / f)


def edit_file(eid):
    if not re.fullmatch(r'[\w-]{4,40}', eid) or not (EDITS / f'{eid}.json').is_file():
        raise HTTPException(404, 'Esa copia no está en la biblioteca')
    return EDITS / f'{eid}.json'


def completar(E):
    """Las copias de antes no tienen tempo: usan el del reel o, si ya no está, el que se estima de sus bloques."""
    bpm = E.get('source_bpm') or bpm_del_reel(E['source']['pid']) or patrones.estimar(E)
    return edicion.completar(E, bpm)


def edit_view(E):
    E = completar(E)
    return dict(E, project=edicion.armar(E))


def copy_title(pid, title):
    """"<reel>, copia N" con el primer N libre entre las copias de ese reel."""
    used = {E['title'] for E in map(read, EDITS.glob('*.json')) if E['source']['pid'] == pid}
    n = 1
    while True:
        end = f', copia {n}'
        t = title[:80 - len(end)] + end
        if t not in used:
            return t
        n += 1


@app.post('/api/proyectos/{pid}/copias')
def copiar(pid: str):
    out = folder(pid)
    if summary(out)['status'] != 'listo':
        raise HTTPException(409, 'Esperá a que termine el análisis para editar este reel')
    with lock:
        title = read(out / 'info.json')['title']
        try:
            E = edicion.crear(read(out / 'proyecto.json'))
        except ValueError as e:
            raise HTTPException(400, str(e))
        eid = time.strftime('%Y%m%d-%H%M%S-') + uuid.uuid4().hex[:4]
        E = edicion.completar(E, bpm_del_reel(pid))
        write(EDITS / f'{eid}.json', dict(E, id=eid, title=copy_title(pid, title), created=time.time(),
                                          source=dict(pid=pid, title=title)))
    return dict(id=eid)


@app.get('/api/ediciones')
def ediciones():
    ds = []
    for p in EDITS.glob('*.json'):
        E = read(p)
        A = edicion.armar(E)
        ds.append(dict(id=E['id'], title=E['title'], created=E['created'], source=E['source'], key=E['key']['name'],
                       chords=[c['name'] for c in A['chords']], duration=A['duration']))
    return sorted(ds, key=lambda d: -d['created'])


@app.get('/api/ediciones/{eid}')
def ver_edicion(eid: str):
    return edit_view(read(edit_file(eid)))


class Hit(BaseModel):
    voice: int = Field(ge=0)
    at: float = Field(ge=0, allow_inf_nan=False)
    dur: float = Field(gt=0, le=512)
    hand: str = Field(pattern='^[DI]$')


class Pattern(BaseModel):
    """Un patrón completo: la copia guarda el suyo, así no depende de la biblioteca."""
    version: int = 1
    id: str = Field('', max_length=40)
    name: str = Field(min_length=1, max_length=80)
    created: float = Field(0, allow_inf_nan=False)
    source: dict = {}
    voices: int = Field(ge=1, le=24)
    beats: float = Field(ge=.08, le=512)
    hits: list[Hit] = Field(min_length=1, max_length=512)
    example: list[int] = Field(max_length=24)

    @model_validator(mode='after')
    def dentro(self):
        if any(h.voice >= self.voices or h.at >= self.beats for h in self.hits):
            raise ValueError('El patrón tiene golpes fuera de sus voces o de su largo')
        return self


class Changes(BaseModel):
    order: list[str]
    applied: list[Pattern | None] = Field(max_length=edicion.MAXIMO)
    bpm: float = Field(ge=edicion.BPM[0], le=edicion.BPM[1])
    pedal: bool


@app.put('/api/ediciones/{eid}')
def cambiar_edicion(eid: str, b: Changes):
    with lock:
        p = edit_file(eid)
        applied = [x.model_dump() if x else None for x in b.applied]
        try:
            E = edicion.ordenar(completar(read(p)), b.order, applied, b.bpm, b.pedal)
        except ValueError as e:
            raise HTTPException(400, str(e))
        write(p, E)
    return edit_view(E)


class Trial(BaseModel):
    index: int = Field(ge=0)
    pattern: Pattern
    bpm: float = Field(ge=edicion.BPM[0], le=edicion.BPM[1])


@app.post('/api/ediciones/{eid}/prueba')
def probar_patron(eid: str, b: Trial):
    """Cómo sonaría un acorde de la copia con un patrón. No guarda nada."""
    E = completar(read(edit_file(eid)))
    if b.index >= len(E['order']):
        raise HTTPException(400, 'Ese acorde no está en la copia')
    return edicion.armar(dict(E, order=[E['order'][b.index]], applied=[b.pattern.model_dump()], bpm=b.bpm))


@app.put('/api/ediciones/{eid}/titulo')
def renombrar_edicion(eid: str, b: Title):
    with lock:
        p = edit_file(eid)
        write(p, dict(read(p), title=b.title))
    return {}


@app.get('/api/ediciones/{eid}/midi')
def midi_edicion(eid: str, octava: int = 0):
    E = completar(read(edit_file(eid)))
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d) / 'edicion.mid'
        engine.write_midi(edicion.armar(E), tmp, max(-3, min(3, octava)), E['bpm'])
        return midi_response(tmp.read_bytes(), E['title'])


@app.delete('/api/ediciones/{eid}')
def quitar_edicion(eid: str):
    with lock:
        p = edit_file(eid)
        EDITS_TRASH.mkdir(exist_ok=True)
        shutil.move(str(p), str(EDITS_TRASH / p.name))
    return {}


app.mount('/', StaticFiles(directory=ROOT / 'web', html=True))
threading.Thread(target=work, daemon=True).start()


def main():
    import uvicorn
    uvicorn.run(app, host='127.0.0.1', port=PORT, log_level='warning')


if __name__ == '__main__':
    main()
