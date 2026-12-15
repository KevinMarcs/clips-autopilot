# Clips Autopilot: guía completa (Español)

Idiomas: [English](guide.en.md) · [Português (Brasil)](guide.pt-BR.md) · **Español** · [Volver al README](../README.es.md)

Esta guía te lleva desde cero, sin nada instalado, hasta tu primer clip vertical
terminado, en Windows. Supone que nunca has programado. Sigue los pasos
en orden.

**Úsalo solo con videos que sean tuyos o para los que tengas permiso.** Descargar
y volver a publicar videos de otras personas puede violar sus derechos y los
términos de las plataformas.

## Qué se probó y qué no

Cada comando de abajo se ejecutó, o se comprobó contra el código de este
repositorio, o se comprobó contra la documentación oficial de la herramienta. Lo
que necesita una clave de pago o una cuenta **no se ejecutó** y está marcado como
**[no probado]**.

| Parte | Estado |
|---|---|
| Scripts de Python, corte con ffmpeg, seguimiento de rostro de respaldo, subtítulos grabados en el video | Se ejecutan automáticamente en runners de Windows y Ubuntu (mira la insignia de CI en el README). |
| `wf_helper.py`, verificaciones del JSON del workflow | Se ejecutan automáticamente en los mismos runners. |
| n8n importando el archivo del workflow | Se ejecuta automáticamente en un runner de Ubuntu (job de CI "n8n imports the workflow"). Revisa la pestaña Actions para ver el resultado actual. |
| OpenAI, YouTube, Instagram, Facebook, Cloudflare R2, TikTok, descargas con yt-dlp, subtítulos con Whisper local, un rostro real en pantalla | **[no probado]**: necesitan claves, cuentas o descargas grandes. |

Los precios cambian. Esta guía da **enlaces a las páginas oficiales de precios**,
consultadas el 2026-12-15, y no copia cifras.

---

## Parte 1. Instalar las herramientas

Necesitas cinco herramientas: **Python**, **Git** (o una descarga en ZIP),
**ffmpeg**, **Node.js** (trae `npm`, que instala n8n) y **Deno** (yt-dlp lo usa
para leer las páginas de YouTube).

### Windows 10/11

Abre **PowerShell** (menú Inicio, escribe `PowerShell`). Pega cada comando y
presiona Enter. `winget` viene incluido en Windows 10/11.

```powershell
winget install Python.Python.3.12
winget install Git.Git
winget install Gyan.FFmpeg
winget install OpenJS.NodeJS.LTS
winget install DenoLand.Deno
```

Cierra PowerShell y ábrelo de nuevo, para que se encuentren los programas
nuevos. Comprueba:

```powershell
python --version
git --version
ffmpeg -version
node --version
deno --version
```

Cada uno debe mostrar una versión. El proyecto necesita **ffmpeg 7 o más
reciente** para la vía rápida de Windows; un ffmpeg más antiguo también
funciona (el script cambia a una opción compatible).

Si un nombre de paquete de `winget` no se encuentra, instala el programa desde su
sitio web: python.org/downloads (marca **Add python.exe to PATH**), git-scm.com,
ffmpeg.org/download.html, nodejs.org, deno.com.


### n8n

n8n es el programa que ejecuta el workflow. Instálalo una sola vez:

```bash
npm install -g n8n
```

Es una instalación grande y necesita varios GB de memoria libre. En Windows, si
`npm` se queja de permisos, abre PowerShell como Administrador solo para este
comando. Si tu Node.js es muy nuevo y la instalación falla al compilar una pieza
nativa, instala la versión **LTS** de Node.js (nodejs.org) e inténtalo de nuevo.
**[no probado]** en las máquinas del autor; sí se prueba en un runner de Ubuntu.

---

## Parte 2. Descargar el proyecto

Con Git:

```bash
git clone https://github.com/KevinMarcs/clips-autopilot.git
cd clips-autopilot
```

Sin Git: en la página del repositorio haz clic en **Code → Download ZIP**,
descomprímelo y abre una terminal dentro de la carpeta descomprimida (Windows: en
el Explorador de archivos, haz clic en la barra de direcciones, escribe
`powershell` y presiona Enter.).

Todos los comandos a partir de ahora se ejecutan **dentro de esta carpeta**.

---

## Parte 3. Entorno de Python

Un entorno virtual mantiene los paquetes de Python de este proyecto separados de
los demás.

