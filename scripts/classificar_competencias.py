"""RF05/RF15: classifica cada questao em competencias de uma lista fixa, com LLM local (Ollama).

Entrada: indice Elasticsearch.  Saidas: data/competencias.json (id -> lista; aplicado pelo produtor)
e docs/experimentos/competencias-log.json (modelo, tempos, falhas: evidencia para o relatorio).
Uso: python scripts/classificar_competencias.py --limite 5   # teste rapido
     python scripts/classificar_competencias.py              # acervo todo; retoma de onde parou
"""
import argparse
import json
import statistics
import sys
import time
import urllib.request
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
SAIDA = RAIZ / "data" / "competencias.json"
LOG = RAIZ / "docs" / "experimentos" / "competencias-log.json"
sys.stdout.reconfigure(encoding="utf-8")

# Taxonomia definida pelo grupo (editar aqui; nao e uma lista oficial do INEP).
COMPETENCIAS = [
    "Interpretação de textos, gráficos e dados",
    "Argumentação e análise crítica",
    "Ética, cidadania e direitos humanos",
    "Diversidade, inclusão e relações étnico-raciais e de gênero",
    "Meio ambiente e sustentabilidade",
    "Ciência, tecnologia e sociedade",
    "Raciocínio lógico-matemático e resolução de problemas",
    "Fundamentos e prática de computação",
    "Metodologias, práticas de ensino e avaliação",
    "Políticas educacionais e educação inclusiva",
    "Eletrônica, circuitos, sinais e sistemas embarcados",
]

DESCRICOES = {
    "Interpretação de textos, gráficos e dados": "o ponto central é extrair e relacionar informações de textos, tabelas, gráficos ou figuras apresentados",
    "Argumentação e análise crítica": "avaliar asserções e relações de justificativa, argumentos, posicionamentos e consequências",
    "Ética, cidadania e direitos humanos": "direitos, deveres, justiça social, violência, democracia e conduta ética",
    "Diversidade, inclusão e relações étnico-raciais e de gênero": "gênero, raça, religião, deficiência, desigualdades e respeito às diferenças",
    "Meio ambiente e sustentabilidade": "recursos naturais, resíduos, sustentabilidade e impactos ambientais",
    "Ciência, tecnologia e sociedade": "impacto social de tecnologias, inteligência artificial, trabalho e comunicação digital",
    "Raciocínio lógico-matemático e resolução de problemas": "cálculo, álgebra, geometria, probabilidade, lógica e demonstração matemática",
    "Fundamentos e prática de computação": "algoritmos, programação, estruturas de dados, redes, sistemas operacionais, bancos de dados e arquitetura de software",
    "Eletrônica, circuitos, sinais e sistemas embarcados": "circuitos elétricos e resistores, filtros, amostragem de sinais, microcontroladores, portas de entrada e saída e hardware digital",
    "Metodologias, práticas de ensino e avaliação": "planejar, conduzir e avaliar aulas, tendências de educação matemática e análise de respostas de estudantes",
    "Políticas educacionais e educação inclusiva": "legislação educacional, gestão escolar, projeto político-pedagógico e educação especial e inclusiva",
}

import re

ELETRONICA = "Eletrônica, circuitos, sinais e sistemas embarcados"
RE_ELETRONICA = re.compile(
    r"resistor|amplificador(?:es)? operaciona|flip-?flops?|\bverilog\b|\bvhdl\b|porta paralela"
    r"|teorema da amostragem|circuitos? el[eé]tricos?|sinais anal[oó]gicos|filtro passa",
    re.IGNORECASE,
)


def aplicar_regras(doc, nomes):
    """Corrige o erro sistematico do modelo em questoes de circuitos e sinais."""
    texto = " ".join(filter(None, [doc.get("texto_base"), doc.get("enunciado")]))
    return [ELETRONICA] if RE_ELETRONICA.search(texto) else nomes

