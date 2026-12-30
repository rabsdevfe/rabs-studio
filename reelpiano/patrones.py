"""Patrones con que se tocan los acordes de un reel: qué voz suena, cuándo, cuánto y con qué mano.

Funciones puras: no leen ni escriben archivos y no modifican lo que reciben.
Adentro se trabaja en pasos de la grilla; el resultado sale en tiempos (negra = 1), nunca en segundos.
"""
from collections import Counter
from fractions import Fraction

import numpy as np

from . import edicion
from .chords import voces

PASOS = np.geomspace(.12, .8, 600)  # pasos que se prueban, en segundos
VENTANA, SALTO = 6., 3.
CERCA = .9        # entre los pulsos casi tan buenos como el mejor gana el más largo
OTRO, OTROS = .7, 5  # qué otros pulsos se ofrecen, y cuántos como máximo
HOLGURA = .06     # cuánto puede alejarse el paso de un acorde del paso del reel
TOLERANCIA = .10  # error medio, en pasos, a partir del cual se prueba subdividir
MEJORA = .6       # subdividir vale si el error queda por debajo de esta fracción
F1 = .80
ENTERO = 16       # pasos como máximo cuando se usa el acorde entero
CORTO = .6

def pulsos(inicios):
    """Pasos de grilla posibles, en segundos, según dónde caen los ataques: primero el automático."""
    t = np.sort(np.asarray(inicios, float))
    if len(t) < 2:
        return []
    suma, total = np.zeros(len(PASOS)), 0
    for a in np.arange(t[0], t[-1] + 1e-9, SALTO):
        v = t[(t >= a) & (t < a + VENTANA)]
        if len(v):
            suma += len(v) * np.abs(np.exp(2j * np.pi * v[:, None] / PASOS).mean(0))
            total += len(v)
    r = suma / total
    picos = [i for i in range(1, len(r) - 1) if r[i - 1] < r[i] >= r[i + 1]]
    casi = [i for i in picos if r[i] >= CERCA * r.max()]
    auto = casi[-1] if casi else int(r.argmax())
    otros = sorted((i for i in picos if i != auto and r[i] >= OTRO * r.max()), key=lambda i: -r[i])
    return [float(PASOS[i]) for i in [auto] + otros[:OTROS]]


def _grilla(t, paso):
    """Ajusta paso y fase a los ataques de un acorde. Devuelve (paso, índices, error medio en pasos)."""
    ps = paso * np.linspace(1 - HOLGURA, 1 + HOLGURA, 241)
    z = np.exp(2j * np.pi * t[:, None] / ps).mean(0)
    i = int((np.abs(z) - .01 * np.abs(ps / paso - 1)).argmax())  # a igualdad, el paso del reel
    x = t / ps[i] - np.angle(z[i]) / (2 * np.pi)
    k = np.rint(x)
    return float(ps[i]), (k - k.min()).astype(int), float(np.abs(x - k).mean())


def _ajustar(t, paso):
    """Como _grilla, dividiendo el paso en 2 o 3 si así los ataques caen claramente mejor."""
    base = _grilla(t, paso)
    if base[2] <= TOLERANCIA:
        return (1,) + base
    mejor = min(((d,) + _grilla(t, paso / d) for d in (2, 3)), key=lambda g: g[3])
    return mejor if mejor[3] < MEJORA * base[2] else (1,) + base


def _f1(celda, golpes, pasos):
    """Qué tan bien explica los golpes la célula repetida a lo largo de `pasos`. `celda`: ({(voz, paso)}, largo)."""
    hits, largo = celda
    repetida = {(v, i + j) for j in range(0, pasos, largo) for v, i in hits if i + j < pasos}
    return 2 * len(repetida & golpes) / (len(repetida) + len(golpes)) if golpes else 0.


