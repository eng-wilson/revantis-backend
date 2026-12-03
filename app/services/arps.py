"""Declínio de Arps: q(t) = qi / (1 + b·Di·t)^(1/b), com t em anos; b = 0 é o exponencial.

Limites de partida do handoff, a validar com a engenharia de reservatórios.
"""

from dataclasses import dataclass
from statistics import median

import numpy as np
from scipy.optimize import least_squares

MIN_PONTOS = 6  # meses válidos para ajustar a curva
MIN_HORAS = 360  # horas no mês para o mês entrar no ajuste (cerca de metade do mês)
R2_MINIMO = 0.5
DI_PADRAO = 0.195  # declínio anual da curva de referência (premissa do front)
MESES_PARADO_REINICIO = 3  # parada que reinicia o comportamento do poço
B_EXPONENCIAL = 0.01  # abaixo disso, o modelo é tratado como exponencial


@dataclass(frozen=True)
class Ajuste:
    modelo: str  # hiperbolico, exponencial ou plano
    qi: float  # bbl/dia no início do ajuste
    di: float  # fração por ano
    b: float
    pontos: int
    r2: float | None
    qualidade: str  # boa, historico_curto, ajuste_fraco, sem_declinio
    motivo: str | None


def vazao(a: Ajuste, t: float) -> float:
    """Vazão esperada t anos depois do início do ajuste."""
    return float(_vazao(a.qi, a.di, a.b, np.asarray(t, dtype=float)))


def _vazao(qi, di, b, t):
    return np.exp(_log_vazao(np.log(qi), di, b, t))


def _log_vazao(ln_qi, di, b, t):
    if b < 1e-8:
        return ln_qi - di * t
    return ln_qi - np.log1p(b * di * t) / b


def _sig(valor: float | None) -> float | None:
    """12 algarismos significativos: o valor volta igual do banco, que devolve só 15 dígitos
    (extra_float_digits = 0 no pooler do Supabase). Assim a curva guardada e a calculada na
    hora dão exatamente o mesmo número."""
    return None if valor is None else float(f"{valor:.12g}")


def ajustar(t: list[float], q: list[float], reserva: list[float] = ()) -> Ajuste:
    """Ajusta a curva aos pontos (t em anos, q > 0 em bbl/dia).

    Com menos de MIN_PONTOS, devolve a curva de referência (qi = média dos pontos, ou de
    `reserva` se não houver ponto, Di = DI_PADRAO e b = 0).
    """
    a = _ajustar(t, q, reserva)
    return Ajuste(
        a.modelo, _sig(a.qi), _sig(a.di), _sig(a.b), a.pontos, _sig(a.r2), a.qualidade, a.motivo
    )


def _ajustar(t: list[float], q: list[float], reserva: list[float]) -> Ajuste:
    n = len(q)
    if n < MIN_PONTOS:
        meses = "mês válido" if n == 1 else "meses válidos"
        declinio = f"{DI_PADRAO * 100:.1f}".replace(".", ",")
        motivo = (
            f"Histórico curto: só {n} {meses} desde o início do ajuste, e são precisos "
            f"{MIN_PONTOS}. Curva de referência com declínio de {declinio}% ao ano; "
            "não use o desvio para priorizar."
        )
        qi = float(np.mean(list(q) or list(reserva)))
        return Ajuste("exponencial", qi, DI_PADRAO, 0.0, n, None, "historico_curto", motivo)

    tt = np.asarray(t, dtype=float)
    lq = np.log(np.asarray(q, dtype=float))
    inclinacao, intercepto = np.polyfit(tt, lq, 1)
    if inclinacao >= 0:
        qi = float(median(q[-MIN_PONTOS:]))
        motivo = "A produção está estável ou subindo; curva plana na mediana dos últimos 6 meses."
        return Ajuste("plano", qi, 0.0, 0.0, n, None, "sem_declinio", motivo)

    def residuos(x):
        return _log_vazao(x[0], x[1], x[2], tt) - lq

    x0 = [intercepto, min(max(-inclinacao, 1e-3), 9.9), 0.5]
    r = least_squares(residuos, x0, bounds=([-np.inf, 1e-6, 0.0], [np.inf, 10.0, 1.0]))
    ln_qi, di, b = (float(v) for v in r.x)

    ss_tot = float(np.sum((lq - lq.mean()) ** 2))
    r2 = 1.0 - float(np.sum(r.fun**2)) / ss_tot if ss_tot > 0 else 1.0
    modelo = "exponencial" if b < B_EXPONENCIAL else "hiperbolico"
    if r2 < R2_MINIMO:
        motivo = f"A curva explica pouco da variação da produção (R² = {r2:.2f})."
        return Ajuste(modelo, float(np.exp(ln_qi)), di, b, n, r2, "ajuste_fraco", motivo)
    return Ajuste(modelo, float(np.exp(ln_qi)), di, b, n, r2, "boa", None)
