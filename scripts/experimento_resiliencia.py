#!/usr/bin/env python3
"""Experimento de ingestao, falha induzida e idempotencia (RNF02, RNF04, RF09, RF10).

Usa documentos sinteticos (copias do acervo com id 'resiliencia-teste-NNNNN') publicados direto no
Kafka e removidos do Elasticsearch no final. Requer a stack no ar (sem Kerberos) e o consumidor rodando.
Uso: python scripts/experimento_resiliencia.py [--n 2000]
Saidas: docs/experimentos/resiliencia.json e resiliencia.png (se houver matplotlib)."""
import argparse
import json
import subprocess
import sys
import threading
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

PREFIXO = "resiliencia-teste-"
SAIDA = Path(__file__).resolve().parents[1] / "docs" / "experimentos"
sys.stdout.reconfigure(encoding="utf-8")


def http(es, caminho, corpo=None):
    dados = json.dumps(corpo).encode() if corpo is not None else None
    req = urllib.request.Request(es + caminho, data=dados)
    if dados:
        req.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read().decode("utf-8"))


def contar(es, indice, so_teste=True):
    corpo = {"query": {"prefix": {"id": PREFIXO}}} if so_teste else None
    return http(es, f"/{indice}/_count", corpo)["count"]


def docker(*args, entrada=None, check=True):
    r = subprocess.run(["docker", *args], input=entrada, capture_output=True)
    if check and r.returncode != 0:
        raise SystemExit(f"docker {' '.join(args)} falhou: {r.stderr.decode('utf-8', 'replace')[:300]}")
    return r.stdout.decode("utf-8", "replace")


def lag(kafka, grupo, topico):
    saida = docker("exec", kafka, "/opt/kafka/bin/kafka-consumer-groups.sh", "--bootstrap-server",
                   "localhost:9092", "--describe", "--group", grupo, check=False)
    col, total, achou = None, 0, False
    for linha in saida.splitlines():
        p = linha.split()
        if "LAG" in p:
            col = p.index("LAG")
        elif col is not None and len(p) > col and p[1] == topico and p[col].isdigit():
            total, achou = total + int(p[col]), True
    return total if achou else None


def publicar(kafka, topico, docs):
    texto = "".join(json.dumps(d, ensure_ascii=True) + "\n" for d in docs)
    docker("exec", "-i", kafka, "/opt/kafka/bin/kafka-console-producer.sh", "--bootstrap-server",
           "localhost:9092", "--topic", topico, entrada=texto.encode("ascii"))


def publicar_em_thread(*args):
    erro = []

    def alvo():
        try:
            publicar(*args)
        except BaseException as e:
            erro.append(e)

    th = threading.Thread(target=alvo)
    th.start()
    return th, erro


def modelo_de_documento(es, indice):
    r = http(es, f"/{indice}/_search", {"size": 1, "sort": [{"id": "asc"}],
             "query": {"bool": {"must_not": [{"prefix": {"id": PREFIXO}}]}}})
    return r["hits"]["hits"][0]["_source"]


def gerar(modelo, inicio, n):
    docs = []
    for i in range(inicio, inicio + n):
        d = json.loads(json.dumps(modelo))
        d["id"] = f"{PREFIXO}{i:05d}"
        docs.append(d)
    return docs


def apagar_teste(es, indice):
    r = http(es, f"/{indice}/_delete_by_query?refresh=true&conflicts=proceed",
             {"query": {"prefix": {"id": PREFIXO}}})
    return r.get("deleted", 0)


def versao(es, indice, doc_id):
    return http(es, f"/{indice}/_doc/{doc_id}?_source=false").get("_version")


class Monitor:
    def __init__(self, a):
        self.a, self.ultimo = a, 0.0

    def lag(self):
        return lag(self.a.kafka, self.a.grupo, self.a.topico)

    def amostra(self, t0, amostras, com_lag=True):
        c = contar(self.a.es, self.a.indice)
        item = {"t": round(time.time() - t0, 2), "indexados": c}
        if com_lag and time.time() - self.ultimo > 2.5:
            item["lag"] = self.lag()
            self.ultimo = time.time()
        amostras.append(item)
        return c


