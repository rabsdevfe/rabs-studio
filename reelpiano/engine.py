"""python -m reelpiano.engine video.mp4 carpeta_de_salida"""
import json
import pickle
import sys
import time
from pathlib import Path
import numpy as np
from . import chords, fuse, hands as hands_, keyboard, media, notes as notes_

STEPS = [('Leyendo el video', .05), ('Escuchando las notas', .30), ('Buscando las manos', .25),
         ('Ubicando el teclado', .30), ('Cruzando sonido e imagen', .10)]


class KeyboardNotFound(Exception):
    pass


def analyze(video, out, points=None, point_frame=0, progress=lambda label, x: None):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    tmp = out / 'cuadros.tmp'
    try:
        return _analyze(video, out, tmp, points, point_frame, progress)
    finally:
        tmp.unlink(missing_ok=True)


def _analyze(video, out, tmp, points, point_frame, progress):
    base = np.cumsum([0] + [w for _, w in STEPS])
    def step(k):
        progress(STEPS[k][0], float(base[k]))
        return lambda x: progress(STEPS[k][0], float(base[k] + STEPS[k][1] * min(1, x)))

    step(0)
    F = media.frames(video, tmp)
    media.audio(video, out / 'audio.wav')
    step(1)
    # escuchar y buscar manos es lo lento: se guarda para poder reubicar el teclado rápido
    cache = out / 'cache.pkl'
    if points and cache.exists():
        N, pedal, HD = pickle.loads(cache.read_bytes())
    else:
        N, pedal = notes_.transcribe(out / 'audio.wav', out / 'crudo.mid')
        HD = hands_.detect(F, step(2))
        cache.write_bytes(pickle.dumps((N, pedal, HD)))
    lists = [[p for p in f.values()] for f in HD]
    p = step(3)
    F = keyboard.balance(F, lists)
    warn = []
    if points:
        Hs = keyboard.follow(F, lists, point_frame, keyboard.from_points(points))
        kb = dict(mode='manual', score=None, ref=point_frame)
    else:
        r = keyboard.locate(F, lists, p)
        ok = r is not None and r[0] > .45
        kb = dict(mode='auto' if ok else 'falta', score=r and round(r[0], 3), ref=r and r[2])
        Hs = r[1] if ok else None
    step(4)
    lag = 0.
    if Hs is not None:
        X = fuse.finger_x(HD, Hs)
        k = fuse.octave_shift(N, X, -.1)
        # Hs lleva teclado->imagen: correr k octavas el origen
        T = np.float64([[1, 0, 7 * k], [0, 1, 0], [0, 0, 1]])
        Hs = [H @ T for H in Hs]
        X = X - 7 * k
        lag, conf = fuse.measure_lag(F, HD, Hs, N)
        kb['lag_conf'] = round(conf, 2)
        if conf < .3:
            warn.append('El desfase entre imagen y sonido es poco seguro')
        fuse.assign(N, X, lag)
    else:
        warn.append('No pude ubicar el teclado: marcá algunas teclas a mano')
        for n in N:
            n.update(hand='D' if n['pitch'] >= 60 else 'I', finger=None, conf=0., doubt=True, ghost=False)
    h, w = F[0].shape[:2]
    P = dict(version=1, fps=fuse.FPS, width=w, height=h, frames=len(F), duration=round(len(F) / fuse.FPS, 3),
             lag=round(lag, 3), keyboard=kb, warnings=warn, notes=N, pedal=pedal,
             tracks=[{s: np.round(p[list(fuse.TIPS)], 1).tolist() for s, p in f.items()} for f in HD],
             homographies=None if Hs is None else [np.round(H / H[2, 2], 6).tolist() for H in Hs])
    chords.describe(P)
    (out / 'proyecto.json').write_text(json.dumps(P))
    write_midi(P, out / 'reel.mid')
    progress('Listo', 1.)
    return P


def write_midi(P, path, octave=0, bpm=None):
    import pretty_midi as pm
    m = pm.PrettyMIDI(initial_tempo=bpm) if bpm else pm.PrettyMIDI()
    for side, nm in (('D', 'Mano derecha'), ('I', 'Mano izquierda')):
        ns = [n for n in P['notes'] if n['hand'] == side and not n.get('ghost')]
        if not ns:
            continue
        t = pm.Instrument(0, name=nm)
        t.notes = [pm.Note(n['vel'], int(np.clip(n['pitch'] + 12 * octave, 0, 127)), n['start'], n['end']) for n in ns]
        t.control_changes = [pm.ControlChange(64, v, s) for s, v in P['pedal']]
        m.instruments.append(t)
    m.write(str(path))


if __name__ == '__main__':
    t = time.time()
    last = [None]
    def show(label, x):
        if label != last[0]:
            print(f'{time.time()-t:6.1f}s  {label}', flush=True)
            last[0] = label
    P = analyze(sys.argv[1], sys.argv[2], progress=show)
    print('teclado', P['keyboard'], '| desfase', P['lag'], '|', P['warnings'])
    print('tonalidad', P['key']['name'], '| acordes', [(c['start'], c['name']) for c in P['chords']])
    print(len(P['notes']), 'notas,', sum(n['doubt'] for n in P['notes']), 'dudosas,', [n['pitch'] for n in P['notes'] if n['ghost']], 'descartadas')
