"""Metricas de qualidade do texto indexado (evidencia de engenharia de dados para o relatorio).
Uso: python scripts/relatorio_qualidade.py [--es http://localhost:9200] [--indice enade-questoes]"""
import argparse
import json
import re
import urllib.request

LIGADURA = re.compile(r"\b[a-zà-ÿ]{2,}(?:ti|tí|fi|fl) [a-zà-ÿ]{2,}", re.IGNORECASE)
AREA_A4 = 595.0 * 842.0


def buscar_todos(es, indice):
    with urllib.request.urlopen(f"{es}/{indice}/_search?size=1000") as r:
        return [h["_source"] | {"_id": h["_id"]} for h in json.load(r)["hits"]["hits"]]


def medir(docs):
    m = {"documentos": len(docs), "com_marca_dagua": 0, "com_rascunho": 0,
         "ligadura_enunciado": 0, "ligadura_texto_base": 0, "ligadura_alternativas": 0,
         "alternativas_repetidas": [], "imagens_sem_arquivo": 0, "midia_pendente": 0,
         "tabelas_pagina_inteira": 0, "objetivas_sem_gabarito": 0, "sem_competencias": 0}
    for d in docs:
        enun, base = d.get("enunciado") or "", d.get("texto_base") or ""
        alts = [a.get("texto") or "" for a in d.get("alternativas") or []]
        if "VALIDIN" in (enun + base + " ".join(alts)):
            m["com_marca_dagua"] += 1
        if "RASCUNHO" in enun:
            m["com_rascunho"] += 1
        m["ligadura_enunciado"] += bool(LIGADURA.search(enun))
        m["ligadura_texto_base"] += bool(LIGADURA.search(base))
        m["ligadura_alternativas"] += bool(LIGADURA.search(" ".join(alts)))
        if len(alts) > 1 and len(set(alts)) < len(alts):
            m["alternativas_repetidas"].append(d["_id"])
        for x in d.get("midia") or []:
            if x.get("tipo") == "imagem" and not x.get("arquivo"):
                m["imagens_sem_arquivo"] += 1
            if x.get("status") == "pendente":
                m["midia_pendente"] += 1
            b = x.get("bbox")
            if x.get("tipo") == "tabela" and b and (b[2] - b[0]) * (b[3] - b[1]) / AREA_A4 > 0.6:
                m["tabelas_pagina_inteira"] += 1
        if d.get("tipo_questao") == "objetiva" and not d.get("gabarito"):
            m["objetivas_sem_gabarito"] += 1
        if not d.get("competencias"):
            m["sem_competencias"] += 1
    return m


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--es", default="http://localhost:9200")
    ap.add_argument("--indice", default="enade-questoes")
    ap.add_argument("--saida", default="docs/experimentos/qualidade-indice.json")
    a = ap.parse_args()
    resultado = medir(buscar_todos(a.es, a.indice))
    for chave, valor in resultado.items():
        print(f"{chave:28s} {valor}")
    with open(a.saida, "w", encoding="utf-8") as f:
        json.dump(resultado, f, ensure_ascii=False, indent=2)