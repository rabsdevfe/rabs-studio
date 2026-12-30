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
También se puede cambiar el BPM. "Volver al inicio" repone el orden, el BPM y el pedal, y quita los patrones.
Para elegir varios, arrastrá por la franja de arriba de los acordes, o hacé clic con Shift (un tramo) o Cmd (de a uno).

Las copias quedan en `ediciones/` y aparecen en la biblioteca, debajo de los reels. Las que quitás pasan a `ediciones/_papelera/`.

## Patrones

Un patrón dice qué voz del acorde suena, en qué momento, cuánto dura y con qué mano. Se guarda en tiempos musicales, así se adapta a cualquier BPM.

1. En un reel, el botón "Patrones" muestra el tempo propuesto. Escuchalo con metrónomo, corregilo y tocá "Confirmar tempo".
   - "Pulso" es la separación real entre notas que se detectó. Si el automático no calza, elegí otro.
   - "Mitad", "Doble" y "Notas por tiempo" cambian solo la figura: el pulso es el mismo.
2. Abajo aparecen los patrones que se encontraron. Con el tempo confirmado se pueden guardar.
3. En Editar, elegí uno o más acordes y tocá "Aplicar", o "Aplicar a todos". El patrón va en esa aparición del acorde: un duplicado tiene el suyo.
   Al duplicar un acorde se copia su patrón, y después son independientes.

Un acorde con patrón dura una cantidad entera de tiempos. "Pedal" prende o apaga el pedal de esos acordes; los demás conservan el del reel.

Los patrones quedan en `patrones/` y se listan en la biblioteca. Los que quitás pasan a `patrones/_papelera/`. Las copias guardan su propio patrón, así que quitarlo de la lista no las cambia.
El tempo confirmado de cada reel queda en `proyectos/<reel>/tempo.json`.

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
| `edicion.py` | Arma las copias en bloques de acorde y la música según su orden, patrones, BPM y pedal |
| `patrones.py` | Detecta el pulso y los patrones con que se tocan los acordes |
| `server.py` | Descarga reels y atiende a la pantalla (`web/`) |

Los tiempos de las notas siguen el audio. Para ubicarlas en la imagen se suma `lag`.

En `web/`, `app.js` tiene la biblioteca y la pantalla del reel; `editar.js`, la pantalla Editar; `patrones.js`, el panel y la lista de patrones.

## Pruebas

    .venv/bin/python -m pytest -q
