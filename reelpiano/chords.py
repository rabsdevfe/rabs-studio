from collections import Counter

import numpy as np

NAMES = ['C', 'Db', 'D', 'Eb', 'E', 'F', 'F#', 'G', 'Ab', 'A', 'Bb', 'B']
QUAL = {'': (0, 4, 7), 'm': (0, 3, 7), '7': (0, 4, 7, 10), 'm7': (0, 3, 7, 10), 'maj7': (0, 4, 7, 11),
        'add9': (0, 2, 4, 7), 'madd9': (0, 2, 3, 7), 'sus4': (0, 5, 7), 'sus2': (0, 2, 7), 'dim': (0, 3, 6),
        'aug': (0, 4, 8), 'm7b5': (0, 3, 6, 10), 'dim7': (0, 3, 6, 9), '6': (0, 4, 7, 9), 'm6': (0, 3, 7, 9),
        '9': (0, 2, 4, 7, 10), 'maj9': (0, 2, 4, 7, 11), 'm9': (0, 2, 3, 7, 10), 'madd11': (0, 3, 5, 7)}


_T = [(q, k, {(q + x) % 12 for x in iv}) for q in range(12) for k, iv in QUAL.items()]
_IN = np.array([[p in S for p in range(12)] for _, _, S in _T], float)
_ROOT = np.array([q for q, _, _ in _T])
_LEN = _IN.sum(1)
_THIRD = np.array(['sus' not in k for _, k, _ in _T])


_RAICES = dict({n: i for i, n in enumerate(NAMES)},
               **{s: NAMES.index(b) for b, s in {'Db': 'C#', 'Eb': 'D#', 'Ab': 'G#', 'Bb': 'A#'}.items()})


def _del_acorde(nombre):
    """Clases de altura del acorde según su nombre, o None si no se reconoce."""
    cuerpo, _, bajo = nombre.partition('/')
    n = 2 if cuerpo[1:2] in ('#', 'b') else 1
    raiz, tipo = _RAICES.get(cuerpo[:n]), QUAL.get(cuerpo[n:])
    if raiz is None or tipo is None:
        return None
    return {(raiz + x) % 12 for x in tipo} | ({_RAICES[bajo]} if bajo in _RAICES else set())


def voces(notas, nombre):
    """Alturas del acorde de grave a aguda, sin las notas de paso (ajenas al acorde y tocadas una vez)."""
    dentro, veces = _del_acorde(nombre), Counter(n['pitch'] for n in notas)
    return sorted(p for p, v in veces.items() if v > 1 or dentro is None or p % 12 in dentro)


def name(weights, bass):
    """weights: {clase de altura: peso}; devuelve (nombre, puntaje)."""
    w = np.zeros(12)
    for p, v in weights.items():
        w[p] = v
    tot = w.sum() or 1
    inside = _IN @ w
    s = (inside - 1.3 * (tot - inside)) / tot - .22 * (_IN @ (w < .12 * tot)) - .08 * _LEN
    has = np.maximum(w[(_ROOT + 3) % 12], w[(_ROOT + 4) % 12]) >= .08 * tot
    s -= .5 * (_THIRD & ~has)  # sin tercera no hay acorde mayor ni menor
    s += .12 * (_ROOT == bass)
    b = int(s.argmax())
    q, k, _ = _T[b]
    return NAMES[q] + k + ('' if q == bass else '/' + NAMES[bass]), float(s[b])


def _dense(ns, first):
    t = sorted(n['start'] for n in ns if n['start'] < first + .2)
    return max(b - a for a, b in zip(t, t[1:])) < .08


def _seg(notes, a, b):
    """Notas que empiezan en el tramo, pesadas por duración."""
    ns = [n for n in notes if a - .04 <= n['start'] < b - .04]
    if not ns:
        return None
    first = min(n['start'] for n in ns)
    attack = {n['pitch'] % 12 for n in ns if n['start'] < first + .2}
    block = len([n for n in ns if n['start'] < first + .2]) >= 3 and any(
        {(q + x) % 12 for x in t} <= {n['pitch'] % 12 for n in ns if n['start'] < first + .12 + .05}
        for q in range(12) for t in ((0, 3, 7), (0, 4, 7))) and _dense(ns, first)
    low = min(n['pitch'] for n in ns if n['start'] < first + .2)
    w = {}
    for n in ns:
        k = min(1, .35 + n['end'] - n['start'])
        alone = not any(m['pitch'] % 12 != n['pitch'] % 12 and abs(m['start'] - n['start']) < .08 for m in ns)
        if block and alone and n['pitch'] > low and n['start'] >= first + .2 and n['pitch'] % 12 not in attack:
            k *= .12  # el acorde ya sonó entero: lo que sigue es melodía
        w[n['pitch'] % 12] = w.get(n['pitch'] % 12, 0) + k
    for n in notes:  # lo que venía sonando y sigue
        if n['start'] < a - .04 and n['end'] > a + .4:
            w[n['pitch'] % 12] = w.get(n['pitch'] % 12, 0) + .7
    bass = min(n['pitch'] for n in ns if b - a < 1 or n['start'] < a + .75 * (b - a)) % 12
    return w, bass


