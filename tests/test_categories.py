import uuid

import pytest
from fastapi.testclient import TestClient

from app.core.security import create_access_token
from app.main import app
from app.models.user import User, UserRole
from app.scripts.create_admin import create_admin_user


@pytest.fixture
def client(db_session):
    with TestClient(app) as c:
        yield c


def _auth_header(client: TestClient, db_session, email: str, role: UserRole) -> dict[str, str]:
    if role == UserRole.ADMIN:
        user = create_admin_user(db_session, email=email, password="password123")
    else:
        resp = client.post(
            "/auth/register",
            json={"email": email, "password": "password123", "role": role.value},
        )
        assert resp.status_code == 201
        user = db_session.get(User, resp.json()["id"])

    token = create_access_token(subject=str(user.id), role=user.role.value)
    return {"Authorization": f"Bearer {token}"}


def test_list_and_get_categories_public(client, db_session):
    admin_headers = _auth_header(client, db_session, "admin@mail.com", UserRole.ADMIN)

    # Lista vacía inicialmente
    assert client.get("/categories").status_code == 200
    assert client.get("/categories").json() == []

    created = client.post(
        "/categories",
        json={"name": "Electrónica & Audio", "description": "Gadgets y sonido"},
        headers=admin_headers,
    )
    assert created.status_code == 201
    cat = created.json()
    assert cat["slug"] == "electronica-audio"

    # Endpoints públicos sin header Authorization
    list_resp = client.get("/categories")
    assert list_resp.status_code == 200
    assert len(list_resp.json()) == 1

    detail_resp = client.get(f"/categories/{cat['id']}")
    assert detail_resp.status_code == 200
    assert detail_resp.json()["name"] == "Electrónica & Audio"


def test_get_nonexistent_category_returns_404(client):
    resp = client.get(f"/categories/{uuid.uuid4()}")
    assert resp.status_code == 404


def test_write_categories_requires_admin(client, db_session):
    buyer_headers = _auth_header(client, db_session, "buyer@mail.com", UserRole.BUYER)
    seller_headers = _auth_header(client, db_session, "seller@mail.com", UserRole.SELLER)
    admin_headers = _auth_header(client, db_session, "admin2@mail.com", UserRole.ADMIN)

    cat_id = client.post(
        "/categories",
        json={"name": "Ropa"},
        headers=admin_headers,
    ).json()["id"]

    assert client.post("/categories", json={"name": "Hogar"}).status_code == 401
    assert client.put(f"/categories/{cat_id}", json={"name": "Hogar"}).status_code == 401
    assert client.delete(f"/categories/{cat_id}").status_code == 401

    for headers in (buyer_headers, seller_headers):
        assert client.post("/categories", json={"name": "Hogar"}, headers=headers).status_code == 403
        assert (
            client.put(f"/categories/{cat_id}", json={"name": "Hogar"}, headers=headers).status_code
            == 403
        )
        assert client.delete(f"/categories/{cat_id}", headers=headers).status_code == 403


def test_create_duplicate_category_returns_409(client, db_session):
    admin_headers = _auth_header(client, db_session, "admin3@mail.com", UserRole.ADMIN)

    assert (
        client.post("/categories", json={"name": "Tecnología"}, headers=admin_headers).status_code
        == 201
    )
    # Duplicado por mayúsculas o acento (mismo slug) -> 409
    assert (
        client.post("/categories", json={"name": "tecnología"}, headers=admin_headers).status_code
        == 409
    )
    assert (
        client.post("/categories", json={"name": "Tecnologia"}, headers=admin_headers).status_code
        == 409
    )


def test_update_category_success_conflict_and_404(client, db_session):
    admin_headers = _auth_header(client, db_session, "admin4@mail.com", UserRole.ADMIN)

    cat1 = client.post("/categories", json={"name": "Calzado"}, headers=admin_headers).json()
    client.post("/categories", json={"name": "Accesorios"}, headers=admin_headers)

    same_name = client.put(
        f"/categories/{cat1['id']}",
        json={"name": "Calzado", "description": "Zapatillas y botas"},
        headers=admin_headers,
    )
    assert same_name.status_code == 200
    assert same_name.json()["description"] == "Zapatillas y botas"

    renamed = client.put(
        f"/categories/{cat1['id']}",
        json={"name": "Calzado Deportivo"},
        headers=admin_headers,
    )
    assert renamed.status_code == 200
    assert renamed.json()["slug"] == "calzado-deportivo"

    conflict = client.put(
        f"/categories/{cat1['id']}",
        json={"name": "Accesorios"},
        headers=admin_headers,
    )
    assert conflict.status_code == 409

    not_found = client.put(
        f"/categories/{uuid.uuid4()}",
        json={"name": "Inexistente"},
        headers=admin_headers,
    )
    assert not_found.status_code == 404


def test_delete_category_success_and_404(client, db_session):
    admin_headers = _auth_header(client, db_session, "admin5@mail.com", UserRole.ADMIN)

    cat = client.post("/categories", json={"name": "Temporal"}, headers=admin_headers).json()

    del_resp = client.delete(f"/categories/{cat['id']}", headers=admin_headers)
    assert del_resp.status_code == 204
    assert client.get(f"/categories/{cat['id']}").status_code == 404

    # Volver a borrar o borrar ID inexistente -> 404
    assert client.delete(f"/categories/{cat['id']}", headers=admin_headers).status_code == 404