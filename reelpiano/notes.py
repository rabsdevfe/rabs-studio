import subprocess
import sys


def transcribe(wav, mid):
    """Audio -> notas y pedal con Transkun."""
    code = ("import torch\n"
            "if not hasattr(torch.jit,'script'): torch.jit.script=lambda f=None,*a,**k: f if f is not None else (lambda g:g)\n"
            "from transkun.transcribe import main; main()")
    r = subprocess.run([sys.executable, '-c', code, str(wav), str(mid)], capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError('No se pudo transcribir el audio: ' + r.stderr[-600:])
    import pretty_midi
    m = pretty_midi.PrettyMIDI(str(mid))
    ins = m.instruments[0] if m.instruments else None
    if not ins or not ins.notes:
        raise RuntimeError('No se detectaron notas de piano en el audio')
    ns = sorted(ins.notes, key=lambda n: (n.start, n.pitch))
    notes = [dict(id=i, start=round(float(n.start), 4), end=round(float(n.end), 4), pitch=int(n.pitch), vel=int(n.velocity))
             for i, n in enumerate(ns)]
    pedal = [(round(float(c.time), 4), int(c.value)) for c in ins.control_changes if c.number == 64]
    return notes, pedal
