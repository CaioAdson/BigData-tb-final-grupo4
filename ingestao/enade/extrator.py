
"""Extracao de provas e gabaritos do ENADE (PDF -> documentos por questao).

Estrategia:
  1. Le o PDF linha a linha com pdfplumber, guardando pagina e posicao vertical.
  2. Segmenta por cabecalhos 'QUESTAO NN' / 'QUESTAO DISCURSIVA NN'.
  3. Em cada bloco separa texto-base, enunciado e alternativas A-E.
  4. Cruza com o gabarito (PDF separado); 'Anulada' vira anulada=True.
  5. Imagens ficam como midia pendente; tabelas viram Markdown.
"""

import logging
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path

import pdfplumber

from .modelos import gerar_id, montar_texto_completo


log = logging.getLogger("extrator")


# ---------------------------------------------------------------------
# Expressoes regulares
# ---------------------------------------------------------------------

RE_CABECALHO = re.compile(
    r"^\s*QUESTAO\s+(DISCURSIVA(?:\s+|$))?(\d{1,2})?\s*(\(.*\))?\s*$",
    re.IGNORECASE
)

RE_FIM = re.compile(
    r"^\s*QUESTIONARIO\s+DE\b",
    re.IGNORECASE
)

RE_ALT = re.compile(
    r"^\(?([A-E])(?:\)|\.|\s|$)\s*(.*)$",
    re.IGNORECASE
)

RE_COMANDO = re.compile(
    r"^(COM BASE|CONSIDERANDO|CONSIDERE|A PARTIR|ASSINALE|ANALISE|"
    r"EM RELACAO|DIANTE|DE ACORDO|NESSE CONTEXTO|NESSE SENTIDO|"
    r"TENDO EM VISTA|SOBRE|ACERCA|A RESPEITO|COM RELACAO|"
    r"E CORRETO|JULGUE|AVALIE|IDENTIFIQUE|QUAL|QUAIS|COMO|"
    r"ESCREVA|ELABORE|REDIJA|JUSTIFIQUE|EXPLIQUE|APRESENTE)\b"
)

RE_INICIO_ENUNCIADO = re.compile(
    r"(?<!\S)(?P<inicio>"
    r"COM BASE|"
    r"CONSIDERE(?:-SE)?|"
    r"ACERCA(?:\s+DE)?|"
    r"A RESPEITO(?:\s+DE)?|"
    r"COM RELACAO(?:\s+A)?|"
    r"EM RELACAO(?:\s+A)?|"
    r"APOS|"
    r"A PARTIR|"
    r"DIANTE|"
    r"NESSE CONTEXTO|"
    r"NESSE SENTIDO|"
    r"TENDO EM VISTA"
    r")\b",
    re.IGNORECASE
)

RE_FIM_FRASE = re.compile(r"[.!?:;»”\"]\s*$")

RUIDO_PADRAO = [
    re.compile(r"^\s*[ÁA]REA\s+LIVRE\s*$", re.IGNORECASE),
    re.compile(r"^\s*\*[A-Z0-9]{6,}\*\s*$"),
]

RE_GAB = re.compile(
    r"\b(\d{1,2})\b\s*[-–:.)]?\s*(ANULADA|ANULADO|[A-E])\b",
    re.IGNORECASE
)


# ---------------------------------------------------------------------
# Estruturas e normalizacao
# ---------------------------------------------------------------------

@dataclass
class Linha:
    texto: str
    pagina: int
    top: float


def _normalizar_texto(texto: str) -> str:
    """Converte para maiusculas e remove acentos."""
    texto = unicodedata.normalize("NFKD", texto.upper())
    return "".join(
        caractere
        for caractere in texto
        if not unicodedata.combining(caractere)
    )


def _normalizar_com_mapa(texto: str) -> tuple[str, list[int]]:
    """Normaliza o texto e guarda a posicao original de cada caractere.

    O mapa permite localizar um trecho no texto original mesmo quando
    a normalizacao expande algum caractere.
    """
    partes = []
    mapa = []

    for indice, caractere in enumerate(texto):
        normalizado = unicodedata.normalize("NFKD", caractere.upper())

        for novo_caractere in normalizado:
            if not unicodedata.combining(novo_caractere):
                partes.append(novo_caractere)
                mapa.append(indice)

    return "".join(partes), mapa


