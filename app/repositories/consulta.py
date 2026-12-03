"""Montagem segura de SELECTs com filtros opcionais (nomes via sql.Identifier, valores via %s)."""

from dataclasses import dataclass, field
from datetime import date
from typing import Any

from psycopg import AsyncConnection, sql


def _escapar_like(valor: str) -> str:
    return valor.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


# Para comparar sem acentos sem depender da extensão unaccent (não instalada no Supabase).
_COM_ACENTO = "ÁÀÂÃÄÉÈÊËÍÌÎÏÓÒÔÕÖÚÙÛÜÇÑ"
_SEM_ACENTO = "AAAAAEEEEIIIIOOOOOUUUUCN"


@dataclass
class Consulta:
    tabela: str
    condicoes: list[sql.Composable] = field(default_factory=list)
    params: list[Any] = field(default_factory=list)

    def contem(self, valor: str | None, *colunas: str) -> "Consulta":
        """Busca parcial, sem diferenciar maiúsculas; com várias colunas, basta uma casar."""
        if valor is None or not valor.strip():
            return self
        padrao = f"%{_escapar_like(valor.strip())}%"
        partes = [sql.SQL("{} ilike %s").format(sql.Identifier(c)) for c in colunas]
        self.condicoes.append(sql.SQL("({})").format(sql.SQL(" or ").join(partes)))
        self.params.extend([padrao] * len(colunas))
        return self

    def igual(self, valor: str | None, coluna: str) -> "Consulta":
        """Valor exato, sem diferenciar maiúsculas nem acentos."""
        if valor is None or not valor.strip():
            return self
        self.condicoes.append(
            sql.SQL("translate(upper({}), %s, %s) = translate(upper(%s), %s, %s)").format(
                sql.Identifier(coluna)
            )
        )
        self.params.extend([_COM_ACENTO, _SEM_ACENTO, valor.strip(), _COM_ACENTO, _SEM_ACENTO])
        return self

    def entre(self, coluna: str, inicio: date | None, fim: date | None) -> "Consulta":
        if inicio is not None:
            self.condicoes.append(sql.SQL("{} >= %s").format(sql.Identifier(coluna)))
            self.params.append(inicio)
        if fim is not None:
            self.condicoes.append(sql.SQL("{} <= %s").format(sql.Identifier(coluna)))
            self.params.append(fim)
        return self

    def _where(self) -> sql.Composable:
        if not self.condicoes:
            return sql.SQL("")
        return sql.SQL(" where ") + sql.SQL(" and ").join(self.condicoes)

    def sql_contagem(self) -> sql.Composed:
        return sql.SQL("select count(*) as total from {}{}").format(
            sql.Identifier(self.tabela), self._where()
        )

    def sql_pagina(self, ordem: list[tuple[str, str]]) -> sql.Composed:
        ordenacao = sql.SQL(", ").join(
            sql.SQL("{} {}").format(sql.Identifier(c), sql.SQL("desc" if d == "desc" else "asc"))
            for c, d in ordem
        )
        return sql.SQL("select * from {}{} order by {} limit %s offset %s").format(
            sql.Identifier(self.tabela), self._where(), ordenacao
        )

    async def listar(
        self, conn: AsyncConnection, ordem: list[tuple[str, str]], limit: int, offset: int
    ) -> tuple[int, list[dict[str, Any]]]:
        # Contagem e página numa só ida ao banco (pipeline).
        async with conn.pipeline():
            contagem = await conn.execute(self.sql_contagem(), self.params)
            pagina = await conn.execute(self.sql_pagina(ordem), [*self.params, limit, offset])
        return (await contagem.fetchone())["total"], await pagina.fetchall()


async def obter_por_id(conn: AsyncConnection, tabela: str, id_: int) -> dict[str, Any] | None:
    cur = await conn.execute(
        sql.SQL("select * from {} where id = %s").format(sql.Identifier(tabela)), [id_]
    )
    return await cur.fetchone()
