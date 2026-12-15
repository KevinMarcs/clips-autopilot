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

[English](README.md) · **Português (Brasil)** · [Español](README.es.md)

Transforma um vídeo longo ou um episódio de podcast em cortes verticais curtos
com legenda queimada (gravada na imagem). Um workflow do [n8n](https://n8n.io)
mais alguns scripts Python e ffmpeg: transcreve o episódio, deixa um LLM
escolher os melhores momentos, corta em 9:16 acompanhando o rosto de quem fala,
queima a legenda e deixa o resultado na fila de publicação.

> **Use somente com conteúdo seu ou com autorização escrita de quem detém os
> direitos.** A ferramenta não dá nenhum direito sobre o vídeo, o áudio ou a
> transcrição de outra pessoa. Você é responsável pelos direitos de tudo o que
> colocar nela e pelos termos de cada plataforma de onde baixa ou onde publica.

## Guias completos (comece por aqui se você nunca programou)

Passo a passo, do computador vazio até o seu primeiro corte, incluindo como criar
cada conta e cada chave e como definir um limite de gastos:

- **[Guia em português](docs/guide.pt-BR.md)**
- **[English guide](docs/guide.en.md)**
- **[Guía en español](docs/guide.es.md)**

## Leia primeiro: o que foi testado e o que não foi

É um pipeline pessoal publicado como está, não um produto polido. As checagens
automáticas (GitHub Actions) rodam em máquinas Windows e Ubuntu: veja a
[aba Actions](../../actions). O projeto é testado em Windows e Linux. O autor
não rodou o n8n localmente; essas máquinas são a única verificação.

| Parte | Situação |
|---|---|
| Rastreamento de rosto (caminho sem rosto), corte 9:16, extração de áudio, estilo e queima da legenda, cortador de vícios (`tests/smoke_test.py`), `wf_helper.py`, compilação e importação de todos os módulos, checagem do JSON do workflow | **Testado automaticamente** num vídeo gerado com ffmpeg. Nenhum rosto real é usado, então o ramo de detecção de rosto em si não é coberto. |
| n8n importando `workflow/clips-autopilot.workflow.json` | **Testado automaticamente** no Ubuntu (`n8n import:workflow`). Rodar o workflow não foi testado. |
| O workflow rodando de ponta a ponta | **Não testado.** Precisa de credenciais pagas e pessoais. |
| OpenAI, YouTube Data API e upload, downloads com yt-dlp, `whisper` local, Instagram / Facebook / Cloudflare R2, TikTok | **Não testado** (sem chaves e sem baixar vídeo de terceiros). |

## Como funciona

![Pipeline overview: source, transcribe, pick moments, cut to 9:16, captions, publish or stage](assets/flow.svg)

1. **Fonte.** O `yt-dlp` baixa o vídeo e o `ffmpeg` extrai o áudio em mono, em
   pedaços de 20 minutos.
2. **Transcrição.** O `whisper_transcribe.py` manda cada pedaço para a API de
   transcrição da OpenAI e guarda a resposta ao lado do pedaço; rodar de novo o
   mesmo episódio não custa nada a mais.
3. **Escolha dos momentos.** O nó `AI Agent` (um modelo de chat com o prompt
   guardado no próprio nó) propõe os cortes; o nó de código `separar-clips`
   aplica regras rígidas no código (duração de 30 a 90 s, padrões de leitura de
   patrocínio, temas sensíveis, a frase de abertura precisa existir na
   transcrição, no máximo 6 cortes por episódio).
   O modo agendado (`escolhe-episodio`) só escolhe episódios entre 120 e 150
   minutos (`MIN_MINUTOS` / `MAX_MINUTOS`) e tenta usar as legendas do próprio
   YouTube antes de recorrer ao Whisper; uma execução manual aceita qualquer URL.
4. **Corte em 9:16.** O `detect_face.py` amostra o corte, acha o rosto de quem
   fala (YuNet do OpenCV, BlazeFace do MediaPipe como reserva, movimento da
   boca para escolher entre dois rostos), o `write_crop.py` escreve um script de
   filtro do ffmpeg e o `corta_video.py` renderiza 1080x1920 com `ffmpeg`.
5. **Legenda.** O `whisper` local (modelo `medium`) gera o tempo de cada palavra
   do áudio do corte, o `fix_ass.py` define o estilo (fonte, tamanho, um título
   de capa curto nos primeiros 1,5 s) e o `ffmpeg` queima a legenda.
6. **Publicar ou separar.** Execuções manuais copiam o corte pronto e um arquivo
   de metadados para `out/ready/<videoId>/`. Execuções agendadas podem enviar
   para o YouTube (privado, agendado), enfileirar cortes para Instagram/Facebook
   num bucket do Cloudflare R2 e separar cortes mais um arquivo de legendas para
   postagem manual no TikTok em `out/tiktok/<videoId>/`.

## Início rápido

Você precisa de Python 3, Git, ffmpeg, Node.js e Deno (o guia mostra como
instalar cada um no Windows).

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

`ALL SMOKE CHECKS PASSED` significa que a parte local funciona. Depois: crie as
chaves, preencha o `.env` (copie o `.env.example`), inicie o n8n com
`start_n8n.cmd` (Windows) ou `./start_n8n.sh` (Linux) a partir desta pasta, com
o ambiente ativado, importe `workflow/clips-autopilot.workflow.json`, cole em
`link-video-manual` a URL de um vídeo sobre o qual você tem os direitos e clique
em **Execute workflow**. Cada um desses passos está explicado no guia.

O idioma é inglês como vem (transcrição, `whisper --language en` e o prompt da
IA). O guia explica como mudar.

## Scripts e variáveis de ambiente

| Arquivo | Para quê |
|---|---|
| `whisper_transcribe.py` | chamada de transcrição com cache (usa `OPENAI_API_KEY`) |
| `detect_face.py`, `write_crop.py`, `corta_video.py` | rastreamento de rosto e corte 9:16 |
| `extract_audio_pieces.py`, `fix_ass.py`, `cut_fillers.py` | áudio da legenda, estilo da legenda, cortador de vícios (desligado por padrão) |
| `save_clip_manual.py`, `save_clip_tiktok.py`, `write_tiktok_caption_md.py` | separação para postagem manual (`CLIPS_READY_DIR`, `CLIPS_TIKTOK_DIR` opcionais) |
| `upload_instagram.py`, `enfileira_instagram.py`, `scripts/publica_instagram_nuvem.py`, `scripts/renova_token_instagram.py`, `refresh_instagram_token.py` | fila, publicador e renovação de token do Instagram/Facebook |
| `upload_tiktok.py` | envio opcional para a caixa de entrada do TikTok |
| `download_assets.py` | baixa os modelos e a fonte |
| `tests/` | `smoke_test.py`, `check_workflow.py`, `import_check.py` |

As variáveis estão listadas, com comentários, no `.env.example`.

## Notas de segurança

- As credenciais ficam em variáveis de ambiente ou no cofre de credenciais do
  n8n, nunca em arquivos deste repositório. Rode um verificador de segredos (por
  exemplo o gitleaks) antes de fazer commit das suas alterações.
- As legendas vão para os comandos de shell codificadas em base64; o texto da
  capa (`capa`) é higienizado no `separar-clips`. Se você adicionar nós, mantenha
  texto não confiável fora das strings de comando do `cmd`.
- `--remote-components ejs:github` faz o yt-dlp baixar e executar um script
  resolvedor do GitHub. Remova se não quiser isso.
- Os arquivos do GitHub Actions são exemplos em `examples/`, então não rodam
  neste repositório nem em forks.

## Licença

MIT, veja [LICENSE](LICENSE). Modelos e fontes baixados pelo
`download_assets.py` mantêm suas próprias licenças (veja o cabeçalho do script).
