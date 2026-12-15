# Clips Autopilot: guia completo (Português do Brasil)

Idiomas: [English](guide.en.md) · **Português (Brasil)** · [Español](guide.es.md) · [Voltar ao README](../README.pt-BR.md)

Este guia leva você de nada instalado até o seu primeiro clipe vertical pronto,
no Windows. Ele parte do princípio de que você nunca programou. Siga
os passos na ordem.

**Use apenas em vídeos que são seus ou que você tem permissão para usar.** Baixar
e republicar vídeos de outras pessoas pode violar os direitos delas e os termos
das plataformas.

## O que foi testado e o que não foi

Cada comando abaixo foi executado, ou conferido com o código deste repositório,
ou conferido com a documentação oficial da ferramenta. O que depende de chave
paga ou de conta **não foi executado** e está marcado como **[não testado]**.

| Parte | Situação |
|---|---|
| Scripts em Python, corte com ffmpeg, plano B de rastreamento de rosto, legendas gravadas no vídeo | Executados automaticamente nos runners de Windows e Ubuntu (veja o selo de CI no README). |
| `wf_helper.py`, verificações do JSON do workflow | Executados automaticamente nos mesmos runners. |
| n8n importando o arquivo do workflow | Executado automaticamente em um runner Ubuntu (job de CI "n8n imports the workflow"). Veja a aba Actions para o resultado atual. |
| OpenAI, YouTube, Instagram, Facebook, Cloudflare R2, TikTok, downloads com yt-dlp, legendas com Whisper local, um rosto de verdade na tela | **[não testado]**: precisam de chaves, contas ou downloads grandes. |

Os preços mudam. Este guia traz **links para as páginas oficiais de preços**,
consultadas em 2026-12-15, e não copia valores.

---

## Parte 1. Instale as ferramentas

Você precisa de cinco ferramentas: **Python**, **Git** (ou baixar um ZIP),
**ffmpeg**, **Node.js** (que traz o `npm`, usado para instalar o n8n) e **Deno**
(o yt-dlp usa para ler as páginas do YouTube).

### Windows 10/11

Abra o **PowerShell** (menu Iniciar, digite `PowerShell`). Cole cada comando e
aperte Enter. O `winget` já vem com o Windows 10/11.

```powershell
winget install Python.Python.3.12
winget install Git.Git
winget install Gyan.FFmpeg
winget install OpenJS.NodeJS.LTS
winget install DenoLand.Deno
```

Feche o PowerShell e abra de novo, para que os programas novos sejam
encontrados. Confira:

```powershell
python --version
git --version
ffmpeg -version
node --version
deno --version
```

Cada um deve mostrar uma versão. O projeto precisa do **ffmpeg 7 ou mais novo**
para o caminho rápido do Windows; um ffmpeg mais antigo também funciona (o
script muda para uma opção compatível).

Se o nome de algum pacote do `winget` não for encontrado, instale o programa pelo
site dele: python.org/downloads (marque **Add python.exe to PATH**),
git-scm.com, ffmpeg.org/download.html, nodejs.org, deno.com.


### n8n (nos dois sistemas)

O n8n é o programa que executa o workflow. Instale uma vez:

```bash
npm install -g n8n
```

A instalação é grande e precisa de alguns GB de memória livre. No Windows, se o
`npm` reclamar de permissões, abra o PowerShell como Administrador só para esse
comando. Se o seu Node.js for muito novo e a instalação falhar ao compilar uma
parte nativa, instale a versão **LTS** do Node.js (nodejs.org) e tente de novo.
**[não testado]** nas máquinas do autor; é testado em um runner Ubuntu.

---

## Parte 2. Baixe o projeto

Com o Git:

```bash
git clone https://github.com/KevinMarcs/clips-autopilot.git
cd clips-autopilot
```

Sem o Git: na página do repositório clique em **Code → Download ZIP**, extraia o
arquivo e abra um terminal dentro da pasta extraída (Windows: no Explorador de
Arquivos, clique na barra de endereço, digite `powershell` e aperte Enter.).

Todos os comandos daqui em diante são executados **dentro dessa pasta**.

---

## Parte 3. Ambiente Python

Um ambiente virtual mantém os pacotes Python deste projeto separados dos outros.