def montar_prompt(doc):
    lista = "\n".join(f"{i}. {nome}: {DESCRICOES.get(nome, '')}" for i, nome in enumerate(COMPETENCIAS, 1))
    texto = " ".join(filter(None, [doc.get("texto_base"), doc.get("enunciado")]))[:2200]
    alternativas = " | ".join(f"{a['letra']}) {a['texto']}" for a in doc.get("alternativas") or [])[:900]
    return ("Voce classifica questoes do ENADE em UMA competencia principal: a que a questao mais exige "
            "para ser respondida. Leia a descricao de cada competencia e escolha o numero correspondente. "
            "Nao escolha 'Interpretacao de textos, graficos e dados' so porque a questao traz um texto: "
            "use-a apenas quando extrair informacao de texto, tabela ou grafico for o ponto central. "
            "Responda SOMENTE com JSON no formato {\"competencias\": [numero]}.\n\n"
            f"Lista:\n{lista}\n\nCurso: {doc.get('curso')}\nQuestao: {texto}\nAlternativas: {alternativas}\n")


def perguntar(modelo, prompt, url="http://localhost:11434/api/chat", timeout=300):
    corpo = json.dumps({"model": modelo, "messages": [{"role": "user", "content": prompt}],
                        "stream": False, "format": "json", "options": {"temperature": 0}}).encode()
    req = urllib.request.Request(url, data=corpo, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(json.loads(r.read())["message"]["content"])


def validar(resposta):
    numeros = resposta.get("competencias") if isinstance(resposta, dict) else None
    if not isinstance(numeros, list):
        return None
    nomes = []
    for n in numeros[:1]:
        if isinstance(n, int) and not isinstance(n, bool) and 1 <= n <= len(COMPETENCIAS):
            if COMPETENCIAS[n - 1] not in nomes:
                nomes.append(COMPETENCIAS[n - 1])
    return nomes or None


def buscar_docs(es, indice):
    url = f"{es}/{indice}/_search?size=1000&_source=id,curso,texto_base,enunciado,alternativas"
    with urllib.request.urlopen(url) as r:
        return [h["_source"] for h in json.load(r)["hits"]["hits"]]


def gravar(caminho, dados):
    caminho.parent.mkdir(parents=True, exist_ok=True)
    caminho.write_text(json.dumps(dados, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--modelo", default="qwen2.5:7b")
    ap.add_argument("--es", default="http://localhost:9200")
    ap.add_argument("--indice", default="enade-questoes")
    ap.add_argument("--limite", type=int, default=0)
    ap.add_argument("--refazer", action="store_true")
    a = ap.parse_args()

    feitos = {} if a.refazer or not SAIDA.exists() else json.loads(SAIDA.read_text(encoding="utf-8"))
    pendentes = [d for d in buscar_docs(a.es, a.indice) if d["id"] not in feitos]
    if a.limite:
        pendentes = pendentes[:a.limite]
    print(f"{len(feitos)} ja classificadas; {len(pendentes)} a processar com {a.modelo}")

    tempos, falhas = [], []
    for i, doc in enumerate(pendentes, 1):
        t0 = time.perf_counter()
        nomes = None
        for _ in range(2):  # uma nova tentativa se a resposta vier invalida
            try:
                nomes = validar(perguntar(a.modelo, montar_prompt(doc)))
            except Exception as erro:
                print("  erro:", type(erro).__name__, erro)
            if nomes:
                break
        nomes = aplicar_regras(doc, nomes)
        tempos.append(time.perf_counter() - t0)
        if nomes:
            feitos[doc["id"]] = nomes
            gravar(SAIDA, feitos)
        else:
            falhas.append(doc["id"])
        print(f"[{i}/{len(pendentes)}] {doc['id']}: {nomes or 'FALHOU'} ({tempos[-1]:.1f}s)")

    execucao = {"data": datetime.now(timezone.utc).isoformat(timespec="seconds"), "modelo": a.modelo,
                "processadas": len(pendentes), "falhas": falhas,
                "tempo_medio_s": round(statistics.mean(tempos), 2) if tempos else None,
                "tempo_total_s": round(sum(tempos), 1)}
    log = json.loads(LOG.read_text(encoding="utf-8")) if LOG.exists() else {"execucoes": []}
    log["execucoes"].append(execucao)
    log["taxonomia"] = COMPETENCIAS
    log["distribuicao"] = dict(Counter(c for lista in feitos.values() for c in lista))
    gravar(LOG, log)
    print(json.dumps(execucao, ensure_ascii=False))