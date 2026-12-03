"""Critérios de aceite do handoff da série do poço. Leem dados reais do banco em DATABASE_URL.

Rode com: uv run pytest -m integracao
"""

import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.main import app

integracao = pytest.mark.skipif(not settings.database_url, reason="DATABASE_URL não definida")


def test_serie_sem_banco_responde_503(client):
    assert client.get("/api/v1/pocos/7-CP-55-SE/serie").status_code == 503


@pytest.fixture(scope="module")
def api():
    with TestClient(app) as c:
        yield c


def _serie(api, nome: str, **params) -> dict:
    r = api.get(f"/api/v1/pocos/{nome}/serie", params=params)
    assert r.status_code == 200, r.text
    return r.json()


def _por_mes(serie: dict) -> dict[str, dict]:
    return {m["mes"]: m for m in serie["meses"]}


@integracao
@pytest.mark.integracao
def test_7_cp_55_meses_eventos_e_historico_curto(api):
    r = api.get("/api/v1/pocos/7-CP-55-SE/serie")
    assert r.headers["cache-control"] == "public, max-age=3600"
    s = r.json()

    meses = [m["mes"] for m in s["meses"]]
    assert meses == sorted(meses) and meses[0] == "2023-12" and meses[-1] == "2026-10"
    assert len(meses) == 35  # dez/2023 a out/2026, sem buracos
    assert _por_mes(s)["2025-03"]["oleo_bbl_dia"] is None  # mês sem registro na ANP

    restauracao = next(e for e in s["eventos"] if e.get("intervencao_id") == 20041)
    assert (restauracao["inicio"], restauracao["fim"]) == ("2026-10-30", "2026-11-02")
    assert restauracao["objetivo"] == "Restauração"

    assert s["curva"]["inicio_ajuste"] == "2026-05"
    assert s["curva"]["qualidade"] == "historico_curto" and s["curva"]["motivo"]
    assert s["poco"]["nome_anp"] == "7-CP-55-SE" and s["poco"]["operador"] == "CARMO"
    assert s["poco"]["nome_operador"] and s["atualizado_em"]
    assert len(s["projecao"]) == 12 and s["projecao"][0]["mes"] == "2026-11"


@integracao
@pytest.mark.integracao
def test_7_cp_2028d_historico_curto(api):
    curva = _serie(api, "7-CP-2028D-SE")["curva"]
    assert curva["qualidade"] == "historico_curto"
    assert "Histórico curto" in curva["motivo"]


@integracao
@pytest.mark.integracao
def test_7_cp_1985d_parada_aberta(api):
    s = _serie(api, "7-CP-1985D-SE")
    meses = _por_mes(s)
    assert meses["2026-07"]["desvio_pct"] == -100
    for mes in ["2026-08", "2026-09", "2026-10"]:
        assert meses[mes]["oleo_bbl_dia"] is None and meses[mes]["desvio_pct"] is None
    paradas = [e for e in s["eventos"] if e["tipo"] == "parada"]
    assert paradas[0] == {"tipo": "parada", "inicio": "2026-07", "fim": "2026-10"} | {
        k: None for k in ("dias", "objetivo", "sonda", "intervencao_id")
    }


@integracao
@pytest.mark.integracao
def test_7_mg_61_se_nada_fosse_feito(api):
    s = _serie(api, "7-MG-61-SE", ref="2025-06", horizonte=6)
    assert [p["mes"] for p in s["projecao"]][:2] == ["2025-06", "2025-07"]
    assert len(s["projecao"]) == 6
    assert s["curva"]["fim_ajuste"] < "2025-06"
    assert not any(m["usado_no_ajuste"] for m in s["meses"] if m["mes"] >= "2025-06")


@integracao
@pytest.mark.integracao
def test_1_me_1_injetor_sem_producao(api):
    s = _serie(api, "1-ME-1-SE")
    assert s["meses"] == [] and s["projecao"] == []
    assert s["curva"]["qualidade"] == "sem_producao"


@integracao
@pytest.mark.integracao
def test_nome_sem_diferenciar_maiusculas_e_nome_incompleto(api):
    assert _serie(api, " 7-cp-55-se ")["poco"]["nome_anp"] == "7-CP-55-SE"
    r = api.get("/api/v1/pocos/7-CP-55/serie")
    assert r.status_code == 404 and r.json() == {"detail": "Poço não encontrado"}


@integracao
@pytest.mark.integracao
def test_de_e_ate_recortam_sem_mudar_a_curva(api):
    inteira = _serie(api, "7-MG-61-SE")
    recorte = _serie(api, "7-MG-61-SE", de="2026-01", ate="2026-06")
    assert [m["mes"] for m in recorte["meses"]] == [f"2026-0{k}" for k in range(1, 7)]
    assert recorte["curva"] == inteira["curva"]


@integracao
@pytest.mark.integracao
@pytest.mark.parametrize(
    "params",
    [{"de": "2026-05", "ate": "2026-01"}, {"horizonte": 37}, {"horizonte": -1}, {"ref": "2026-13"}],
)
def test_parametros_invalidos_dao_422(api, params):
    r = api.get("/api/v1/pocos/7-CP-55-SE/serie", params=params)
    assert r.status_code == 422 and r.json()["detail"][0]["loc"][0] == "query"


@integracao
@pytest.mark.integracao
def test_schema_no_openapi(api):
    esquemas = api.get("/openapi.json").json()["components"]["schemas"]
    assert {"SeriePoco", "MesSerie", "CurvaArps", "EventoPoco"} <= set(esquemas)
