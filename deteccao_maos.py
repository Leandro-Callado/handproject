import cv2
import mediapipe as mp
import os

# =========================
# CORES
# =========================
BRANCO     = (255, 255, 255)
PRETO      = (0,   0,   0  )
VERDE      = (0,   255, 0  )
AZUL       = (255, 0,   0  )
VERMELHO   = (0,   0,   255)
AZUL_CLARO = (255, 255, 0  )

# =========================
# CONFIGURAÇÕES
# =========================
RESOLUCAO_X = 1280
RESOLUCAO_Y = 720
OFFSET      = 50

MODELO_MAOS = "hand_landmarker.task"

# Estados dos apps
bloco_notas  = False
github       = False
calculadora  = False

# Layout do teclado virtual
TECLAS = [
    ['Q', 'W', 'E', 'R', 'T', 'Y', 'U', 'I', 'O', 'P'],
    ['A', 'S', 'D', 'F', 'G', 'H', 'J', 'K', 'L'],
    ['Z', 'X', 'C', 'V', 'B', 'N', 'M', ',', '.', ' '],
]

# Conexões anatômicas da mão para desenho manual
CONEXOES_MAO = [
    (0, 1),  (1, 2),  (2, 3),  (3, 4),
    (0, 5),  (5, 6),  (6, 7),  (7, 8),
    (5, 9),  (9, 10), (10, 11),(11, 12),
    (9, 13), (13, 14),(14, 15),(15, 16),
    (13, 17),(17, 18),(18, 19),(19, 20),
    (0, 17),
]

# =========================
# MEDIAPIPE TASKS API (0.10.x+)
# mp.solutions foi removido nessa versão.
# Usamos mp.tasks.vision.HandLandmarker diretamente.
# =========================
HandLandmarker        = mp.tasks.vision.HandLandmarker
HandLandmarkerOptions = mp.tasks.vision.HandLandmarkerOptions
VisionRunningMode     = mp.tasks.vision.RunningMode

options = HandLandmarkerOptions(
    base_options=mp.tasks.BaseOptions(model_asset_path=MODELO_MAOS),
    running_mode=VisionRunningMode.IMAGE,
    num_hands=2,
    min_hand_detection_confidence=0.5,
    min_hand_presence_confidence=0.5,
    min_tracking_confidence=0.5,
)

landmarker = HandLandmarker.create_from_options(options)

# =========================
# CÂMERA
# =========================
camera = cv2.VideoCapture(0)
camera.set(cv2.CAP_PROP_FRAME_WIDTH,  RESOLUCAO_X)
camera.set(cv2.CAP_PROP_FRAME_HEIGHT, RESOLUCAO_Y)


# =========================
# FUNÇÕES
# =========================

def encontra_coord_maos(img, lado_invertido=False):
    """
    Detecta mãos com a Tasks API do MediaPipe.

    Retorna:
      - img com landmarks desenhados
      - lista de dicts: {'lado': 'Left'|'Right', 'coordenadas': [(x, y, z), ...]}

    Nota: a Tasks API recebe mp.Image (não numpy direto).
    """
    img_rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)

    # mp.Image é o formato exigido pela Tasks API
    mp_image  = mp.Image(image_format=mp.ImageFormat.SRGB, data=img_rgb)
    resultado = landmarker.detect(mp_image)

    todas_maos = []

    if not resultado.hand_landmarks:
        return img, todas_maos

    for landmarks, handedness_list in zip(resultado.hand_landmarks, resultado.handedness):
        # Converte coordenadas normalizadas → pixels
        coordenadas = [
            (
                int(lm.x * RESOLUCAO_X),
                int(lm.y * RESOLUCAO_Y),
                int(lm.z * RESOLUCAO_Y),
            )
            for lm in landmarks
        ]

        # handedness_list[0].category_name → "Left" ou "Right"
        lado_detectado = handedness_list[0].category_name
        lado = ("Right" if lado_detectado == "Left" else "Left") if lado_invertido else lado_detectado

        todas_maos.append({'lado': lado, 'coordenadas': coordenadas})
        _desenha_landmarks(img, coordenadas)

    return img, todas_maos