Windows (PowerShell):

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
```

Si PowerShell dice que la ejecución de scripts está deshabilitada, ejecuta esto
una vez y vuelve a intentarlo:

```powershell
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
```

Ahora el prompt empieza con `(.venv)`. **Cada vez que abras una terminal nueva,
actívalo otra vez** (el mismo segundo comando).

Instala los paquetes y descarga los modelos:

```bash
pip install -r requirements.txt
python download_assets.py
python tests/smoke_test.py
```

- `pip install` descarga PyTorch (a través de `openai-whisper`), así que es una
  descarga grande y tarda un rato.
- `download_assets.py` descarga dos modelos de detección de rostros y la fuente de
  los subtítulos (Poppins SemiBold). No se guardan en el repositorio.
- `smoke_test.py` crea un video de prueba con ffmpeg y ejecuta los pasos de corte
  y de subtítulos. Al final imprime `ALL SMOKE CHECKS PASSED`. No necesita
  ninguna clave ni internet después de las descargas.

Si esto pasa, todo lo que no depende de un servicio en línea funciona.

---

## Parte 4. Crear las cuentas y las claves

Haz solo las partes que vayas a usar. **OpenAI (4.1) y Google/YouTube (4.2) son obligatorias** (incluso la ejecución manual consulta el video por la API de YouTube); lo demás es opcional. Nunca
pegues una clave en un chat, en una captura de pantalla ni en un archivo que no
sea `.env` (Parte 5).

### 4.1 OpenAI (obligatorio): transcripción y la IA que elige los clips

1. Crea una cuenta en https://platform.openai.com/ y agrega un método de pago en
   la sección **Billing**. La API se cobra aparte de ChatGPT.
2. Crea una clave en https://platform.openai.com/api-keys (**Create new secret
   key**). Cópiala ahora: se muestra una sola vez. Será tu `OPENAI_API_KEY`.
3. **Pon un límite de gasto** antes que nada: en los ajustes **Billing** /
   **Limits** de la plataforma define un presupuesto mensual y un correo de
   alerta. Los nombres de los menús cambian; si no lo encuentras, busca en el
   centro de ayuda (https://help.openai.com) "usage limits".
4. Precios oficiales: https://openai.com/api/pricing/ (consultado el 2026-12-15).
   El workflow usa el modelo de transcripción `whisper-1` y el modelo de chat
   elegido en el nodo `OpenAI Chat Model` (`gpt-4o` tal como viene). Un episodio
   largo cuesta dinero: la transcripción se cobra por minuto de audio y el modelo
   de chat por token.

**[no probado]** (necesita una clave de pago).

### 4.2 Google / YouTube (lo necesitan las consultas a YouTube del workflow, incluso en modo manual)

El workflow consulta los datos del video a través de la YouTube Data API, y el
nodo opcional de subida publica a través de ella.

1. Entra a https://console.cloud.google.com/ e inicia sesión con una cuenta de
   Google.
2. Crea un proyecto (barra superior → lista de proyectos → **New project**).
3. **APIs & Services → Library**: busca **YouTube Data API v3** → **Enable**.
4. **APIs & Services → OAuth consent screen**: elige **External**, completa el
   nombre de la app y tu correo, y agrega tu propia cuenta de Google en **Test
   users**.
5. **APIs & Services → Credentials → Create credentials → OAuth client ID**: tipo
   **Web application**. En **Authorized redirect URIs** pega la URL que n8n
   muestra en su cuadro de credencial de YouTube (Parte 7, paso 4). Guarda. Copia
   el **Client ID** y el **Client secret**.
6. Costo y límites: la API tiene una cuota diaria gratuita, sin tarjeta. Página
   oficial de cuotas: https://developers.google.com/youtube/v3/getting-started#quota
   (consultada el 2026-12-15). Subir un video nuevo gasta muchas más unidades de
   cuota que una consulta.

**[no probado]**.

### 4.3 Cloudflare R2 (opcional): almacenamiento temporal para Instagram/Facebook

Instagram descarga el video desde una dirección web pública, así que primero el
clip se sube a un bucket.

1. Crea una cuenta de Cloudflare en https://dash.cloudflare.com/ y abre **R2
   Object Storage** (pide un método de pago incluso para el plan gratuito).
2. **Create bucket**; el nombre que elijas es `R2_BUCKET_NAME`.
3. Abre el bucket → **Settings** → activa la URL pública de desarrollo (`r2.dev`)
   o conecta tu propio dominio. La dirección pública es `R2_PUBLIC_URL`.
4. **R2 → Manage R2 API tokens → Create API token**, permiso **Object Read &
   Write**, limitado a tu bucket. Obtienes un **Access Key ID**
   (`R2_ACCESS_KEY_ID`), un **Secret Access Key** (`R2_SECRET_ACCESS_KEY`) y el
   endpoint S3 `https://<account-id>.r2.cloudflarestorage.com`
   (`R2_ENDPOINT_URL`).
