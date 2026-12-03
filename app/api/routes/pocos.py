from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Response, status
from fastapi.exceptions import RequestValidationError
from psycopg import AsyncConnection

from app.core.db import get_conn
from app.repositories import pocos as repo
from app.schemas.pocos import SeriePoco
from app.services.serie import (
    calcular_curva,
    montar_serie,
    resumo_curva,
    somar_meses,
    ultimos_meses,
)

router = APIRouter(tags=["pocos"])

Conn = Annotated[AsyncConnection, Depends(get_conn)]
PADRAO_MES = r"^\d{4}-(0[1-9]|1[0-2])$"
INICIO_DADOS = date(1900, 1, 1)
CACHE = "public, max-age=3600"  # a ANP publica uma vez por mês


def _mes(texto: str | None) -> date | None:
    if texto is None:
        return None
    ano, mes = texto.split("-")
    return date(int(ano), int(mes), 1)


def _erro_parametro(nome: str, valor: str, mensagem: str) -> RequestValidationError:
    return RequestValidationError(
        [{"type": "value_error", "loc": ("query", nome), "msg": mensagem, "input": valor}]
    )


@router.get(
    "/pocos/{nome}/serie",
    response_model=SeriePoco,
    summary="Produção mensal de um poço com a curva de Arps, a projeção e os eventos",
    responses={404: {"description": "Poço não encontrado"}},
)
async def obter_serie(
    conn: Conn,
    response: Response,
    nome: Annotated[
        str,
        Path(
            description="Nome do poço na ANP (nome_poco_anp), exato, sem diferenciar "
            "maiúsculas. Ex.: 7-CP-55-SE"
        ),
    ],
    de: Annotated[
        str | None,
        Query(
            pattern=PADRAO_MES,
            description="Início da janela (AAAA-MM). Padrão: primeiro mês com dados",
        ),
    ] = None,
    ate: Annotated[
        str | None,
        Query(
            pattern=PADRAO_MES,
            description="Fim da janela (AAAA-MM). Padrão: último mês publicado pela ANP",
        ),
    ] = None,
    horizonte: Annotated[int, Query(ge=0, le=36, description="Meses de projeção")] = 12,
    ref: Annotated[
        str | None,
        Query(
            pattern=PADRAO_MES,
            description="Ajusta a curva só com os meses anteriores a `ref` e projeta a partir "
            'dele: a linha "se nada fosse feito" de uma intervenção (AAAA-MM)',
        ),
    ] = None,
):
    """Meses em ordem crescente e sem buracos (mês sem registro vem com null). A produção de
    um poço rateada entre campos é somada. A curva usa sempre o histórico todo, mesmo quando
    `de` e `ate` recortam a janela; sem `ref`, ela vem da carga mensal (app/jobs)."""
    if de and ate and de > ate:
        raise _erro_parametro("de", de, "`de` deve ser anterior ou igual a `ate`")

    nome_anp = repo.normalizar_nome(nome)
    meta = await repo.obter_meta(conn)
    ultimo = meta["ultimo_mes_publicado"]
    dados = await repo.dados_dos_pocos(
        conn,
        [nome_anp],
        INICIO_DADOS,
        ultimo,
        situacao=True,
        intervencoes=True,
        curvas=ref is None,  # com ref, a curva é sempre calculada na hora
    )
    situacao, producao = dados.situacao.get(nome_anp), dados.producao[nome_anp]
    if situacao is None and not producao:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Poço não encontrado")

    guardada = dados.curvas.get(nome_anp)
    serie = montar_serie(
        [repo.registro(r) for r in producao],
        dados.intervencoes[nome_anp],
        ultimo,
        de=_mes(de),
        ate=_mes(ate),
        horizonte=horizonte,
        ref=_mes(ref),
        curva=repo.curva_guardada(guardada) if guardada else None,
    )

    recente = producao[-1] if producao else {}
    situacao = situacao or {}
    poco = {
        "nome_anp": nome_anp,
        "nome_operador": recente.get("nome_operador"),
        "campo": situacao.get("campo") or recente.get("campo"),
        "bacia": situacao.get("bacia") or recente.get("bacia"),
        "operador": situacao.get("operador_atual") or recente.get("operador"),
        "situacao": situacao.get("situacao_do_poco"),
        "metodo_elevacao": situacao.get("metodo_de_elevacao"),
        "latitude": situacao.get("latitude_da_base"),
        "longitude": situacao.get("longitude_da_base"),
    }
    atualizado = meta["atualizado_em"]
    response.headers["Cache-Control"] = CACHE
    return {"poco": poco, "atualizado_em": atualizado and atualizado.isoformat(), **serie}


async def com_curvas(conn: AsyncConnection, items: list[dict]) -> list[dict]:
    """Acrescenta a cada poço o resumo da curva e os últimos 12 meses (incluir=curva).

    Lê as curvas guardadas pelo job; um poço sem curva guardada tem a curva calculada aqui,
    com o histórico todo, como em /pocos/{nome}/serie."""
    nomes = [i["nome_poco_anp"] for i in items if i["nome_poco_anp"]]
    if not nomes:
        return items
    ultimo = (await repo.obter_meta(conn))["ultimo_mes_publicado"]
    dados = await repo.dados_dos_pocos(conn, nomes, somar_meses(ultimo, -11), ultimo, curvas=True)
    curvas = {n: repo.curva_guardada(g) for n, g in dados.curvas.items()}
    registros = {n: [repo.registro(r) for r in linhas] for n, linhas in dados.producao.items()}

    if faltam := [n for n in nomes if n not in curvas]:  # job não rodou ou poço novo
        completos = await repo.dados_dos_pocos(
            conn, faltam, INICIO_DADOS, ultimo, intervencoes=True
        )
        for n in faltam:
            registros[n] = [repo.registro(r) for r in completos.producao[n]]
            curvas[n] = calcular_curva(registros[n], completos.intervencoes[n], ultimo)

    resultado = []
    for item in items:
        nome = item["nome_poco_anp"]
        if nome in curvas:
            item = item | {
                "curva": resumo_curva(curvas[nome], registros[nome], ultimo),
                "ultimos_12_meses": ultimos_meses(registros[nome], curvas[nome], ultimo, 12),
            }
        resultado.append(item)
    return resultado
