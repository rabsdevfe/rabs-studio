"""Cruza lo que se oye (notas) con lo que se ve (dedos sobre teclas)."""
import cv2
import numpy as np
from scipy.optimize import linear_sum_assignment
from .keyboard import key_x, project

FPS = 30
TIPS = (4, 8, 12, 16, 20)
SLOTS = [(h, f) for h in 'DI' for f in range(1, 6)]


def finger_x(hands, Hs):
    """[cuadro, dedo] -> posición sobre el teclado."""
    X = np.full((len(hands), 10), np.nan)
    for i, fr in enumerate(hands):
        Hi = np.linalg.inv(Hs[i])
        for s, side in enumerate('DI'):
            if side in fr:
                X[i, 5*s:5*s+5] = project(fr[side][list(TIPS)], Hi)[:, 0]
    return X


def _groups(notes, gap=.05):
    g = []
    for n in notes:
        if g and n['start'] - g[-1][0]['start'] < gap:
            g[-1].append(n)
        else:
            g.append([n])
    return g


def octave_shift(notes, X, lag):
    """El video no dice qué octava es; el audio sí."""
    best = None
    for k in range(-4, 5):
        c = []
        for n in notes:
            i = int(np.clip(round((n['start'] + lag) * FPS), 0, len(X) - 1))
            d = np.abs(X[i] - (key_x(n['pitch']) + 7 * k))
            if np.isfinite(d).any():
                c.append(min(np.nanmin(d), 3))
        m = np.mean(c) if c else 9
        if best is None or m < best[0]:
            best = (m, k)
    return best[1]


def measure_lag(frames, hands, Hs, notes, lo=-.6, hi=.4):
    """Segundos que hay que sumarle al audio para caer en la imagen.

    Busca cuándo se mueve de verdad la tecla de cada nota: su imagen, con el
    teclado enderezado, cambia al bajar más que la de las teclas lejanas.
    """
    from .keyboard import _draw_hand
    pit = sorted({n['pitch'] for n in notes})
    x0, x1 = key_x(pit[0]) - 2, key_x(pit[-1]) + 2
    S, HT = 24, 60
    W = int((x1 - x0) * S)
    A = np.float32([[S, 0, -x0 * S], [0, HT / 1.5, 0], [0, 0, 1]])
    T, V = [], []
    for f, fr, H in zip(frames, hands, Hs):
        M = (A @ np.linalg.inv(H)).astype(np.float64)
        g = cv2.cvtColor(f, cv2.COLOR_BGR2GRAY)
        m = np.full(g.shape, 255, np.uint8)
        for p in fr.values():
            _draw_hand(m, p, 0)
        T.append(cv2.GaussianBlur(cv2.warpPerspective(g, M, (W, HT)), (3, 3), 0).astype(np.float32))
        V.append(cv2.warpPerspective(m, M, (W, HT)) > 200)
    ok = [V[i+2] & V[i] for i in range(len(V) - 2)]
    col = np.array([(np.abs(T[i+2] - T[i]) * m).sum(0) for i, m in enumerate(ok)])
    cnt = np.array([m.sum(0) for m in ok])
    def act(pitch):
        c = (key_x(pitch) - x0) * S
        a, b = int(max(c - .55 * S, 0)), int(c + .55 * S)
        s, k = col[:, a:b].sum(1), cnt[:, a:b].sum(1)
        return np.where(k > .15 * HT * (b - a), s / np.maximum(k, 1), np.nan)
    bg = np.nanmedian(np.where(cnt > 10, col / np.maximum(cnt, 1), np.nan), axis=1)
    sig = {p: act(p) - bg for p in pit}
    lags = np.arange(int(lo * FPS), int(hi * FPS) + 1)
    rows = []
    for n in notes:
        s = sig[n['pitch']]
        c = n['start'] * FPS - 1
        r = np.array([s[int(round(c + l))] if 0 <= round(c + l) < len(s) else np.nan for l in lags])
        if np.isfinite(r).sum() > .7 * len(r):
            r = r - np.nanmedian(r)
            sd = np.nanstd(r)
            if sd > 0:
                rows.append(np.clip(r / sd, -1, 3))
    if len(rows) < 4:
        return 0., 0.
    P = np.nanmean(rows, 0)
    P = np.convolve(np.nan_to_num(P), [.25, .5, .25], 'same')
    k = int(P[1:-1].argmax()) + 1
    y0, y1, y2 = P[k-1:k+2]
    frac = (y0 - y2) / (2 * (y0 - 2 * y1 + y2)) if y0 - 2 * y1 + y2 else 0
    rest = np.delete(P, range(max(0, k - 3), k + 4))
    conf = (y1 - rest.max()) / (P.std() + 1e-6)
    return float((lags[k] + frac) / FPS), float(conf)