5. Precios: https://developers.cloudflare.com/r2/pricing/ (consultado el
   2026-12-15). Configura una notificación de facturación en el panel de
   Cloudflare (**Notifications**), ya que R2 tiene un uso gratuito y después cobra
   por consumo.

**[no probado]**.

### 4.4 Instagram + Página de Facebook (opcional)

El publicador sube el Reel a Instagram **y** a una Página de Facebook vinculada.

1. La cuenta de Instagram debe ser **Profesional** (Business o Creator) y estar
   vinculada a una **Página de Facebook** que administres.
2. Crea una cuenta de desarrollador de Meta en https://developers.facebook.com/,
   luego **My Apps → Create App**, y agrega los productos Instagram API y Facebook
   Login.
3. En el **Graph API Explorer** (menú *Tools*) elige tu app, genera un token de
   usuario con los permisos `instagram_basic`, `instagram_content_publish`,
   `pages_show_list`, `pages_read_engagement` y `pages_manage_posts`. Cámbialo por
   un token de larga duración como se describe en
   https://developers.facebook.com/docs/facebook-login/guides/access-tokens/get-long-lived
   . Este es `INSTAGRAM_ACCESS_TOKEN`.
4. En el Explorer llama a `me/accounts?fields=id,name,instagram_business_account`.
   El número dentro de `instagram_business_account` es `INSTAGRAM_USER_ID`.
5. **App settings → Basic** muestra `INSTAGRAM_APP_ID` e `INSTAGRAM_APP_SECRET` (el
   secret se usa solo para renovar el token con `refresh_instagram_token.py`; los
   tokens de larga duración duran unos 60 días).
6. La API en sí es gratuita; las apps en modo desarrollo solo pueden publicar en
   cuentas que tengan un rol en la app. Puede hacer falta la revisión de la app
   para publicar en nombre de otras personas. Documentación:
   https://developers.facebook.com/docs/instagram-platform/content-publishing

**[no probado]**. Los nombres de los permisos y los menús cambian; la
documentación de Meta es la fuente de verdad.

### 4.5 TikTok (opcional, avanzado)

Sin ninguna cuenta, el workflow ya **deja preparado** cada clip junto con un
archivo de textos en `out/tiktok/<videoId>/` para que lo publiques a mano. La
subida automática (`upload_tiktok.py`, nodo `upload-tiktok`, desactivado por
defecto) necesita:

1. Una cuenta de desarrollador de TikTok y una app en https://developers.tiktok.com/
   con la Content Posting API (la subida a la bandeja/borradores).
