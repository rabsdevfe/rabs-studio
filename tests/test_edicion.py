import copy
import itertools

import pytest

from reelpiano import edicion, engine, patrones

INICIO = .25
CAMPOS = ('pitch', 'vel', 'hand', 'finger')


def nota(i, start, end, pitch, vel=60, hand='D', finger=1, ghost=False):
    return dict(id=i, start=start, end=end, pitch=pitch, vel=vel, hand=hand, finger=finger,
                conf=.9, doubt=False, ghost=ghost)


def proyecto():
    """Cuatro acordes de 2 s con ritmo irregular, notas que cruzan los límites y pedal."""
    triadas = [('C', (48, 64, 67)), ('F', (53, 65, 69)), ('G', (55, 67, 71)), ('Am', (57, 64, 72))]
    ns, acordes = [], []
    for k, (nombre, ps) in enumerate(triadas):
        a = INICIO + 2 * k
        acordes.append(dict(start=round(a + .01, 3), end=round(a + 2.01, 3), name=nombre, score=.9))
        for j, p in enumerate(ps):
            s = a + .013 * j
            ns.append(nota(len(ns), s, s + (2.4 if j == 0 else 1.1), p, 50 + 3 * k + j, 'I' if j == 0 else 'D', j + 1))
        ns.append(nota(len(ns), a + 1.37, a + 1.9, ps[-1] + 12, 80 + k, 'D', 5))
    ns.append(nota(len(ns), 3., 3.4, 90, ghost=True))
    pedal = [[.1, 127], [2.2, 0], [2.4, 127], [4.3, 0], [4.45, 127], [6.2, 0], [6.4, 127], [9., 0]]
    return dict(notes=ns, chords=acordes, pedal=pedal, key=dict(name='Do mayor', sharps=False), duration=9.)


def vivas(P):
    return sorted((n for n in P['notes'] if not n['ghost']), key=lambda n: n['start'])


def con_orden(E, *ids):
    return edicion.armar(edicion.ordenar(E, list(ids)))


def pedal_en(A, t):
    return next((v for s, v in reversed(A['pedal']) if s <= t), 0)


def test_orden_inicial_reproduce_el_original():
    P = proyecto()
    A = edicion.armar(edicion.crear(P))
    orig = vivas(P)
    assert len(A['notes']) == len(orig)
    for n, o in zip(A['notes'], orig):
        assert n['start'] == pytest.approx(o['start'] - INICIO, abs=.001)
        assert n['end'] == pytest.approx(o['end'] - INICIO, abs=.001)
        assert [n[k] for k in CAMPOS] == [o[k] for k in CAMPOS]
    assert A['notes'][0]['start'] == 0
    assert [c['name'] for c in A['chords']] == ['C', 'F', 'G', 'Am']
    internos = [[s - INICIO, v] for s, v in P['pedal'] if INICIO < s < INICIO + A['duration']]
    assert A['pedal'][0] == [0, 127]
    for (s, v), (so, vo) in zip(A['pedal'][1:], internos):
        assert s == pytest.approx(so) and v == vo


def test_reordenar_conserva_cada_bloque():
    E = edicion.crear(proyecto())
    bloques = {b['id']: b for b in E['blocks']}
    A = con_orden(E, 'b3', 'b1', 'b4', 'b2')
    for c in A['chords']:
        dentro = [n for n in A['notes'] if c['start'] - 1e-6 <= n['start'] < c['end'] - 1e-6]
        orig = bloques[c['block']]['notes']
        assert len(dentro) == len(orig)
        for n, o in zip(dentro, orig):
            assert n['start'] - c['start'] == pytest.approx(o['start'])
            assert [n[k] for k in CAMPOS] == [o[k] for k in CAMPOS]


@pytest.mark.parametrize('quitado', ['b1', 'b2', 'b3'])
def test_eliminar_acorta_lo_que_duraba(quitado):
    E = edicion.crear(proyecto())
    dur = next(b['dur'] for b in E['blocks'] if b['id'] == quitado)
    A = con_orden(E, *[i for i in E['order'] if i != quitado])
    assert edicion.armar(E)['duration'] - A['duration'] == pytest.approx(dur)


