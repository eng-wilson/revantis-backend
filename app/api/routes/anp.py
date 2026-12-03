from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Path, Query, status
from psycopg import AsyncConnection

from app.api.routes.pocos import com_curvas
from app.core.db import get_conn
from app.repositories.consulta import Consulta, obter_por_id
from app.schemas.anp import CodigoPoco, Intervencao, Pagina, Producao, SituacaoPoco, Sonda
from app.schemas.pocos import PocoComCurva

router = APIRouter()

_BUSCA = "Busca parcial, sem diferenciar maiúsculas/minúsculas."
Conn = Annotated[AsyncConnection, Depends(get_conn)]
Campo = Annotated[str | None, Query(description=f"Nome do campo. {_BUSCA}")]
Bacia = Annotated[str | None, Query(description=f"Nome da bacia. {_BUSCA}")]
Poco = Annotated[str | None, Query(description=f"Nome do poço (ANP ou do operador). {_BUSCA}")]
Limit = Annotated[int, Query(ge=1, le=500, description="Máximo de registros por página")]
Offset = Annotated[int, Query(ge=0, description="Quantos registros pular")]
Id = Annotated[int, Path(ge=1, description="`id` do registro")]
NAO_ENCONTRADO = {404: {"description": "Registro não encontrado"}}


async def _detalhe(conn: AsyncConnection, tabela: str, id_: int) -> dict:
    registro = await obter_por_id(conn, tabela, id_)
    if registro is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Registro não encontrado")
    return registro


# --- Produção -------------------------------------------------------------------------


@router.get(
    "/producao",
    response_model=Pagina[Producao],
    tags=["producao"],
    summary="Lista a produção mensal por poço",
)
async def listar_producao(
    conn: Conn,
    campo: Campo = None,
    bacia: Bacia = None,
    operadora: Annotated[str | None, Query(description=f"Operadora (operador). {_BUSCA}")] = None,
    poco: Poco = None,
    periodo_inicio: Annotated[date | None, Query(description="A partir deste mês")] = None,
    periodo_fim: Annotated[date | None, Query(description="Até este mês")] = None,
    limit: Limit = 50,
    offset: Offset = 0,
):
    """Ordenada do período mais recente para o mais antigo."""
    consulta = (
        Consulta("anp_producao")
        .contem(campo, "campo")
        .contem(bacia, "bacia")
        .contem(operadora, "operador")
        .contem(poco, "nome_poco_anp", "nome_poco_operador")
        .entre("periodo", periodo_inicio, periodo_fim)
    )
    ordem = [("periodo", "desc"), ("nome_poco_anp", "asc"), ("id", "asc")]
    total, items = await consulta.listar(conn, ordem, limit, offset)
    return {"total": total, "limit": limit, "offset": offset, "items": items}


@router.get(
    "/producao/{id}",
    response_model=Producao,
    tags=["producao"],
    summary="Detalhes de um registro de produção",
    responses=NAO_ENCONTRADO,
)
async def obter_producao(conn: Conn, id: Id):
    return await _detalhe(conn, "anp_producao", id)


# --- Intervenções ---------------------------------------------------------------------


@router.get(
    "/intervencoes",
    response_model=Pagina[Intervencao],
    tags=["intervencoes"],
    summary="Lista as intervenções em poços",
)
async def listar_intervencoes(
    conn: Conn,
    campo: Campo = None,
    bacia: Bacia = None,
    operadora: Annotated[
        str | None, Query(description=f"Operadora (operador_atual ou operador_epoca). {_BUSCA}")
    ] = None,
    poco: Poco = None,
    limit: Limit = 50,
    offset: Offset = 0,
):
    """Ordenada da intervenção mais recente para a mais antiga."""
    consulta = (
        Consulta("anp_intervencoes")
        .contem(campo, "campo")
        .contem(bacia, "bacia")
        .contem(operadora, "operador_atual", "operador_epoca")
        .contem(poco, "nome_poco_anp", "nome_poco_operador")
    )
    ordem = [("data_inicio", "desc"), ("id", "asc")]
    total, items = await consulta.listar(conn, ordem, limit, offset)
    return {"total": total, "limit": limit, "offset": offset, "items": items}


@router.get(
    "/intervencoes/{id}",
    response_model=Intervencao,
    tags=["intervencoes"],
    summary="Detalhes de uma intervenção",
    responses=NAO_ENCONTRADO,
)
async def obter_intervencao(conn: Conn, id: Id):
    return await _detalhe(conn, "anp_intervencoes", id)


# --- Situação dos poços ---------------------------------------------------------------


@router.get(
    "/situacao-pocos",
    response_model=Pagina[SituacaoPoco],
    tags=["situacao-pocos"],
    summary="Lista a situação dos poços",
)
async def listar_situacao_pocos(
    conn: Conn,
    campo: Campo = None,
    bacia: Bacia = None,
    operadora: Annotated[
        str | None, Query(description=f"Operadora (operador_atual). {_BUSCA}")
    ] = None,
    poco: Annotated[str | None, Query(description=f"Nome do poço na ANP. {_BUSCA}")] = None,
    limit: Limit = 50,
    offset: Offset = 0,
):
    """Ordenada pelo nome do poço."""
    consulta = (
        Consulta("anp_situacao_pocos")
        .contem(campo, "campo")
        .contem(bacia, "bacia")
        .contem(operadora, "operador_atual")
        .contem(poco, "nome_poco_anp")
    )
    ordem = [("nome_poco_anp", "asc"), ("id", "asc")]
    total, items = await consulta.listar(conn, ordem, limit, offset)
    return {"total": total, "limit": limit, "offset": offset, "items": items}


