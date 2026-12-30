"""Ubica el teclado en la imagen y lo sigue cuando la cámara se mueve.

Sistema de coordenadas del teclado:
  x = teclas blancas contadas desde Do3 (Do3 va de 0 a 1)
  y = 0 en el fondo de las teclas negras, 1 en su punta
"""
import itertools
import cv2
import numpy as np

_CENTER = {0: .5, 2: 1.5, 4: 2.5, 5: 3.5, 7: 4.5, 9: 5.5, 11: 6.5,
           1: .93, 3: 2.08, 6: 3.9, 8: 5.0, 10: 6.1}
BLACK = (1, 3, 6, 8, 10)
FRONT = 1.5  # borde delantero aproximado de las blancas


def key_x(pitch):
    return (pitch // 12 - 4) * 7 + _CENTER[pitch % 12]


def project(pts, H):
    return cv2.perspectiveTransform(np.float32(pts).reshape(1, -1, 2), H)[0]


_BONES = [(0, 1), (1, 2), (2, 3), (3, 4), (5, 6), (6, 7), (7, 8), (9, 10), (10, 11), (11, 12),
          (13, 14), (14, 15), (15, 16), (17, 18), (18, 19), (19, 20)]


def _draw_hand(mask, p, val):
    size = np.linalg.norm(p[5] - p[17]) + .4 * np.linalg.norm(p[0] - p[9])
    th = max(3, int(.3 * size))
    cv2.fillConvexPoly(mask, cv2.convexHull(np.int32(p[[0, 1, 2, 5, 9, 13, 17]])), val)
    for a, b in _BONES:
        cv2.line(mask, tuple(int(v) for v in p[a]), tuple(int(v) for v in p[b]), val, th)


def _blobs(img, hand_polys, narrow=True):
    """Manchas oscuras, alargadas y rodeadas de blanco: candidatas a tecla negra."""
    h, w = img.shape[:2]
    s = 720 / min(h, w)
    small = cv2.resize(img, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
    lab = cv2.cvtColor(small, cv2.COLOR_BGR2LAB)
    L = cv2.GaussianBlur(lab[:, :, 0], (3, 3), 0)
    hsv = cv2.cvtColor(small, cv2.COLOR_BGR2HSV)
    white = ((L > 135) & (hsv[:, :, 1] < 105)).astype(np.uint8)
    hand = np.zeros(L.shape, np.uint8)
    for p in hand_polys:
        _draw_hand(hand, np.array(p) * s, 1)
    near = cv2.dilate(white, np.ones((9, 9), np.uint8))
    best = []
    # "blackhat" deja solo lo oscuro y angosto: separa las teclas de la madera
    masks = [(L < t) for t in (45, 60, 75, 90)]
    filled = np.where(hand > 0, 200, L).astype(np.uint8)
    for k in (25, 41, 61, 85) if narrow else ():
        bh = cv2.morphologyEx(filled, cv2.MORPH_BLACKHAT, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k)))
        masks += [(bh > 70) & (L < 100), (bh > 100) & (L < 75)]
    for dark in masks:
        dark = (dark & (hand == 0)).astype(np.uint8)
        for er in (3, 5):
            m = cv2.morphologyEx(dark, cv2.MORPH_OPEN, np.ones((er, er), np.uint8))
            n, lb, st, _ = cv2.connectedComponentsWithStats(m, connectivity=4)
            for i in range(1, n):
                x, y, bw, bh, a = st[i]
                if a < 120 or a > .02 * L.size:
                    continue
                pad = 1
                sub = (lb[y:y+bh, x:x+bw] == i).astype(np.uint8)
                sub = cv2.copyMakeBorder(sub, pad, pad, pad, pad, cv2.BORDER_CONSTANT)
                c = max(cv2.findContours(sub, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)[0], key=len)
                if len(c) < 10:
                    continue
                (cx, cy), (rw, rh), _ = cv2.minAreaRect(c)
                lo, sh = max(rw, rh), max(min(rw, rh), 1)
                if not 2.5 < lo / sh < 14 or a / (lo * sh) < .62:
                    continue
                edge = c[:, 0] - pad + [x, y]
                frac = near[edge[:, 1], edge[:, 0]].mean()
                if frac < .55:
                    continue
                if x <= 1 or y <= 1 or x + bw >= L.shape[1] - 1 or y + bh >= L.shape[0] - 1:
                    continue
                P = np.float32(edge)
                mu = P.mean(0)
                ax = np.linalg.svd(P - mu, full_matrices=False)[2][0]
                t = (P - mu) @ ax
                q = np.array([-ax[1], ax[0]])
                def end(sel):
                    e = P[sel]; o = (e - mu) @ q
                    return mu + ax * ((e - mu) @ ax).mean() + q * (o.min() + o.max()) / 2
                e1, e2 = end(t > t.max() - .06 * lo), end(t < t.min() + .06 * lo)
                best.append(dict(c=mu / s, e=(e1 / s, e2 / s), ax=ax, lo=lo / s, sh=sh / s, q=frac * a / (lo * sh)))
    best.sort(key=lambda b: -b['q'] * b['lo'] * b['sh'] ** .5)
    out = []
    for b in best:  # la misma tecla aparece con varios umbrales
        if all(np.linalg.norm(b['c'] - o['c']) > .8 * max(b['sh'], o['sh']) for o in out):
            out.append(b)
    return out


