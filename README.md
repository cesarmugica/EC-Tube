# EC-Tube

Descarga **audio y video** de YouTube (y de los demás sitios que soporta yt-dlp) en Windows, con una ventana sencilla: pegas el enlace, eliges formato y calidad, y listo.

- **Audio:** MP3 (128, 192 o 320 kbps), M4A (calidad original) o WAV. Con portada, título y artista dentro del archivo.
- **Video:** MP4 de 360p a 4K. Hasta 1080p usa H.264, que se reproduce en cualquier lado.
- Varias descargas a la vez, con progreso, cancelar y reintentar.
- **✂ Editor de audio y video**: ves la onda del audio (silencios, bajadas de volumen), marcas tramos de una o varias canciones o videos y los unes en el orden que quieras. En video puedes dejar su audio, quitarlo o ponerle otra pista de audio. Escuchas el resultado antes de guardarlo y puedes quitarle la voz o la música. Guarda una copia «(edición)» en la carpeta de editados y no toca los originales.
- **🔊 Sonidos encima**: aplausos, «boing», risas, fanfarrias… (63 de fábrica) o **tus propios sonidos** (⭐ Mis sonidos). Suenan encima del audio o del video sin cortarlo; los mueves arrastrándolos en la línea de tiempo y puedes recortarlos, repetirlos y cambiarles el volumen.
- **🎙 Grabar voz**: graba una narración con el micrófono (o usa un audio tuyo), ponle un efecto de voz si quieres (tono, graves, agudos, eco, radio, volumen parejo; con ajustes listos y los tuyos guardados con nombre) y queda en ⭐ Mis sonidos para ponerla encima de tu edición, más una copia WAV.
- **🎬 Animaciones encima (video)**: personajes del banco de animaciones EC-Tube con tu texto en el letrero, efectos, cintillos de texto o tus propias animaciones (GIF, WebP, WebM…). Las mueves y cambias de tamaño en un lienzo con el cuadro del video, y eliges cuándo salen y cuánto duran en la línea de tiempo. El banco se baja aparte y EC-Tube avisa cuando hay uno nuevo.
- **🎵 / 🎤 Separar:** en el editor puedes guardar **solo la música** (sin voz, para cantar encima) o **solo la voz** (sin música). Usa el modelo MDX-Net «Kim Vocal 2» de [UVR](https://github.com/TRvlvr/model_repo) con ONNX Runtime + DirectML (tarjeta de video NVIDIA/AMD/Intel, o procesador).
- **💬 Subtítulos:** pon subtítulos (en bloques, como en las películas) a cualquier video: con tu guion marcando los tiempos con la espaciadora, con los subtítulos que YouTube ya tiene, abriendo un .srt, o **🤖 automático**: EC-Tube escucha el audio y los escribe (con [faster-whisper](https://github.com/SYSTRAN/faster-whisper), en tu PC). Varias fuentes y estilos (amarillo con orilla negra, negro con orilla amarilla, con caja…). Guarda el video con los subtítulos pegados y su .srt.
- **🎤 Karaoke:** escribe la letra, márcala con la espaciadora mientras suena la música y crea un video (16:9 o 9:16) con la letra iluminándose sobre el video original, una imagen o un degradado.
- **🎵 Reproductor** tipo Winamp con varias listas guardadas, tomando canciones de las carpetas de descargas y de editados.
- Listas de reproducción completas (opcional), en una carpeta con el nombre de la lista.
- El motor (yt-dlp) se actualiza solo una vez al día, para que siga funcionando cuando YouTube cambia algo. También hay un botón **Actualizar motor**.
- Se cierra solo cuando cierras la ventana y no hay descargas pendientes.
- En **español o inglés** (🌐 en la app; también se elige en el instalador).

## Instalar

1. Descarga `EC-Tube-Setup-x.y.z.exe` de [Releases](../../releases/latest) y ejecútalo (no pide permisos de administrador).
2. Abre **EC-Tube** desde el escritorio.

Todo se guarda por defecto en tu carpeta de usuario, en `EC-Tube Outputs`: `MUSIC\Downloaded` y `MUSIC\Edited`, `VIDEO\Downloaded` y `VIDEO\Edited`, `KARAOKE\Downloaded` y `KARAOKE\Edited` (ahí quedan los videos de karaoke). Cada carpeta se cambia con **Cambiar…**.

## Cómo está hecho

- `src/ectube_server.py`: servidor local (solo `127.0.0.1:8791`) que maneja la cola y corre `yt-dlp.exe`.
- `src/web/index.html`: la ventana (se abre con Edge en modo aplicación).
- `windows/build.ps1` + `windows/ectube.iss`: GitHub Actions descarga yt-dlp, Deno y FFmpeg, compila con PyInstaller y arma el instalador con Inno Setup. Cada versión nueva de `APP_VERSION` publica un Release.
- Datos: `%LOCALAPPDATA%\EC-Tube` (`config.json`, `bin\yt-dlp.exe`, `logs\ectube.log`).

## Componentes

- [yt-dlp](https://github.com/yt-dlp/yt-dlp) (Unlicense) — descargas.
- [Deno](https://deno.com) (MIT) — yt-dlp lo usa para resolver los retos de YouTube.
- [FFmpeg](https://ffmpeg.org) (GPL, build de gyan.dev) — conversión y unión de audio y video.
- Sonidos de fábrica (🔊 Sonidos encima): **CC0 / dominio público** — [Meta Open Sound](https://github.com/facebookincubator/meta-open-sound), [Kenney](https://kenney.nl), [OpenGameArt](https://opengameart.org) y algunos sintetizados especialmente (también CC0). Los sonidos que cada quien agrega son responsabilidad de quien los usa.

Uso personal. Descarga solo contenido tuyo, libre o con permiso de sus autores; los términos de YouTube no permiten descargar fuera de su app.