Windows (PowerShell):

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
```

Se o PowerShell disser que a execução de scripts está desativada, rode isto uma
vez e tente de novo:

```powershell
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
```

A linha de comando agora começa com `(.venv)`. **Toda vez que abrir um terminal
novo, ative de novo** (o mesmo segundo comando).

Instale os pacotes e baixe os modelos:

```bash
pip install -r requirements.txt
python download_assets.py
python tests/smoke_test.py
```

- O `pip install` traz o PyTorch (pelo `openai-whisper`), então é um download
  grande e demora um pouco.
- O `download_assets.py` baixa dois modelos de detecção de rosto e a fonte das
  legendas (Poppins SemiBold). Eles não ficam guardados no repositório.
- O `smoke_test.py` cria um vídeo de teste com o ffmpeg e executa as etapas de
  corte e de legenda. No final ele mostra `ALL SMOKE CHECKS PASSED`. Não precisa
  de chave nem de internet depois dos downloads.

Se isso passar, tudo o que não depende de serviço online está funcionando.

---

## Parte 4. Crie as contas e as chaves

Faça só as partes que você vai usar. **OpenAI (4.1) e Google/YouTube (4.2) são obrigatórias** (até a execução manual consulta o vídeo pela API do YouTube); o resto é opcional. Nunca
cole uma chave em um chat, em uma captura de tela ou em qualquer arquivo que não
seja o `.env` (Parte 5).

### 4.1 OpenAI (obrigatória): transcrição e a IA que escolhe os clipes

1. Crie uma conta em https://platform.openai.com/ e adicione uma forma de
   pagamento na seção **Billing**. A API é cobrada separadamente do ChatGPT.
2. Crie uma chave em https://platform.openai.com/api-keys (**Create new secret
   key**). Copie agora: ela só aparece uma vez. Essa será a sua
   `OPENAI_API_KEY`.
3. **Defina um limite de gastos** antes de qualquer outra coisa: nas
   configurações **Billing** / **Limits** da plataforma, defina um orçamento
   mensal e um e-mail de alerta. Os nomes dos menus mudam; se não encontrar,
   procure na central de ajuda (https://help.openai.com) por "usage limits".
4. Preços oficiais: https://openai.com/api/pricing/ (consultado em 2026-12-15).
   O workflow usa o modelo de transcrição `whisper-1` e o modelo de chat
   escolhido no nó `OpenAI Chat Model` (`gpt-4o` como vem de fábrica). Um
   episódio longo custa dinheiro: a transcrição é cobrada por minuto de áudio e
   o modelo de chat por token.

**[não testado]** (precisa de chave paga).

### 4.2 Google / YouTube (necessário para as consultas ao YouTube do workflow, mesmo no modo manual)

O workflow busca os detalhes do vídeo pela API de dados do YouTube (YouTube Data
API), e o nó opcional de envio publica por ela.

1. Acesse https://console.cloud.google.com/ e entre com uma conta Google.
2. Crie um projeto (barra superior → lista de projetos → **New project**).
3. **APIs & Services → Library**: procure **YouTube Data API v3** → **Enable**.
4. **APIs & Services → OAuth consent screen**: escolha **External**, preencha o
   nome do app e o seu e-mail, e adicione a sua própria conta Google em **Test
   users**.
5. **APIs & Services → Credentials → Create credentials → OAuth client ID**:
   tipo **Web application**. Em **Authorized redirect URIs**, cole o endereço
   que o n8n mostra na janela da credencial do YouTube (Parte 7, passo 4).
   Salve. Copie o **Client ID** e o **Client secret**.
6. Custo e limites: a API tem uma cota diária gratuita, sem precisar de cartão.
   Página oficial da cota:
   https://developers.google.com/youtube/v3/getting-started#quota (consultado
   em 2026-12-15). Enviar um vídeo novo gasta muito mais unidades de cota do que
   uma consulta.

**[não testado]**.

### 4.3 Cloudflare R2 (opcional): armazenamento temporário para Instagram/Facebook

O Instagram baixa o vídeo de um endereço público da web, então o clipe é enviado
antes para um bucket.

1. Crie uma conta na Cloudflare em https://dash.cloudflare.com/ e abra **R2
   Object Storage** (ele pede uma forma de pagamento mesmo no plano gratuito).
2. **Create bucket**; o nome que você escolher é o `R2_BUCKET_NAME`.
3. Abra o bucket → **Settings** → ative a URL pública de desenvolvimento
   (`r2.dev`) ou conecte um domínio seu. O endereço público é o
   `R2_PUBLIC_URL`.
4. **R2 → Manage R2 API tokens → Create API token**, permissão **Object Read &
   Write**, limitada ao seu bucket. Você recebe um **Access Key ID**
   (`R2_ACCESS_KEY_ID`), um **Secret Access Key** (`R2_SECRET_ACCESS_KEY`) e o
   endpoint S3 `https://<account-id>.r2.cloudflarestorage.com`
   (`R2_ENDPOINT_URL`).
