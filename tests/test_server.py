"""Las funciones de la API, con las carpetas de la app apuntadas a un directorio temporal."""
import json

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from reelpiano import edicion, server
from tests.test_patrones import CELULA, acorde, tocar

PID = 'reel-test'


@pytest.fixture
def reel(tmp_path, monkeypatch):
    for name, d in (('DATA', 'proyectos'), ('EDITS', 'ediciones'), ('PATRONES', 'patrones'),
                    ('TRASH', 'proyectos/_papelera'), ('EDITS_TRASH', 'ediciones/_papelera')):
        monkeypatch.setattr(server, name, tmp_path / d)
    monkeypatch.setattr(server, 'state', {})
    out = tmp_path / 'proyectos' / PID
    out.mkdir(parents=True)
    (tmp_path / 'ediciones').mkdir()
    ns = [dict(n, id=i, conf=1, doubt=False, finger=1) for i, n in enumerate(tocar(CELULA, .2, 16))]
    P = dict(notes=ns, chords=[acorde('C', .25, 3.45), acorde('C', 3.45, 6.65)], pedal=[],
             key=dict(name='Do mayor', sharps=False), duration=6.7)
    (out / 'proyecto.json').write_text(json.dumps(P))
    (out / 'info.json').write_text(json.dumps(dict(id=PID, title='Prueba', created=1, link=None)))
    return out


def cambios(E, **kw):
    return server.Changes(**dict(dict(order=E['order'], applied=E['applied'], bpm=E['bpm'], pedal=E['pedal']), **kw))


def test_confirmar_el_tempo_y_guardar_un_patron(reel):
    D = server.ver_patrones(PID, None)
    assert (D['tempo']['bpm'], D['tempo']['k'], D['tempo']['confirmed']) == (75, 4, False)
    nuevo = server.NewPattern(pid=PID, chord=0, name='Base')
    with pytest.raises(HTTPException) as e:
        server.guardar_patron(nuevo)
    assert e.value.status_code == 409
    server.confirmar_tempo(PID, server.Tempo(bpm=150, k=2, step=D['tempo']['step']))
    D = server.ver_patrones(PID, None)
    assert D['tempo'] == dict(bpm=150, k=2, step=D['tempo']['step'], confirmed=True)
    assert server.ver_patrones(PID, D['tempo']['step'])['tempo']['confirmed']
    otro = server.ver_patrones(PID, .1)['tempo']
    assert not otro['confirmed'] and otro['step'] == .1
    p = server.guardar_patron(nuevo)
    assert p['beats'] == 1 and p['source'] == dict(pid=PID, title='Prueba', chord='C')
    assert [x['name'] for x in server.biblioteca_patrones()] == ['Base']
    assert server.biblioteca_patrones()[0]['bpm'] == 150
    server.renombrar_patron(p['id'], server.Name(name='Otro'))
    assert server.biblioteca_patrones()[0]['name'] == 'Otro'
    server.quitar_patron(p['id'])
    assert server.biblioteca_patrones() == [] and (server.PATRONES / '_papelera' / f"{p['id']}.json").exists()


@pytest.mark.parametrize('mid', ['../x', 'nada-nada', 'a/b', ''])
def test_un_patron_que_no_esta(reel, mid):
    with pytest.raises(HTTPException):
        server.quitar_patron(mid)


@pytest.mark.parametrize('malo', [dict(bpm=29, k=2), dict(bpm=241, k=2), dict(bpm=90, k=5), dict(bpm=90, k=0),
                                  dict(bpm=float('nan'), k=2), dict(bpm=90, k=2, step=5)])
def test_tempos_invalidos(malo):
    with pytest.raises(ValidationError):
        server.Tempo(**malo)


@pytest.mark.parametrize('cambio', [dict(beats=0), dict(voices=0), dict(hits=[]),
                                    dict(hits=[dict(voice=3, at=0, dur=1, hand='D')]),
                                    dict(hits=[dict(voice=0, at=1, dur=1, hand='D')])])
def test_patrones_invalidos(cambio):
    with pytest.raises(ValidationError):
        server.Pattern(**dict(dict(name='x', voices=3, beats=1, example=[48],
                                   hits=[dict(voice=0, at=0, dur=1, hand='D')]), **cambio))


def test_la_copia_guarda_su_propio_patron(reel):
    server.confirmar_tempo(PID, server.Tempo(bpm=75, k=4))
    p = server.guardar_patron(server.NewPattern(pid=PID, chord=0, name='Base'))
    eid = server.copiar(PID)['id']
    E = server.ver_edicion(eid)
    assert (E['source_bpm'], E['bpm'], E['pedal'], E['applied']) == (75, 75, True, [None, None])
    E = server.cambiar_edicion(eid, cambios(E, order=['b1', 'b2', 'b1'], applied=[server.Pattern(**p), None, None], bpm=100))
    assert [x and x['name'] for x in E['applied']] == ['Base', None, None]
    server.quitar_patron(p['id'])
    assert server.ver_edicion(eid)['project'] == E['project']
    assert server.probar_patron(eid, server.Trial(index=1, pattern=p, bpm=100))['notes']
    with pytest.raises(HTTPException):
        server.cambiar_edicion(eid, cambios(E, applied=[None]))
    assert server.midi_edicion(eid).body[:4] == b'MThd'


def test_una_copia_de_antes_usa_el_tempo_del_reel(reel):
    E = edicion.crear(json.loads((reel / 'proyecto.json').read_text()))
    viejo = dict(E, id='vieja-0001', title='Vieja', created=1, source=dict(pid=PID, title='Prueba'))
    (server.EDITS / 'vieja-0001.json').write_text(json.dumps(viejo))
    assert server.ver_edicion('vieja-0001')['bpm'] == 75
    server.confirmar_tempo(PID, server.Tempo(bpm=88, k=3))
    assert server.ver_edicion('vieja-0001')['source_bpm'] == 88
    assert server.ediciones()[0]['title'] == 'Vieja'
    reel.rename(reel.parent / 'otro')  # el reel ya no está
    assert server.ver_edicion('vieja-0001')['bpm'] == 75
