"""Demonstracao RF13/RF14/RF16/RF18: login LDAP, busca interdisciplinar com destaque e efeito do cache."""
import json
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

API = "http://localhost:8001"
sys.stdout.reconfigure(encoding="utf-8")


def ler_env(chave):
    arquivo = Path(__file__).resolve().parents[1] / ".env"
    for linha in arquivo.read_text(encoding="utf-8").splitlines():
        if linha.startswith(chave + "="):
            return linha.split("=", 1)[1].strip().strip('"')
    raise SystemExit(f"{chave} ausente no .env")


def chamar(caminho, token=None, corpo=None):
    dados = json.dumps(corpo).encode() if corpo is not None else None
    req = urllib.request.Request(API + caminho, data=dados, method="POST" if dados else "GET")
    if dados:
        req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    with urllib.request.urlopen(req) as r:
        return json.loads(r.read().decode("utf-8"))


def lista(resposta):
    return next(v for v in resposta.values() if isinstance(v, list))


token = chamar("/api/auth/login", corpo={"usuario": "prof.demo", "senha": ler_env("LDAP_SENHA_PROFESSOR_DEMO")})["access_token"]

for termo in ["violencia contra a mulher", "inteligencia artificial", "ia", "desigualdade social"]:
    caminho = "/api/questoes?q=" + urllib.parse.quote(termo) + "&tamanho=10"
    t0 = time.perf_counter()
    resposta = chamar(caminho, token)
    ms1 = (time.perf_counter() - t0) * 1000
    t0 = time.perf_counter()
    chamar(caminho, token)
    ms2 = (time.perf_counter() - t0) * 1000
    print(f"\n== busca: '{termo}'  ({resposta.get('total')} resultados; 1a chamada {ms1:.0f} ms, 2a {ms2:.0f} ms)")
    for q in lista(resposta):
        destaques = q.get("destaques") or {}
        trecho = next((t[0] for t in destaques.values() if t), "")
        trecho = " ".join(trecho.split())[:110]
        print(f"  {q['curso']:<28} {q['ano']}  q{q['numero']:<3} {q['tipo_prova']:<22} {trecho}")