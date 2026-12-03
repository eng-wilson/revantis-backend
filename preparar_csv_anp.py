"""
Converte os CSVs da ANP para o formato usado em data/anp/<pasta>/converted/.

- Lê UTF-8 (com ou sem BOM) ou Windows-1252 (codificação original da ANP) e grava em UTF-8
- Renomeia colunas para snake_case sem acento (ex.: "Óleo (bbl/dia)" -> oleo_bbl_dia)
- Converte "Período" (2026/11) para data (2026-11-01) e "Data de atualização" para AAAA-MM-DD
- Remove espaços repetidos em "Nome Poço Operador" ("1A   0001  BA" -> "1A 0001 BA")

O resultado de cada pasta vai para <pasta>/converted/, com o mesmo nome de arquivo.
Depois, carregue no Supabase com data/anp/carregar_supabase.py.

Uso (na raiz do projeto):
    uv run python preparar_csv_anp.py                      # todas as pastas de data/anp
    uv run python preparar_csv_anp.py producao codigos     # só algumas pastas
    uv run python preparar_csv_anp.py caminho/arquivo.csv  # um arquivo
"""

import csv
import re
import sys
import unicodedata
from datetime import datetime
from pathlib import Path

PASTA_ANP = Path(__file__).resolve().parent / "data" / "anp"
PASTA_SAIDA = "converted"


def nome_coluna(original: str) -> str:
    s = original.replace("%", " pct ")
    s = unicodedata.normalize("NFKD", s)  # "³" vira "3", "ó" vira "o" + acento
    s = s.encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^0-9a-zA-Z]+", "_", s).strip("_").lower()


def ler_texto(caminho: Path) -> str:
    dados = caminho.read_bytes()
    try:
        return dados.decode("utf-8-sig")
    except UnicodeDecodeError:
        return dados.decode("cp1252")


def data_iso(valor: str, formato: str, saida: str) -> str:
    """Reformata a data; valores vazios ou inválidos viram vazio."""
    try:
        return datetime.strptime(valor.strip(), formato).strftime(saida)
    except ValueError:
        return ""


def converter_valor(coluna: str, valor: str) -> str:
    if coluna == "nome_poco_operador":
        return " ".join(valor.split())
    if coluna == "periodo":
        return data_iso(valor, "%Y/%m", "%Y-%m-01")
    if coluna == "data_de_atualizacao":
        return data_iso(valor, "%d/%m/%Y", "%Y-%m-%d")
    return valor


def preparar(caminho: Path) -> None:
    linhas = csv.reader(ler_texto(caminho).splitlines())
    cabecalho = [nome_coluna(c) for c in next(linhas)]

    destino = caminho.parent / PASTA_SAIDA / caminho.name
    destino.parent.mkdir(exist_ok=True)
    total = 0
    with destino.open("w", encoding="utf-8", newline="") as f:
        escritor = csv.writer(f, lineterminator="\n")
        escritor.writerow(cabecalho)
        for linha in linhas:
            if not linha:
                continue
            escritor.writerow(converter_valor(c, v) for c, v in zip(cabecalho, linha, strict=True))
            total += 1
    print(f"{caminho.relative_to(PASTA_ANP)}: {total} linhas -> {destino.relative_to(PASTA_ANP)}")


def arquivos_de(alvo: Path) -> list[Path]:
    if alvo.is_file():
        return [alvo]
    return sorted(alvo.glob("*.csv"))


def main() -> None:
    if len(sys.argv) > 1:
        alvos = [Path(a) if Path(a).exists() else PASTA_ANP / a for a in sys.argv[1:]]
    else:
        alvos = sorted(p for p in PASTA_ANP.iterdir() if p.is_dir() and p.name != PASTA_SAIDA)

    for alvo in alvos:
        if not alvo.exists():
            sys.exit(f"Não encontrei {alvo}")
        for arquivo in arquivos_de(alvo):
            preparar(arquivo)


if __name__ == "__main__":
    main()
