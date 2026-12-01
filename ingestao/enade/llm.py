
"""Revisao textual conservadora assistida por Ollama.

O Python remove residuos conhecidos da extracao antes da chamada
ao modelo. A IA corrige erros evidentes de OCR.

Alteracoes suspeitas sao rejeitadas e o documento original
e preservado.
"""

import copy
import json
import logging
import re

import requests

from .modelos import montar_texto_completo


log = logging.getLogger("llm")

OLLAMA_URL = "http://localhost:11434/api/chat"
OLLAMA_MODELO = "qwen2.5:7b"
TIMEOUT_SEGUNDOS = 300

# Exige que pelo menos 90% do tamanho do texto legitimo seja preservado.
PROPORCAO_MINIMA_TEXTO = 0.90

# Identificadores conhecidos de residuos da extracao ENADE.
PADRAO_RESIDUO_ENADE = re.compile(
    r"\s+(?:VALIDINEP2023|VALIDIN3P2023|VALIDIN3P2)[\s\S]*$",
    flags=re.IGNORECASE,
)


def _remover_residuo_conhecido(texto):
    """Remove residuos ENADE conhecidos no final do campo."""

    if not isinstance(texto, str) or not texto:
        return texto

    ocorrencia = PADRAO_RESIDUO_ENADE.search(texto)

    if not ocorrencia:
        return texto

    conteudo_legitimo = texto[:ocorrencia.start()].rstrip()

    # Caso 1: o conteudo termina em pontuacao.
    if conteudo_legitimo.endswith((".", "!", "?", ";")):
        return conteudo_legitimo

    # Caso 2: questoes discursivas com campo de rascunho.
    if re.search(
        r"RASCUNHO\s+(?:\d+\s*)+$",
        conteudo_legitimo,
        flags=re.IGNORECASE,
    ):
        return conteudo_legitimo

    # Sem evidencia suficiente, nao remove nada.
    return texto


def _preparar_documento(documento):
    """Prepara uma copia do documento antes de chamar a IA."""

    preparado = copy.deepcopy(documento)

    enunciado = preparado.get("enunciado")

    if isinstance(enunciado, str):
        preparado["enunciado"] = _remover_residuo_conhecido(
            enunciado
        )

    alternativas = preparado.get("alternativas", [])

    if isinstance(alternativas, list):
        for alternativa in alternativas:
            if not isinstance(alternativa, dict):
                continue

            texto = alternativa.get("texto")

            if isinstance(texto, str):
                alternativa["texto"] = _remover_residuo_conhecido(
                    texto
                )

    return preparado


def _montar_prompt(documento):
    """Prepara instrucoes conservadoras para a revisao."""

    entrada = {
        "tipo_questao": documento.get("tipo_questao"),
        "texto_base": documento.get("texto_base", ""),
        "enunciado": documento.get("enunciado", ""),
        "alternativas": documento.get("alternativas", []),
    }

    dados_json = json.dumps(
        entrada,
        ensure_ascii=False,
        indent=2,
    )

    return f"""
Voce e um corretor de OCR de provas oficiais do ENADE.

Sua tarefa e corrigir exclusivamente erros mecanicos e evidentes
de reconhecimento optico de caracteres.

Voce NAO deve resumir, reescrever ou melhorar o texto.

REGRAS OBRIGATORIAS:

1. Preserve todas as informacoes legitimas.
2. Preserve a ordem dos paragrafos e das frases.
3. Nao resuma nem parafraseie.
4. Nao invente palavras para preencher trechos ilegiveis.
5. Preserve nomes proprios, siglas, numeros, datas e formulas.
6. Preserve URLs, creditos de fotografias, legendas e referencias.
7. Corrija palavras separadas ou unidas incorretamente pelo OCR
   somente quando a correcao for evidente.
8. Nao altere o significado do texto.
9. Preserve exatamente a quantidade, as letras e a ordem
   das alternativas.
10. Nao invente alternativas.
11. Nao altere nem tente inferir o gabarito.
12. Em questoes discursivas, preserve todos os comandos e itens
    como a), b), c), etc.
13. Se houver duvida sobre uma palavra, mantenha o texto original.
14. Se nao conseguir revisar com seguranca, mantenha os campos
    originais e marque requer_revisao como true.
15. Retorne o texto completo de cada campo.
16. Preserve integralmente qualquer conteudo que nao tenha sido
    removido pela limpeza deterministica do Python.
17. Nao remova campos de rascunho, numeracoes, instrucoes
    ou identificacoes editoriais.
18. Nao considere um trecho descartavel apenas por parecer
    repetitivo ou nao fazer parte do enunciado principal.
19. Se nao puder preservar integralmente o conteudo,
    retorne requer_revisao como true.
20. Em questoes discursivas, texto_base vazio e valido.
21. Nao considere que o texto-base esta ausente quando
    o conteudo estiver corretamente dentro de enunciado.
22. Nunca mova conteudo entre texto_base e enunciado.
23. Preserve a distribuicao original dos campos.

IMPORTANTE:
- O Python ja realizou uma limpeza deterministica de residuos
  conhecidos da extracao.
- Nao remova outras palavras, simbolos ou identificacoes
  sem certeza de que sao erros de OCR.
- Nao altere o gabarito.
- Nao acrescente explicacoes fora do JSON.

Responda SOMENTE com JSON valido neste formato:

{{
  "texto_base": "texto completo revisado",
  "enunciado": "enunciado completo revisado",
  "alternativas": [
    {{"letra": "A", "texto": "texto completo da alternativa"}}
  ],
  "requer_revisao": false,
  "motivos_revisao": []
}}

DADOS ORIGINAIS:
{dados_json}
"""