def celula(golpes, pasos):
    """La célula más corta que, repetida, explica los golpes {(voz, paso)}.

    Devuelve (golpes de la célula, largo, F1, entero). Si no hay ninguna, es el acorde entero."""
    for largo in range(1, pasos // 2 + 1):
        caben = Counter(i % largo for i in range(pasos))
        hay = Counter((v, i % largo) for v, i in golpes)
        hits = {h for h, c in hay.items() if 2 * c >= caben[h[1]]}
        f = _f1((hits, largo), golpes, pasos)
        if f >= F1:
            return hits, largo, f, False
    largo = min(pasos, ENTERO)
    hits = {(v, i) for v, i in golpes if i < largo}
    return hits, largo, _f1((hits, largo), golpes, pasos), True


def _acorde(notas, nombre, dur, paso):
    """El patrón de un acorde, en pasos de su propia grilla."""
    alturas = voces(notas, nombre)
    notas_voz = [n for n in notas if n['pitch'] in alturas]
    d, p, idx, error = _ajustar(np.array([n['start'] for n in notas_voz]), paso)
    golpes = [(alturas.index(n['pitch']), int(i), n) for n, i in zip(notas_voz, idx)]
    pasos = max(int(idx.max()) + 1, round(dur / p))
    hits, largo, f, entero = celula({(v, i) for v, i, _ in golpes}, pasos)
    detalle = {}
    for v, i in hits:
        ns = [n for w, j, n in golpes if w == v and (j == i if entero else j % largo == i)]
        dura = max(1, round(float(np.median([(n['end'] - n['start']) / p for n in ns]))))
        detalle[v, i] = dura, Counter(n['hand'] for n in ns).most_common(1)[0][0]
    suenan = sorted({v for v, _ in detalle})  # las voces que el patrón nunca toca no cuentan
    detalle = {(suenan.index(v), i): x for (v, i), x in detalle.items()}
    alturas = [alturas[v] for v in suenan]
    return dict(alturas=alturas, sub=d, largo=largo, golpes=detalle, f1=f, entero=entero, error=error)


def _forma(a):
    """Golpes y largo medidos en pasos del reel, para comparar acordes con distinta subdivisión."""
    d = a['sub']
    return frozenset((v, Fraction(i, d)) for v, i in a['golpes']), Fraction(a['largo'], d)


def _iguales(a, b):
    """Mismo patrón, quizá rotado o repitiendo de más una voz interna."""
    (ha, la), (hb, lb) = _forma(a), _forma(b)
    n = len(a['alturas'])
    if la != lb or n != len(b['alturas']):
        return False
    for giro in {(i - j) % la for _, i in ha for _, j in hb}:
        girado = frozenset((v, (i + giro) % la) for v, i in hb)
        comunes = {v for v, _ in ha} & {v for v, _ in girado}
        if all(0 < v < n - 1 and v in comunes for v, _ in ha ^ girado):
            return True
    return False


def tempo(paso, largos):
    """(bpm, k): k pasos por tiempo, el que deja el BPM más cerca de 90.

    Es 3 si la mayoría de las células, con `largos` en pasos, dura un múltiplo de 3."""
    if sum(x % 3 == 0 for x in largos) * 2 > len(largos):
        k = 3
    else:
        k = min((1, 2, 4), key=lambda k: abs(60 / (paso * k) - 90))
    return min(edicion.BPM[1], max(edicion.BPM[0], round(60 / (paso * k)))), k


def estimar(E):
    """BPM de una copia cuyo reel ya no está, según el pulso de sus bloques puestos en el orden original."""
    ataques, t = [], 0.
    for b in E['blocks']:
        ataques += [t + n['start'] for n in b['notes']]
        t += b['dur']
    posibles = pulsos(ataques)
    return tempo(posibles[0], [])[0] if posibles else 90


def _patron(a, k):
    """Un patrón con el formato que se guarda: tiempos en negras."""
    def t(x):
        return round(x / (a['sub'] * k), 6)
    hits = [dict(voice=v, at=t(i), dur=t(dur), hand=hand)
            for (v, i), (dur, hand) in sorted(a['golpes'].items(), key=lambda g: g[0][::-1])]
    return dict(voices=len(a['alturas']), beats=t(a['largo']), hits=hits, example=a['alturas'])


def detectar(notas, acordes, k=None, paso=None):
    """Detecta los patrones de un reel a partir de sus notas y acordes analizados.

    `k` son los pasos por tiempo confirmados por el usuario y `paso` el pulso que eligió; si faltan, se proponen.
    Devuelve el paso en segundos, bpm, k, los patrones del más al menos frecuente y los acordes ignorados."""
    notas = sorted((n for n in notas if not n.get('ghost')), key=lambda n: n['start'])
    posibles = pulsos([n['start'] for n in notas])
    paso = paso or (posibles[0] if posibles else None)
    if not paso:
        return dict(step=None, pulses=[], bpm=None, k=None, patterns=[], skipped=[])
    grupos = edicion._agrupar(notas, sorted(acordes, key=lambda c: c['start']))
    usados, ignorados = [], []
    for i, (nombre, ns) in enumerate(grupos):
        dur = edicion._final(grupos, i) - ns[0]['start']
        info = dict(index=i, name=nombre, start=ns[0]['start'])
        if dur < CORTO:
            ignorados.append(dict(info, reason='corto'))
        elif len(voces(ns, nombre)) < 3:
            ignorados.append(dict(info, reason='pocas notas'))
        else:
            usados.append(dict(_acorde(ns, nombre, dur, paso), info=info))
    bpm, propuesto = tempo(paso, [a['largo'] / a['sub'] for a in usados if not a['entero']])
    if k:
        bpm = min(edicion.BPM[1], max(edicion.BPM[0], round(60 / (paso * k))))
    k = k or propuesto
    familias = []
    for a in usados:
        familia = next((f for f in familias if _iguales(f[0], a)), None)
        if familia:
            familia.append(a)
        else:
            familias.append([a])
    patrones = []
    for f in sorted(familias, key=len, reverse=True):
        formas = Counter(_forma(a) for a in f)
        a = max(f, key=lambda a: formas[_forma(a)])  # la variante más repetida
        patrones.append(dict(
            _patron(a, k), chord=a['info'], whole=a['entero'], sub=a['sub'], cell=a['largo'], f1=round(a['f1'], 3),
            chords=[dict(x['info'], f1=round(x['f1'], 3), sub=x['sub'], whole=x['entero'],
                         error=round(x['error'], 3)) for x in f]))
    return dict(step=paso, pulses=posibles, bpm=bpm, k=k, patterns=patrones, skipped=ignorados)