def assign(notes, X, lag):
    """Mano y dedo por nota, con nivel de confianza."""
    def cost(bias):
        out = []
        for g in _groups(notes):
            C = []
            for n in g:
                ii = [int(np.clip(round((n['start'] + lag + d) * FPS), 0, len(X) - 1)) for d in (0, .035, .07, .1)]
                C.append(np.nanmedian(np.abs(X[ii] - bias - key_x(n['pitch'])), 0) if np.isfinite(X[ii]).any() else np.full(10, np.nan))
            out.append((g, np.nan_to_num(np.array(C), nan=9.)))
        return out
    bias = np.zeros(10)
    for rnd in range(2):
        res, off = [], [[] for _ in range(10)]
        for g, C in cost(bias):
            r, c = linear_sum_assignment(np.minimum(C, 3))
            for a, b in zip(r, c):
                n, s = g[a], np.sort(C[a])
                res.append((n, b, C[a, b], s[1] - s[0]))
                if C[a, b] < 1.2 and s[1] - s[0] > .5:
                    i = int(np.clip(round((n['start'] + lag + .035) * FPS), 0, len(X) - 1))
                    off[b].append(X[i, b] - key_x(n['pitch']))
        # cada dedo tiene un corrimiento propio por la perspectiva
        if rnd == 0:
            for b in range(10):
                if len(off[b]) >= 4:
                    bias[b] = np.clip(np.nanmedian(off[b]), -.8, .8)
            for h in (0, 5):  # sin datos propios, usa los dedos vecinos
                k = [b for b in range(h, h + 5) if len(off[b]) >= 4]
                if k:
                    bias[h:h+5] = np.interp(range(h, h + 5), k, bias[k])
    seen = set()
    for n, b, d, margin in res:
        seen.add(n['id'])
        n['hand'], n['finger'] = SLOTS[b]
        n['conf'] = round(float(np.clip(1 - d / 1.2, 0, 1) * np.clip(margin / .8, 0, 1)), 2)
        n['ghost'] = bool(d > 2)
    for n in notes:
        if n['id'] not in seen:
            n.update(hand='D' if n['pitch'] >= 60 else 'I', finger=None, conf=0., ghost=False)
    _vote(notes, X, lag)
    _span(notes)
    # un dedo no puede tocar dos teclas a la vez: la que no tiene dedo cerca es ruido
    D = {n['id']: d for n, b, d, _ in res}
    for n in notes:
        if D.get(n['id'], 0) > 1 and any(
                m is not n and m['pitch'] != n['pitch'] and (m['hand'], m['finger']) == (n['hand'], n['finger'])
                and abs(m['start'] - n['start']) < .15 and D.get(m['id'], 9) < .5 * D[n['id']] for m in notes):
            n['ghost'] = True
    for n in notes:
        n['doubt'] = n['conf'] < .45
    return notes


def _vote(notes, X, lag):
    """La misma tecla con la mano en el mismo lugar se toca con el mismo dedo."""
    pos = {}
    for n in notes:
        i = int(np.clip(round((n['start'] + lag + .035) * FPS), 0, len(X) - 1))
        s = 0 if n['hand'] == 'D' else 5
        pos[n['id']] = float(np.mean(X[i, s:s+5]))
    new = {}
    for n in notes:
        if n['finger'] is None:
            continue
        w = {}
        for m in notes:
            if m['pitch'] == n['pitch'] and m['hand'] == n['hand'] and m['finger'] and abs(pos[m['id']] - pos[n['id']]) < .6:
                w[m['finger']] = w.get(m['finger'], 0) + .1 + m['conf']
        if not w:  # la mano no se veía en ese momento
            continue
        top = max(w, key=w.get)
        share = w[top] / sum(w.values())
        if top != n['finger'] and share > .6:
            new[n['id']] = (top, round(share * .7, 2))
    for n in notes:
        if n['id'] in new:
            n['finger'], n['conf'] = new[n['id']]


def _span(notes):
    """Con el pulgar a una octava o más, la otra punta de la mano es el meñique."""
    for n in notes:
        if n['finger'] == 4 and any(m['hand'] == n['hand'] and m['finger'] == 1 and abs(m['start'] - n['start']) < .6
                                    and (n['pitch'] - m['pitch']) * (1 if n['hand'] == 'D' else -1) >= 11 for m in notes):
            n['finger'], n['conf'] = 5, max(n['conf'], .5)