def _proporcao_tamanho(original, revisado):
    """Compara o tamanho dos textos sem considerar espacos externos."""

    original = (original or "").strip()
    revisado = (revisado or "").strip()

    if not original:
        return 1.0 if not revisado else 0.0

    return len(revisado) / len(original)


def _marcadores_protegidos(texto):
    """Identifica referencias que nao podem desaparecer."""

    texto = texto or ""

    padroes = [
        r"https?://\S+",
        r"\b\d{1,2}\s+de\s+\w+\s+de\s+\d{4}\b",
        r"\b\d{1,2}[/-]\d{1,2}[/-]\d{2,4}\b",
        r"\b\d{4}\b",
        r"\bRASCUNHO\s+(?:\d+\s*)+",
    ]

    marcadores = []

    for padrao in padroes:
        marcadores.extend(
            re.findall(
                padrao,
                texto,
                flags=re.IGNORECASE,
            )
        )

    # Preserva a quantidade de identificadores editoriais.
    for marcador in ("Foto:", "Disponível em:", "Acesso em:"):
        quantidade = texto.lower().count(marcador.lower())
        marcadores.extend([marcador] * quantidade)

    return marcadores


def _validar_integridade_textual(original, resposta):
    """Rejeita cortes indevidos e referencias removidas."""

    campos = [
        "texto_base",
        "enunciado",
    ]

    campos.extend(
        f"alternativa_{indice}"
        for indice in range(len(original.get("alternativas", [])))
    )

    textos_originais = [
        original.get("texto_base", ""),
        original.get("enunciado", ""),
    ]

    textos_revisados = [
        resposta.get("texto_base", ""),
        resposta.get("enunciado", ""),
    ]

    alternativas_originais = original.get("alternativas", [])
    alternativas_revisadas = resposta.get("alternativas", [])

    textos_originais.extend(
        alternativa.get("texto", "")
        for alternativa in alternativas_originais
    )

    textos_revisados.extend(
        alternativa.get("texto", "")
        for alternativa in alternativas_revisadas
    )

    for campo, texto_original, texto_revisado in zip(
        campos,
        textos_originais,
        textos_revisados,
    ):
        proporcao = _proporcao_tamanho(
            texto_original,
            texto_revisado,
        )

        if proporcao < PROPORCAO_MINIMA_TEXTO:
            log.warning(
                "Campo %s ficou menor que o limite permitido: %.2f",
                campo,
                proporcao,
            )
            return False

    marcadores_originais = _marcadores_protegidos(
        original.get("texto_base", "")
        + "\n"
        + original.get("enunciado", "")
    )

    texto_revisado_completo = (
        resposta.get("texto_base", "")
        + "\n"
        + resposta.get("enunciado", "")
    )

    texto_revisado_normalizado = re.sub(
        r"\s+",
        " ",
        texto_revisado_completo,
    ).casefold()

    for marcador in marcadores_originais:
        marcador_normalizado = re.sub(
            r"\s+",
            " ",
            marcador,
        ).casefold()

        if marcador_normalizado not in texto_revisado_normalizado:
            log.warning(
                "Marcador protegido removido: %s",
                marcador,
            )
            return False

    return True