def _change_cost(notes, lifts, t):
    """Un cambio de acorde es más creíble con ataque múltiple, bajo o pedal nuevo."""
    now = [n for n in notes if t - .02 <= n['start'] < t + .12]
    k = len({n['pitch'] for n in now})
    low = min(n['pitch'] for n in now)
    recent = [n['pitch'] for n in notes if t - 2.5 <= n['start'] < t - .02]
    c = {1: .9, 2: .5}.get(k, .15)
    if any(-.3 < p - t < .15 for p in lifts):
        c -= .3
    if recent and low <= min(recent) + 1 and low not in recent:
        c -= .25
    return max(c, .1)


def segment(notes, pedal=None):
    """Parte la música en los tramos que mejor se explican como un solo acorde cada uno."""
    notes = [n for n in notes if not n.get('ghost')]
    if not notes:
        return []
    end = max(n['end'] for n in notes)
    T = []
    for t in sorted(n['start'] for n in notes):
        if not T or t - T[-1] > .1:
            T.append(t)
    lifts = [t for t, v in pedal or [] if v < 64]
    cost = [.1] + [_change_cost(notes, lifts, t) for t in T[1:]]
    N = len(T)
    T.append(max(end, T[-1] + .2))
    best = [(0., None, None)] + [(-1e9, None, None)] * N
    for j in range(1, N + 1):
        # un ataque suelto puede quedar sin acorde propio
        best[j] = (best[j-1][0] - .1 - .5 * (T[j] - T[j-1]), j - 1, None)
        for i in range(max(0, j - 48), j):
            a, b = T[i], T[j]
            if b - a > 9:
                continue
            r = _seg(notes, a, b)
            if not r or len(r[0]) < 3:
                continue
            nm, sc = name(*r)
            v = best[i][0] + (sc - .25) * min(b - a, 6) - cost[i]
            if v > best[j][0]:
                best[j] = (v, i, (nm, sc))
    segs, j = [], N
    while j > 0:
        _, i, c = best[j]
        segs.append((T[i], T[j], c))
        j = i
    out = []
    for a, b, c in reversed(segs):
        if out and (c is None or c[0] == out[-1]['name']):
            out[-1]['end'] = round(b, 3)
        elif c:
            out.append(dict(start=round(a, 3), end=round(b, 3), name=c[0], score=round(c[1], 2)))
    return out


_MAYOR = (6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88)
_MENOR = (6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17)
SHARPS = {'Db': 'C#', 'Eb': 'D#', 'Ab': 'G#', 'Bb': 'A#'}


def key_of(notes, first=''):
    """Tonalidad aproximada y si conviene escribir con sostenidos."""
    w = np.zeros(12)
    for n in notes:
        if not n.get('ghost'):
            w[n['pitch'] % 12] += min(1.5, .2 + n['end'] - n['start'])
    if w.sum() == 0:
        return dict(name='', sharps=False)
    root0 = next((i for i, x in sorted(enumerate(NAMES), key=lambda t: -len(t[1])) if first.startswith(x)), -1)
    # las progresiones cortas suelen empezar por la tónica
    r = max((np.corrcoef(w, np.roll(p, k))[0, 1] + .15 * (k == root0 and first[len(NAMES[k]):len(NAMES[k]) + 1] in (('m',) if m else ('', 'a', '7', '/', '6', '9'))), k, m) for p, m in ((_MAYOR, 0), (_MENOR, 1)) for k in range(12))
    major = (r[1] + 3 * r[2]) % 12
    sharps = major in (7, 2, 9, 4, 11, 6)
    root = NAMES[r[1]]
    return dict(name=(SHARPS.get(root, root) if sharps else root) + (' menor' if r[2] else ' mayor'), sharps=sharps)


def spell(name, sharps):
    if sharps:
        for a, b in SHARPS.items():
            name = name.replace(a, b)
    return name


def describe(P):
    """Completa o rehace tonalidad y acordes a partir de las notas."""
    P['chords'] = segment(P['notes'], P['pedal'])
    P['key'] = key_of(P['notes'], P['chords'][0]['name'] if P['chords'] else '')
    for c in P['chords']:
        c['name'] = spell(c['name'], P['key']['sharps'])
    return P
