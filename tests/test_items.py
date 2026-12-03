def test_items_crud(client):
    created = client.post("/api/v1/items", json={"name": "Caneta", "price": 2.5})
    assert created.status_code == 201
    item_id = created.json()["id"]

    assert client.get(f"/api/v1/items/{item_id}").json()["name"] == "Caneta"

    updated = client.patch(f"/api/v1/items/{item_id}", json={"price": 3.0})
    assert updated.json()["price"] == 3.0

    assert client.delete(f"/api/v1/items/{item_id}").status_code == 204
    assert client.get(f"/api/v1/items/{item_id}").status_code == 404


def test_create_item_validation(client):
    response = client.post("/api/v1/items", json={"name": "", "price": -1})
    assert response.status_code == 422