def test_sin_notas_colgadas_ni_pedal_pisado_en_ningun_orden():
    E = edicion.crear(proyecto())
    indice = {b['id']: b['index'] for b in E['blocks']}
    for largo in range(1, 5):
        for orden in itertools.permutations(E['order'], largo):
            A = con_orden(E, *orden)
            for c, d in zip(A['chords'], A['chords'][1:]):
                if indice[d['block']] == indice[c['block']] + 1:
                    continue
                lim = c['end']
                assert not [n for n in A['notes'] if n['start'] < lim - 1e-6 and n['end'] > lim + 1e-6]
                assert pedal_en(A, lim - .01) == 0
            assert pedal_en(A, A['duration']) == 0
            assert max(n['end'] for n in A['notes']) <= A['duration'] + 1e-6
            assert all(n['end'] > n['start'] >= 0 for n in A['notes'])
            assert [n['id'] for n in A['notes']] == list(range(len(A['notes'])))
            tiempos = [s for s, _ in A['pedal']]
            assert tiempos == sorted(tiempos)


def test_los_consecutivos_no_se_cortan():
    A = con_orden(edicion.crear(proyecto()), 'b3', 'b1', 'b2')
    b1 = next(c for c in A['chords'] if c['block'] == 'b1')
    assert any(n['start'] < b1['end'] - 1e-6 and n['end'] > b1['end'] + .1 for n in A['notes'])


@pytest.mark.parametrize('corto', [0, 1, 3])
def test_los_cortos_se_unen_sin_perder_notas(corto):
    P = proyecto()
    durs = [.4 if k == corto else 2. for k in range(4)]
    P['notes'], P['chords'], t = [], [], INICIO
    for k, d in enumerate(durs):
        P['chords'].append(dict(start=t, end=t + d, name=f'X{k}', score=1))
        P['notes'] += [nota(len(P['notes']) + j, t, t + d - .05, p + k) for j, p in enumerate((48, 64, 67))]
        t += d
    E = edicion.crear(P)
    assert len(E['blocks']) == 3
    assert all(b['dur'] >= .6 for b in E['blocks'])
    assert sum(len(b['notes']) for b in E['blocks']) == 12
    unido = E['blocks'][min(corto, 2)]
    assert len(unido['notes']) == 6 and unido['name'] and not unido['name'].startswith('X')
    assert [b['index'] for b in E['blocks']] == [0, 1, 2]


def test_nota_adelantada_y_notas_previas():
    P = dict(pedal=[], key=dict(name='', sharps=False),
             chords=[dict(start=1., end=3., name='C'), dict(start=3., end=5., name='F')],
             notes=[nota(0, .2, .5, 60), nota(1, 1., 2., 64), nota(2, 2.97, 4., 65), nota(3, 3., 4., 69)])
    E = edicion.crear(P)
    assert [len(b['notes']) for b in E['blocks']] == [2, 2]
    assert E['blocks'][0]['dur'] == pytest.approx(2.77)  # hasta el ataque adelantado


def test_sin_acordes_queda_un_bloque():
    P = dict(proyecto(), chords=[])
    E = edicion.crear(P)
    assert len(E['blocks']) == 1 and len(E['blocks'][0]['notes']) == len(vivas(P))


def test_sin_notas_avisa():
    with pytest.raises(ValueError):
        edicion.crear(dict(proyecto(), notes=[]))


def test_notas_iguales_pisadas_se_separan():
    P = proyecto()
    P['notes'].append(nota(99, .7, 1.2, 48))
    ns = [n for n in edicion.armar(edicion.crear(P))['notes'] if n['pitch'] == 48]
    assert ns[0]['end'] < ns[1]['start']


@pytest.mark.parametrize('orden', [[], ['b1', 'nada'], ['b1'] * (edicion.MAXIMO + 1)])
def test_ordenes_invalidos(orden):
    with pytest.raises(ValueError):
        edicion.ordenar(edicion.crear(proyecto()), orden)


def test_duplicar_repite_el_bloque_entero():
    E = edicion.crear(proyecto())
    b2 = E['blocks'][1]
    A = con_orden(E, 'b1', 'b2', 'b2', 'b3', 'b4')
    assert A['duration'] - edicion.armar(E)['duration'] == pytest.approx(b2['dur'])
    assert [c['block'] for c in A['chords']] == ['b1', 'b2', 'b2', 'b3', 'b4']
    assert len({n['id'] for n in A['notes']}) == len(A['notes'])
    for c in A['chords'][1:3]:
        dentro = [n for n in A['notes'] if c['start'] - 1e-6 <= n['start'] < c['end'] - 1e-6]
        assert [n['start'] - c['start'] for n in dentro] == pytest.approx([n['start'] for n in b2['notes']])
        assert [[n[k] for k in CAMPOS] for n in dentro] == [[n[k] for k in CAMPOS] for n in b2['notes']]
    lim = A['chords'][1]['end']  # entre las dos copias hay un corte
    assert not [n for n in A['notes'] if n['start'] < lim - 1e-6 and n['end'] > lim + 1e-6]
    assert pedal_en(A, lim - .01) == 0


