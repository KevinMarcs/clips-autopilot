<p align="center">
  <img src="assets/banner.svg" alt="clips-autopilot: long video in, vertical clips with captions out" width="760">
</p>

<p align="center">
  <a href="https://github.com/KevinMarcs/clips-autopilot/actions/workflows/ci.yml"><img alt="CI: Windows, Ubuntu" src="https://github.com/KevinMarcs/clips-autopilot/actions/workflows/ci.yml/badge.svg"></a>
  <a href="LICENSE"><img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-blue"></a>
  <img alt="Python 3, tested with 3.12" src="https://img.shields.io/badge/python-3%20(tested%203.12)-3776ab">
  <img alt="Platforms: Windows, Linux" src="https://img.shields.io/badge/platform-Windows%20%7C%20Linux-0078d4">
  <img alt="Status: published as-is" src="https://img.shields.io/badge/status-published%20as--is-lightgrey">
</p>

# clips-autopilot

[English](README.md) · [Português (Brasil)](README.pt-BR.md) · **Español**

Convierte un video largo o un episodio de podcast en clips verticales cortos con
subtítulos incrustados. Es un flujo de trabajo de [n8n](https://n8n.io) más unos
pocos scripts de Python y ffmpeg: transcribe el episodio, deja que un LLM elija
los mejores momentos, los recorta en 9:16 siguiendo el rostro de quien habla,
incrusta los subtítulos y deja el resultado en la cola de publicación.

> **Úsalo solo con contenido que sea tuyo o que tengas permiso por escrito para
> reutilizar.** La herramienta no te da ningún derecho sobre el video, el audio
> ni la transcripción de otra persona. Tú eres responsable de los derechos de
> todo lo que le des y de los términos de cada plataforma de la que descargues o
> en la que publiques.

## Guías completas (empieza aquí si nunca has programado)

Paso a paso, desde una computadora vacía hasta tu primer clip, incluyendo cómo
crear cada cuenta y cada clave y cómo poner un límite de gasto:

- **[Guía en español](docs/guide.es.md)**
- **[English guide](docs/guide.en.md)**
- **[Guia em português](docs/guide.pt-BR.md)**

## Lee esto primero: qué está probado y qué no

Este es un proceso personal publicado tal cual, no un producto pulido. Las
comprobaciones automáticas (GitHub Actions) se ejecutan en equipos con Windows
y Ubuntu: mira la [pestaña Actions](../../actions). El proyecto se prueba en
Windows y Linux. El autor no ejecutó n8n localmente; esos equipos automáticos son la única verificación.

| Parte | Estado |
|---|---|
| Respaldo del seguimiento de rostro, recorte 9:16, extracción de audio, estilo e incrustado de subtítulos, cortador de muletillas (`tests/smoke_test.py`), `wf_helper.py`, compilación e importación de cada módulo, comprobaciones del JSON del workflow | **Probado automáticamente** con un video generado con ffmpeg. No interviene ningún rostro real, así que la rama de detección de rostros no queda cubierta. |
| n8n importando `workflow/clips-autopilot.workflow.json` | **Probado automáticamente** en Ubuntu (`n8n import:workflow`). Ejecutar el workflow no está probado. |
| El workflow ejecutándose de punta a punta | **No probado.** Necesita credenciales personales y de pago. |
| OpenAI, YouTube Data API y subida, descargas con yt-dlp, `whisper` local, Instagram / Facebook / Cloudflare R2, TikTok | **No probado** (sin claves y sin descargar videos de terceros). |

## Cómo funciona

![Pipeline overview: source, transcribe, pick moments, cut to 9:16, captions, publish or stage](assets/flow.svg)

1. **Fuente.** `yt-dlp` descarga el video y `ffmpeg` extrae el audio mono en
   trozos de 20 minutos.
2. **Transcripción.** `whisper_transcribe.py` envía cada trozo a la API de
   transcripción de OpenAI y guarda la respuesta junto al trozo, así que volver
   a procesar un episodio no cuesta nada extra.
3. **Elección de momentos.** El nodo `AI Agent` (un modelo de chat con el prompt
   guardado en el propio nodo) propone los clips; el nodo de código
   `separar-clips` aplica reglas estrictas en el código (duración de 30 a 90 s,
   patrones de lectura de patrocinio, temas sensibles, la frase de apertura debe
   existir en la transcripción, máximo 6 clips por episodio).
   El modo programado (`escolhe-episodio`) solo elige episodios de entre 120 y
   150 minutos (`MIN_MINUTOS` / `MAX_MINUTOS`) e intenta primero los subtítulos
   propios de YouTube antes de recurrir a Whisper; una ejecución manual acepta
   cualquier URL.
4. **Recorte 9:16.** `detect_face.py` toma muestras del clip y encuentra el
   rostro de quien habla (YuNet de OpenCV, BlazeFace de MediaPipe como respaldo,
   y el movimiento de la boca para elegir entre dos rostros), `write_crop.py`
   escribe un script de filtro de ffmpeg y `corta_video.py` genera el video de
   1080x1920 con `ffmpeg`.
5. **Subtítulos.** El `whisper` local (modelo `medium`) calcula el tiempo de cada
   palabra del audio del clip, `fix_ass.py` define el estilo (fuente, tamaño, un
   título de portada corto durante los primeros 1,5 s) y `ffmpeg` los incrusta.
6. **Publicar o preparar.** Las ejecuciones manuales copian el clip terminado y
   un archivo de metadatos a `out/ready/<videoId>/`. Las ejecuciones programadas
   pueden subir a YouTube (privado, programado), poner clips en cola para
   Instagram/Facebook mediante un bucket de Cloudflare R2 y preparar clips junto
   con un archivo de textos para publicar a mano en TikTok en
   `out/tiktok/<videoId>/`.

## Inicio rápido

Necesitas Python 3, Git, ffmpeg, Node.js y Deno (la guía muestra cómo instalar
cada uno en Windows).

Windows (PowerShell):

```powershell
git clone https://github.com/KevinMarcs/clips-autopilot.git
cd clips-autopilot
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python download_assets.py
python tests/smoke_test.py
```

`ALL SMOKE CHECKS PASSED` significa que la parte local funciona. Después: crea
las claves, completa `.env` (copia `.env.example`), inicia n8n con
`start_n8n.cmd` (Windows) o `./start_n8n.sh` (Linux) desde esta carpeta y con el
entorno activado, importa `workflow/clips-autopilot.workflow.json`, pega en
`link-video-manual` la URL de un video sobre el que tengas los derechos y haz
clic en **Execute workflow**. Cada uno de estos pasos está explicado en la guía.

El idioma es inglés tal como viene (la transcripción, `whisper --language en` y
el prompt de la IA). La guía explica cómo cambiarlo.

## Scripts y variables de entorno

| Archivo | Para qué sirve |
|---|---|
| `whisper_transcribe.py` | llamada de transcripción con caché (necesita `OPENAI_API_KEY`) |
| `detect_face.py`, `write_crop.py`, `corta_video.py` | seguimiento de rostro y recorte 9:16 |
| `extract_audio_pieces.py`, `fix_ass.py`, `cut_fillers.py` | audio de los subtítulos, estilo de los subtítulos, cortador de muletillas (desactivado por defecto) |
| `save_clip_manual.py`, `save_clip_tiktok.py`, `write_tiktok_caption_md.py` | preparación para publicar a mano (`CLIPS_READY_DIR`, `CLIPS_TIKTOK_DIR` opcionales) |
| `upload_instagram.py`, `enfileira_instagram.py`, `scripts/publica_instagram_nuvem.py`, `scripts/renova_token_instagram.py`, `refresh_instagram_token.py` | cola de Instagram/Facebook, publicador y renovación del token |
| `upload_tiktok.py` | subida opcional a la bandeja de TikTok |
| `download_assets.py` | descarga los modelos y la fuente |
| `tests/` | `smoke_test.py`, `check_workflow.py`, `import_check.py` |

Las variables están listadas, con comentarios, en `.env.example`.

## Notas de seguridad

- Las credenciales viven en variables de entorno o en el almacén de credenciales
  de n8n, nunca en archivos de este repositorio. Ejecuta un detector de secretos
  (por ejemplo gitleaks) antes de hacer commit de tus propios cambios.
- Los subtítulos llegan a los comandos de shell codificados en base64; el texto
  de la portada (`capa`) se limpia en `separar-clips`. Si agregas nodos, mantén
  el texto no confiable fuera de las cadenas de comandos de `cmd`.
- `--remote-components ejs:github` hace que yt-dlp descargue y ejecute un script
  resolvedor desde GitHub. Quítalo si no lo quieres.
- Los archivos de GitHub Actions son ejemplos en `examples/`, así que no se
  ejecutan en este repositorio ni en sus forks.

## Licencia

MIT, ver [LICENSE](LICENSE). Los modelos y fuentes que descarga
`download_assets.py` conservan sus propias licencias (ver el encabezado de ese
script).
