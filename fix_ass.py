import sys
import re
import os

ass_path = sys.argv[1]
# Texto curto da capa (opcional). Vindo vazio ou ausente, o arquivo sai
# exatamente como saia antes.
capa_texto = sys.argv[2] if len(sys.argv) > 2 else ''

with open(ass_path, 'r', encoding='utf-8') as f:
    content = f.read()

PLAY_X, PLAY_Y = 1080, 1920
content = re.sub(r'PlayResX: \d+', 'PlayResX: 1080', content)
content = re.sub(r'PlayResY: \d+', 'PlayResY: 1920', content)

# Poppins SemiBold ships as its own font family (not a Bold toggle of
# "Poppins") - the .ttf's internal family name is literally "Poppins
# SemiBold", style "Regular". Keep Bold=0 so libass looks up that family
# directly instead of hunting for a (non-existent) bold variant of it.
# Font file lives in fontsdir passed to the `ass` filter by queimar-legenda
# (<repo>/fonts, fetched by download_assets.py), not system-installed.
FONT_NAME = 'Poppins SemiBold'
# #FFDE21 (RGB) -> ASS colour is &H BBGGRR (alpha byte omitted = opaque)
PRIMARY_COLOUR = '&H21DEFF'   # yellow FFDE21
OUTLINE_COLOUR = '&H000000'   # black, thin contour (see Outline width below)
# Soft drop shadow so the text reads as gently floating above the video,
# not a heavy stamped-on look. &HAABBGGRR - alpha 60 is ~37% transparent
# (00=opaque, FF=invisible), a bit stronger than the first pass (80), which was too faint. Shadow
# distance bumped to match.
SHADOW_COLOUR = '&H60000000'
SHADOW_DISTANCE = '3'
# A target text height was measured of ~70-80px directly off a screenshot
# of the 1080x1920 output - set fontsize as a fixed pixel target instead of
# scaling off the srt->ass conversion's own (arbitrary, ffmpeg-chosen)
# default size, which made the actual rendered size a moving target.
#
# Measured in pixels on a rendered frame, not estimated: at 95 a lowercase word
# came out about 56px tall, below the 70-80px target above; at 135 it is about
# 80px, and a long word (15 letters) takes about 720px of the 1080px width,
# leaving ample margin on each side. 155 was tried and gets too close to the
# edge.
FONTSIZE_PX = 135
# Text position: a bit below center of the 1080x1920 canvas.
POS_X = 540
POS_Y = 1250

# ---------------------------------------------------------------- capa
# Short cover text burned in from second 0. YouTube uses the first frame as the
# thumbnail in the feed, and without a cover that frame shows whatever single
# word happens to be spoken at that instant.
#
# Tudo sai dentro do proprio .ass: a caixa e desenhada com os comandos de vetor
# do ASS, entao nao entra filtro novo de ffmpeg nem imagem gerada.
#
# CALIBRACAO, medida e nao estimada: o libass renderiza esta fonte a 0.5627 da
# largura que o Pillow reporta pro mesmo tamanho nominal. Verificado contando
# pixels amarelos de um frame renderizado a fontsize 170 - 879px reais contra
# 1562px do Pillow. Sem o fator, a largura calculada erra 78% pra mais e o
# texto quebra em linhas sem nenhuma necessidade.
FATOR_LIBASS = 0.5627
CAPA_ATE = '0:00:01.50'      # how long the cover stays on screen
CAPA_MAX_CAIXA = 1000        # a caixa nunca encosta na borda
CAPA_PAD_X, CAPA_PAD_Y = 40, 24
CAPA_RAIO = 28               # cantos levemente arredondados
CAPA_ENTRELINHA = 1.2
CAPA_TAM_MAX, CAPA_TAM_MIN = 180, 110
FONTE_TTF = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                         'fonts', 'Poppins-SemiBold.ttf')


def _largura(texto, tamanho):
    """Largura em unidades do ASS. Cai num palpite por caractere se o Pillow
    nao estiver disponivel - melhor uma capa torta que a rodada quebrada."""
    try:
        from PIL import ImageFont
        f = ImageFont.truetype(FONTE_TTF, tamanho)
        bb = f.getbbox(texto)
        return (bb[2] - bb[0]) * FATOR_LIBASS
    except Exception:
        return len(texto) * tamanho * 0.32


def _escolhe_tamanho(texto, limite):
    for t in range(CAPA_TAM_MAX, CAPA_TAM_MIN - 1, -2):
        if _largura(texto, t) <= limite:
            return t, True
    return CAPA_TAM_MIN, False