def _line(pts, tol):
    best = None
    for i, j in itertools.combinations(range(len(pts)), 2):
        d = pts[j] - pts[i]
        n = np.linalg.norm(d)
        if n < 5 * tol:
            continue
        v = pts - pts[i]
        r = np.abs(d[0] * v[:, 1] - d[1] * v[:, 0]) / n
        ok = r < tol
        if best is None or ok.sum() > best.sum():
            best = ok
    return best


def detect(img, hands):
    r = [d for d in (_detect(img, hands, n) for n in (True, False)) if d]
    return max(r, key=lambda d: d[1] * min(1, visible(img, d[0]) / 14) ** .5) if r else None


def visible(img, H):
    h, w = img.shape[:2]
    q = project([(x, .7) for x in range(-21, 29)], H)
    den = np.arange(-21, 29) * H[2, 0] + .7 * H[2, 1] + H[2, 2]
    return int(((q > 0).all(1) & (q[:, 0] < w) & (q[:, 1] < h) & (den * H[2, 2] > 0)).sum())


def _detect(img, hands, narrow):
    """Devuelve (H, puntaje, n_teclas) o None. La octava queda sin definir."""
    B = _blobs(img, hands, narrow)
    if len(B) < 5 or not hands:
        return None
    wrist = np.mean([h[0] for h in hands], 0)
    tips = np.mean([np.mean([h[k] for k in (8, 12, 16)], 0) for h in hands], 0)
    # la punta de la tecla mira hacia la muñeca
    axs = np.array([b['ax'] for b in B])
    M = axs.T @ (axs * np.array([b['lo'] for b in B])[:, None])
    main = np.linalg.eigh(M)[1][:, 1]
    if main @ (wrist - tips) < 0:
        main = -main
    B = [b for b in B if abs(b['ax'] @ main) > .8]
    if len(B) < 5:
        return None
    fr = np.array([max(b['e'], key=lambda e: e @ main) for b in B])
    bk = np.array([min(b['e'], key=lambda e: e @ main) for b in B])
    tol = .35 * np.median([b['sh'] for b in B])
    right = np.array([main[1], -main[0]])  # hacia los agudos, visto por quien toca
    cands = []
    for line_pts in (bk, fr):
        ok = _line(line_pts, 1.2 * tol)
        if ok is None or ok.sum() < 5:
            continue
        f, b = fr[ok], bk[ok]
        u = line_pts[ok] @ right
        o = np.argsort(u)
        for sc, inl, j in _match(u[o]):
            H = _homography(f[o][inl], b[o][inl], KX[j[inl]], tol)
            if H is not None:
                cands.append((score(img, H, hands), H, int(inl.sum())))
    if not cands:
        return None
    sc, H, n = max(cands, key=lambda c: c[0])
    H, sc = refine(img, H, hands)
    return H, sc, n


KEYS = [p for p in range(24, 97) if p % 12 in BLACK]
KX = np.array([key_x(p) for p in KEYS])


def _homography(fr, bk, x, tol):
    """Fondo siempre confiable; las puntas pueden estar tapadas por la mano."""
    L = np.linalg.norm(fr - bk, axis=1)
    # largo esperado: varía suave a lo largo del teclado
    A = np.c_[x, np.ones(len(x))]
    good = np.ones(len(x), bool)
    for _ in range(3):
        c = np.linalg.lstsq(A[good], L[good], rcond=None)[0]
        g = (L - A @ c) > -.08 * np.median(L)
        if g.sum() < 3:
            break
        good = g
    W = [(v, 0) for v in x] + [(v, 1) for v in x[good]]
    H, m = cv2.findHomography(np.float32(W), np.float32(np.r_[bk, fr[good]]), cv2.RANSAC, 2 * tol)
    return H if H is not None and m.sum() >= 7 else None