def _ruido(texto: str, extra=()) -> bool:
    texto_normalizado = _normalizar_texto(texto)

    return any(
        padrao.match(texto_normalizado)
        for padrao in RUIDO_PADRAO
    ) or any(
        padrao.match(texto)
        for padrao in extra
    )


# ---------------------------------------------------------------------
# Leitura do PDF
# ---------------------------------------------------------------------

def ler_linhas(pdf, ruido_extra=()) -> list[Linha]:
    linhas = []

    for numero_pagina, page in enumerate(pdf.pages, start=1):
        palavras = page.extract_words(
            x_tolerance=2,
            y_tolerance=3,
            keep_blank_chars=False
        )

        if not palavras:
            continue

        # Ignora elementos deslocados para fora da pagina fisica.
        palavras = [
            palavra for palavra in palavras
            if (
                float(palavra["x0"]) >= 0
                and float(palavra["x1"]) <= page.width
                and float(palavra["top"]) >= 0
                and float(palavra["bottom"]) <= page.height
            )
        ]

        if not palavras:
            continue

        palavras = sorted(
            palavras,
            key=lambda palavra: (
                float(palavra["top"]),
                float(palavra["x0"])
            )
        )

        # Descobre onde comecam os cabecalhos das questoes.
        posicoes_cabecalho = []

        for palavra in palavras:
            if _normalizar_texto(palavra["text"]) != "QUESTAO":
                continue

            top = float(palavra["top"])
            x0 = float(palavra["x0"])

            proximas = [
                p for p in palavras
                if abs(float(p["top"]) - top) <= 2.5
                and x0 <= float(p["x0"]) <= x0 + 120
            ]

            proximas.sort(key=lambda p: float(p["x0"]))

            tokens = [
                _normalizar_texto(p["text"])
                for p in proximas
            ]

            trecho = " ".join(tokens)

            if (
                re.search(r"\bDISCURSIVA\b", trecho)
                or re.search(r"\b\d{1,2}\b", trecho)
            ):
                posicoes_cabecalho.append(x0)

        # Agrupa cabecalhos proximos, evitando contar a mesma coluna duas vezes.
        colunas_cabecalho = []

        for x in sorted(posicoes_cabecalho):
            if (
                not colunas_cabecalho
                or abs(x - colunas_cabecalho[-1]) > 30
            ):
                colunas_cabecalho.append(x)

        grupos_palavras = []

        # Quando ha cabecalhos em duas posicoes distantes, separa as colunas.
        if len(colunas_cabecalho) >= 2:
            diferencas = [
                (
                    colunas_cabecalho[i + 1] - colunas_cabecalho[i],
                    i
                )
                for i in range(len(colunas_cabecalho) - 1)
            ]

            maior_gap, indice_gap = max(diferencas)

            if maior_gap > 120:
                meio = (
                    colunas_cabecalho[indice_gap]
                    + colunas_cabecalho[indice_gap + 1]
                ) / 2

                colunas = [
                    [
                        p for p in palavras
                        if float(p["x0"]) < meio
                    ],
                    [
                        p for p in palavras
                        if float(p["x0"]) >= meio
                    ],
                ]

                grupos_palavras = [
                    coluna for coluna in colunas if coluna
                ]
            else:
                grupos_palavras = [palavras]
        else:
            grupos_palavras = [palavras]

        linhas_pagina = []

        # Reconstrui as linhas de cada coluna separadamente.
        for coluna in grupos_palavras:
            coluna = sorted(
                coluna,
                key=lambda palavra: (
                    float(palavra["top"]),
                    float(palavra["x0"])
                )
            )

            grupos = []

            for palavra in coluna:
                top = float(palavra["top"])

                if (
                    not grupos
                    or abs(top - grupos[-1][0]) > 2.5
                ):
                    grupos.append([top, [palavra]])
                else:
                    grupos[-1][1].append(palavra)

            for top, grupo in grupos:
                grupo.sort(key=lambda palavra: float(palavra["x0"]))

                texto = " ".join(
                    palavra["text"]
                    for palavra in grupo
                ).strip()

                if texto and not _ruido(texto, ruido_extra):
                    linhas_pagina.append(
                        Linha(texto, numero_pagina, top)
                    )

        # Detecta o inicio real do questionario, depois da pagina de instrucoes.
        marcador_questionario = (
            next(
                (
                    linha for linha in linhas_pagina
                    if _normalizar_texto(linha.texto).strip() in {
                        "QUESTIONARIO",
                        "QUESTIONARIO DE",
                        "QUESTIONARIO DE PERCEPCAO DA PROVA",
                    }
                ),
                None
            )
            if numero_pagina > 1
            else None
        )

        # Mantem a ordem de leitura das colunas.
        linhas.extend(linhas_pagina)

        if marcador_questionario:
            break

    return linhas