def esperar(m, t0, alvo, limite, amostras):
    while time.time() - t0 < limite:
        if m.amostra(t0, amostras) >= alvo:
            return True
        time.sleep(0.3)
    return False


def grafico(res, caminho):
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        print("matplotlib nao instalado: grafico nao gerado (pip install matplotlib)")
        return
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 4.2))
    f1 = res["fase1_vazao"]["amostras"]
    ax1.plot([x["t"] for x in f1], [x["indexados"] for x in f1], marker="o")
    ax1.set_xlabel("Tempo (s)")
    ax1.set_ylabel("Documentos indexados")
    ax1.set_title("Vazão de ingestão (Kafka → Elasticsearch)")
    f2 = res["fase2_falha"]
    ax2.plot([x["t"] for x in f2["amostras"]], [x["indexados"] for x in f2["amostras"]], label="indexados")
    ax2.axvline(f2["t_queda_s"], color="red", linestyle="--", label="consumidor derrubado (SIGKILL)")
    ax2.axvline(f2["t_reinicio_s"], color="green", linestyle="--", label="consumidor reiniciado")
    ax2.set_xlabel("Tempo (s)")
    ax2.set_ylabel("Documentos indexados (acumulado)")
    ax2.set_title("Falha induzida e recuperação")
    ax2.legend(loc="center left", fontsize=8)
    pontos = [(x["t"], x["lag"]) for x in f2["amostras"] if x.get("lag") is not None]
    if pontos:
        eixo = ax2.twinx()
        eixo.plot([p[0] for p in pontos], [p[1] for p in pontos], color="orange", marker="s")
        eixo.set_ylabel("Lag do consumidor (mensagens)")
    fig.tight_layout()
    fig.savefig(caminho, dpi=150)


