import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event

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


def _seed_catalog(client: TestClient, db_session):
    _, admin_headers = _auth_header(client, db_session, "admin@mail.com", UserRole.ADMIN)
    s1_id, s1_headers = _auth_header(client, db_session, "seller1@mail.com", UserRole.SELLER)
    s2_id, s2_headers = _auth_header(client, db_session, "seller2@mail.com", UserRole.SELLER)

    cat1_id = client.post("/categories", json={"name": "Ropa"}, headers=admin_headers).json()["id"]
    cat2_id = client.post("/categories", json={"name": "Audio"}, headers=admin_headers).json()["id"]

    products_data = [
        (s1_headers, cat1_id, "Remera Básica", 1500, True),
        (s1_headers, cat1_id, "Remera Oversize", 2500, True),
        (s2_headers, cat1_id, "Campera Denim", 8000, True),
        (s2_headers, cat2_id, "Auriculares Pro", 12000, True),
        (s1_headers, cat2_id, "Parlante Mini", 5000, False),  # Inactivo (no debe listarse)
    ]

    for headers, cat_id, name, price, active in products_data:
        resp = client.post(
            "/products",
            json={"category_id": cat_id, "name": name, "price_cents": price, "stock": 10},
            headers=headers,
        )
        assert resp.status_code == 201
        if not active:
            prod = db_session.get(Product, resp.json()["id"])
            prod.is_active = False
            db_session.commit()

    return {"cat1_id": cat1_id, "cat2_id": cat2_id, "s1_id": s1_id, "s2_id": s2_id}


def test_list_products_pagination_and_only_active(client, db_session):
    _seed_catalog(client, db_session)

    resp_p1 = client.get("/products?page=1&page_size=2")
    assert resp_p1.status_code == 200
    body_p1 = resp_p1.json()
    assert body_p1["total"] == 4  # El inactivo queda excluido
    assert body_p1["page"] == 1
    assert body_p1["page_size"] == 2
    assert body_p1["pages"] == 2
    assert len(body_p1["items"]) == 2

    resp_p2 = client.get("/products?page=2&page_size=2")
    body_p2 = resp_p2.json()
    assert len(body_p2["items"]) == 2
    ids_p1 = {item["id"] for item in body_p1["items"]}
    ids_p2 = {item["id"] for item in body_p2["items"]}
    assert ids_p1.isdisjoint(ids_p2)


def test_list_products_filters(client, db_session):
    meta = _seed_catalog(client, db_session)

    # Filtro por categoría
    by_cat = client.get(f"/products?category_id={meta['cat2_id']}").json()
    assert by_cat["total"] == 1
    assert by_cat["items"][0]["name"] == "Auriculares Pro"

    # Filtro por vendedor
    by_seller = client.get(f"/products?seller_id={meta['s1_id']}").json()
    assert by_seller["total"] == 2

    # Filtro por rango de precio
    by_price = client.get("/products?min_price=2000&max_price=9000").json()
    names = {item["name"] for item in by_price["items"]}
    assert names == {"Remera Oversize", "Campera Denim"}

    # Búsqueda por nombre case-insensitive (q)
    by_q = client.get("/products?q=remera").json()
    assert by_q["total"] == 2


def test_list_products_sorting(client, db_session):
    _seed_catalog(client, db_session)

    asc = client.get("/products?sort=price").json()["items"]
    prices_asc = [item["price_cents"] for item in asc]
    assert prices_asc == sorted(prices_asc)

    desc = client.get("/products?sort=-price").json()["items"]
    prices_desc = [item["price_cents"] for item in desc]
    assert prices_desc == sorted(prices_desc, reverse=True)

    # Orden por created_at y -created_at
    assert client.get("/products?sort=created_at").status_code == 200
    assert client.get("/products?sort=-created_at").status_code == 200


def test_list_products_invalid_params_return_422(client):
    assert client.get("/products?page=0").status_code == 422
    assert client.get("/products?page_size=0").status_code == 422
    assert client.get("/products?page_size=101").status_code == 422
    assert client.get("/products?min_price=-10").status_code == 422
    assert client.get("/products?min_price=5000&max_price=1000").status_code == 422
    assert client.get("/products?sort=invalid_field").status_code == 422
    assert client.get(f"/products?category_id={uuid.uuid4()}").status_code == 200


def test_list_products_fixed_query_count_no_n_plus_1(client, db_session, engine):
    _, admin_headers = _auth_header(client, db_session, "admin_q@mail.com", UserRole.ADMIN)
    _, seller_headers = _auth_header(client, db_session, "seller_q@mail.com", UserRole.SELLER)
    cat_id = client.post("/categories", json={"name": "Varios"}, headers=admin_headers).json()["id"]

    # Insertamos 15 productos para comparar contra pocos productos
    for i in range(15):
        resp = client.post(
            "/products",
            json={"category_id": cat_id, "name": f"Producto {i}", "price_cents": 1000 + i, "stock": 5},
            headers=seller_headers,
        )
        assert resp.status_code == 201

    queries_small: list[str] = []
    queries_large: list[str] = []
    active_log: list[str] | None = None

    def count_queries(conn, cursor, statement, parameters, context, executemany):
        if active_log is not None:
            active_log.append(statement)

    event.listen(engine, "before_cursor_execute", count_queries)
    try:
        active_log = queries_small
        assert client.get("/products?page=1&page_size=2").status_code == 200

        active_log = queries_large
        assert client.get("/products?page=1&page_size=15").status_code == 200
    finally:
        event.remove(engine, "before_cursor_execute", count_queries)

    # Cantidad fija de consultas (COUNT + SELECT = 2), independiente de N
    assert len(queries_small) == 2
    assert len(queries_large) == 2