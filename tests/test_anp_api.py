"""Testes de integração: leem dados reais do banco em DATABASE_URL.

Rode com: uv run pytest -m integracao
"""

import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.main import app

ROTAS = ["producao", "intervencoes", "situacao-pocos", "sondas"]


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