def _match(u):
    """Encaja posiciones sobre una recta con el patrón 2-3 de las teclas negras."""
    n = len(u)
    gap = np.median(np.diff(u))
    trip = [t for t in itertools.combinations(range(n), 3) if t[2] - t[0] >= min(4, n - 1)]
    if len(trip) > 250:
        trip = [trip[i] for i in np.random.default_rng(0).choice(len(trip), 250, False)]
    found = {}
    for a, b, c in trip:
        for ph in range(5):
            i0 = 15 + ph
            for d1 in range(b - a, b - a + 5):
                for d2 in range(c - b, c - b + 5):
                    if i0 + d1 + d2 >= len(KX):
                        continue
                    X = KX[[i0, i0 + d1, i0 + d1 + d2]]
                    U = u[[a, b, c]]
                    try:
                        p, q, r = np.linalg.solve(np.c_[X, np.ones(3), -U * X], U)
                    except np.linalg.LinAlgError:
                        continue
                    ends = r * X[[0, 2]] + 1
                    if ends.min() <= .2 or p - q * r <= 0:
                        continue
                    den = r * KX + 1
                    est = np.where(den > .2, (p * KX + q) / np.maximum(den, .2), 1e9)
                    D = np.abs(u[:, None] - est[None])
                    j = D.argmin(1)
                    e = D[np.arange(n), j]
                    inl = e < .2 * gap
                    if inl.sum() < 5 or len(set(j[inl])) < inl.sum():
                        continue
                    miss = np.ptp(j[inl]) + 1 - inl.sum()
                    sc = inl.sum() - .35 * miss - (e[inl] / gap).mean() * 6
                    k = (j[inl].min() % 5, miss)
                    if k not in found or sc > found[k][0]:
                        found[k] = (sc, inl, j)
    return sorted(found.values(), key=lambda t: -t[0])[:8]


_PB = np.float32([(key_x(p) + d, y) for p in KEYS for y in (.3, .5, .7, .88) for d in (-.12, .12)])
_PW = np.float32([(key_x(p), y) for p in range(24, 97) if p % 12 not in BLACK for y in (1.15, 1.3)] +
                 [(7 * o + v, y) for o in range(-3, 4) for v in (.2, 2.8, 3.25, 6.75, 1.5, 4.45, 5.55)
                  for y in (.4, .7)])


def score(img, H, hands):
    """Entre -1 y 1: qué tan oscuro es lo que debería ser negro y claro lo blanco."""
    h, w = img.shape[:2]
    G = img if img.ndim == 2 else cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    mask = np.zeros((h, w), np.uint8)
    for p in hands:
        _draw_hand(mask, np.array(p), 1)
    def take(P):
        den = P @ H[2, :2] + H[2, 2]
        q = project(P, H)
        ok = (den * np.sign(H[2, 2]) > 0) & (q > 2).all(1) & (q[:, 0] < w - 3) & (q[:, 1] < h - 3)
        q = q[ok].astype(int)
        q = q[mask[q[:, 1], q[:, 0]] == 0]
        return np.clip((G[q[:, 1], q[:, 0]].astype(float) - 105) / 45, -1, 1)
    b, c = take(_PB), take(_PW)
    if len(b) < 25 or len(c) < 15:
        return -1.
    return float((c.mean() - b.mean()) / 2)


def refine(img, H, hands):
    """Ajuste fino moviendo cuatro puntos de control."""
    G = cv2.GaussianBlur(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), (5, 5), 0)
    h, w = G.shape
    xs = np.arange(-21, 28, .5)
    q = project([(x, .5) for x in xs], H)
    vis = xs[(q > 0).all(1) & (q[:, 0] < w) & (q[:, 1] < h)]
    if len(vis) < 4:
        return H, score(G, H, hands)
    src = np.float32([(vis[0], 0), (vis[-1], 0), (vis[-1], 1), (vis[0], 1)])
    dst = project(src, H)
    best = score(G, H, hands)
    step = np.linalg.norm(dst[1] - dst[0]) / (vis[-1] - vis[0]) * .25
    while step > .7:
        moved = False
        for i in range(4):
            for d in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                t = dst.copy()
                t[i] += np.float32(d) * step
                Ht = cv2.getPerspectiveTransform(src, t)
                s = score(G, Ht, hands)
                if s > best + 1e-4:
                    best, dst, H, moved = s, t, Ht, True
        if not moved:
            step /= 2
    return H, best


# ---------- seguimiento de la cámara ----------

