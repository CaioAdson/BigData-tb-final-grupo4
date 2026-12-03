"""Limpeza deterministica do texto extraido, aplicada antes de publicar no Kafka.

Remove o que o PDF do ENADE injeta no texto e atrapalha a busca full-text (RF13):
marca d'agua, rodape, bloco RASCUNHO e ligaduras tipograficas quebradas ("Insti tuto").
O texto_bruto original NAO e alterado, preservando a rastreabilidade (RF06).
"""
import re
import unicodedata

from .modelos import montar_texto_completo

_MARCA_DAGUA = re.compile(r"VALIDIN[A-Z0-9]*")
_CODIGO_PROVA = re.compile(r"\*R\d{3,}\*\S*")
# Depois da numeracao do rascunho (1 2 3 ...) so ha rodape da pagina.
_RASCUNHO = re.compile(r"\s*\bRASCUNHO(?:\s+\d{1,2}){3,}[\s\S]*$")
# O PDF usa ligaduras (ti, tt, fi, fl) e o extrator deixa um espaco depois delas.
# Um "ti" sozinho nao e juntado, porque pode ser o pronome ("para ti").
_LIGADURA = re.compile(r"(?<=\w(?:ti|tí|tt|fi|fl)) (?=[a-zà-ÿ])")
_AREA_A4 = 595.0 * 842.0


def limpar_texto(texto):
    if not isinstance(texto, str) or not texto:
        return texto
    t = unicodedata.normalize("NFC", texto)
    t = _MARCA_DAGUA.sub(" ", t)
    t = _CODIGO_PROVA.sub(" ", t)
    t = _RASCUNHO.sub("", t)
    anterior = None
    while anterior != t:  # repete: "justi fi cati va" precisa de mais de uma passada
        anterior, t = t, _LIGADURA.sub("", t)
    return re.sub(r"[ \t]+", " ", t).strip()


def tabela_pagina_inteira(midia: dict) -> bool:
    """O detector de tabelas do PDF as vezes engloba a pagina toda (texto de outras questoes)."""
    bbox = midia.get("bbox")
    if midia.get("tipo") != "tabela" or not bbox or len(bbox) != 4:
        return False
    x0, y0, x1, y1 = bbox
    return (x1 - x0) * (y1 - y0) / _AREA_A4 > 0.6


def limpar_documento(doc: dict) -> dict:
    """Limpa os campos pesquisaveis no proprio dicionario e o devolve."""
    for campo in ("texto_base", "enunciado"):
        if doc.get(campo):
            doc[campo] = limpar_texto(doc[campo])
    for alt in doc.get("alternativas") or []:
        if alt.get("texto"):
            alt["texto"] = limpar_texto(alt["texto"])
    midia = doc.get("midia") or []
    mantida = [m for m in midia if not tabela_pagina_inteira(m)]
    if len(mantida) != len(midia):
        doc["midia"] = mantida
        doc["midia_pendente"] = any(m.get("status") == "pendente" for m in mantida)
    doc["texto_completo"] = montar_texto_completo(doc)
    return doc