def test_no_modifica_lo_que_recibe():
    P = proyecto()
    antes = copy.deepcopy(P)
    E = edicion.crear(P)
    assert P == antes
    E2 = edicion.ordenar(E, ['b4', 'b1'])
    copia, copia2 = copy.deepcopy(E), copy.deepcopy(E2)
    edicion.armar(E)
    edicion.armar(E2)
    assert E == copia and E2 == copia2
    assert E['order'] == ['b1', 'b2', 'b3', 'b4']


def patron(voces=4, tiempos=1., nombre='x', golpes=None):
    """Por defecto, todas las voces en el tiempo y la más grave otra vez en la mitad."""
    golpes = golpes if golpes is not None else [(v, 0.) for v in range(voces)] + [(0, .5)]
    return dict(name=nombre, voices=voces, beats=tiempos, example=list(range(48, 48 + voces)),
                hits=[dict(voice=v, at=a, dur=.5, hand='I' if v == 0 else 'D') for v, a in golpes])


def copia(alturas=(48, 64, 67), nombre='C', dur=2., bpm=60):
    ns = [nota(i, i * .01, 1.5, p, hand='I' if i == 0 else 'D', finger=i % 5 + 1) for i, p in enumerate(alturas)]
    P = dict(notes=ns, chords=[dict(start=0., end=dur, name=nombre)], pedal=[], key=dict(name='', sharps=False))
    E = edicion.crear(P)
    E['blocks'][0]['dur'] = dur
    return edicion.completar(E, bpm)


def con_patron(E, p, **kw):
    return edicion.armar(edicion.ordenar(E, E['order'], [p] * len(E['order']), **kw))


@pytest.mark.parametrize('alturas, voces, esperado', [
    ((48, 64, 67), 3, [48, 64, 67]),
    ((48, 64, 67), 4, [36, 48, 64, 67]),            # el bajo una octava abajo
    ((48, 64, 67), 6, [36, 48, 64, 67, 76, 79]),    # y después, otras voces arriba
    ((48, 55, 64, 67), 3, [48, 64, 67]),            # sobran: quedan los extremos
    ((48, 52, 55, 60, 64), 3, [48, 55, 64]),
    ((48, 52, 55, 60, 64), 5, [48, 52, 55, 60, 64]),
    ((36, 48, 52, 55, 60, 64, 67), 4, [36, 52, 60, 67]),
    ((24, 64, 67), 4, [24, 64, 67, 76]),
    ((21, 64, 67), 4, [21, 64, 67, 76]),            # no hay más abajo del piano
])
def test_las_voces_del_patron(alturas, voces, esperado):
    A = con_patron(copia(alturas, 'C' if alturas[0] != 21 else 'Am7'), patron(voces))
    primeras = [n for n in A['notes'] if n['start'] < .4]
    assert sorted(n['pitch'] for n in primeras) == esperado
    assert {n['vel'] for n in A['notes']} == {edicion.FUERZA}


def test_las_notas_de_paso_no_son_voces():
    assert sorted({n['pitch'] for n in con_patron(copia((48, 62, 64, 67)), patron(3))['notes']}) == [48, 64, 67]
    assert sorted({n['pitch'] for n in con_patron(copia((49, 62), 'C'), patron(2))['notes']}) == [49, 62]


def test_la_mano_es_del_patron_y_el_dedo_del_bloque():
    A = con_patron(copia((48, 64, 67)), patron(4))
    primeras = {n['pitch']: (n['hand'], n['finger']) for n in A['notes'] if n['start'] == 0}
    assert primeras == {36: ('I', None), 48: ('D', None), 64: ('D', 2), 67: ('D', 3)}


def test_repite_hasta_llenar_y_corta_en_el_limite():
    p = patron(3, 1.5, golpes=[(0, 0.), (1, .5), (2, 1.)])
    A = con_patron(copia(dur=4.4), p)  # 4 tiempos a 60
    assert A['duration'] == 4
    assert [(n['start'], n['pitch']) for n in A['notes']] == [
        (0, 48), (.5, 64), (1, 67), (1.5, 48), (2, 64), (2.5, 67), (3, 48), (3.5, 64)]
    largo = patron(3, 8., golpes=[(0, 0.)])
    largo['hits'][0]['dur'] = 8.
    assert [n['end'] for n in con_patron(copia(dur=2.), largo)['notes']] == [2]
    assert con_patron(copia(dur=.3), p)['duration'] == 1  # nunca menos de un tiempo


