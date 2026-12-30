# ReelPiano

Convierte un reel de piano en un proyecto editable: notas, manos, dedos, acordes y MIDI.

## Abrir la app

    ./ReelPiano.command

O doble clic en `ReelPiano.command` desde Finder. La primera vez instala lo que falta.
Se abre en http://localhost:8377 y solo funciona en esta Mac. Para cerrarla, cerrá la ventana de Terminal.

Los reels analizados quedan en `proyectos/`. Los que quitás pasan a `proyectos/_papelera/`.

## Editar

El botón "Editar" de un reel crea una copia y la abre sin video, para cambiar el orden de los acordes, duplicarlos o eliminarlos.
El reel original no cambia. Los acordes de menos de 0,6 s se unen a su vecino. Cada cambio se guarda solo.
Para elegir varios, arrastrá por la franja de arriba de los acordes, o hacé clic con Shift (un tramo) o Cmd (de a uno).

Las copias quedan en `ediciones/` y aparecen en la biblioteca, debajo de los reels. Las que quitás pasan a `ediciones/_papelera/`.

## Atajos

Espacio reproduce, R repite, flechas izquierda y derecha avanzan (con Shift, más rápido).
Con una nota elegida: 1 a 5 cambian el dedo, flechas arriba y abajo la altura, Borrar la descarta. Cmd+Z deshace.

En Editar, con uno o más acordes elegidos: Alt con flecha izquierda o derecha los mueve, Cmd+D los duplica, Supr o Borrar los elimina.
Cmd+A elige todos. Doble clic en uno lo repite. Cmd+Z deshace y Cmd+Shift+Z rehace.

## Solo el motor

    ./analizar.sh ~/Desktop/reel.mp4

## Partes

| Archivo | Qué hace |
|---|---|
| `notes.py` | Escucha el audio y saca notas, intensidad y pedal (Transkun) |
| `hands.py` | Ubica las manos y los dedos (MediaPipe) |
| `keyboard.py` | Encuentra las teclas y sigue la cámara; acepta teclas marcadas a mano |
| `fuse.py` | Mide el desfase imagen-sonido y asigna mano y dedo a cada nota |
| `chords.py` | Separa y nombra los acordes |
| `engine.py` | Une todo y guarda el proyecto |
| `edicion.py` | Arma las copias en bloques de acorde y la música según su orden |
| `server.py` | Descarga reels y atiende a la pantalla (`web/`) |

Los tiempos de las notas siguen el audio. Para ubicarlas en la imagen se suma `lag`.

En `web/`, `app.js` tiene la biblioteca y la pantalla del reel; `editar.js`, la pantalla Editar.

## Pruebas

    .venv/bin/python -m pytest -q