# ---------------------------------------------------------------------
# Tabelas
# ---------------------------------------------------------------------

def tabela_para_markdown(linhas_tabela) -> str:
    rows = [
        [
            (celula or "").replace("\n", " ").strip()
            for celula in linha
        ]
        for linha in linhas_tabela
        if linha
    ]

    if len(rows) < 2 or not rows[0]:
        return ""

    cabecalho = "| " + " | ".join(rows[0]) + " |"
    separador = "|" + "|".join(["---"] * len(rows[0])) + "|"

    corpo = [
        "| " + " | ".join(linha) + " |"
        for linha in rows[1:]
    ]

    return "\n".join([cabecalho, separador, *corpo])


# ---------------------------------------------------------------------
# Segmentacao das questoes
# ---------------------------------------------------------------------

def segmentar(linhas: list[Linha]):
    """Retorna lista de (numero, discursiva, inicio, fim)."""
    cabecalhos = []
    limite = len(linhas)

    padrao = re.compile(
        r"^\s*QUESTAO\s+(DISCURSIVA(?:\s+|$))?(\d{1,2})?\s*(\(.*\))?\s*$",
        re.IGNORECASE
    )

    for indice, linha in enumerate(linhas):
        texto = _normalizar_texto(linha.texto).strip()

        if (
            linha.pagina > 1
            and texto in {
                "QUESTIONARIO",
                "QUESTIONARIO DE",
                "QUESTIONARIO DE PERCEPCAO DA PROVA",
            }
        ):
            limite = indice
            break

        correspondencia = padrao.match(texto)

        if correspondencia:
            numero = (
                int(correspondencia.group(2))
                if correspondencia.group(2)
                else None
            )

            discursiva = bool(correspondencia.group(1))

            cabecalhos.append(
                (indice, numero, discursiva)
            )

    # Remove cabecalhos repetidos sem confundir objetiva e discursiva.
    cabecalhos_unicos = []
    vistos = set()

    maior_numero = max(
        (
            numero
            for _, numero, _ in cabecalhos
            if numero is not None
        ),
        default=0
    )

    for indice, numero, discursiva in cabecalhos:
        if numero is None:
            maior_numero += 1
            numero = maior_numero

        chave = (numero, discursiva)

        if chave in vistos:
            logging.warning(
                "Cabecalho repetido ignorado: questao %s (discursiva=%s)",
                numero,
                discursiva
            )
            continue

        vistos.add(chave)

        cabecalhos_unicos.append(
            (indice, numero, discursiva)
        )

    blocos = []

    for posicao, (indice, numero, discursiva) in enumerate(
        cabecalhos_unicos
    ):
        fim = (
            cabecalhos_unicos[posicao + 1][0]
            if posicao + 1 < len(cabecalhos_unicos)
            else limite
        )

        blocos.append(
            (numero, discursiva, indice, fim)
        )

    return blocos


# ---------------------------------------------------------------------
# Interpretacao de cada bloco
# ---------------------------------------------------------------------

