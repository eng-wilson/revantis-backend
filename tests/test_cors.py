def test_preflight_libera_qualquer_origem(client):
    response = client.options(
        "/api/v1/producao",
        headers={"Origin": "http://localhost:3000", "Access-Control-Request-Method": "GET"},
    )
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "*"


def test_get_simples_tem_cabecalho_cors(client):
    response = client.get("/api/v1/health", headers={"Origin": "https://exemplo.com"})
    assert response.headers["access-control-allow-origin"] == "*"
