import json
import subprocess
import cv2
import numpy as np


def frames(path, tmp, max_side=1280, fps=30):
    """Cuadros a ritmo constante: el cuadro i corresponde al segundo i / fps."""
    info = json.loads(subprocess.check_output([
        'ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries',
        'stream=width,height:stream_side_data=rotation', '-of', 'json', str(path)]))['streams'][0]
    w, h = info['width'], info['height']
    if any(abs(int(s.get('rotation', 0))) == 90 for s in info.get('side_data_list', [])):
        w, h = h, w
    s = min(1, max_side / max(w, h))
    w, h = int(w * s) // 2 * 2, int(h * s) // 2 * 2
    # los cuadros van a un archivo temporal: un reel de un minuto ocupa varios GB
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', str(path), '-vf', f'fps={fps},scale={w}:{h}',
                    '-f', 'rawvideo', '-pix_fmt', 'bgr24', str(tmp)], check=True)
    return np.memmap(tmp, np.uint8, 'r+').reshape(-1, h, w, 3)


def audio(path, out):
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', str(path), '-vn', '-ac', '2', '-ar', '44100', str(out)], check=True)
