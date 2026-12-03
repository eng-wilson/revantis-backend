import math
from datetime import date

import pytest

from app.services.serie import (
    Intervencao,
    RegistroMes,
    calcular_curva,
    montar_serie,
    resumo_curva,
    ultimo_mes_publicado,
    ultimos_meses,
)


def m(texto: str) -> date:
    ano, mes = texto.split("-")
    return date(int(ano), int(mes), 1)


def reg(mes: str, oleo: float, horas: int | None = 720, agua: float = 10.0) -> RegistroMes:
    return RegistroMes(m(mes), oleo, agua, 0.1, horas)


def declinio(inicio: str, n: int, qi: float = 20.0, di: float = 0.4) -> list[RegistroMes]:
    a, b = inicio.split("-")
    regs = []
    for k in range(n):
        ano, mes = int(a) + (int(b) - 1 + k) // 12, (int(b) - 1 + k) % 12 + 1
        regs.append(reg(f"{ano}-{mes:02d}", qi * math.exp(-di * k / 12)))
    return regs


def interv(id_: int, inicio: date, fim: date | None) -> Intervencao:
    return Intervencao(id_, inicio, fim, None, "Restauração", "SONDA 1")


def serie(registros, intervencoes=(), ultimo="2026-10", **kw):
    return montar_serie(list(registros), list(intervencoes), m(ultimo), **kw)


def por_mes(s: dict) -> dict[str, dict]:
    return {x["mes"]: x for x in s["meses"]}


def test_meses_crescentes_sem_buracos_ate_o_ultimo_publicado():
    s = serie([reg("2026-08", 5), reg("2026-06", 6)], ultimo="2026-10")
    assert [x["mes"] for x in s["meses"]] == ["2026-06", "2026-07", "2026-08", "2026-09", "2026-10"]
    vazio = por_mes(s)["2026-07"]
    assert vazio["oleo_bbl_dia"] is None and vazio["horas_mes"] is None
    assert vazio["desvio_pct"] is None and vazio["usado_no_ajuste"] is False


def test_registros_depois_do_ultimo_publicado_sao_ignorados():
    s = serie(declinio("2026-01", 11), ultimo="2026-10")
    assert s["meses"][-1]["mes"] == "2026-10"


def test_intervencao_depois_do_corte_nao_reinicia_o_ajuste():
    # Caso 7-CP-55-SE: intervenções terminadas em 07/04/2026 e 02/11/2026; último mês out/2026.
    intervencoes = [
        interv(1, date(2026, 4, 5), date(2026, 4, 7)),
        interv(2, date(2026, 10, 30), date(2026, 11, 2)),
    ]
    s = serie(declinio("2025-01", 22), intervencoes)
    curva = s["curva"]
    assert curva["inicio_ajuste"] == "2026-05"
    assert curva["qualidade"] == "historico_curto" and curva["pontos"] == 5
    meses = por_mes(s)
    assert meses["2026-10"]["usado_no_ajuste"] is False  # em intervenção
    assert meses["2026-04"]["usado_no_ajuste"] is False  # antes do início do ajuste
    assert meses["2026-04"]["esperado_bbl_dia"] is None
    assert meses["2026-09"]["usado_no_ajuste"] is True


def test_retomada_depois_de_3_meses_parado_reinicia_o_ajuste():
    regs = declinio("2025-01", 3) + [reg("2025-04", 0, horas=0)] + declinio("2025-07", 8)
    s = serie(regs, ultimo="2026-02")
    assert s["curva"]["inicio_ajuste"] == "2025-07"  # abr com 0 h, mai e jun sem registro


def test_parada_de_2_meses_nao_reinicia_o_ajuste():
    regs = declinio("2025-01", 3) + declinio("2025-06", 9)
    assert serie(regs, ultimo="2026-02")["curva"]["inicio_ajuste"] == "2025-01"


def test_curva_boa_com_historico_suficiente():
    s = serie(declinio("2025-01", 22))
    assert s["curva"]["qualidade"] == "boa" and s["curva"]["pontos"] == 22
    ultimo = s["meses"][-1]
    assert ultimo["esperado_bbl_dia"] == pytest.approx(ultimo["oleo_bbl_dia"], rel=0.01)
    assert ultimo["desvio_pct"] == pytest.approx(0, abs=1)


def test_meses_com_poucas_horas_ficam_fora_do_ajuste():
    regs = declinio("2025-01", 10)
    regs[4] = reg("2025-05", regs[4].oleo, horas=300)
    regs[5] = reg("2025-06", 0, horas=0, agua=0)
    s = serie(regs, ultimo="2025-10")
    meses = por_mes(s)
    assert meses["2025-05"]["usado_no_ajuste"] is False
    assert meses["2025-06"]["usado_no_ajuste"] is False
    assert meses["2025-06"]["desvio_pct"] == -100
    assert meses["2025-06"]["bsw_pct"] is None
    assert s["curva"]["pontos"] == 8
    assert meses["2025-01"]["bsw_pct"] == pytest.approx(10 / (20 + 10) * 100, abs=0.1)


def test_parada_aberta_ate_o_ultimo_mes_publicado():
    # Caso 7-CP-1985D-SE: 0 h em jul/2026 e nenhum registro depois.
    regs = declinio("2025-01", 18) + [reg("2026-07", 0, horas=0)]
    s = serie(regs, ultimo="2026-10")
    meses = por_mes(s)
    assert meses["2026-07"]["desvio_pct"] == -100
    for mes in ["2026-08", "2026-09", "2026-10"]:
        assert meses[mes]["oleo_bbl_dia"] is None and meses[mes]["desvio_pct"] is None
    paradas = [e for e in s["eventos"] if e["tipo"] == "parada"]
    assert paradas == [{"tipo": "parada", "inicio": "2026-07", "fim": "2026-10"}]