def parse_bloco(textos: list[str], discursiva: bool) -> dict:
    """Separa texto-base, enunciado e alternativas de um bloco de linhas."""
    alternativas = []
    corpo = list(textos)
    incerta = False

    if not discursiva:
        texto = " ".join(textos).strip()

        # Localiza marcadores A, B, C, D ou E.
        marcador = re.compile(
            r"(?<!\S)([A-E])\s+(?=[a-zA-Z0-9\u00C0-\u00FF\[])"
        )

        candidatos = list(marcador.finditer(texto))
        sequencia = None

        # Procura primeiro uma sequencia completa A-E.
        # Se nao encontrar, procura uma sequencia A-D.
        for quantidade in (5, 4):
            letras = "ABCDE"[:quantidade]

            for posicao in range(len(candidatos) - 1, -1, -1):
                if candidatos[posicao].group(1) != "A":
                    continue

                achados = [candidatos[posicao]]
                posicao_atual = posicao

                for letra in letras[1:]:
                    proximo = next(
                        (
                            candidato
                            for candidato in candidatos[posicao_atual + 1:]
                            if candidato.group(1) == letra
                        ),
                        None
                    )

                    if proximo is None:
                        break

                    achados.append(proximo)
                    posicao_atual = candidatos.index(proximo)

                if len(achados) == quantidade:
                    sequencia = achados
                    break

            if sequencia:
                break

        if sequencia:
            corpo = [
                texto[:sequencia[0].start()].strip()
            ]

            for numero_alternativa, marcador_alternativa in enumerate(
                sequencia
            ):
                fim = (
                    sequencia[numero_alternativa + 1].start()
                    if numero_alternativa + 1 < len(sequencia)
                    else len(texto)
                )

                conteudo = texto[
                    marcador_alternativa.end():fim
                ].strip()

                # Remove rodape do PDF quando anexado a alternativa.
                # Remove rodape do PDF quando anexado a alternativa.
                conteudo = re.sub(
                    r"\s+(?:\d{1,2}\s+)?MATEM[ÁA]TICA"
                    r"(?:\s+\d{1,3})?\s+RR\d+.*$",
                    "",
                    conteudo,
                    flags=re.IGNORECASE
                ).strip()
                
                                 # Remove rodape da prova de Formacao Geral Docente.
                conteudo = re.sub(
                    r"\s+(?:\d{1,2}\s+)?FORMA[CÇ][AÃ]O\s+GERAL\s+DOCENTE"
                    r"(?:\s+\d{1,2})?\s+RR\d+.*$",
                    "",
                    conteudo,
                    flags=re.IGNORECASE
                ).strip()

                # Numero de pagina so aparece colado na ULTIMA alternativa; as demais sao
                # delimitadas pelo marcador seguinte. Alternativas numericas ("10 1 0") nao
                # sao tocadas: so remove se o numero vier depois de algo que nao seja digito.
                if numero_alternativa == len(sequencia) - 1:
                    conteudo = re.sub(
                        r"(?<=[^\d\s])\s+\d{1,2}\s*$",
                        "",
                        conteudo
                    ).strip()
                
                # Remove o rodape do ENADE que contem a marca VALIDINEP.
                conteudo = re.sub(
                    r"VALIDINEP.*$",
                    "",
                    conteudo,
                    flags=re.IGNORECASE | re.DOTALL
                ).strip()
                
                alternativas.append({
                    "letra": marcador_alternativa.group(1),
                    "texto": conteudo
                })

    # Procura o inicio do enunciado no texto completo.
    texto_corpo = " ".join(corpo).strip()

    # Normaliza para reconhecer comandos com ou sem acentos.
    texto_normalizado, mapa_posicoes = _normalizar_com_mapa(
        texto_corpo
    )

    candidato = RE_INICIO_ENUNCIADO.search(texto_normalizado)

    if candidato:
        posicao_normalizada = candidato.start("inicio")

        # Converte a posicao normalizada para a posicao original.
        corte = (
            mapa_posicoes[posicao_normalizada]
            if posicao_normalizada < len(mapa_posicoes)
            else len(texto_corpo)
        )

        base = [
            texto_corpo[:corte].strip()
        ]

        enunciado = [
            texto_corpo[corte:].strip()
        ]

    elif RE_COMANDO.match(texto_normalizado):
        base = []
        enunciado = [texto_corpo]

    else:
        base = []
        enunciado = [texto_corpo]
        incerta = True

    return {
        "texto_base": " ".join(base).strip(),
        "enunciado": " ".join(enunciado).strip(),
        "alternativas": alternativas,
        "segmentacao_incerta": incerta,
    }


