import copy

import numpy as np
import pytest

from reelpiano import patrones

C = (48, 52, 55, 60, 64)
CELULA = [[0, 2, 4], [1, 3]]  # voces que suenan en cada paso


def tocar(celda, paso, veces, alturas=C, desde=.25, variacion=0., giro=0, semilla=1):
    """Notas de una célula repetida. `variacion` corre cada ataque hasta esos segundos."""
    r = np.random.default_rng(semilla)
    ns = []
    for i in range(veces * len(celda)):
        for v in celda[(i + giro) % len(celda)]:
            s = desde + i * paso + r.uniform(-variacion, variacion)
            ns.append(dict(start=s, end=s + .9 * paso, pitch=alturas[v], vel=60, ghost=False,
                           hand='I' if v < 2 else 'D', finger=None))
    return ns


def acorde(nombre, inicio, fin):
    return dict(name=nombre, start=inicio, end=fin)


def forma(p, k):
    """Golpes del patrón como (voz, paso)."""
    return {(h['voice'], round(h['at'] * k)) for h in p['hits']}


def esperada(celda):
    return {(v, i) for i, vs in enumerate(celda) for v in vs}


def test_detecta_una_celula_con_variacion():
    D = patrones.detectar(tocar(CELULA, .197, 16, variacion=.015), [acorde('C', .25, 6.6)])
    assert D['step'] == pytest.approx(.197, abs=.002)
    assert (D['bpm'], D['k']) == (76, 4)
    p, = D['patterns']
    assert (p['voices'], p['beats'], p['whole']) == (5, .5, False)
    assert forma(p, 4) == esperada(CELULA)
    assert {h['hand'] for h in p['hits'] if h['voice'] < 2} == {'I'}
    assert {h['dur'] for h in p['hits']} == {.25}
    assert p['example'] == list(C)


def test_la_version_rotada_es_el_mismo_patron():
    paso = .197
    ns = tocar(CELULA, paso, 8, variacion=.015) + tocar(CELULA, paso, 8, desde=.25 + 16 * paso, giro=1, variacion=.015)
    D = patrones.detectar(ns, [acorde('C', .25, .25 + 16 * paso), acorde('C', .25 + 16 * paso, 9.)])
    p, = D['patterns']
    assert len(p['chords']) == 2
    assert forma(p, 4) == esperada(CELULA)


def test_repetir_una_voz_interna_no_cambia_el_patron():
    otra = [[0, 2, 4], [1, 2, 3]]
    ns = tocar(CELULA, .2, 8) + tocar(CELULA, .2, 8, desde=3.45) + tocar(otra, .2, 8, desde=6.65)
    D = patrones.detectar(ns, [acorde('C', .25, 3.45), acorde('C', 3.45, 6.65), acorde('C', 6.65, 9.85)])
    p, = D['patterns']
    assert len(p['chords']) == 3 and forma(p, 4) == esperada(CELULA)


def test_la_misma_celula_a_dos_velocidades_da_los_mismos_tiempos():
    a, b = (patrones.detectar(tocar(CELULA, p, 16), [acorde('C', .25, .25 + 32 * p)]) for p in (.2, .23))
    assert a['k'] == b['k'] and a['bpm'] != b['bpm']
    assert [{k: x[k] for k in ('voices', 'beats', 'hits')} for x in a['patterns']] == \
           [{k: x[k] for k in ('voices', 'beats', 'hits')} for x in b['patterns']]


def test_un_acorde_sin_repeticion_devuelve_el_gesto_completo():
    gesto = [[0], [1], [2], [], [3, 4], [], [0], [2]]
    D = patrones.detectar(tocar(gesto, .3, 1), [acorde('C', .25, 2.65)])
    p, = D['patterns']
    assert p['whole'] and p['f1'] == 1
    assert forma(p, D['k']) == esperada(gesto)
    assert p['beats'] == len(gesto) / D['k']


def test_el_acorde_entero_tiene_hasta_16_pasos():
    golpes = {(v % 3, v * v % 41) for v in range(12)}
    hits, largo, _, entero = patrones.celula(golpes, 41)
    assert entero and largo == 16 and hits == {h for h in golpes if h[1] < 16}


