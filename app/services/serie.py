"""Série mensal de um poço com a curva de Arps: regras puras, sem acesso ao banco.

Usadas pelo endpoint /pocos/{nome}/serie e pelo job que grava as curvas (app/jobs).
Meses são `date` no dia 1; na saída viram "AAAA-MM".
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date

from app.services.arps import MESES_PARADO_REINICIO, MIN_HORAS, Ajuste, ajustar, vazao


@dataclass(frozen=True)
class RegistroMes:
    """Produção do poço no mês, já somada entre os campos (rateio)."""

    mes: date
    oleo: float | None
    agua: float | None
    gas: float | None
    horas: int | None


@dataclass(frozen=True)
class Intervencao:
    id: int
    inicio: date
    fim: date | None
    dias: int | None
    objetivo: str | None
    sonda: str | None


@dataclass(frozen=True)
class Curva:
    qualidade: str
    motivo: str | None
    ajuste: Ajuste | None = None
    inicio: date | None = None  # primeiro mês do ajuste
    fim: date | None = None  # último mês válido usado no ajuste


# --- Meses ----------------------------------------------------------------------------


def somar_meses(mes: date, n: int) -> date:
    total = mes.year * 12 + mes.month - 1 + n
    return date(total // 12, total % 12 + 1, 1)


def meses_entre(a: date, b: date) -> int:
    return (b.year - a.year) * 12 + b.month - a.month


def intervalo(inicio: date, fim: date) -> list[date]:
    return [somar_meses(inicio, k) for k in range(meses_entre(inicio, fim) + 1)]


def primeiro_dia(d: date) -> date:
    return d.replace(day=1)


def texto_mes(mes: date | None) -> str | None:
    return None if mes is None else f"{mes.year:04d}-{mes.month:02d}"


def ultimo_mes_publicado(linhas_por_mes: Mapping[date, int]) -> date | None:
    """Mês mais recente com pelo menos metade das linhas do mês anterior (ignora mês parcial)."""
    meses = sorted(linhas_por_mes)
    for i in range(len(meses) - 1, 0, -1):
        if linhas_por_mes[meses[i]] * 2 >= linhas_por_mes[meses[i - 1]]:
            return meses[i]
    return meses[0] if meses else None


# --- Regras do ajuste -----------------------------------------------------------------


def _parado(r: RegistroMes | None) -> bool:
    return r is None or r.horas == 0


def _com_oleo(r: RegistroMes | None) -> bool:
    return r is not None and (r.oleo or 0) > 0


def meses_em_intervencao(intervencoes: Iterable[Intervencao], ultimo: date) -> set[date]:
    meses: set[date] = set()
    for i in intervencoes:
        fim = primeiro_dia(i.fim) if i.fim else ultimo
        if fim >= primeiro_dia(i.inicio):
            meses.update(intervalo(primeiro_dia(i.inicio), fim))
    return meses


def inicio_ajuste(
    por_mes: Mapping[date, RegistroMes], intervencoes: Iterable[Intervencao], corte: date
) -> date | None:
    """O mais recente entre: primeiro mês com óleo, mês após a última intervenção terminada e
    retomada após MESES_PARADO_REINICIO ou mais meses parados. Só conta o que for até `corte`."""
    com_oleo = [mes for mes, r in por_mes.items() if mes <= corte and _com_oleo(r)]
    if not com_oleo:
        return None
    candidatos = [min(com_oleo)]

    for i in intervencoes:
        if i.fim is not None and (seguinte := somar_meses(primeiro_dia(i.fim), 1)) <= corte:
            candidatos.append(seguinte)

    parados = 0
    for mes in intervalo(min(por_mes), corte):
        if _parado(por_mes.get(mes)):
            parados += 1
            continue
        if parados >= MESES_PARADO_REINICIO:
            candidatos.append(mes)
        parados = 0

    return max(candidatos)


def meses_validos(
    por_mes: Mapping[date, RegistroMes], em_intervencao: set[date], inicio: date, corte: date
) -> list[date]:
    return [
        mes
        for mes in intervalo(inicio, corte)
        if (r := por_mes.get(mes)) is not None
        and r.horas is not None
        and r.horas >= MIN_HORAS
        and mes not in em_intervencao
        and _com_oleo(r)
    ]


def _anos(inicio: date, mes: date) -> float:
    return meses_entre(inicio, mes) / 12


def _sem_producao(ref: date | None) -> Curva:
    if ref is None:
        motivo = "O poço não tem produção de óleo registrada na ANP no período disponível."
    else:
        motivo = f"Não há produção de óleo antes de {texto_mes(ref)}."
    return Curva("sem_producao", motivo)


def _registros_por_mes(registros: Iterable[RegistroMes], ultimo: date) -> dict[date, RegistroMes]:
    return {r.mes: r for r in registros if r.mes <= ultimo}


def calcular_curva(
    registros: Iterable[RegistroMes],
    intervencoes: Iterable[Intervencao],
    ultimo: date,
    ref: date | None = None,
) -> Curva:
    """Ajusta a curva com os meses até o último publicado (ou até o mês anterior a `ref`)."""
    intervencoes = list(intervencoes)
    corte = somar_meses(ref, -1) if ref else ultimo
    por_mes = {m: r for m, r in _registros_por_mes(registros, ultimo).items() if m <= corte}
    inicio = inicio_ajuste(por_mes, intervencoes, corte) if por_mes else None
    if inicio is None:
        return _sem_producao(ref)

    validos = meses_validos(por_mes, meses_em_intervencao(intervencoes, ultimo), inicio, corte)
    reserva = [por_mes[m].oleo for m in intervalo(inicio, corte) if _com_oleo(por_mes.get(m))]
    if not reserva:  # nenhum mês com óleo desde o início do ajuste: usa o último com óleo
        reserva = [por_mes[max(m for m, r in por_mes.items() if _com_oleo(r))].oleo]
    ajuste = ajustar(
        [_anos(inicio, m) for m in validos], [por_mes[m].oleo for m in validos], reserva
    )
    fim = max(validos) if validos else corte
    return Curva(ajuste.qualidade, ajuste.motivo, ajuste, inicio, fim)


def esperado(curva: Curva, mes: date) -> float | None:
    if curva.ajuste is None or curva.inicio is None or mes < curva.inicio:
        return None
    return vazao(curva.ajuste, _anos(curva.inicio, mes))


def desvio_pct(r: RegistroMes | None, esperado_: float | None) -> float | None:
    if r is None or esperado_ is None:
        return None
    if r.horas == 0:
        return -100.0
    if r.oleo is None or esperado_ <= 0:
        return None
    return (r.oleo / esperado_ - 1) * 100


# --- Montagem da resposta -------------------------------------------------------------


def _arred(valor: float | None, casas: int) -> float | None:
    return None if valor is None else round(valor, casas)


def _bsw(r: RegistroMes) -> float | None:
    oleo, agua = r.oleo or 0, r.agua or 0
    return None if oleo + agua == 0 else agua / (oleo + agua) * 100


def _curva_json(c: Curva) -> dict:
    a = c.ajuste
    return {
        "modelo": a.modelo if a else None,
        "qi_bbl_dia": _arred(a.qi, 4) if a else None,
        "di_anual": _arred(a.di, 4) if a else None,
        "b": _arred(a.b, 4) if a else None,
        "inicio_ajuste": texto_mes(c.inicio),
        "fim_ajuste": texto_mes(c.fim),
        "pontos": a.pontos if a else 0,
        "r2": _arred(a.r2, 4) if a else None,
        "qualidade": c.qualidade,
        "motivo": c.motivo,
    }


def _paradas(por_mes: Mapping[date, RegistroMes], ultimo: date) -> list[dict]:
    eventos, inicio = [], None
    for mes in intervalo(min(por_mes), ultimo):
        if _parado(por_mes.get(mes)):
            inicio = inicio or mes
        elif inicio:
            eventos.append((inicio, somar_meses(mes, -1)))
            inicio = None
    if inicio:
        eventos.append((inicio, ultimo))
    return [
        {"tipo": "parada", "inicio": texto_mes(a), "fim": texto_mes(b)}
        for a, b in sorted(eventos, reverse=True)
    ]


def _eventos_intervencao(intervencoes: Iterable[Intervencao]) -> list[dict]:
    return [
        {
            "tipo": "intervencao",
            "inicio": i.inicio.isoformat(),
            "fim": i.fim.isoformat() if i.fim else None,
            "dias": i.dias,
            "objetivo": i.objetivo,
            "sonda": i.sonda,
            "intervencao_id": i.id,
        }
        for i in sorted(intervencoes, key=lambda i: (i.inicio, i.id), reverse=True)
    ]


def montar_serie(
    registros: Iterable[RegistroMes],
    intervencoes: Iterable[Intervencao],
    ultimo: date,
    *,
    de: date | None = None,
    ate: date | None = None,
    horizonte: int = 12,
    ref: date | None = None,
    curva: Curva | None = None,
) -> dict:
    """Meses reais com a curva ao lado, a curva, a projeção e os eventos.

    `curva` é a guardada pelo job; sem ela (ou com `ref`), a curva é calculada aqui.
    `de` e `ate` só recortam os meses devolvidos: a curva usa sempre o histórico todo.
    """
    intervencoes = list(intervencoes)
    por_mes = _registros_por_mes(registros, ultimo)
    if curva is None or ref is not None:
        curva = calcular_curva(por_mes.values(), intervencoes, ultimo, ref)

    meses, eventos = [], _eventos_intervencao(intervencoes)
    if por_mes:
        corte = somar_meses(ref, -1) if ref else ultimo
        usados: set[date] = set()
        if curva.inicio is not None:
            em_intervencao = meses_em_intervencao(intervencoes, ultimo)
            usados = set(meses_validos(por_mes, em_intervencao, curva.inicio, corte))

        janela_inicio = max(de or min(por_mes), min(por_mes))
        janela_fim = min(ate or ultimo, ultimo)
        for mes in intervalo(janela_inicio, janela_fim) if janela_inicio <= janela_fim else []:
            r = por_mes.get(mes)
            esp = esperado(curva, mes)
            meses.append(
                {
                    "mes": texto_mes(mes),
                    "oleo_bbl_dia": r.oleo if r else None,
                    "agua_bbl_dia": r.agua if r else None,
                    "gas_mil_m3_dia": r.gas if r else None,
                    "bsw_pct": _arred(_bsw(r), 2) if r else None,
                    "horas_mes": r.horas if r else None,
                    "esperado_bbl_dia": _arred(esp, 4),
                    "desvio_pct": _arred(desvio_pct(r, esp), 1),
                    "usado_no_ajuste": mes in usados,
                }
            )
        eventos += _paradas(por_mes, ultimo)

    projecao = []
    if curva.ajuste is not None:
        inicio_projecao = ref or somar_meses(ultimo, 1)
        projecao = [
            {"mes": texto_mes(mes), "esperado_bbl_dia": _arred(esperado(curva, mes), 4)}
            for mes in (somar_meses(inicio_projecao, k) for k in range(horizonte))
        ]

    return {"meses": meses, "curva": _curva_json(curva), "projecao": projecao, "eventos": eventos}


def ultimos_meses(
    registros: Iterable[RegistroMes], curva: Curva, ultimo: date, n: int = 12
) -> list[dict]:
    """Os `n` meses até `ultimo`, com o óleo real e o esperado (sparkline do Ranking)."""
    por_mes = _registros_por_mes(registros, ultimo)
    return [
        {
            "mes": texto_mes(mes),
            "oleo_bbl_dia": por_mes[mes].oleo if mes in por_mes else None,
            "esperado_bbl_dia": _arred(esperado(curva, mes), 4),
        }
        for mes in intervalo(somar_meses(ultimo, 1 - n), ultimo)
    ]


def resumo_curva(curva: Curva, registros: Iterable[RegistroMes], ultimo: date) -> dict:
    """A curva com o desvio do último mês publicado: os mesmos números de montar_serie."""
    r = _registros_por_mes(registros, ultimo).get(ultimo)
    return _curva_json(curva) | {
        "ultimo_mes": texto_mes(ultimo),
        "desvio_ultimo_mes_pct": _arred(desvio_pct(r, esperado(curva, ultimo)), 1),
    }