def resumo(res):
    f1, f2, f3, lim = res["fase1_vazao"], res["fase2_falha"], res["fase3_idempotencia"], res["limpeza"]
    print("\n== Fase 1: vazão (consumidor ativo)")
    print(f"   {f1['docs']} docs em {f1['tempo_total_s']} s -> {f1['docs_por_s']} docs/s "
          f"(publicação: {f1['tempo_publicacao_s']} s)")
    print("== Fase 2: falha induzida (SIGKILL no consumidor)")
    print(f"   derrubado aos {f2['t_queda_s']} s com {f2['indexados_na_queda']}/{f1['docs']} indexados; "
          f"lag pendente com ele parado: {f2['lag_pendente']}")
    print(f"   contagem estável durante a queda: {f2['contagem_estavel_parado']}")
    print(f"   reiniciado aos {f2['t_reinicio_s']} s; recuperação completa em {f2['t_recuperacao_s']} s")
    print(f"   ao final: {f2['indexados_ao_final']}/{f1['docs']} -> perdidos: {f2['perdidos']}")
    if f2["queda_tardia"]:
        print("   ATENÇÃO: a queda ocorreu quase no fim da ingestão; rode de novo com --n maior")
    print("== Fase 3: idempotência (mesmos documentos republicados)")
    print(f"   contagem {f3['contagem_antes']} -> {f3['contagem_depois']}; "
          f"_version do controle: {f3['versao_controle']}, do reprocessado: {f3['versao_reprocessado']}")
    print(f"== Limpeza: {lim['removidos']} removidos; acervo {res['acervo_antes']} -> {lim['acervo_depois']}")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--n", type=int, default=2000, help="documentos sinteticos por fase")
    ap.add_argument("--es", default="http://localhost:9200")
    ap.add_argument("--indice", default="enade-questoes")
    ap.add_argument("--kafka", default="enade-kafka")
    ap.add_argument("--consumidor", default="enade-consumidor")
    ap.add_argument("--topico", default="enade.questoes")
    ap.add_argument("--grupo", default="enade-indexador")
    a = ap.parse_args()
    n, m = a.n, Monitor(a)

    if docker("inspect", "-f", "{{.State.Running}}", a.consumidor, check=False).strip() != "true":
        raise SystemExit("consumidor fora do ar: docker compose --profile pipeline up -d consumidor")
    apagar_teste(a.es, a.indice)
    base = contar(a.es, a.indice, so_teste=False)
    modelo = modelo_de_documento(a.es, a.indice)
    res = {"data": datetime.now(timezone.utc).isoformat(timespec="seconds"), "docs_por_fase": n,
           "acervo_antes": base}
    try:
        # Fase 1: vazao
        am1, t0 = [], time.time()
        publicar(a.kafka, a.topico, gerar(modelo, 0, n))
        t_pub = time.time() - t0
        if not esperar(m, t0, n, 180, am1):
            raise SystemExit(f"fase 1: so {am1[-1]['indexados']}/{n} indexados em 180 s; "
                             "veja a DLQ (enade.questoes.dlq) e os logs do consumidor")
        t_tot = time.time() - t0
        res["fase1_vazao"] = {"docs": n, "tempo_publicacao_s": round(t_pub, 2), "tempo_total_s": round(t_tot, 2),
                              "docs_por_s": round(n / t_tot, 1), "amostras": am1}

        # Fase 2: falha induzida
        docs2 = gerar(modelo, n, n)
        am2, t0 = [], time.time()
        docker("update", "--restart=no", a.consumidor)
        th, erro = publicar_em_thread(a.kafka, a.topico, docs2)
        meta = n + int(0.2 * n)
        while m.amostra(t0, am2, com_lag=False) < meta:
            if time.time() - t0 > 120:
                raise SystemExit("fase 2: o consumidor nao avancou em 120 s")
            time.sleep(0.1)
        docker("kill", a.consumidor)
        t_queda = round(time.time() - t0, 2)
        c_queda = contar(a.es, a.indice)
        th.join()
        if erro:
            raise SystemExit(f"fase 2: publicacao falhou: {erro[0]}")
        t_ref = time.time()
        while time.time() - t_ref < 12:
            m.amostra(t0, am2)
            time.sleep(1)
        lag_pendente = m.lag()
        parado = [x["indexados"] for x in am2 if x["t"] >= t_queda + 4]
        docker("start", a.consumidor)
        t_reinicio = round(time.time() - t0, 2)
        if not esperar(m, t0, 2 * n, 300, am2):
            raise SystemExit("fase 2: o consumidor nao recuperou tudo em 300 s")
        t_fim = round(time.time() - t0, 2)
        c_final = contar(a.es, a.indice)
        res["fase2_falha"] = {
            "t_queda_s": t_queda, "indexados_na_queda": c_queda - n, "lag_pendente": lag_pendente,
            "contagem_estavel_parado": bool(parado) and len(set(parado)) == 1,
            "t_reinicio_s": t_reinicio, "t_recuperacao_s": round(t_fim - t_reinicio, 2),
            "indexados_ao_final": c_final - n, "perdidos": 2 * n - c_final,
            "queda_tardia": (c_queda - n) >= 0.9 * n, "amostras": am2}

        # Fase 3: idempotencia
        t0 = time.time()
        publicar(a.kafka, a.topico, docs2)
        while time.time() - t0 < 120 and m.lag() != 0:
            time.sleep(1)
        time.sleep(3)
        res["fase3_idempotencia"] = {
            "republicados": n, "contagem_antes": c_final, "contagem_depois": contar(a.es, a.indice),
            "versao_controle": versao(a.es, a.indice, f"{PREFIXO}00000"),
            "versao_reprocessado": versao(a.es, a.indice, f"{PREFIXO}{n:05d}")}
    finally:
        docker("update", "--restart=unless-stopped", a.consumidor, check=False)
        docker("start", a.consumidor, check=False)
        removidos = apagar_teste(a.es, a.indice)
        res["limpeza"] = {"removidos": removidos, "acervo_depois": contar(a.es, a.indice, so_teste=False)}

    SAIDA.mkdir(parents=True, exist_ok=True)
    (SAIDA / "resiliencia.json").write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    grafico(res, SAIDA / "resiliencia.png")
    resumo(res)


if __name__ == "__main__":
    main()