@router.get(
    "/operadoras/{operadora}/pocos",
    response_model=Pagina[PocoComCurva],
    tags=["situacao-pocos"],
    summary="Lista os poços produtores de uma operadora, sem repetição",
)
async def listar_pocos_da_operadora(
    conn: Conn,
    operadora: Annotated[
        str,
        Path(
            description="Nome exato da operadora (operador_atual), sem diferenciar maiúsculas "
            "nem acentos. Ex.: `PetroReconcavo` encontra PETRORECÔNCAVO, mas `3R` não "
            "encontra 3R BAHIA."
        ),
    ],
    produziu_desde: Annotated[
        date | None,
        Query(
            description="Só poços que produziram deste mês em diante. "
            "Padrão: 1º de janeiro do ano atual."
        ),
    ] = None,
    ambiente: Annotated[str | None, Query(description="TERRA ou MAR. Padrão: os dois.")] = None,
    campo: Campo = None,
    incluir: Annotated[
        Literal["curva"] | None,
        Query(
            description="`curva` acrescenta a cada poço o resumo da curva de Arps e os "
            "últimos 12 meses (óleo real e esperado), os mesmos de /pocos/{nome}/serie"
        ),
    ] = None,
    limit: Limit = 50,
    offset: Offset = 0,
):
    """Um item por poço (nome ANP), a partir da situação cadastral dos poços.

    Produtor é o poço cuja última produção (óleo, condensado ou gás) é de `produziu_desde`
    em diante. Injetores que não produziram ficam de fora. A operadora é a atual do poço,
    não a da época da produção. Ordenada pelo nome do poço.
    """
    desde = produziu_desde or date(date.today().year, 1, 1)
    consulta = (
        Consulta("anp_situacao_pocos")
        .igual(operadora, "operador_atual")
        .igual(ambiente, "ambiente")
        .contem(campo, "campo")
        .entre("data_ultima_producao_mes_ano", desde, None)
    )
    ordem = [("nome_poco_anp", "asc"), ("id", "asc")]
    total, items = await consulta.listar(conn, ordem, limit, offset)
    if incluir == "curva":
        items = await com_curvas(conn, items)
    return {"total": total, "limit": limit, "offset": offset, "items": items}


@router.get(
    "/situacao-pocos/{id}",
    response_model=SituacaoPoco,
    tags=["situacao-pocos"],
    summary="Detalhes da situação de um poço",
    responses=NAO_ENCONTRADO,
)
async def obter_situacao_poco(conn: Conn, id: Id):
    return await _detalhe(conn, "anp_situacao_pocos", id)


# --- Sondas ---------------------------------------------------------------------------


@router.get(
    "/sondas",
    response_model=Pagina[Sonda],
    tags=["sondas"],
    summary="Lista as sondas em operação",
)
async def listar_sondas(
    conn: Conn,
    campo: Campo = None,
    operadora: Annotated[
        str | None, Query(description=f"Operadora (operador_da_sonda). {_BUSCA}")
    ] = None,
    limit: Limit = 50,
    offset: Offset = 0,
):
    """A tabela da ANP não tem bacia nem poço. Ordenada do ano mais recente para o mais antigo."""
    consulta = Consulta("anp_sondas").contem(campo, "campo").contem(operadora, "operador_da_sonda")
    ordem = [("arquivo_origem", "desc"), ("sigla_da_sonda", "asc"), ("id", "asc")]
    total, items = await consulta.listar(conn, ordem, limit, offset)
    return {"total": total, "limit": limit, "offset": offset, "items": items}


@router.get(
    "/sondas/{id}",
    response_model=Sonda,
    tags=["sondas"],
    summary="Detalhes de uma sonda",
    responses=NAO_ENCONTRADO,
)
async def obter_sonda(conn: Conn, id: Id):
    return await _detalhe(conn, "anp_sondas", id)


# --- Códigos dos poços ----------------------------------------------------------------


@router.get(
    "/codigos-pocos",
    response_model=Pagina[CodigoPoco],
    tags=["codigos-pocos"],
    summary="Lista os códigos de cadastro dos poços",
)
async def listar_codigos_pocos(
    conn: Conn,
    campo: Campo = None,
    bacia: Bacia = None,
    operadora: Annotated[str | None, Query(description=f"Operadora (operador). {_BUSCA}")] = None,
    poco: Annotated[
        str | None,
        Query(description=f"Nome do poço (ANP ou do operador) ou número de cadastro. {_BUSCA}"),
    ] = None,
    categoria: Annotated[
        str | None, Query(description=f"Categoria do poço (ex.: Pioneiro). {_BUSCA}")
    ] = None,
    limit: Limit = 50,
    offset: Offset = 0,
):
    """Ordenada pelo nome do poço."""
    consulta = (
        Consulta("anp_codigos_pocos")
        .contem(campo, "campo")
        .contem(bacia, "bacia")
        .contem(operadora, "operador")
        .contem(poco, "nome_poco_anp", "nome_poco_operador", "numero_de_cadastro")
        .contem(categoria, "categoria")
    )
    ordem = [("nome_poco_anp", "asc"), ("id", "asc")]
    total, items = await consulta.listar(conn, ordem, limit, offset)
    return {"total": total, "limit": limit, "offset": offset, "items": items}


@router.get(
    "/codigos-pocos/{id}",
    response_model=CodigoPoco,
    tags=["codigos-pocos"],
    summary="Detalhes do cadastro de um poço",
    responses=NAO_ENCONTRADO,
)
async def obter_codigo_poco(conn: Conn, id: Id):
    return await _detalhe(conn, "anp_codigos_pocos", id)