5. Preços: https://developers.cloudflare.com/r2/pricing/ (consultado em
   2026-12-15). Configure um aviso de cobrança no painel da Cloudflare
   (**Notifications**), já que o R2 tem uma franquia gratuita e depois cobra por
   uso.

**[não testado]**.

### 4.4 Instagram + Página do Facebook (opcional)

O publicador posta o Reel no Instagram **e** em uma Página do Facebook
vinculada.

1. A conta do Instagram precisa ser **Profissional** (Business ou Creator) e
   estar vinculada a uma **Página do Facebook** que você administra.
2. Crie uma conta de desenvolvedor da Meta em https://developers.facebook.com/,
   depois **My Apps → Create App**, e adicione os produtos Instagram API e
   Facebook Login.
3. No **Graph API Explorer** (menu *Tools*) escolha o seu app e gere um token de
   usuário com as permissões `instagram_basic`, `instagram_content_publish`,
   `pages_show_list`, `pages_read_engagement` e `pages_manage_posts`. Troque-o
   por um token de longa duração, como descrito em
   https://developers.facebook.com/docs/facebook-login/guides/access-tokens/get-long-lived
   . Esse é o `INSTAGRAM_ACCESS_TOKEN`.
4. No Explorer, chame `me/accounts?fields=id,name,instagram_business_account`. O
   número dentro de `instagram_business_account` é o `INSTAGRAM_USER_ID`.
5. **App settings → Basic** mostra o `INSTAGRAM_APP_ID` e o
   `INSTAGRAM_APP_SECRET` (o secret é usado só para renovar o token com o
   `refresh_instagram_token.py`; tokens de longa duração valem cerca de 60
   dias).
6. A API em si é gratuita; apps em modo de desenvolvimento só conseguem postar
   em contas que tenham uma função no app. Pode ser preciso passar pela revisão
   do app para postar em nome de outras pessoas. Documentação:
   https://developers.facebook.com/docs/instagram-platform/content-publishing

**[não testado]**. Os nomes das permissões e dos menus mudam; a documentação da
Meta é a fonte da verdade.

### 4.5 TikTok (opcional, avançado)

Mesmo sem nenhuma conta, o workflow já **deixa preparado** cada clipe, junto com
um arquivo de legendas, em `out/tiktok/<videoId>/` para você postar à mão. O
envio automático (`upload_tiktok.py`, nó `upload-tiktok`, desativado por padrão)
precisa de:

1. Uma conta de desenvolvedor do TikTok e um app em
   https://developers.tiktok.com/ com a Content Posting API (o envio para a
   caixa de entrada/rascunho).