# ---------------------------------------------------------------------
# Leitura do gabarito
# ---------------------------------------------------------------------

def ler_gabarito(caminho: Path) -> dict[int, str]:
    """Le gabaritos em linhas separadas ou no formato oficial do INEP."""
    gabarito = {}

    with pdfplumber.open(caminho) as pdf:
        for pagina in pdf.pages:
            texto = pagina.extract_text() or ""
            linhas = [
                linha.strip()
                for linha in texto.splitlines()
            ]

            for linha in linhas:
                resultado = re.match(
                    r"^\s*(?:QUEST\S*\s+)?(\d{1,2})\s+"
                    r"(ANULADA|ANULADO|[A-E])\s*$",
                    _normalizar_texto(linha),
                    re.IGNORECASE
                )

                if resultado:
                    numero, resposta = resultado.groups()

                    gabarito.setdefault(
                        int(numero),
                        (
                            "ANULADA"
                            if resposta.upper().startswith("ANULAD")
                            else resposta.upper()
                        )
                    )

            # Mantem compatibilidade com o formato antigo.
            for indice in range(len(linhas) - 1):
                numeros = linhas[indice].split()
                respostas = linhas[indice + 1].split()

                if (
                    numeros
                    and all(item.isdigit() for item in numeros)
                    and len(numeros) == len(respostas)
                    and all(
                        resposta.upper() in {
                            "A", "B", "C", "D", "E", "*"
                        }
                        for resposta in respostas
                    )
                ):
                    for numero, resposta in zip(numeros, respostas):
                        gabarito.setdefault(
                            int(numero),
                            (
                                "ANULADA"
                                if resposta == "*"
                                else resposta.upper()
                            )
                        )

    return gabarito


# ---------------------------------------------------------------------
# Associacao de midia
# ---------------------------------------------------------------------

def _bloco_da_posicao(linhas, blocos_por_linha, pagina, y):
    na_pagina = [
        indice
        for indice, linha in enumerate(linhas)
        if linha.pagina == pagina
    ]

    if not na_pagina:
        return None

    anteriores = [
        indice
        for indice in na_pagina
        if linhas[indice].top <= y
    ]

    if anteriores:
        indice = max(
            anteriores,
            key=lambda i: linhas[i].top
        )
    else:
        indice = min(
            na_pagina,
            key=lambda i: linhas[i].top
        )

    return blocos_por_linha[indice]


