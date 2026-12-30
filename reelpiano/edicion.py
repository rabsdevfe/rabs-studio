"""Copias editables de un reel: bloques de acorde que se pueden reordenar, duplicar y eliminar.

Funciones puras: no leen ni escriben archivos y no modifican lo que reciben.
Los bloques nunca cambian; editar es cambiar `order`, donde un bloque duplicado aparece más de una vez,
el tempo, el pedal y `applied`: una lista paralela a `order` con el patrón de cada posición, o None.
Así cada aparición de un bloque tiene su propio patrón.
"""
from . import chords

VERSION = 1
MARGEN = .04   # una nota puede adelantarse esto al acorde y seguir siendo suya
MAXIMO = 500   # bloques en el orden, contando los duplicados
MINIMO = .6    # un bloque más corto se une a su vecino
SOLTAR = .02   # el pedal se levanta esto antes de un corte
HUECO = .001   # separación entre dos notas iguales que se pisaban
BPM = 30, 240
FUERZA = 72    # de las notas que salen de un patrón
PISAR = .04    # el pedal de un bloque con patrón baja esto después de empezar


def _agrupar(notas, acordes):
    """Reparte las notas entre los acordes. Devuelve [(nombre, notas)] sin grupos vacíos."""
    if not acordes:
        return [('', notas)]
    grupos = [(c['name'], []) for c in acordes]
    for n in notas:
        k = max((i for i, c in enumerate(acordes) if c['start'] - MARGEN <= n['start']), default=0)
        grupos[k][1].append(n)
    return [g for g in grupos if g[1]]


def _final(grupos, i):
    """Dónde termina un grupo: en el ataque del siguiente o, si es el último, con su última nota."""
    if i + 1 < len(grupos):
        return grupos[i + 1][1][0]['start']
    return max(n['end'] for n in grupos[i][1])


def _nombrar(notas, a, b, sharps):
    r = chords._seg(notas, a, b)
    return chords.spell(chords.name(*r)[0], sharps) if r else ''


def _unir_cortos(grupos):
    """Une cada grupo corto al siguiente (el último, al anterior). El nombre None pide recalcularlo."""
    grupos, i = list(grupos), 0
    while i < len(grupos) and len(grupos) > 1:
        if _final(grupos, i) - grupos[i][1][0]['start'] >= MINIMO:
            i += 1
            continue
        j = min(i, len(grupos) - 2)
        grupos[j:j + 2] = [(None, grupos[j][1] + grupos[j + 1][1])]
        i = j
    return grupos


def _pedal(eventos, a, b):
    """Estado del pedal al empezar el tramo y los cambios que ocurren adentro."""
    estado = 0
    for t, v in eventos:
        if t <= a:
            estado = v
    return [[0., estado]] + [[t - a, v] for t, v in eventos if a < t < b]


def crear(P):
    """Arma los bloques, la tonalidad y el orden inicial a partir de un proyecto analizado."""
    notas = sorted((n for n in P['notes'] if not n.get('ghost')), key=lambda n: n['start'])
    if not notas:
        raise ValueError('Este reel no tiene notas para editar')
    acordes = sorted(P['chords'], key=lambda c: c['start'])
    eventos = sorted(P['pedal'], key=lambda e: e[0])
    grupos = _unir_cortos(_agrupar(notas, acordes))
    bloques = []
    for i, (nombre, ns) in enumerate(grupos):
        a, b = ns[0]['start'], _final(grupos, i)
        bloques.append(dict(
            id=f'b{i + 1}', index=i, dur=b - a,
            name=nombre or _nombrar(notas, a, b, P['key']['sharps']),
            notes=[dict({k: v for k, v in n.items() if k != 'id'}, start=n['start'] - a, end=n['end'] - a) for n in ns],
            pedal=_pedal(eventos, a, b)))
    ids = [b['id'] for b in bloques]
    return dict(version=VERSION, key=dict(P['key']), blocks=bloques, initial=ids, order=list(ids))


def completar(E, bpm):
    """La copia con sus campos de tempo, pedal y patrones. A las de antes les faltan: `bpm` es el del reel."""
    base = E.get('source_bpm', bpm)
    return dict(dict(source_bpm=base, bpm=base, pedal=True, applied=[None] * len(E['order'])), **E)


def ordenar(E, order, applied=None, bpm=None, pedal=None):
    """Devuelve la edición con otro orden y, si se dan, otros patrones, tempo y pedal.

    Un id repetido es un bloque duplicado. `applied` va en el mismo orden que `order`; si falta, no hay patrones.
    Rechaza ids desconocidos, una lista vacía o una más larga que MAXIMO."""
    if not order:
        raise ValueError('Tiene que quedar al menos un acorde')
    if len(order) > MAXIMO:
        raise ValueError(f'Una copia puede tener hasta {MAXIMO} acordes')
    if set(order) - {b['id'] for b in E['blocks']}:
        raise ValueError('Hay un acorde que no es de esta copia')
    if applied is not None and len(applied) != len(order):
        raise ValueError('Los patrones no coinciden con los acordes')
    if bpm is not None and not BPM[0] <= bpm <= BPM[1]:
        raise ValueError(f'El BPM va de {BPM[0]} a {BPM[1]}')
    d = dict(E, order=list(order))
    if applied is not None or 'applied' in E:
        d['applied'] = list(applied) if applied is not None else [None] * len(order)
    if bpm is not None:
        d['bpm'] = bpm
    if pedal is not None:
        d['pedal'] = pedal
    return d


