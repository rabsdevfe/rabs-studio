import cv2
import numpy as np


def detect(frames, progress=lambda x: None):
    """Por cuadro: {'D': 21x2, 'I': 21x2}. 'D' es la mano derecha."""
    import mediapipe as mp
    h, w = frames[0].shape[:2]
    out = []
    with mp.solutions.hands.Hands(max_num_hands=2, min_detection_confidence=.4, min_tracking_confidence=.4) as M:
        for i, f in enumerate(frames):
            r = M.process(cv2.cvtColor(f, cv2.COLOR_BGR2RGB))
            fr = {}
            for lm, hd in zip(r.multi_hand_landmarks or [], r.multi_handedness or []):
                c = hd.classification[0]
                # MediaPipe supone imagen espejada (selfie): acá es al revés
                side = 'D' if c.label == 'Left' else 'I'
                p = np.float32([(l.x * w, l.y * h) for l in lm.landmark])
                if side not in fr or c.score > fr[side][0]:
                    fr[side] = (c.score, p)
            out.append({k: v[1] for k, v in fr.items()})
            if i % 30 == 0:
                progress(i / len(frames))
    # completa huecos cortos
    for side in 'DI':
        have = [i for i, f in enumerate(out) if side in f]
        if len(have) < .05 * len(out):  # aparición espuria
            for f in out:
                f.pop(side, None)
            continue
        for a, b in zip(have, have[1:]):
            if 1 < b - a <= 12:
                for i in range(a + 1, b):
                    t = (i - a) / (b - a)
                    out[i][side] = out[a][side] * (1 - t) + out[b][side] * t
    return out