def test_los_ataques_que_no_caen_en_el_pulso_subdividen_el_paso():
    ns = tocar(CELULA, .4, 16) + tocar([[0], [2], [4]], .2, 2, desde=13.05)
    D = patrones.detectar(ns, [acorde('C', .25, 13.05), acorde('C', 13.05, 14.25)])
    assert D['step'] == pytest.approx(.4, abs=.003)
    assert sorted(c['sub'] for p in D['patterns'] for c in p['chords']) == [1, 2]


def test_las_voces_que_el_patron_nunca_toca_se_quitan():
    con_grave = (43,) + C
    otra = [[1, 3, 5], [2, 4]]
    ns = tocar(CELULA, .2, 8) + tocar(otra, .2, 8, alturas=con_grave, desde=3.45)
    ns.append(dict(ns[0], pitch=43, start=4.05, end=4.2))  # suena una sola vez
    D = patrones.detectar(ns, [acorde('C', .25, 3.45), acorde('C', 3.45, 6.65)])
    p, = D['patterns']
    assert p['voices'] == 5 and len(p['chords']) == 2 and forma(p, 4) == esperada(CELULA)


def test_ofrece_otros_pulsos_y_acepta_el_elegido():
    ns, A = tocar(CELULA, .2, 16), [acorde('C', .25, 6.65)]
    D = patrones.detectar(ns, A)
    assert D['pulses'][0] == D['step'] and len(D['pulses']) == len(set(D['pulses'])) <= 6
    E = patrones.detectar(ns, A, paso=.1)
    assert E['step'] == .1 and E['pulses'] == D['pulses'] and E['patterns'][0]['cell'] == 4


def test_descarta_las_notas_de_paso():
    ns = [dict(pitch=p) for p in (48, 52, 55, 62, 65, 65)]
    assert patrones.voces(ns, 'C') == [48, 52, 55, 65]  # el re suena una vez; el fa, dos
    assert patrones.voces(ns, 'Dm/C') == [48, 62, 65]
    assert patrones.voces([dict(pitch=p) for p in (49, 56, 60, 65, 66)], 'C#maj7') == [49, 56, 60, 65]


@pytest.mark.parametrize('fin, ns, motivo', [(.7, C, 'corto'), (3., C[:2], 'pocas notas')])
def test_ignora_acordes_cortos_o_de_pocas_notas(fin, ns, motivo):
    notas = tocar([list(range(len(ns)))], .2, 2, alturas=ns)
    notas += tocar(CELULA, .2, 8, desde=fin)
    D = patrones.detectar(notas, [acorde('C', .25, fin), acorde('C', fin, 9.)])
    assert [(i['index'], i['reason']) for i in D['skipped']] == [(0, motivo)]
    assert [c['index'] for p in D['patterns'] for c in p['chords']] == [1]


def test_no_usa_las_notas_descartadas():
    ns = tocar(CELULA, .2, 16)
    ruido = dict(ns[0], start=.33, end=.4, pitch=90, ghost=True)
    A = [acorde('C', .25, 6.65)]
    assert patrones.detectar(ns + [ruido], A) == patrones.detectar(ns, A)


@pytest.mark.parametrize('paso, largos, tiempo', [
    (.197, [2, 2], (76, 4)), (.38, [2], (79, 2)), (.171, [6, 12, 2], (117, 3)), (.6, [], (100, 1))])
def test_propone_el_tempo(paso, largos, tiempo):
    assert patrones.tempo(paso, largos) == tiempo


def test_los_pasos_por_tiempo_confirmados_cambian_los_tiempos():
    ns, A = tocar(CELULA, .2, 16), [acorde('C', .25, 6.65)]
    D = patrones.detectar(ns, A, k=2)
    assert (D['bpm'], D['k'], D['patterns'][0]['beats']) == (150, 2, 1.)


def test_sin_notas_no_hay_patrones():
    assert patrones.detectar([], [])['patterns'] == []


def test_no_modifica_lo_que_recibe():
    ns, A = tocar(CELULA, .197, 16, variacion=.015), [acorde('C', .25, 6.6)]
    antes = copy.deepcopy((ns, A))
    patrones.detectar(ns, A)
    assert (ns, A) == antes