def _voces(b, n):
    """Las `n` alturas del bloque que va a tocar un patrón, de grave a aguda. Pueden faltar si no hay de dónde."""
    ps = chords.voces(b['notes'], b['name'])
    if len(ps) < 2:
        ps = sorted({x['pitch'] for x in b['notes']})
    if len(ps) >= n:  # la más grave, la más aguda y medias repartidas
        return [ps[round(i * (len(ps) - 1) / max(1, n - 1))] for i in range(n)]
    extra = []
    # primero el bajo una octava abajo; después, las otras voces octavas arriba
    for p in [ps[0] - 12] + [q + o for o in range(12, 96, 12) for q in ps[1:] + ps[:1]]:
        if len(ps) + len(extra) < n and 21 <= p <= 108 and p not in ps and p not in extra:
            extra.append(p)
    return sorted(ps + extra)


def _con_patron(b, patron, tiempos, seg):
    """Las notas del bloque tocadas con el patrón, repetido hasta llenar `tiempos` y cortado ahí."""
    alturas = _voces(b, patron['voices'])
    dedos = {(n['pitch'], n['hand']): n['finger'] for n in b['notes'] if n['finger']}
    notas, vuelta = {}, 0
    while vuelta * patron['beats'] < tiempos - .001:
        for h in patron['hits']:
            en = vuelta * patron['beats'] + h['at']
            if en < tiempos - .001:
                p = alturas[min(h['voice'], len(alturas) - 1)]
                notas[en, p] = dict(pitch=p, vel=FUERZA, hand=h['hand'], finger=dedos.get((p, h['hand'])),
                                    conf=0, doubt=False, ghost=False,
                                    start=en * seg, end=min(en + h['dur'], tiempos) * seg)
        vuelta += 1
    return list(notas.values())


def _separar_iguales(notas):
    """Si dos notas de igual altura se pisan, la primera termina antes de que empiece la segunda."""
    previa = {}
    for n in notas:
        p = previa.get(n['pitch'])
        if p and p['end'] > n['start']:
            p['end'] = max(p['start'], n['start'] - HUECO)
        previa[n['pitch']] = n


def armar(E):
    """Recorre `order` y devuelve la música resultante, con la forma que usa la pantalla.

    Sin patrón, un bloque suena como en el reel, escalado al tempo de la copia. Con patrón dura tiempos
    enteros, toca las notas del patrón y no deja que nada cruce sus límites."""
    por_id = {b['id']: b for b in E['blocks']}
    orden = [por_id[i] for i in E['order']]
    patrones = E.get('applied') or [None] * len(orden)
    origen = E.get('source_bpm')
    bpm = E.get('bpm') or origen
    escala = origen / bpm if origen else 1
    ultimo = len(E['blocks']) - 1
    notas, pedal, acordes = [], [], []
    tramo = []  # notas desde el último corte: las únicas que pueden cruzar el próximo
    t, pisado = 0., 0
    for i, b in enumerate(orden):
        patron = patrones[i]
        if patron:
            tiempos = max(1, round(b['dur'] * origen / 60))
            dur = tiempos * 60 / bpm
            suyas = _con_patron(b, patron, tiempos, 60 / bpm)
            suyo = [[0., 0], [PISAR, 127], [dur - SOLTAR, 0]] if E.get('pedal', True) else [[0., 0]]
        else:
            dur = b['dur'] * escala
            suyas = [dict(n, start=n['start'] * escala, end=n['end'] * escala) for n in b['notes']]
            suyo = [[s * escala, v] for s, v in b['pedal']]
        fin = t + dur
        for n in suyas:
            tramo.append(dict(n, start=t + n['start'], end=t + n['end']))
        for s, v in suyo:
            if v != pisado:
                pedal.append([t + s, v])
                pisado = v
        acordes.append(dict(start=t, end=fin, name=b['name'], block=b['id']))
        sigue = orden[i + 1]['index'] if i + 1 < len(orden) else None
        if patron or (sigue is not None and patrones[i + 1]) or sigue != b['index'] + 1:
            # el final original se deja sonar entero
            if patron or sigue is not None or b['index'] != ultimo:
                for n in tramo:
                    n['end'] = min(n['end'], fin)
            corte = fin if sigue is None else fin - SOLTAR
            while pedal and pedal[-1][0] >= corte:
                pedal.pop()
            pisado = pedal[-1][1] if pedal else 0
            if pisado:
                pedal.append([corte, 0])
                pisado = 0
            notas += tramo
            tramo = []
        t = fin
    notas.sort(key=lambda n: n['start'])
    _separar_iguales(notas)
    for i, n in enumerate(notas):
        n['id'] = i
    return dict(notes=notas, pedal=pedal, chords=acordes, key=dict(E['key']), duration=t)
