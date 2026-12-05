import csv
import pdfplumber
from pathlib import Path

raiz = Path("data/raw")
arquivo_csv = Path("docs/experimentos/auditoria-50-questoes.csv")
saida = Path("docs/experimentos/conferencia-manual.txt")

with arquivo_csv.open(encoding="utf-8-sig", newline="") as f:
    questoes = list(csv.DictReader(f))

selecionadas = [
    q for q in questoes
    if q["SegmentacaoIncerta"] == "True"
    or q["MidiaPendente"] == "True"
][:5]

with saida.open("w", encoding="utf-8") as out:
    for q in selecionadas:
        pdf_path = raiz / q["PDF"]
        inicio = int(q["PaginaInicio"])
        fim = int(q["PaginaFim"])

        out.write("\n" + "=" * 80 + "\n")
        out.write(f"QUESTÃO: {q['Id']}\n")
        out.write(f"PÁGINAS: {inicio} a {fim}\n")

        out.write("\n--- TEXTO EXTRAÍDO PELO SISTEMA ---\n")
        out.write(q["TextoBase"] or "")
        out.write("\n")
        out.write(q["Enunciado"] or "")
        out.write("\n")
        out.write(q["Alternativas"] or "")

        out.write("\n--- TEXTO ORIGINAL DO PDF ---\n")

        with pdfplumber.open(pdf_path) as pdf:
            for pagina in range(inicio - 1, fim):
                out.write(f"\n[PÁGINA {pagina + 1}]\n")
                out.write(pdf.pages[pagina].extract_text() or "[Sem texto extraído]")
                out.write("\n")

print(f"Conferência criada: {saida}")
print(f"Questões selecionadas: {len(selecionadas)}")