def coletar_midia(
    pdf,
    linhas,
    blocos,
    pasta_midia: Path | None,
    prefixo: str
):
    """Retorna dict numero -> lista de midias.

    Imagens recebem status 'pendente'. Tabelas sao convertidas para Markdown.
    """
    por_linha = [None] * len(linhas)

    for numero, _, inicio, fim in blocos:
        for indice in range(inicio, fim):
            por_linha[indice] = numero

    saida: dict[int, list] = {}

    for numero_pagina, page in enumerate(pdf.pages, start=1):
        itens = []

        for imagem in page.images:
            largura = imagem["x1"] - imagem["x0"]
            altura = imagem["bottom"] - imagem["top"]

            if largura >= 15 and altura >= 15:
                itens.append((
                    "imagem",
                    (
                        imagem["x0"],
                        imagem["top"],
                        imagem["x1"],
                        imagem["bottom"]
                    ),
                    None
                ))

        try:
            for tabela in page.find_tables():
                markdown = tabela_para_markdown(tabela.extract())

                if markdown:
                    itens.append((
                        "tabela",
                        tabela.bbox,
                        markdown
                    ))

        except Exception as erro:
            log.debug(
                "find_tables falhou na pagina %s: %s",
                numero_pagina,
                erro
            )

        for tipo, bbox, markdown in itens:
            numero = _bloco_da_posicao(
                linhas,
                por_linha,
                numero_pagina,
                bbox[1]
            )

            if numero is None:
                continue

            lista = saida.setdefault(numero, [])

            item = {
                "tipo": tipo,
                "pagina": numero_pagina,
                "bbox": [
                    round(valor, 1)
                    for valor in bbox
                ]
            }

            if tipo == "tabela":
                item.update(
                    formato="markdown",
                    conteudo=markdown,
                    status="ok"
                )

            else:
                item.update(
                    formato=None,
                    conteudo=None,
                    status="pendente"
                )

                if pasta_midia:
                    try:
                        pasta_midia.mkdir(
                            parents=True,
                            exist_ok=True
                        )

                        arquivo = (
                            pasta_midia
                            / f"{prefixo}-q{numero:03d}-{len(lista) + 1}.png"
                        )

                        recorte = (
                            max(bbox[0], 0),
                            max(bbox[1], 0),
                            min(bbox[2], page.width),
                            min(bbox[3], page.height)
                        )

                        page.crop(recorte).to_image(
                            resolution=150
                        ).save(str(arquivo))

                        item["arquivo"] = str(arquivo)

                    except Exception as erro:
                        log.warning(
                            "Nao foi possivel salvar recorte: %s",
                            erro
                        )

            lista.append(item)

    return saida


# ---------------------------------------------------------------------
# Orquestracao da extracao
# ---------------------------------------------------------------------


