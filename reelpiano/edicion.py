"""Copias editables de un reel: bloques de acorde que se pueden reordenar, duplicar y eliminar.

Funciones puras: no leen ni escriben archivos y no modifican lo que reciben.
Los bloques nunca cambian; editar es solamente cambiar `order`,
donde un bloque duplicado aparece más de una vez.
"""
from . import chords

VERSION = 1
MARGEN = .04   # una nota puede adelantarse esto al acorde y seguir siendo suya
MAXIMO = 500   # bloques en el orden, contando los duplicados
MINIMO = .6    # un bloque más corto se une a su vecino
SOLTAR = .02   # el pedal se levanta esto antes de un corte
HUECO = .001   # separación entre dos notas iguales que se pisaban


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


def ordenar(E, order):
    """Devuelve la edición con otro orden. Un id repetido es un bloque duplicado.

    Rechaza ids desconocidos, una lista vacía o una más larga que MAXIMO."""
    if not order:
        raise ValueError('Tiene que quedar al menos un acorde')
    if len(order) > MAXIMO:
        raise ValueError(f'Una copia puede tener hasta {MAXIMO} acordes')
    if set(order) - {b['id'] for b in E['blocks']}:
        raise ValueError('Hay un acorde que no es de esta copia')
    return dict(E, order=list(order))


def _separar_iguales(notas):
    """Si dos notas de igual altura se pisan, la primera termina antes de que empiece la segunda."""
    previa = {}
    for n in notas:
        p = previa.get(n['pitch'])
        if p and p['end'] > n['start']:
            p['end'] = max(p['start'], n['start'] - HUECO)
        previa[n['pitch']] = n


def armar(E):
    """Recorre `order` y devuelve la música resultante, con la forma que usa la pantalla."""
    por_id = {b['id']: b for b in E['blocks']}
    orden = [por_id[i] for i in E['order']]
    ultimo = len(E['blocks']) - 1
    notas, pedal, acordes = [], [], []
    tramo = []  # notas desde el último corte: las únicas que pueden cruzar el próximo
    t, pisado = 0., 0
    for i, b in enumerate(orden):
        fin = t + b['dur']
        for n in b['notes']:
            tramo.append(dict(n, start=t + n['start'], end=t + n['end']))
        for s, v in b['pedal']:
            if v != pisado:
                pedal.append([t + s, v])
                pisado = v
        acordes.append(dict(start=t, end=fin, name=b['name'], block=b['id']))
        sigue = orden[i + 1]['index'] if i + 1 < len(orden) else None
        if sigue != b['index'] + 1:
            if sigue is not None or b['index'] != ultimo:  # el final original se deja sonar entero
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