def _desenha_landmarks(img, coordenadas):
    """
    Desenha conexões e pontos da mão sobre o frame BGR.
    A Tasks API não fornece draw_landmarks para coordenadas em pixels,
    então fazemos manualmente via cv2.
    """
    for inicio, fim in CONEXOES_MAO:
        cv2.line(
            img,
            coordenadas[inicio][:2],
            coordenadas[fim][:2],
            VERDE, 2,
        )

    for x, y, _ in coordenadas:
        cv2.circle(img, (x, y), 5, AZUL_CLARO, cv2.FILLED)


def dedos_levantados(mao):
    """
    Retorna lista booleana [polegar, indicador, médio, anelar, mínimo].

    Lógica do polegar: compara X da ponta (4) com a junta anterior (3),
    invertendo a direção conforme o lado da mão.
    Demais dedos: ponta (Y menor) acima da penúltima junta (Y maior = mais baixo).
    """
    coords = mao['coordenadas']
    dedos  = []

    # Polegar
    if mao['lado'] == 'Right':
        dedos.append(coords[4][0] < coords[3][0])
    else:
        dedos.append(coords[4][0] > coords[3][0])

    # Indicador, médio, anelar, mínimo
    for ponta in [8, 12, 16, 20]:
        dedos.append(coords[ponta][1] < coords[ponta - 2][1])

    return dedos


def _imprime_botao(img, posicao, letra, tamanho=50, cor=BRANCO):
    x, y = posicao
    cv2.rectangle(img, (x, y), (x + tamanho, y + tamanho), cor,  cv2.FILLED)
    cv2.rectangle(img, (x, y), (x + tamanho, y + tamanho), AZUL, 2)
    cv2.putText(img, letra, (x + 15, y + 30), cv2.FONT_HERSHEY_PLAIN, 2, PRETO, 2)


def desenha_teclado(img):
    for i_linha, linha in enumerate(TECLAS):
        for i_col, letra in enumerate(linha):
            x = OFFSET + i_col  * 80
            y = OFFSET + i_linha * 80
            _imprime_botao(img, (x, y), letra)
    return img


def abrir_app(caminho):
    try:
        os.startfile(caminho)
    except Exception as e:
        print(f"Erro ao abrir '{caminho}': {e}")


def fechar_app(nome_processo):
    os.system(f'taskkill /im {nome_processo} /f')


# =========================
# LOOP PRINCIPAL
# =========================
while True:
    sucesso, img = camera.read()
    if not sucesso:
        print("Erro ao capturar frame da câmera.")
        break

    img = cv2.flip(img, 1)
    img, todas_maos = encontra_coord_maos(img, lado_invertido=True)

    if len(todas_maos) == 1:
        mao        = todas_maos[0]
        info_dedos = dedos_levantados(mao)

        if mao['lado'] == 'Left':
            img = desenha_teclado(img)

        if mao['lado'] == 'Right':
            # Indicador → Bloco de Notas
            if info_dedos == [False, True, False, False, False] and not bloco_notas:
                bloco_notas = True
                abrir_app(r'C:\Windows\System32\notepad.exe')

            # Polegar → GitHub (pasta)
            if info_dedos == [True, False, False, False, False] and not github:
                github = True
                abrir_app(r'C:\Users\Leandro\Desktop\GitHub')

            # Indicador + médio → Calculadora
            if info_dedos == [False, True, True, False, False] and not calculadora:
                calculadora = True
                abrir_app(r'C:\Windows\System32\calc.exe')

            # Mão fechada → fecha Bloco de Notas
            if info_dedos == [False, False, False, False, False] and bloco_notas:
                bloco_notas = False
                fechar_app('notepad.exe')

            # Polegar + mínimo → sair
            if info_dedos == [True, False, False, False, True]:
                break

    cv2.imshow("Controle por Gestos - MediaPipe Tasks", img)

    if cv2.waitKey(1) == 27:  # ESC
        break

# =========================
# ENCERRAMENTO
# =========================
landmarker.close()   # libera recursos do modelo corretamente
camera.release()
cv2.destroyAllWindows()