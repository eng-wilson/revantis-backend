import math
from datetime import date

import pytest

from app.jobs.calcular_curvas import linha_curva
from app.repositories.pocos import curva_guardada
from app.services.serie import RegistroMes, calcular_curva

ULTIMO = date(2026, 10, 1)


def _registros(n: int, ultimo_horas: int = 720) -> list[RegistroMes]:
    regs = []
    for k in range(n):
        total = 2025 * 12 + k
        mes = date(total // 12, total % 12 + 1, 1)
        horas = ultimo_horas if k == n - 1 else 720
        regs.append(RegistroMes(mes, 20 * math.exp(-0.4 * k / 12), 5.0, 0.1, horas))
    return regs


@pytest.mark.parametrize("n", [22, 3])
def test_linha_gravada_volta_como_a_mesma_curva(n):
    regs = _registros(n)
    curva = calcular_curva(regs, [], ULTIMO)
    linha = linha_curva("7-CP-55-SE", curva, regs, ULTIMO)
    assert linha["nome_poco_anp"] == "7-CP-55-SE" and linha["ultimo_mes"] == ULTIMO
    assert curva_guardada(linha) == curva


def test_linha_guarda_o_desvio_do_ultimo_mes():
    regs = _registros(22, ultimo_horas=0)
    linha = linha_curva("X", calcular_curva(regs, [], ULTIMO), regs, ULTIMO)
    assert linha["desvio_ultimo_mes_pct"] == -100


def test_linha_sem_producao():
    curva = calcular_curva([], [], ULTIMO)
    linha = linha_curva("1-ME-1-SE", curva, [], ULTIMO)
    assert linha["qualidade"] == "sem_producao" and linha["modelo"] is None
    assert linha["desvio_ultimo_mes_pct"] is None
    assert curva_guardada(linha) == curva
