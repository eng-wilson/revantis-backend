"""Consultas da série do poço e das curvas guardadas pelo job app/jobs/calcular_curvas.py."""

import time
from dataclasses import dataclass, field
from datetime import date
from typing import Any

from psycopg import AsyncConnection, errors

from app.services.arps import Ajuste
from app.services.serie import Curva, Intervencao, RegistroMes, ultimo_mes_publicado

# Produção do poço por mês, somada entre os campos quando ela é rateada. A rota e o job
# usam a mesma agregação; só o filtro muda.
SQL_PRODUCAO_MENSAL = """
    select nome_poco_anp, periodo as mes,
           sum(oleo_bbl_dia)::float as oleo,
           sum(agua_bbl_dia)::float as agua,
           sum(gas_natural_mm3_dia_total)::float as gas,
           max(tempo_de_producao_hs_por_mes)::int as horas,
           max(nome_poco_operador) as nome_operador,
           max(campo) as campo,
           max(bacia) as bacia,
           max(operador) as operador
    from anp_producao
    where {filtro}
    group by nome_poco_anp, periodo
    order by nome_poco_anp, periodo
"""

SQL_INTERVENCOES = """
    select nome_poco_anp, id, data_inicio, data_termino, dias_em_intervencao, objetivo, sonda
    from anp_intervencoes where data_inicio is not null {filtro}
"""

SQL_SITUACAO = """
    select nome_poco_anp, campo, bacia, operador_atual, situacao_do_poco, metodo_de_elevacao,
           latitude_da_base::float, longitude_da_base::float
    from anp_situacao_pocos where nome_poco_anp = any(%s)
"""

SQL_LINHAS_POR_MES = "select periodo, count(*) as linhas from anp_producao group by periodo"
SQL_ATUALIZADO_EM = "select max(data_de_atualizacao) as atualizado_em from anp_producao"


def normalizar_nome(nome: str) -> str:
    """Os nomes ANP estão em maiúsculas nas três tabelas."""
    return nome.strip().upper()


def registro(linha: dict[str, Any]) -> RegistroMes:
    return RegistroMes(linha["mes"], linha["oleo"], linha["agua"], linha["gas"], linha["horas"])


def intervencao_de(linha: dict[str, Any]) -> tuple[str, Intervencao]:
    return linha["nome_poco_anp"], Intervencao(
        linha["id"],
        linha["data_inicio"],
        linha["data_termino"],
        linha["dias_em_intervencao"],
        linha["objetivo"],
        linha["sonda"],
    )


def curva_guardada(linha: dict[str, Any]) -> Curva:
    ajuste = None
    if linha["modelo"] is not None:
        ajuste = Ajuste(
            linha["modelo"],
            linha["qi_bbl_dia"],
            linha["di_anual"],
            linha["b"],
            linha["pontos"],
            linha["r2"],
            linha["qualidade"],
            linha["motivo"],
        )
    return Curva(
        linha["qualidade"], linha["motivo"], ajuste, linha["inicio_ajuste"], linha["fim_ajuste"]
    )


_META_SEGUNDOS = 300  # anp_meta só muda quando o job roda, uma vez por carga mensal
_meta: tuple[float, dict[str, date | None]] | None = None


async def obter_meta(conn: AsyncConnection) -> dict[str, date | None]:
    """Último mês publicado e data de atualização da ANP, gravados pelo job.

    Fica 5 minutos em memória. Se o job ainda não rodou, calcula direto da produção."""
    global _meta
    if _meta is not None and time.monotonic() < _meta[0]:
        return _meta[1]
    meta = None
    try:
        cur = await conn.execute("select ultimo_mes_publicado, atualizado_em from anp_meta")
        meta = await cur.fetchone()
    except errors.UndefinedTable:
        pass
    if meta is None:
        cur = await conn.execute(SQL_LINHAS_POR_MES)
        linhas = {r["periodo"]: r["linhas"] for r in await cur.fetchall()}
        cur = await conn.execute(SQL_ATUALIZADO_EM)
        atualizado = (await cur.fetchone())["atualizado_em"]
        meta = {"ultimo_mes_publicado": ultimo_mes_publicado(linhas), "atualizado_em": atualizado}
    _meta = (time.monotonic() + _META_SEGUNDOS, meta)
    return meta


@dataclass
class DadosPocos:
    producao: dict[str, list[dict[str, Any]]]  # linhas de SQL_PRODUCAO_MENSAL, por poço
    situacao: dict[str, dict[str, Any]] = field(default_factory=dict)
    intervencoes: dict[str, list[Intervencao]] = field(default_factory=dict)
    curvas: dict[str, dict[str, Any]] = field(default_factory=dict)  # linhas de anp_curvas


async def dados_dos_pocos(
    conn: AsyncConnection,
    nomes: list[str],
    de: date,
    ate: date,
    *,
    situacao: bool = False,
    intervencoes: bool = False,
    curvas: bool = False,
) -> DadosPocos:
    """Produção mensal de `de` a `ate` e, se pedidos, situação, intervenções e curvas guardadas.

    As consultas vão juntas numa só ida ao banco (pipeline). Se o job ainda não criou
    anp_curvas, devolve sem curvas."""
    try:
        return await _dados_dos_pocos(conn, nomes, de, ate, situacao, intervencoes, curvas)
    except errors.UndefinedTable:
        if not curvas:
            raise
        return await _dados_dos_pocos(conn, nomes, de, ate, situacao, intervencoes, False)


async def _dados_dos_pocos(conn, nomes, de, ate, situacao, intervencoes, curvas) -> DadosPocos:
    filtro_producao = "nome_poco_anp = any(%s) and periodo between %s and %s"
    cursores = {}
    async with conn.pipeline():
        cursores["producao"] = await conn.execute(
            SQL_PRODUCAO_MENSAL.format(filtro=filtro_producao), [nomes, de, ate]
        )
        if situacao:
            cursores["situacao"] = await conn.execute(SQL_SITUACAO, [nomes])
        if intervencoes:
            sql = SQL_INTERVENCOES.format(filtro="and nome_poco_anp = any(%s)")
            cursores["intervencoes"] = await conn.execute(sql, [nomes])
        if curvas:
            sql = "select * from anp_curvas where nome_poco_anp = any(%s)"
            cursores["curvas"] = await conn.execute(sql, [nomes])

    dados = DadosPocos(producao={n: [] for n in nomes})
    for r in await cursores["producao"].fetchall():
        dados.producao[r["nome_poco_anp"]].append(r)
    if situacao:
        dados.situacao = {r["nome_poco_anp"]: r for r in await cursores["situacao"].fetchall()}
    if intervencoes:
        dados.intervencoes = {n: [] for n in nomes}
        for r in await cursores["intervencoes"].fetchall():
            nome, intervencao = intervencao_de(r)
            dados.intervencoes[nome].append(intervencao)
    if curvas:
        dados.curvas = {r["nome_poco_anp"]: r for r in await cursores["curvas"].fetchall()}
    return dados