def extrair_prova(
    pdf_prova: Path,
    pdf_gabarito: Path | None,
    *,
    area: str,
    curso: str,
    ano: int,
    qtd_fg: int = 27,
    pasta_midia: Path | None = None
) -> list[dict]:

    gabarito = (
        ler_gabarito(pdf_gabarito)
        if pdf_gabarito and Path(pdf_gabarito).exists()
        else {}
    )

    docs = []

    with pdfplumber.open(pdf_prova) as pdf:
        linhas = ler_linhas(pdf)
        blocos = segmentar(linhas)

        midia = coletar_midia(
            pdf,
            linhas,
            blocos,
            pasta_midia,
            f"{ano}-{Path(pdf_prova).stem}"
        )

    numeros_objetivos = {
        numero
        for numero, discursiva, _, _ in blocos
        if not discursiva
    }

    for numero, discursiva, inicio, fim in blocos:
        corpo = linhas[inicio + 1:fim]

        resultado = parse_bloco(
            [linha.texto for linha in corpo],
            discursiva
        )

        if discursiva:
            tipo_prova = "FG" if numero == 1 else "CE"
        else:
            tipo_prova = "FG" if numero <= qtd_fg else "CE"

        
        # Correcoes localizadas das formulas matematicas do ENADE 2024.

        if ano == 2024 and tipo_prova == "CE" and numero == 49:
            resultado["enunciado"] = re.sub(
                r"ax\s*\+\+\s*b\s*==\s*c",
                "ax + b = c",
                resultado["enunciado"]
            )

            resultado["enunciado"] = re.sub(
                r"a,\s*b\s*Î\s*Â\*\s*e\s*c\s*Î\s*Â",
                "a, b ∈ ℝ* e c ∈ ℝ",
                resultado["enunciado"]
            )

        if ano == 2024 and tipo_prova == "CE" and numero == 59:
            resultado["enunciado"] = re.sub(
                r"^\s*a\s+(?=Uma turma)",
                "",
                resultado["enunciado"]
            )

            resultado["enunciado"] = re.sub(
                r"números na forma.*?resultam em números irracionais",
                (
                    "números na forma a/b + c√2, "
                    "com a ∈ Z e b, c ∈ Z* "
                    "resultam em números irracionais"
                ),
                resultado["enunciado"],
                count=1,
                flags=re.IGNORECASE
            )

        if ano == 2024 and tipo_prova == "CE" and numero == 56:
            for alternativa in resultado["alternativas"]:
                letra = alternativa["letra"]

                if letra == "A":
                    alternativa["texto"] = alternativa["texto"].replace(
                        "P == 2x ++ 2y",
                        "P = 2x + 2y"
                    )

                elif letra == "B":
                    alternativa["texto"] = alternativa["texto"].replace(
                        "P == 4.x.y",
                        "P = 4·x·y"
                    )

                elif letra == "C":
                    alternativa["texto"] = alternativa["texto"].replace(
                        "P == x.y",
                        "P = x·y"
                    )

                elif letra == "D":
                    alternativa["texto"] = alternativa["texto"].replace(
                        "P == x ++ y",
                        "P = x + y"
                    )

        if ano == 2024 and tipo_prova == "CE" and numero == 60:
            resultado["enunciado"] = re.sub(
                r"responderam equivocadamente o exercício indicando.*?Analisando",
                (
                    "responderam equivocadamente o exercício indicando "
                    "que a resposta era 46√3/3 cm. Analisando"
                ),
                resultado["enunciado"],
                count=1,
                flags=re.DOTALL
            )

            for alternativa in resultado["alternativas"]:
                if alternativa["letra"] == "B":
                    alternativa["texto"] = (
                        "na resolução de problemas para trabalhar com a "
                        "trigonometria, com vistas a superar as dificuldades "
                        "dos estudantes com o conceito de seno, pois a "
                        "resposta correta é 23/2 cm."
                    )

                elif alternativa["letra"] == "C":
                    alternativa["texto"] = (
                        "em uma aula expositiva tradicional para trabalhar "
                        "com a trigonometria, com vistas a superar as "
                        "dificuldades dos estudantes com o conceito de "
                        "cosseno, pois a resposta correta é √3/2 cm."
                    )

        resposta = gabarito.get(numero)
        anulada = resposta == "ANULADA"

        identificador = gerar_id(
            curso,
            ano,
            tipo_prova,
            numero
        )

        # Acrescenta sufixo quando existe colisao entre
        # uma discursiva e uma objetiva com o mesmo numero.
        if discursiva and numero in numeros_objetivos:
            identificador += "-disc"

        documento = {
            "id": identificador,
            "area": area,
            "curso": curso,
            "ano": ano,
            "tipo_prova": tipo_prova,
            "tipo_questao": (
                "discursiva"
                if discursiva
                else "objetiva"
            ),
            "numero": numero,
            "anulada": anulada,
            "texto_base": resultado["texto_base"],
            "enunciado": resultado["enunciado"],
            "alternativas": resultado["alternativas"],
            "gabarito": (
                None
                if (anulada or discursiva)
                else resposta
            ),
            "competencias": [],
            "objetos_conhecimento": [],
            "midia": midia.get(numero, []),
            "origem": {
                "pdf": Path(pdf_prova).name,
                "pagina_inicio": linhas[inicio].pagina,
                "pagina_fim": linhas[fim - 1].pagina,
            },
            "texto_bruto": "\n".join(
                linha.texto
                for linha in corpo
            ),
        }

        documento["midia_pendente"] = any(
            item["status"] == "pendente"
            for item in documento["midia"]
        )

        documento["texto_completo"] = (
            montar_texto_completo(documento)
            or documento["texto_bruto"]
            or f"questao {numero}"
        )

        documento["qualidade"] = {
            "segmentacao_incerta": resultado["segmentacao_incerta"],
            "alternativas_incompletas": (
                not discursiva
                and len(resultado["alternativas"]) not in (4, 5)
            ),
            "sem_gabarito": (
                not discursiva
                and not anulada
                and resposta is None
            ),
        }

        docs.append(documento)

    log.info(
        "%s: %d questoes extraidas (%d com alerta de qualidade)",
        Path(pdf_prova).name,
        len(docs),
        sum(
            any(documento["qualidade"].values())
            for documento in docs
        )
    )

    return docs

