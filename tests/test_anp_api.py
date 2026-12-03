"""Testes de integração: leem dados reais do banco em DATABASE_URL.

Rode com: uv run pytest -m integracao
"""

import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.main import app

ROTAS = ["producao", "intervencoes", "situacao-pocos", "sondas", "codigos-pocos"]


def test_sem_banco_responde_503(client):
    # A fixture `client` não executa o lifespan, então não há pool.
    response = client.get("/api/v1/sondas")
    assert response.status_code == 503


integracao = pytest.mark.skipif(not settings.database_url, reason="DATABASE_URL não definida")


@pytest.fixture(scope="module")
def api():
    with TestClient(app) as c:
        yield c


@integracao
@pytest.mark.integracao
@pytest.mark.parametrize("rota", ROTAS)
def test_listagem_e_detalhe(api, rota):
    pagina = api.get(f"/api/v1/{rota}", params={"limit": 2}).json()
    assert pagina["total"] > 0 and len(pagina["items"]) == 2

    item = pagina["items"][0]
    detalhe = api.get(f"/api/v1/{rota}/{item['id']}")
    assert detalhe.status_code == 200 and detalhe.json() == item


@integracao
@pytest.mark.integracao
@pytest.mark.parametrize("rota", ROTAS)
def test_detalhe_inexistente(api, rota):
    assert api.get(f"/api/v1/{rota}/999999999").status_code == 404


@integracao
@pytest.mark.integracao
def test_filtros_producao(api):
    params = {"campo": "santana", "operadora": "energizzi", "periodo_inicio": "2026-01-01"}
    pagina = api.get("/api/v1/producao", params=params).json()
    assert pagina["total"] > 0
    for item in pagina["items"]:
        assert "SANTANA" in item["campo"].upper()
        assert "ENERGIZZI" in item["operador"].upper()
        assert item["periodo"] >= "2026-01-01"


@integracao
@pytest.mark.integracao
def test_filtro_poco_situacao(api):
    pagina = api.get("/api/v1/situacao-pocos", params={"poco": "1-bas-85-bas"}).json()
    assert pagina["total"] == 1
    assert pagina["items"][0]["latitude_da_base"] == pytest.approx(-18.3778294)


@integracao
@pytest.mark.integracao
def test_filtros_codigos_pocos(api):
    params = {"poco": "1-a-1-ba", "categoria": "pioneiro", "bacia": "recôncavo"}
    pagina = api.get("/api/v1/codigos-pocos", params=params).json()
    assert pagina["total"] >= 1
    assert all(i["categoria"] == "Pioneiro" for i in pagina["items"])

    # Busca pelo número de cadastro, mantendo o zero à esquerda.
    pagina = api.get("/api/v1/codigos-pocos", params={"poco": "0", "limit": 500}).json()
    assert any(i["numero_de_cadastro"].startswith("0") for i in pagina["items"])


@integracao
@pytest.mark.integracao
def test_pocos_produtores_da_operadora_sem_repeticao(api):
    params = {"produziu_desde": "2026-01-01", "limit": 500}
    pagina = api.get("/api/v1/operadoras/PetroRecôncavo/pocos", params=params).json()
    assert pagina["total"] > 500  # mais de uma página

    nomes = []
    for offset in range(0, pagina["total"], 500):
        p = api.get(
            "/api/v1/operadoras/PetroRecôncavo/pocos", params={**params, "offset": offset}
        ).json()
        for item in p["items"]:
            assert item["operador_atual"] == "PETRORECÔNCAVO"
            assert item["data_ultima_producao_mes_ano"] >= "2026-01-01"
            nomes.append(item["nome_poco_anp"])
    assert len(nomes) == pagina["total"] == len(set(nomes))
    assert None not in nomes


@integracao
@pytest.mark.integracao
def test_operadora_casa_inteira_sem_acento_nem_maiusculas(api):
    def total(operadora: str) -> int:
        params = {"produziu_desde": "2026-01-01", "limit": 1}
        return api.get(f"/api/v1/operadoras/{operadora}/pocos", params=params).json()["total"]

    assert total("petroreconcavo") == total("PetroRecôncavo") > 0
    assert total("3R") == 0  # não junta 3R Bahia com 3R Potiguar
    assert total("3r bahia") > 0


@integracao
@pytest.mark.integracao
def test_pocos_da_operadora_filtra_ambiente(api):
    params = {"ambiente": "mar", "produziu_desde": "2026-01-01", "limit": 50}
    pagina = api.get("/api/v1/operadoras/Petrobras/pocos", params=params).json()
    assert pagina["total"] > 0
    assert all(i["ambiente"] == "MAR" for i in pagina["items"])


@integracao
@pytest.mark.integracao
def test_incluir_curva_traz_resumo_e_12_meses(api):
    params = {"incluir": "curva", "produziu_desde": "2026-10-01", "limit": 30}
    pagina = api.get("/api/v1/operadoras/Carmo/pocos", params=params).json()
    assert len(pagina["items"]) == 30
    for item in pagina["items"]:
        curva, meses = item["curva"], item["ultimos_12_meses"]
        assert curva["qualidade"] and curva["ultimo_mes"]
        assert len(meses) == 12 and meses[-1]["mes"] == curva["ultimo_mes"]

    # O desvio da lista é o mesmo da série do poço (Ranking e Ficha mostram o mesmo número).
    for item in pagina["items"][:5]:
        serie = api.get(f"/api/v1/pocos/{item['nome_poco_anp']}/serie").json()
        assert item["curva"]["desvio_ultimo_mes_pct"] == serie["meses"][-1]["desvio_pct"]
        assert {k: item["curva"][k] for k in serie["curva"]} == serie["curva"]


@integracao
@pytest.mark.integracao
def test_sem_incluir_nao_traz_curva(api):
    item = api.get("/api/v1/operadoras/Carmo/pocos", params={"limit": 1}).json()["items"][0]
    assert item["curva"] is None and item["ultimos_12_meses"] is None
    r = api.get("/api/v1/operadoras/Carmo/pocos", params={"incluir": "outra"})
    assert r.status_code == 422