def test_a_otro_bpm_el_ritmo_es_el_mismo():
    a, b = (con_patron(copia(), patron(3), bpm=x) for x in (60, 120))
    assert b['duration'] == a['duration'] / 2
    assert [(n['start'] / 2, n['pitch']) for n in a['notes']] == [(n['start'], n['pitch']) for n in b['notes']]


def test_pedal_de_un_bloque_con_patron():
    a = con_patron(copia(), patron(3))
    assert a['pedal'] == [[.04, 127], [pytest.approx(1.98), 0]]
    assert con_patron(copia(), patron(3), pedal=False)['pedal'] == []


def test_un_bloque_con_patron_corta_lo_que_viene_y_lo_que_sigue():
    E = edicion.completar(edicion.crear(proyecto()), 60)
    A = edicion.armar(edicion.ordenar(E, E['order'], [None, patron(3), None, None]))
    for c in A['chords'][:2]:
        lim = c['end']
        assert not [n for n in A['notes'] if n['start'] < lim - 1e-6 and n['end'] > lim + 1e-6]
        assert pedal_en(A, lim - .01) == 0
    tercero = A['chords'][2]['end']  # entre dos bloques sin patrón seguidos no hay corte
    assert [n for n in A['notes'] if n['start'] < tercero - 1e-6 and n['end'] > tercero + .1]


def test_un_patron_va_en_una_sola_aparicion_del_bloque():
    E = edicion.completar(edicion.crear(proyecto()), 60)
    A = edicion.armar(edicion.ordenar(E, ['b1', 'b1'], [None, patron(3)]))
    a, b = ([n['vel'] for n in A['notes'] if c['start'] <= n['start'] < c['end']] for c in A['chords'])
    assert a != b and set(b) == {edicion.FUERZA}


def test_sin_patrones_y_al_tempo_original_no_cambia_nada():
    E = edicion.ordenar(edicion.crear(proyecto()), ['b3', 'b1', 'b2', 'b2'])
    assert edicion.armar(edicion.completar(E, 97)) == edicion.armar(E)


def test_otro_tempo_escala_los_bloques_sin_patron():
    E = edicion.completar(edicion.crear(proyecto()), 80)
    a, b = edicion.armar(E), edicion.armar(edicion.ordenar(E, E['order'], E['applied'], bpm=160))
    assert b['duration'] == pytest.approx(a['duration'] / 2)
    assert [n['start'] * 2 for n in b['notes']] == pytest.approx([n['start'] for n in a['notes']])
    assert [s * 2 for s, _ in b['pedal'][:3]] == pytest.approx([s for s, _ in a['pedal'][:3]])


def test_una_copia_de_antes_abre_bien():
    E = edicion.crear(proyecto())
    assert not {'source_bpm', 'bpm', 'pedal', 'applied'} & set(E)
    C = edicion.completar(E, 90)
    assert (C['source_bpm'], C['bpm'], C['pedal'], C['applied']) == (90, 90, True, [None] * 4)
    assert edicion.completar(dict(C, bpm=60), 120)['source_bpm'] == 90
    assert patrones.estimar(E) in range(30, 241)


@pytest.mark.parametrize('kw', [dict(applied=[None]), dict(bpm=29), dict(bpm=241)])
def test_cambios_invalidos(kw):
    E = edicion.crear(proyecto())
    with pytest.raises(ValueError):
        edicion.ordenar(E, E['order'], **kw)


def test_aplicar_no_modifica_lo_que_recibe():
    E, p = edicion.completar(edicion.crear(proyecto()), 60), patron(5)
    antes = copy.deepcopy((E, p))
    con_patron(E, p, bpm=100, pedal=False)
    assert (E, p) == antes


def test_el_midi_de_una_copia_lleva_su_bpm(tmp_path):
    import pretty_midi
    A = con_patron(copia(), patron(3), bpm=110)
    engine.write_midi(A, tmp_path / 'c.mid', bpm=110)
    engine.write_midi(A, tmp_path / 'r.mid')
    c, r = (pretty_midi.PrettyMIDI(str(tmp_path / f)) for f in ('c.mid', 'r.mid'))
    assert c.get_tempo_changes()[1][0] == pytest.approx(110, abs=.01)
    assert r.get_tempo_changes()[1][0] == pytest.approx(120)
    starts = sorted(n.start for i in c.instruments for n in i.notes)
    assert starts == pytest.approx([n['start'] for n in A['notes']], abs=.005)