def _validar_resposta(original, resposta):
    """Valida estrutura e integridade da resposta da IA."""

    if not isinstance(resposta, dict):
        return False

    for campo in ("texto_base", "enunciado"):
        if not isinstance(resposta.get(campo), str):
            return False

    alternativas_originais = original.get("alternativas", [])
    alternativas_novas = resposta.get("alternativas")

    if not isinstance(alternativas_novas, list):
        return False

    if not all(
        isinstance(alternativa, dict)
        for alternativa in alternativas_novas
    ):
        return False

    letras_originais = [
        alternativa.get("letra")
        for alternativa in alternativas_originais
    ]

    letras_novas = [
        alternativa.get("letra")
        for alternativa in alternativas_novas
    ]

    if letras_originais != letras_novas:
        log.warning(
            "A IA alterou a quantidade ou ordem das alternativas."
        )
        return False

    if not all(
        isinstance(alternativa.get("texto"), str)
        for alternativa in alternativas_novas
    ):
        return False

    if original.get("tipo_questao") == "discursiva":
        if alternativas_novas:
            return False

    if original.get("tipo_questao") == "objetiva":
        if alternativas_originais and not alternativas_novas:
            return False

    if not isinstance(resposta.get("requer_revisao"), bool):
        return False

    motivos = resposta.get("motivos_revisao", [])

    if not isinstance(motivos, list):
        return False

    if not all(isinstance(motivo, str) for motivo in motivos):
        return False

    return _validar_integridade_textual(original, resposta)


def _separar_rascunho(texto):
    """Retira o bloco RASCUNHO para protege-lo da revisao da IA."""

    if not isinstance(texto, str):
        return texto, ""

    padrao = re.compile(
        r"RASCUNHO\s+(?:\d+\s*){2,}",
        flags=re.IGNORECASE,
    )

    encontrado = padrao.search(texto)

    if not encontrado:
        return texto, ""

    bloco = encontrado.group(0)

    texto_sem_rascunho = (
        texto[:encontrado.start()].rstrip()
        + texto[encontrado.end():]
    ).strip()

    return texto_sem_rascunho, bloco


def revisar_documento(
    documento,
    url=OLLAMA_URL,
    modelo=OLLAMA_MODELO,
    timeout=TIMEOUT_SEGUNDOS,
):
    """Revisa o documento com Ollama e protege o bloco RASCUNHO."""

    original = copy.deepcopy(documento)

    # Remove residuos conhecidos em uma copia.
    preparado = _preparar_documento(original)

    # Retira o RASCUNHO antes de enviar o texto a IA.
    enunciado_sem_rascunho, bloco_rascunho = _separar_rascunho(
        preparado.get("enunciado", "")
    )

    entrada_ia = copy.deepcopy(preparado)
    entrada_ia["enunciado"] = enunciado_sem_rascunho

    payload = {
        "model": modelo,
        "messages": [
            {
                "role": "user",
                "content": _montar_prompt(entrada_ia),
            }
        ],
        "stream": False,
        "format": "json",
        "options": {
            "temperature": 0,
        },
    }

    try:
        resposta_http = requests.post(
            url,
            json=payload,
            timeout=timeout,
        )

        resposta_http.raise_for_status()

        conteudo = resposta_http.json()["message"]["content"]
        resposta_ia = json.loads(conteudo)

    except (
        requests.RequestException,
        ValueError,
        KeyError,
        TypeError,
    ) as erro:
        log.warning("Falha na revisao LLM: %s", erro)

        return original, {
            "status": "erro",
            "motivos": [str(erro)],
        }

    # Valida a resposta sem o RASCUNHO, pois ele sera
    # recolocado pelo proprio Python.
    if not _validar_resposta(entrada_ia, resposta_ia):
        return original, {
            "status": "rejeitado",
            "motivos": [
                "Resposta invalida, texto reduzido ou referencia removida."
            ],
        }

    # Se a IA solicitar revisao, verifica o motivo.
    if resposta_ia["requer_revisao"]:
        motivos = resposta_ia["motivos_revisao"]

        # Texto-base vazio e valido em questoes discursivas
        # quando o conteudo esta corretamente no enunciado.
        motivo_estrutura_discursiva = (
            original.get("tipo_questao") == "discursiva"
            and not original.get("texto_base", "").strip()
            and bool(motivos)
            and all(
                "texto base" in motivo.casefold()
                and "enunciado" in motivo.casefold()
                for motivo in motivos
            )
        )

        if not motivo_estrutura_discursiva:
            return original, {
                "status": "requer_revisao",
                "motivos": motivos,
            }

    # Comeca pelo original para preservar todos os metadados.
    revisado = copy.deepcopy(original)

    revisado["texto_base"] = resposta_ia["texto_base"]

    enunciado_revisado = resposta_ia["enunciado"]

    # Recoloca o bloco original sem permitir alteracoes da IA.
    if bloco_rascunho:
        enunciado_revisado = (
            enunciado_revisado.rstrip()
            + "\n\n"
            + bloco_rascunho
        )

    revisado["enunciado"] = enunciado_revisado
    revisado["alternativas"] = resposta_ia["alternativas"]

    # Recalcula o texto completo.
    revisado["texto_completo"] = montar_texto_completo(revisado)

    return revisado, {
        "status": "revisado",
        "motivos": [],
    }
