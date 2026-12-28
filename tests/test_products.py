import uuid

import pytest
from fastapi.testclient import TestClient

from app.core.security import create_access_token
from app.main import app
from app.models.product import Product
from app.models.user import User, UserRole
from app.scripts.create_admin import create_admin_user


@pytest.fixture
def client(db_session):
    with TestClient(app) as c:
        yield c


def _auth_header(client: TestClient, db_session, email: str, role: UserRole) -> tuple[str, dict]:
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
    return str(user.id), {"Authorization": f"Bearer {token}"}


def _create_category(client: TestClient, admin_headers: dict, name: str = "Electrónica") -> str:
    resp = client.post("/categories", json={"name": name}, headers=admin_headers)
    assert resp.status_code == 201
    return resp.json()["id"]


def test_create_product_permissions_and_seller_from_token(client, db_session):
    _, buyer_headers = _auth_header(client, db_session, "b@mail.com", UserRole.BUYER)
    seller_id, seller_headers = _auth_header(client, db_session, "s@mail.com", UserRole.SELLER)
    _, admin_headers = _auth_header(client, db_session, "a@mail.com", UserRole.ADMIN)

    cat_id = _create_category(client, admin_headers)
    payload = {
        "category_id": cat_id,
        "name": "Auriculares Bluetooth",
        "description": "Cancelación de ruido",
        "price_cents": 25000,
        "stock": 10,
        "seller_id": str(uuid.uuid4()),
    }

    assert client.post("/products", json=payload).status_code == 401
    assert client.post("/products", json=payload, headers=buyer_headers).status_code == 403
    assert client.post("/products", json=payload, headers=admin_headers).status_code == 403

    resp = client.post("/products", json=payload, headers=seller_headers)
    assert resp.status_code == 201
    data = resp.json()
    assert data["seller_id"] == seller_id
    assert data["price_cents"] == 25000
    assert data["is_active"] is True


def test_create_product_validations(client, db_session):
    _, seller_headers = _auth_header(client, db_session, "s2@mail.com", UserRole.SELLER)
    _, admin_headers = _auth_header(client, db_session, "a2@mail.com", UserRole.ADMIN)
    cat_id = _create_category(client, admin_headers, name="Ropa")

    assert (
        client.post(
            "/products",
            json={"category_id": cat_id, "name": "Remera", "price_cents": 0, "stock": 5},
            headers=seller_headers,
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/products",
            json={"category_id": cat_id, "name": "Remera", "price_cents": 1000, "stock": -1},
            headers=seller_headers,
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/products",
            json={
                "category_id": str(uuid.uuid4()),
                "name": "Remera",
                "price_cents": 1000,
                "stock": 5,
            },
            headers=seller_headers,
        ).status_code
        == 404
    )


def test_get_product_public_only_active(client, db_session):
    _, seller_headers = _auth_header(client, db_session, "s3@mail.com", UserRole.SELLER)
    _, admin_headers = _auth_header(client, db_session, "a3@mail.com", UserRole.ADMIN)
    cat_id = _create_category(client, admin_headers, name="Hogar")

    prod_id = client.post(
        "/products",
        json={"category_id": cat_id, "name": "Lámpara", "price_cents": 4500, "stock": 3},
        headers=seller_headers,
    ).json()["id"]

    assert client.get(f"/products/{prod_id}").status_code == 200
    assert client.get(f"/products/{uuid.uuid4()}").status_code == 404

    assert client.delete(f"/products/{prod_id}", headers=seller_headers).status_code == 204
    assert client.get(f"/products/{prod_id}").status_code == 404

    db_prod = db_session.get(Product, prod_id)
    assert db_prod is not None
    assert db_prod.is_active is False


def test_update_and_delete_product_ownership_and_admin(client, db_session):
    _, buyer_headers = _auth_header(client, db_session, "b4@mail.com", UserRole.BUYER)
    _, owner_headers = _auth_header(client, db_session, "owner@mail.com", UserRole.SELLER)
    _, other_seller_headers = _auth_header(client, db_session, "other@mail.com", UserRole.SELLER)
    _, admin_headers = _auth_header(client, db_session, "a4@mail.com", UserRole.ADMIN)

    cat_id = _create_category(client, admin_headers, name="Deportes")
    prod_id = client.post(
        "/products",
        json={"category_id": cat_id, "name": "Pelota", "price_cents": 3000, "stock": 5},
        headers=owner_headers,
    ).json()["id"]

    assert (
        client.patch(f"/products/{prod_id}", json={"stock": 20}, headers=buyer_headers).status_code
        == 403
    )
    assert (
        client.patch(
            f"/products/{prod_id}", json={"stock": 20}, headers=other_seller_headers
        ).status_code
        == 403
    )
    assert client.delete(f"/products/{prod_id}", headers=other_seller_headers).status_code == 403

    patch_resp = client.patch(
        f"/products/{prod_id}",
        json={"price_cents": 3500},
        headers=owner_headers,
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["price_cents"] == 3500
    assert patch_resp.json()["stock"] == 5

    assert (
        client.patch(
            f"/products/{prod_id}", json={"stock": 0}, headers=admin_headers
        ).status_code
        == 200
    )
    assert client.delete(f"/products/{prod_id}", headers=admin_headers).status_code == 204


def test_cannot_delete_category_with_products_returns_409(client, db_session):
    _, seller_headers = _auth_header(client, db_session, "s5@mail.com", UserRole.SELLER)
    _, admin_headers = _auth_header(client, db_session, "a5@mail.com", UserRole.ADMIN)
    cat_id = _create_category(client, admin_headers, name="Libros")

    client.post(
        "/products",
        json={"category_id": cat_id, "name": "Clean Code", "price_cents": 5000, "stock": 4},
        headers=seller_headers,
    )

    del_resp = client.delete(f"/categories/{cat_id}", headers=admin_headers)
    assert del_resp.status_code == 409