2. `TIKTOK_CLIENT_KEY` y `TIKTOK_CLIENT_SECRET`, que están en la página de la app.
3. Un archivo `tiktok_tokens.json` junto a los scripts, con el contenido
   `{"refresh_token": "..."}`, que obtienes ejecutando tú mismo el flujo de inicio
   de sesión OAuth de TikTok (documentación:
   https://developers.tiktok.com/doc/oauth-user-access-token-management).
   El proyecto no incluye ese flujo de inicio de sesión.

**[no probado]**.

---

## Parte 5. El archivo `.env`, campo por campo

Copia la plantilla y ábrela en cualquier editor de texto (Bloc de notas,
TextEdit):

Windows: `copy .env.example .env`

Reglas: un `KEY=value` por línea, **sin espacios alrededor del `=`, sin comillas,
sin comentarios después del valor**. Nunca compartas ni subas este archivo (ya
está en `.gitignore`).

| Campo | Qué es | De dónde sale |
|---|---|---|
| `OPENAI_API_KEY` | Clave para la transcripción del audio. **Obligatoria.** | 4.1 |
| `INSTAGRAM_ACCESS_TOKEN` | Token de Meta de larga duración | 4.4 paso 3 |
| `INSTAGRAM_USER_ID` | Número de la cuenta profesional de Instagram | 4.4 paso 4 |
| `INSTAGRAM_APP_ID` / `INSTAGRAM_APP_SECRET` | Se usan solo para renovar el token | 4.4 paso 5 |
| `R2_ACCESS_KEY_ID` / `R2_SECRET_ACCESS_KEY` | Credenciales del bucket | 4.3 paso 4 |
| `R2_ENDPOINT_URL` | `https://<account-id>.r2.cloudflarestorage.com` | 4.3 paso 4 |
| `R2_PUBLIC_URL` | Dirección pública del bucket | 4.3 paso 3 |
| `R2_BUCKET_NAME` | Nombre del bucket | 4.3 paso 2 |
| `TIKTOK_CLIENT_KEY` / `TIKTOK_CLIENT_SECRET` | App de TikTok | 4.5 |
| `CLIPS_READY_DIR` / `CLIPS_TIKTOK_DIR` | Carpetas de salida opcionales (por defecto `out/ready`, `out/tiktok`) | tú decides |

Deja vacío lo que no uses. Para una primera ejecución solo hace falta
`OPENAI_API_KEY`.

---

## Parte 6. Iniciar n8n

Inícialo siempre **desde la carpeta del proyecto** y con el entorno virtual
activo (Parte 3); de lo contrario el workflow no puede encontrar `python`,
`whisper`, `yt-dlp` ni sus scripts.

Windows (PowerShell):

```powershell
.\start_n8n.cmd
```

Ambos cargan `.env` y luego ejecutan `n8n start`. Cuando diga que el editor está
listo, abre http://localhost:5678 en tu navegador y crea la cuenta de propietario
que pide n8n (se guarda solo en tu computadora).

Si n8n se queja de que el nodo **Execute Command** es desconocido o está
deshabilitado, tu versión de n8n lo excluye por defecto. Consulta la
documentación de n8n sobre la variable de entorno `NODES_EXCLUDE` y quita de ella
`n8n-nodes-base.executeCommand`. **[no probado]**.

---

## Parte 7. Importar el workflow y crear las credenciales

1. En n8n: **Workflows → menú ⋯ → Import from file** y elige
   `workflow/clips-autopilot.workflow.json`. (Alternativa por línea de comandos:
   `n8n import:workflow --input=workflow/clips-autopilot.workflow.json`.)
2. El archivo **no** contiene credenciales. Los nodos que necesitan una muestran
   una advertencia.
3. **Credencial de OpenAI:** abre el nodo `OpenAI Chat Model` → **Credential** →
   **Create new** → pega la misma clave de OpenAI → Save. Elige un modelo de chat
   que tu cuenta pueda usar si `gpt-4o` no está disponible para ti.
4. **Credencial de YouTube:** abre `busca-video-manual` → **Credential → Create
   new → YouTube OAuth2 API**. n8n muestra la **OAuth Redirect URL**: cópiala en
   la consola de Google (4.2 paso 5). Pega el Client ID y el Secret, haz clic en
   **Sign in with Google** y acepta. Después selecciona esta credencial en los
   demás nodos de YouTube (`busca-acervo`, `detalhes-episodios`, `Upload a
   video`).
5. Guarda el workflow (Ctrl+S / Cmd+S).

**[no probado]**: la importación del archivo la verifica el CI; crear las
credenciales necesita tus cuentas.

---

## Parte 8. Elegir el video

La primera ejecución es **manual**. Abre el nodo `link-video-manual` y pega, en
`youtube_url`, la dirección de un video que sea **tuyo o para el que tengas
permiso**, idealmente uno con una sola persona hablando a la cámara y de 5 a 20
minutos de duración (un video corto sale más barato para la primera prueba).

El modo programado (`Trigger Acervo`, desactivado) elige episodios de los canales
listados en el nodo `canais-acervo` (marcadores `UC_REPLACE_WITH_CHANNEL_ID_n`;
usa canales que sean tuyos o que estés autorizado a reutilizar). Solo acepta
episodios de entre 120 y 150 minutos.

Idioma: el workflow supone audio en **inglés**. Para usar otro idioma edita
`language=en` en `whisper_transcribe.py`, `--language en` en el nodo
`gerar-legenda`, `--sub-lang en` en `baixa-legenda`, los nombres `.en.vtt` y el
prompt en el nodo `AI Agent`.

---

## Parte 9. Ejecutarlo y revisar el resultado

1. Abre el workflow y haz clic en **Execute workflow** en el disparador
   `Trigger Video Especifico`.
2. Mira cómo los nodos se ponen verdes uno por uno. Un video largo tarda mucho
   (descarga, transcripción, seguimiento de rostro, subtítulos).
3. Cuando termine, tus clips están en `out/ready/<videoId>/`:
   - `clip_1.mp4`, `clip_2.mp4`... (vertical 1080×1920, con los subtítulos
     grabados en el video, de 30 a 90 segundos cada uno, hasta 6 por video)
   - un archivo de metadatos por clip con el título, la descripción y los
     hashtags sugeridos.
4. Abre un clip en cualquier reproductor de video. Lo esperado: la persona que
   habla encuadrada en el recorte vertical, subtítulos palabra por palabra
   grabados en el video y un título corto de portada durante los primeros 1,5
   segundos.

**[no probado]** de punta a punta (necesita claves y un video real). Las etapas de
corte y de subtítulos se prueban con un video generado en `tests/smoke_test.py`.

Si no se produce nada, mira la Parte 11.

---

## Parte 10. Publicar (opcional)

Todo lo de abajo está **desactivado por defecto**.

- **YouTube:** activa el nodo `Upload a video`. Sube el video como **privado** con
  una hora de publicación programada, para que nada se haga público por
  accidente.
- **Instagram + Facebook:** completa los campos `INSTAGRAM_*` y `R2_*`; luego, en
  el nodo `gate-instagram`, define `HORAS_INSTAGRAM` (por ejemplo `[13, 20]`, las
  horas del día en las que se permite poner clips en cola). El clip se sube a R2
  y queda en cola; algo tiene que publicar esa cola. Usa el ejemplo de GitHub
  Actions en `examples/github-actions/`: copia los dos archivos a
  `.github/workflows/` de tu **propio** repositorio, reemplaza `OWNER/REPO` y
  agrega los secretos del repositorio que se nombran en los archivos (**Settings →
  Secrets and variables → Actions**). El publicador es
  `scripts/publica_instagram_nuvem.py`. Renueva el token antes de que venza
  (cada 60 días más o menos) con `python refresh_instagram_token.py`; guarda el
  token nuevo en `.env`; reinicia n8n después.
- **TikTok:** publica a mano desde `out/tiktok/<videoId>/` (los textos están en el
  archivo `.md`), o configura 4.5 y activa `upload-tiktok`.

---

## Parte 11. Problemas comunes

| Lo que ves | Causa y solución |
|---|---|
| `'python' is not recognized` (Windows) | Python no está instalado, o el entorno virtual no está activo. Ejecuta el comando de activación de la Parte 3. |
| `ModuleNotFoundError: No module named 'cv2'` (o `boto3`, `PIL`) | No estás dentro del entorno virtual, o `pip install -r requirements.txt` no terminó. Actívalo y ejecútalo de nuevo. |
| No se encuentra `whisper` | Lo mismo: n8n no se inició desde un entorno activado. Cierra n8n, activa `.venv` e inícialo de nuevo (Parte 6). |
| `RuntimeError: Missing environment variable(s): ...` | Alguno de los nombres listados está vacío en `.env`, o n8n no se inició con `start_n8n`. Completa `.env` y reinicia. |
| `CORTA_VIDEO_FAIL (video): ...` | ffmpeg falló. Ejecuta `ffmpeg -version`; actualiza ffmpeg. El texto después de los dos puntos es el error del propio ffmpeg. |
| Error de OpenAI `401` / "Incorrect API key provided" | Clave incorrecta o revocada. Crea una nueva (4.1). |
| Error de OpenAI `429` / "You exceeded your current quota" | La cuenta no tiene saldo. Agrega saldo en Billing (4.1). |
| yt-dlp: "Sign in to confirm you're not a bot" u otros errores de descarga | YouTube bloqueó la descarga. Actualiza yt-dlp (`pip install -U yt-dlp`), inténtalo más tarde o usa un archivo de video que ya tengas: ponlo en la carpeta con el nombre `video_<id>.mp4`. |
| n8n: "The workflow has issues" antes de ejecutar | Algún nodo todavía no tiene credencial (Parte 7). |
| Windows: `Activate.ps1 cannot be loaded because running scripts is disabled` | Ejecuta una vez `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`. |
| Los clips quedan recortados al centro, no se sigue el rostro | No se detectó el rostro de la persona (pequeño, de perfil o sin rostro). El script recurre a un paneo lento. Usa un video con un rostro bien visible. |

Los mensajes de OpenAI, Google, Meta, Cloudflare y TikTok los escriben esos
servicios y pueden cambiar; busca el texto del error en su documentación.

---

## Parte 12. Recordatorios de seguridad

- Las claves viven solo en `.env` y en las credenciales de n8n. Nunca en una
  captura de pantalla, un chat o un archivo que subas.
- Pon límites de gasto (4.1, 4.3) antes de la primera ejecución real.
- `yt-dlp --remote-components ejs:github` hace que yt-dlp descargue un script
  auxiliar desde GitHub en cada ejecución: infórmate en
  https://github.com/yt-dlp/yt-dlp antes de dejarlo.
- n8n no debe quedar expuesto a internet. Mantenlo en `localhost`.

¿Encontraste un problema en esta guía? Abre un issue (mira [CONTRIBUTING](../CONTRIBUTING.md)).