2. `TIKTOK_CLIENT_KEY` e `TIKTOK_CLIENT_SECRET`, da página do app.
3. Um arquivo `tiktok_tokens.json` ao lado dos scripts, contendo
   `{"refresh_token": "..."}`, que você obtém executando por conta própria o
   fluxo de login OAuth do TikTok (documentação:
   https://developers.tiktok.com/doc/oauth-user-access-token-management). O
   projeto não inclui esse fluxo de login.

**[não testado]**.

---

## Parte 5. O arquivo `.env`, campo por campo

Copie o modelo e abra em qualquer editor de texto (Bloco de Notas, TextEdit):

Windows: `copy .env.example .env`

Regras: um `CHAVE=valor` por linha, **sem espaços em volta do `=`, sem aspas e
sem comentários depois do valor**. Nunca compartilhe nem envie este arquivo para
o Git (ele já está no `.gitignore`).

| Campo | O que é | De onde vem |
|---|---|---|
| `OPENAI_API_KEY` | Chave para a transcrição do áudio. **Obrigatória.** | 4.1 |
| `INSTAGRAM_ACCESS_TOKEN` | Token da Meta de longa duração | 4.4 passo 3 |
| `INSTAGRAM_USER_ID` | Número da conta profissional do Instagram | 4.4 passo 4 |
| `INSTAGRAM_APP_ID` / `INSTAGRAM_APP_SECRET` | Usados só para renovar o token | 4.4 passo 5 |
| `R2_ACCESS_KEY_ID` / `R2_SECRET_ACCESS_KEY` | Credenciais do bucket | 4.3 passo 4 |
| `R2_ENDPOINT_URL` | `https://<account-id>.r2.cloudflarestorage.com` | 4.3 passo 4 |
| `R2_PUBLIC_URL` | Endereço público do bucket | 4.3 passo 3 |
| `R2_BUCKET_NAME` | Nome do bucket | 4.3 passo 2 |
| `TIKTOK_CLIENT_KEY` / `TIKTOK_CLIENT_SECRET` | App do TikTok | 4.5 |
| `CLIPS_READY_DIR` / `CLIPS_TIKTOK_DIR` | Pastas de saída opcionais (padrão `out/ready`, `out/tiktok`) | você escolhe |

Deixe vazio o que você não usa. Para a primeira execução, só a `OPENAI_API_KEY`
é necessária.

---

## Parte 6. Inicie o n8n

Inicie sempre **a partir da pasta do projeto** e com o ambiente virtual ativo
(Parte 3); senão o workflow não encontra o `python`, o `whisper`, o `yt-dlp` nem
os scripts dele.

Windows (PowerShell):

```powershell
.\start_n8n.cmd
```

Os dois carregam o `.env` e depois executam `n8n start`. Quando ele avisar que o
editor está pronto, abra http://localhost:5678 no navegador e crie a conta de
dono que o n8n pedir (ela fica guardada só no seu computador).

Se o n8n reclamar que o nó **Execute Command** é desconhecido ou está
desativado, a sua versão do n8n o exclui por padrão. Veja a documentação do n8n
sobre a variável de ambiente `NODES_EXCLUDE` e remova dela o
`n8n-nodes-base.executeCommand`. **[não testado]**.

---

## Parte 7. Importe o workflow e crie as credenciais

1. No n8n: **Workflows → menu ⋯ → Import from file** e escolha
   `workflow/clips-autopilot.workflow.json`. (Alternativa pela linha de comando:
   `n8n import:workflow --input=workflow/clips-autopilot.workflow.json`.)
2. O arquivo **não** contém credenciais. Os nós que precisam de uma mostram um
   aviso.
3. **Credencial da OpenAI:** abra o nó `OpenAI Chat Model` → **Credential** →
   **Create new** → cole a mesma chave da OpenAI → Save. Escolha um modelo de
   chat que a sua conta possa usar, se o `gpt-4o` não estiver disponível para
   você.
4. **Credencial do YouTube:** abra o `busca-video-manual` → **Credential →
   Create new → YouTube OAuth2 API**. O n8n mostra a **OAuth Redirect URL**:
   copie para o console do Google (4.2 passo 5). Cole o Client ID e o Secret,
   clique em **Sign in with Google** e aceite. Depois selecione essa credencial
   nos outros nós do YouTube (`busca-acervo`, `detalhes-episodios`, `Upload a
   video`).
5. Salve o workflow (Ctrl+S / Cmd+S).

**[não testado]**: a importação do arquivo é verificada pelo CI; criar as
credenciais depende das suas contas.

---

## Parte 8. Escolha o vídeo

A primeira execução é **manual**. Abra o nó `link-video-manual` e cole, em
`youtube_url`, o endereço de um vídeo que seja **seu ou que você tenha permissão
para usar**, de preferência com uma única pessoa falando para a câmera e de 5 a
20 minutos de duração (um vídeo curto sai mais barato para o primeiro teste).

O modo agendado (`Trigger Acervo`, desativado) escolhe episódios dos canais
listados no nó `canais-acervo` (marcadores `UC_REPLACE_WITH_CHANNEL_ID_n`; use
canais que sejam seus ou que você esteja autorizado a reaproveitar). Ele só
aceita episódios entre 120 e 150 minutos.

Idioma: o workflow parte do princípio de que o áudio está em **inglês**. Para
usar outro idioma, edite `language=en` no `whisper_transcribe.py`,
`--language en` no nó `gerar-legenda`, `--sub-lang en` no `baixa-legenda`, os
nomes `.en.vtt` e o prompt do nó `AI Agent`.

---

## Parte 9. Execute e confira o resultado

1. Abra o workflow e clique em **Execute workflow** no gatilho
   `Trigger Video Especifico`.
2. Veja os nós ficarem verdes um por um. Um vídeo longo leva bastante tempo
   (download, transcrição, rastreamento de rosto, legendas).
3. Quando terminar, os seus clipes estarão em `out/ready/<videoId>/`:
   - `clip_1.mp4`, `clip_2.mp4`... (vertical 1080×1920, legendas gravadas no
     vídeo, de 30 a 90 segundos cada, até 6 por vídeo)
   - um arquivo de metadados por clipe, com o título, a descrição e as hashtags
     sugeridos.
4. Abra um clipe em qualquer player de vídeo. O esperado: a pessoa que fala
   enquadrada no corte vertical, legendas palavra por palavra gravadas no vídeo
   e um título curto de capa nos primeiros 1,5 segundo.

**[não testado]** de ponta a ponta (precisa de chaves e de um vídeo real). As
etapas de corte e de legenda são testadas em um vídeo gerado pelo
`tests/smoke_test.py`.

Se nada for produzido, veja a Parte 11.

---

## Parte 10. Publique (opcional)

Tudo abaixo vem **desativado por padrão**.

- **YouTube:** ative o nó `Upload a video`. Ele envia como **privado**, com um
  horário de publicação agendado, para que nada vá ao ar sem querer.
- **Instagram + Facebook:** preencha os campos `INSTAGRAM_*` e `R2_*` e, no nó
  `gate-instagram`, defina `HORAS_INSTAGRAM` (por exemplo `[13, 20]`, as horas do
  dia em que é permitido colocar na fila). O clipe é enviado para o R2 e entra
  numa fila; alguma coisa precisa publicar essa fila. Use o exemplo de GitHub
  Actions em `examples/github-actions/`: copie os dois arquivos para
  `.github/workflows/` do **seu próprio** repositório, troque `OWNER/REPO` e
  adicione os secrets do repositório citados nos arquivos (**Settings → Secrets
  and variables → Actions**). O publicador é o
  `scripts/publica_instagram_nuvem.py`. Renove o token antes de ele vencer
  (cerca de a cada 60 dias) com `python refresh_instagram_token.py`; ele salva o
  token novo no `.env`; reinicie o n8n depois.
- **TikTok:** poste à mão a partir de `out/tiktok/<videoId>/` (as legendas estão
  no arquivo `.md`), ou configure o 4.5 e ative o `upload-tiktok`.

---

## Parte 11. Problemas comuns

| O que você vê | Causa e solução |
|---|---|
| `'python' is not recognized` (Windows) | O Python não está instalado, ou o ambiente virtual não está ativo. Rode o comando de ativação da Parte 3. |
| `ModuleNotFoundError: No module named 'cv2'` (ou `boto3`, `PIL`) | Você não está dentro do ambiente virtual, ou o `pip install -r requirements.txt` não terminou. Ative o ambiente e rode de novo. |
| `whisper` não encontrado | Mesma causa: o n8n não foi iniciado a partir de um ambiente ativado. Feche o n8n, ative o `.venv` e inicie de novo (Parte 6). |
| `RuntimeError: Missing environment variable(s): ...` | Um dos nomes listados está vazio no `.env`, ou o n8n não foi iniciado com o `start_n8n`. Preencha o `.env` e reinicie. |
| `CORTA_VIDEO_FAIL (video): ...` | O ffmpeg falhou. Rode `ffmpeg -version`; atualize o ffmpeg. O texto depois dos dois pontos é o erro do próprio ffmpeg. |
| Erro `401` da OpenAI / "Incorrect API key provided" | Chave errada ou revogada. Crie uma nova (4.1). |
| Erro `429` da OpenAI / "You exceeded your current quota" | A conta está sem crédito. Adicione crédito em Billing (4.1). |
| yt-dlp: "Sign in to confirm you're not a bot" ou outros erros de download | O YouTube bloqueou o download. Atualize o yt-dlp (`pip install -U yt-dlp`), tente de novo mais tarde ou use um arquivo de vídeo que você já tenha: coloque-o na pasta com o nome `video_<id>.mp4`. |
| n8n: "The workflow has issues" antes de executar | Algum nó ainda está sem credencial (Parte 7). |
| Windows: `Activate.ps1 cannot be loaded because running scripts is disabled` | Rode `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` uma vez. |
| Clipes cortados no centro, sem seguir o rosto | O rosto de quem fala não foi detectado (pequeno, de lado, ou sem rosto). O script volta para um movimento lento de câmera. Use um vídeo com o rosto bem visível. |

As mensagens da OpenAI, do Google, da Meta, da Cloudflare e do TikTok são
escritas por esses serviços e podem mudar; procure o texto do erro na
documentação deles.

---

## Parte 12. Lembretes de segurança

- As chaves ficam só no `.env` e nas credenciais do n8n. Nunca em uma captura de
  tela, em um chat ou em um arquivo que você envia.
- Defina limites de gastos (4.1, 4.3) antes da primeira execução de verdade.
- O `yt-dlp --remote-components ejs:github` faz o yt-dlp buscar um script
  auxiliar no GitHub a cada execução: leia sobre isso em
  https://github.com/yt-dlp/yt-dlp antes de decidir mantê-lo.
- O n8n não deve ficar exposto à internet. Mantenha-o em `localhost`.

Encontrou um problema neste guia? Abra uma issue (veja o
[CONTRIBUTING](../CONTRIBUTING.md)).
