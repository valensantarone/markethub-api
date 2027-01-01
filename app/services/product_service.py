import math
import uuid
from typing import Literal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.exceptions import BusinessRuleViolation, Forbidden, NotFound
from app.models.category import Category
from app.models.product import Product
from app.models.user import User, UserRole
from app.schemas.product import ProductCreate, ProductUpdate
from app.services.category_services import CategoryNotFoundError

SortOption = Literal["price", "-price", "created_at", "-created_at"]

SORT_MAPPING = {
    "price": Product.price_cents.asc(),
    "-price": Product.price_cents.desc(),
    "created_at": Product.created_at.asc(),
    "-created_at": Product.created_at.desc(),
}

class ProductNotFoundError(NotFound):
    pass

class ProductPermissionError(Forbidden):
    pass

def _ensure_category_exists(db: Session, category_id: uuid.UUID) -> None:
    if db.get(Category, category_id) is None:
        raise CategoryNotFoundError("La categoría especificada no existe.")
    
def _ensure_owner_or_admin(product: Product, user: User) -> None:
    if user.role != UserRole.ADMIN and product.seller_id != user.id:
        raise ProductPermissionError("No tenés permisos para modificar este producto.")
    
def create_product(db: Session, data: ProductCreate, seller: User) -> Product:
    _ensure_category_exists(db, data.category_id)
    
    product = Product(
        seller_id=seller.id,
        category_id=data.category_id,
        name=data.name.strip(),
        description=data.description,
        price_cents=data.price_cents,
        stock=data.stock,
    )
    db.add(product)
    db.commit()
    db.refresh(product)
    return product

def get_active_product(db: Session, product_id: uuid.UUID) -> Product:
    product = db.execute(
        select(Product).where(Product.id == product_id, Product.is_active.is_(True))
    ).scalar_one_or_none()
    
    if product is None:
        raise ProductNotFoundError("Producto no encontrado.")
    return product

def update_product(
    db: Session,
    product_id: uuid.UUID,
    data: ProductUpdate,
    current_user: User,
) -> Product:
    product = db.get(Product, product_id)
    if product is None or not product.is_active:
        raise ProductNotFoundError("Producto no encontrado.")
    
    _ensure_owner_or_admin(product, current_user)
    
    updates = data.model_dump(exclude_unset=True)
    if "category_id" in updates:
        if updates["category_id"] is None:
            raise CategoryNotFoundError("La categoría no puede ser nula.")
        _ensure_category_exists(db, updates["category_id"])
        
    if "name" in updates:
        if updates["name"] is None:
            raise BusinessRuleViolation("El nombre no puede ser nulo.")
        updates["name"] = updates["name"].strip()
        
    for field, value in updates.items():
        setattr(product, field, value)
        
    db.commit()
    db.refresh(product)
    return product

def delete_product(db: Session, product_id: uuid.UUID, current_user: User) -> None:
    product = db.get(Product, product_id)
    if product is None or not product.is_active:
        raise ProductNotFoundError("Producto no encontrado.")
    
    _ensure_owner_or_admin(product, current_user)
    
    product.is_active = False
    db.commit()
    
def list_products(
    db: Session,
    *,
    page: int = 1,
    page_size: int = 20,
    category_id: uuid.UUID | None = None,
    seller_id: uuid.UUID | None = None,
    min_price: int | None = None,
    max_price: int | None = None,
    q: str | None = None,
    sort: SortOption = "-created_at",
) -> dict:
    conditions = [Product.is_active.is_(True)]
    
    if category_id is not None:
        conditions.append(Product.category_id == category_id)
    if seller_id is not None:
        conditions.append(Product.seller_id == seller_id)
    if min_price is not None:
        conditions.append(Product.price_cents >= min_price)
    if max_price is not None:
        conditions.append(Product.price_cents <= max_price)
    if q is not None and q.strip():
        conditions.append(Product.name.ilike(f"%{q.strip()}%"))
        
    count_stmt = select(func.count()).select_from(Product).where(*conditions)
    total = db.execute(count_stmt).scalar_one()
    
    offset = (page - 1) * page_size
    order_clause = SORT_MAPPING[sort]
    items_stmt = (
        select(Product)
        .where(*conditions)
        .order_by(order_clause, Product.id.asc())
        .offset(offset)
        .limit(page_size)
    )
    items = list(db.execute(items_stmt).scalars().all())
    
    pages = math.ceil(total / page_size) if total > 0 else 0
    
    return {
        "items": items,
        "total": total,
        "page": page,
        "page_size": page_size,
        "pages": pages,
    }