def balance(frames, hands):
    """Lleva las teclas blancas a un brillo estándar, para que sirvan videos oscuros.

    La referencia es lo más claro que hay alrededor de los dedos, sin contar la mano.
    """
    ref = []
    for i in np.linspace(0, len(frames) - 1, 16).astype(int):
        g = cv2.cvtColor(frames[i], cv2.COLOR_BGR2GRAY)
        for p in hands[i]:
            r = int(1.1 * np.linalg.norm(p[0] - p[9]))
            m = np.zeros(g.shape, np.uint8)
            for k in (4, 8, 12, 16, 20):
                cv2.circle(m, tuple(int(v) for v in p[k]), r, 1, -1)
            for q in hands[i]:
                _draw_hand(m, q, 0)
            if m.sum() > 500:
                ref.append(np.percentile(g[m > 0], 85))
    if not ref:
        return frames
    gain = float(np.clip(205 / max(np.median(ref), 1), .8, 4))
    if .93 < gain < 1.15:
        return frames
    lut = np.clip(np.arange(256) * gain, 0, 255).astype(np.uint8)
    for i in range(len(frames)):
        frames[i] = cv2.LUT(np.asarray(frames[i]), lut)
    return frames

def _step(g0, g1, H, hands, w, h):
    m = np.zeros((h, w), np.uint8)
    q = project([(x, y) for y in (-.02, 1.45) for x in np.arange(-21, 28.5, .5)], H)
    n = len(q) // 2
    ok = (np.abs(q) < 4 * max(w, h)).all(1)
    top, bot = q[:n][ok[:n] & ok[n:]], q[n:][ok[:n] & ok[n:]]
    if len(top) > 1:
        cv2.fillPoly(m, [np.int32(np.r_[top, bot[::-1]])], 255)
    for p in hands:
        _draw_hand(m, np.array(p), 0)
    p = cv2.goodFeaturesToTrack(g0, 400, .01, 7, mask=m)
    if p is None or len(p) < 12:
        return np.eye(3)
    kw = dict(winSize=(27, 27), maxLevel=3)
    q, a, _ = cv2.calcOpticalFlowPyrLK(g0, g1, p, None, **kw)
    r, b, _ = cv2.calcOpticalFlowPyrLK(g1, g0, q, None, **kw)
    ok = (a.ravel() == 1) & (b.ravel() == 1) & (np.linalg.norm((r - p).reshape(-1, 2), axis=1) < 1)
    if ok.sum() < 12:
        return np.eye(3)
    M, _ = cv2.findHomography(p[ok], q[ok], cv2.RANSAC, 2)
    return np.eye(3) if M is None else M


def follow(frames, hands, ref, H):
    """Propaga la ubicación del cuadro `ref` a todo el video."""
    h, w = frames[0].shape[:2]
    gray = lambda i: cv2.cvtColor(np.asarray(frames[i]), cv2.COLOR_BGR2GRAY)
    out = {ref: H}
    for d in (1, -1):
        i = ref
        g0 = gray(i)
        while 0 <= i + d < len(frames):
            g1 = gray(i + d)
            Hn = _step(g0, g1, out[i], hands[i], w, h) @ out[i]
            i += d
            g0 = g1
            out[i] = Hn / Hn[2, 2]
            if (i - ref) % 20 == 0:  # corrige la deriva acumulada
                Hr, sr = refine(frames[i], out[i], hands[i])
                if sr > score(frames[i], out[i], hands[i]) + .02:
                    out[i] = Hr
    return [out[i] for i in range(len(frames))]


def locate(frames, hands, progress=lambda x: None):
    """Prueba varios cuadros y se queda con la ubicación que mejor explica todo el video."""
    n = len(frames)
    idx = np.unique(np.linspace(0, n - 1, min(12, n)).astype(int))
    idx = np.r_[idx[::3], idx[1::3], idx[2::3]]  # repartidos por el video
    cand = []
    for k, i in enumerate(idx):
        d = detect(frames[i], hands[i]) if hands[i] else None
        progress(k / len(idx) * .5)
        if d:
            v = visible(frames[i], d[0])
            cand.append((d[1] * min(1, v / 14) ** .5, i, d[0]))
            if sum(c[0] > .93 for c in cand) >= 2:
                break
    cand.sort(key=lambda c: -c[0])
    best = None
    for _, i, H in cand[:3]:
        Hs = follow(frames, hands, i, H)
        sc = float(np.mean([score(frames[j], Hs[j], hands[j]) * min(1, visible(frames[j], Hs[j]) / 14) ** .5 for j in idx]))
        if best is None or sc > best[0]:
            best = (sc, Hs, int(i))
        progress(.5 + .15 * len(cand))
        if sc > .85:
            break
    return best


def from_points(points):
    """Ajuste manual: [(altura MIDI, 'punta'|'fondo', x, y), ...], cuatro o más."""
    W = [(key_x(p), 1 if e == 'punta' else 0) for p, e, _, _ in points]
    H, _ = cv2.findHomography(np.float32(W), np.float32([q[2:] for q in points]), 0)
    if H is None:
        raise ValueError('Los puntos marcados no alcanzan para ubicar el teclado')
    return H