def _quebra(texto, tamanho, limite):
    linhas, atual = [], ''
    for p in texto.split():
        teste = (atual + ' ' + p).strip()
        if _largura(teste, tamanho) <= limite or not atual:
            atual = teste
        else:
            linhas.append(atual)
            atual = p
    if atual:
        linhas.append(atual)
    return linhas


def _caixa(x, y, w, h, r):
    return (f'm {x+r} {y} l {x+w-r} {y} b {x+w} {y} {x+w} {y} {x+w} {y+r} '
            f'l {x+w} {y+h-r} b {x+w} {y+h} {x+w} {y+h} {x+w-r} {y+h} '
            f'l {x+r} {y+h} b {x} {y+h} {x} {y+h} {x} {y+h-r} '
            f'l {x} {y+r} b {x} {y} {x} {y} {x+r} {y}')


def monta_capa(texto):
    """Devolve (linhas de estilo, linhas de evento) da capa."""
    texto = re.sub(r'\s+', ' ', texto).strip().upper()
    if not texto:
        return [], []
    limite = CAPA_MAX_CAIXA - CAPA_PAD_X * 2
    tamanho, coube = _escolhe_tamanho(texto, limite)
    linhas = [texto] if coube else _quebra(texto, tamanho, limite)

    passo = int(tamanho * FATOR_LIBASS * CAPA_ENTRELINHA)
    w = int(max(_largura(l, tamanho) for l in linhas)) + CAPA_PAD_X * 2
    h = passo * len(linhas) + CAPA_PAD_Y * 2
    x0 = (PLAY_X - w) // 2
    y0 = PLAY_Y // 2 - h // 2

    estilos = [
        f'Style: CapaCaixa,{FONT_NAME},{tamanho},&H00000000,&H00000000,'
        f'&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,0,0,7,0,0,0,1',
        f'Style: CapaTexto,{FONT_NAME},{tamanho},{PRIMARY_COLOUR},{PRIMARY_COLOUR},'
        f'&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,0,0,5,0,0,0,1',
    ]
    eventos = [
        f'Dialogue: 0,0:00:00.00,{CAPA_ATE},CapaCaixa,,0,0,0,,'
        rf'{{\p1\pos(0,0)\an7\c&H000000&\bord0\shad0}}'
        rf'{_caixa(x0, y0, w, h, CAPA_RAIO)}{{\p0}}'
    ]
    primeira = y0 + CAPA_PAD_Y + passo // 2
    for i, linha in enumerate(linhas):
        eventos.append(
            f'Dialogue: 1,0:00:00.00,{CAPA_ATE},CapaTexto,,0,0,0,,'
            rf'{{\pos({PLAY_X // 2},{primeira + i * passo})\an5}}{linha}')
    return estilos, eventos


def adjust_style(match):
    parts = match.group(0).split(',')
    parts[1] = FONT_NAME
    parts[2] = str(FONTSIZE_PX)
    parts[3] = PRIMARY_COLOUR
    parts[5] = OUTLINE_COLOUR
    parts[6] = SHADOW_COLOUR
    parts[7] = '0'    # Bold off - weight comes from the font family itself
    parts[16] = '2'   # Outline (thin black contour, was 4)
    parts[17] = SHADOW_DISTANCE
    parts[19] = '130'
    parts[20] = '130'
    parts[22] = '0'
    return ','.join(parts)

content = re.sub(r'^Style: Default,.+$', adjust_style, content, flags=re.MULTILINE)

def add_pos(match):
    line = match.group(0)
    parts = line.split(',', 9)
    if len(parts) == 10:
        parts[9] = f'{{\\pos({POS_X},{POS_Y})}}' + parts[9]
    return ','.join(parts)

content = re.sub(r'^Dialogue: .+$', add_pos, content, flags=re.MULTILINE)

# A capa entra DEPOIS do add_pos: aquele re.sub carimba a posicao da legenda
# falada em toda linha de Dialogue, e a capa tem posicao propria.
if capa_texto.strip():
    estilos, eventos = monta_capa(capa_texto)
    if eventos:
        NL = chr(10)
        content = re.sub(r'^(Style: Default,.+)$',
                         lambda m: m.group(1) + NL + NL.join(estilos),
                         content, count=1, flags=re.MULTILINE)
        content = content.rstrip(NL) + NL + NL.join(eventos) + NL

with open(ass_path, 'w', encoding='utf-8') as f:
    f.write(content)

print("FIX_ASS_OK")
# n8n's Execute Command node can lose stdout from nested processes on Windows,
# so this script also writes its result to a result file next to its output.
with open(ass_path + '.log', 'w') as sf:
    sf.write("FIX_ASS_OK")