def test_eventos_trazem_intervencoes_da_mais_recente_e_paradas():
    intervencoes = [
        interv(10, date(2025, 3, 22), date(2025, 3, 24)),
        interv(11, date(2025, 6, 26), None),
    ]
    regs = declinio("2025-01", 4) + declinio("2025-06", 5)
    s = serie(regs, intervencoes, ultimo="2025-10")
    tipos = [(e["tipo"], e["inicio"]) for e in s["eventos"]]
    assert tipos == [
        ("intervencao", "2025-06-26"),
        ("intervencao", "2025-03-22"),
        ("parada", "2025-05"),
    ]
    aberta = s["eventos"][0]
    assert aberta["fim"] is None and aberta["intervencao_id"] == 11
    assert aberta["objetivo"] == "Restauração" and aberta["sonda"] == "SONDA 1"
    # Intervenção sem término: os meses ficam fora do ajuste, mas ela não reinicia a curva.
    assert s["curva"]["inicio_ajuste"] == "2025-04"
    assert por_mes(s)["2025-09"]["usado_no_ajuste"] is False


def test_projecao_comeca_depois_do_ultimo_mes():
    s = serie(declinio("2025-01", 22), horizonte=3)
    assert [p["mes"] for p in s["projecao"]] == ["2026-11", "2026-12", "2027-01"]
    valores = [p["esperado_bbl_dia"] for p in s["projecao"]]
    assert valores[0] > valores[1] > valores[2] > 0
    assert serie(declinio("2025-01", 22), horizonte=0)["projecao"] == []


def test_ref_ajusta_so_com_meses_anteriores_e_projeta_a_partir_dele():
    regs = declinio("2025-01", 9) + [reg(f"2025-{k:02d}", 30) for k in (10, 11, 12)]
    s = serie(regs, ultimo="2025-12", ref=m("2025-10"), horizonte=3)
    assert s["curva"]["qualidade"] == "boa" and s["curva"]["fim_ajuste"] == "2025-09"
    assert [p["mes"] for p in s["projecao"]] == ["2025-10", "2025-11", "2025-12"]
    meses = por_mes(s)
    assert meses["2025-11"]["usado_no_ajuste"] is False
    assert meses["2025-11"]["desvio_pct"] > 50  # a intervenção fez o poço produzir acima da curva


def test_ref_antes_da_producao_da_sem_producao():
    s = serie(declinio("2025-01", 9), ultimo="2025-09", ref=m("2024-06"))
    assert s["curva"]["qualidade"] == "sem_producao" and s["curva"]["motivo"]
    assert s["projecao"] == []


def test_poco_sem_producao():
    s = serie([], [interv(1, date(2024, 1, 1), date(2024, 1, 2))])
    assert s["meses"] == [] and s["projecao"] == []
    assert s["curva"]["qualidade"] == "sem_producao" and s["curva"]["qi_bbl_dia"] is None
    assert [e["tipo"] for e in s["eventos"]] == ["intervencao"]


def test_de_e_ate_recortam_a_janela_sem_mudar_a_curva():
    regs = declinio("2025-01", 22)
    inteira = serie(regs)
    recorte = serie(regs, de=m("2026-01"), ate=m("2026-03"))
    assert [x["mes"] for x in recorte["meses"]] == ["2026-01", "2026-02", "2026-03"]
    assert recorte["curva"] == inteira["curva"]
    assert recorte["projecao"] == inteira["projecao"]


def test_curva_guardada_da_o_mesmo_resultado():
    regs, intervencoes = declinio("2025-01", 22), [interv(1, date(2025, 2, 1), date(2025, 2, 3))]
    calculada = calcular_curva(regs, intervencoes, m("2026-10"))
    assert serie(regs, intervencoes, curva=calculada) == serie(regs, intervencoes)


def test_ultimo_mes_publicado_ignora_mes_parcial():
    contagens = {m("2026-09"): 6296, m("2026-10"): 6285, m("2026-11"): 14}
    assert ultimo_mes_publicado(contagens) == m("2026-10")
    assert ultimo_mes_publicado({m("2026-09"): 6296, m("2026-10"): 4000}) == m("2026-10")


def test_ultimos_meses_para_o_ranking():
    regs = declinio("2025-01", 22)
    curva = calcular_curva(regs, [], m("2026-10"))
    meses = ultimos_meses(regs, curva, m("2026-10"), 12)
    assert [x["mes"] for x in meses][0] == "2025-11" and len(meses) == 12
    assert meses[-1] == {
        "mes": "2026-10",
        "oleo_bbl_dia": regs[-1].oleo,
        "esperado_bbl_dia": pytest.approx(regs[-1].oleo, rel=0.01),
    }


def test_resumo_da_curva_tem_os_mesmos_numeros_da_serie():
    regs = declinio("2025-01", 21) + [reg("2026-10", 3.0)]
    s = serie(regs)
    resumo = resumo_curva(calcular_curva(regs, [], m("2026-10")), regs, m("2026-10"))
    assert resumo == s["curva"] | {
        "ultimo_mes": "2026-10",
        "desvio_ultimo_mes_pct": s["meses"][-1]["desvio_pct"],
    }
    assert resumo["desvio_ultimo_mes_pct"] < -50
