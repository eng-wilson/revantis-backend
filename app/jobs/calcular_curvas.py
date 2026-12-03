"""Calcula a curva de Arps de cada poço e grava em anp_curvas (e o último mês em anp_meta).

Rode depois de cada carga da ANP (data/anp/carregar_supabase.py), inclusive depois de
--recriar, que apaga os índices criados aqui:

    uv run python -m app.jobs.calcular_curvas

Tudo é gravado em uma transação: se der erro, as curvas anteriores continuam valendo.
"""

import os
import sys
import time
from collections import defaultdict
from datetime import date
from typing import Any

import psycopg
from dotenv import load_dotenv
from psycopg.rows import dict_row

from app.repositories.pocos import (
    SQL_ATUALIZADO_EM,
    SQL_INTERVENCOES,
    SQL_LINHAS_POR_MES,
    SQL_PRODUCAO_MENSAL,
    intervencao_de,
    registro,
)
from app.services.serie import (
    Curva,
    Intervencao,
    RegistroMes,
    calcular_curva,
    desvio_pct,
    esperado,
    ultimo_mes_publicado,
)

DDL = [
    # Índices das consultas por poço (a série de um poço lê só as linhas dele).
    "create index if not exists anp_producao_poco_periodo_idx"
    " on anp_producao (nome_poco_anp, periodo)",
    "create index if not exists anp_intervencoes_poco_idx on anp_intervencoes (nome_poco_anp)",
    "create index if not exists anp_situacao_pocos_poco_idx on anp_situacao_pocos (nome_poco_anp)",
    """
    create table if not exists anp_curvas (
      nome_poco_anp text primary key,
      modelo text,
      qi_bbl_dia double precision,
      di_anual double precision,
      b double precision,
      inicio_ajuste date,
      fim_ajuste date,
      pontos integer not null,
      r2 double precision,
      qualidade text not null,
      motivo text,
      ultimo_mes date not null,
      desvio_ultimo_mes_pct double precision,
      calculado_em timestamptz not null default now()
    )
    """,
    "alter table anp_curvas enable row level security",
    """
    create table if not exists anp_meta (
      id integer primary key default 1 check (id = 1),
      ultimo_mes_publicado date not null,
      atualizado_em date,
      calculado_em timestamptz not null default now()
    )
    """,
    "alter table anp_meta enable row level security",
]

COLUNAS = [
    "nome_poco_anp",
    "modelo",
    "qi_bbl_dia",
    "di_anual",
    "b",
    "inicio_ajuste",
    "fim_ajuste",
    "pontos",
    "r2",
    "qualidade",
    "motivo",
    "ultimo_mes",
    "desvio_ultimo_mes_pct",
]


def linha_curva(
    nome: str, curva: Curva, registros: list[RegistroMes], ultimo: date
) -> dict[str, Any]:
    a = curva.ajuste
    no_ultimo = next((r for r in registros if r.mes == ultimo), None)
    return {
        "nome_poco_anp": nome,
        "modelo": a.modelo if a else None,
        "qi_bbl_dia": a.qi if a else None,
        "di_anual": a.di if a else None,
        "b": a.b if a else None,
        "inicio_ajuste": curva.inicio,
        "fim_ajuste": curva.fim,
        "pontos": a.pontos if a else 0,
        "r2": a.r2 if a else None,
        "qualidade": curva.qualidade,
        "motivo": curva.motivo,
        "ultimo_mes": ultimo,
        "desvio_ultimo_mes_pct": desvio_pct(no_ultimo, esperado(curva, ultimo)),
    }


def main() -> None:
    load_dotenv()
    url = os.environ.get("DATABASE_URL")
    if not url:
        sys.exit("Defina DATABASE_URL (no ambiente ou em .env).")

    inicio = time.monotonic()
    opcoes = {"autocommit": True, "prepare_threshold": None, "row_factory": dict_row}
    with psycopg.connect(url, **opcoes) as conn:
        linhas_por_mes = {r["periodo"]: r["linhas"] for r in conn.execute(SQL_LINHAS_POR_MES)}
        ultimo = ultimo_mes_publicado(linhas_por_mes)
        atualizado = conn.execute(SQL_ATUALIZADO_EM).fetchone()["atualizado_em"]
        print(f"Último mês publicado: {ultimo:%Y-%m} (atualizado em {atualizado})")

        producao: dict[str, list[RegistroMes]] = defaultdict(list)
        sql_producao = SQL_PRODUCAO_MENSAL.format(filtro="periodo <= %s")
        for r in conn.execute(sql_producao, [ultimo]):
            producao[r["nome_poco_anp"]].append(registro(r))

        intervencoes: dict[str, list[Intervencao]] = defaultdict(list)
        for r in conn.execute(SQL_INTERVENCOES.format(filtro="")):
            nome, intervencao = intervencao_de(r)
            intervencoes[nome].append(intervencao)
        print(f"{len(producao)} poços com produção ({time.monotonic() - inicio:.0f}s)")

        linhas, qualidades = [], defaultdict(int)
        for k, (nome, registros) in enumerate(sorted(producao.items()), 1):
            curva = calcular_curva(registros, intervencoes[nome], ultimo)
            linhas.append(linha_curva(nome, curva, registros, ultimo))
            qualidades[curva.qualidade] += 1
            if k % 1000 == 0:
                print(f"  {k} curvas ({time.monotonic() - inicio:.0f}s)")

        with conn.transaction():
            conn.execute("set local statement_timeout = 0")
            for comando in DDL:
                conn.execute(comando)
            conn.execute("truncate anp_curvas")
            sql_copy = f"copy anp_curvas ({', '.join(COLUNAS)}) from stdin"
            with conn.cursor() as cur, cur.copy(sql_copy) as copy:
                for linha in linhas:
                    copy.write_row([linha[c] for c in COLUNAS])
            conn.execute(
                """
                insert into anp_meta (id, ultimo_mes_publicado, atualizado_em, calculado_em)
                values (1, %s, %s, now())
                on conflict (id) do update set ultimo_mes_publicado = excluded.ultimo_mes_publicado,
                  atualizado_em = excluded.atualizado_em, calculado_em = excluded.calculado_em
                """,
                [ultimo, atualizado],
            )

    resumo = ", ".join(f"{q}: {n}" for q, n in sorted(qualidades.items()))
    duracao = time.monotonic() - inicio
    print(f"{len(linhas)} curvas gravadas em anp_curvas ({duracao:.0f}s). {resumo}")


if __name__ == "__main__":
    main()
