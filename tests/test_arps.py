import math

import pytest

from app.services.arps import DI_PADRAO, MIN_PONTOS, ajustar, vazao


def _hiperbolica(qi: float, di: float, b: float, t: float) -> float:
    if b == 0:
        return qi * math.exp(-di * t)
    return qi / (1 + b * di * t) ** (1 / b)


def _meses(n: int) -> list[float]:
    return [k / 12 for k in range(n)]


def test_recupera_curva_hiperbolica():
    t = _meses(24)
    q = [_hiperbolica(50, 0.8, 0.5, x) for x in t]
    a = ajustar(t, q)
    assert a.qualidade == "boa" and a.modelo == "hiperbolico"
    assert a.qi == pytest.approx(50, rel=0.02)
    assert a.di == pytest.approx(0.8, rel=0.05)
    assert a.b == pytest.approx(0.5, abs=0.05)
    assert a.r2 == pytest.approx(1, abs=1e-6)
    assert a.motivo is None


def test_recupera_curva_exponencial():
    t = _meses(18)
    a = ajustar(t, [_hiperbolica(20, 0.3, 0, x) for x in t])
    assert a.qualidade == "boa" and a.modelo == "exponencial"
    assert a.di == pytest.approx(0.3, rel=0.05)
    assert a.b < 0.05


def test_producao_crescente_e_sem_declinio():
    t = _meses(10)
    q = [10 + k for k in range(10)]
    a = ajustar(t, q)
    assert a.qualidade == "sem_declinio" and a.modelo == "plano"
    assert a.qi == pytest.approx(16.5)  # mediana dos últimos 6 (14..19)
    assert a.di == 0 and a.motivo
    assert vazao(a, 3) == pytest.approx(16.5)


def test_historico_curto_usa_curva_de_referencia():
    t = _meses(MIN_PONTOS - 2)
    q = [76.9, 40.0, 20.0, 12.8]
    a = ajustar(t, q)
    assert a.qualidade == "historico_curto" and a.motivo
    assert a.qi == pytest.approx(sum(q) / 4)
    assert (a.di, a.b) == (DI_PADRAO, 0)
    assert a.r2 is None and a.pontos == 4


def test_historico_curto_sem_pontos_usa_reserva():
    a = ajustar([], [], reserva=[2.0, 4.0])
    assert a.qualidade == "historico_curto" and a.qi == pytest.approx(3.0)


def test_dados_ruidosos_dao_ajuste_fraco():
    t = _meses(12)
    q = [_hiperbolica(10, 0.2, 0, x) * (1 / 3 if k % 2 else 3) for k, x in enumerate(t)]
    a = ajustar(t, q)
    assert a.qualidade == "ajuste_fraco" and a.r2 < 0.5 and a.motivo


def test_vazao_hiperbolica_e_exponencial():
    a = ajustar(_meses(24), [_hiperbolica(50, 0.8, 0.5, x) for x in _meses(24)])
    assert vazao(a, 0) == pytest.approx(a.qi)
    assert vazao(a, 1) < vazao(a, 0.5) < a.qi


@pytest.mark.parametrize(
    "q",
    [
        [_hiperbolica(50, 0.8, 0.5, x) for x in _meses(24)],  # boa
        [0.34205, 0.3421, 0.342],  # historico_curto
        [10 + k * 0.123456789 for k in range(10)],  # sem_declinio
    ],
)
def test_parametros_sobrevivem_ao_banco_com_15_digitos(q):
    # O pooler do Supabase devolve double precision com 15 dígitos (extra_float_digits = 0).
    a = ajustar(_meses(len(q)), q)
    for valor in (a.qi, a.di, a.b, a.r2):
        assert valor is None or float(f"{valor:.15g}") == valor
