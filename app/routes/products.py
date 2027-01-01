import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import require_role
from app.core.exceptions import BusinessRuleViolation
from app.models.user import User, UserRole
from app.schemas.product import (
    PaginatedProductsResponse,
    ProductCreate,
    ProductResponse,
    ProductUpdate,
)
from app.services.product_service import (
    SortOption,
    create_product,
    delete_product,
    get_active_product,
    list_products,
    update_product,
)

router = APIRouter(prefix="/products", tags=["Products"])

DbSession = Annotated[Session, Depends(get_db)]
SellerUser = Annotated[User, Depends(require_role(UserRole.SELLER))]
SellerOrAdminUser = Annotated[User, Depends(require_role(UserRole.SELLER, UserRole.ADMIN))]

@router.get("", response_model=PaginatedProductsResponse)
def list_products_endpoint(
    db: DbSession,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
    category_id: uuid.UUID | None = None,
    seller_id: uuid.UUID | None = None,
    min_price: Annotated[int | None, Query(ge=0)] = None,
    max_price: Annotated[int | None, Query(ge=0)] = None,
    q: Annotated[str | None, Query(min_length=1, max_length=100)] = None,
    sort: SortOption = "-created_at",
) -> PaginatedProductsResponse:
    if min_price is not None and max_price is not None and min_price > max_price:
        raise BusinessRuleViolation("El precio mínimo no puede ser mayor que el precio máximo.")
    
    return list_products(
        db,
        page=page,
        page_size=page_size,
        category_id=category_id,
        seller_id=seller_id,
        min_price=min_price,
        max_price=max_price,
        q=q,
        sort=sort,
    )

@router.get("/{product_id}", response_model=ProductResponse)
def get_product_endpoint(product_id: uuid.UUID, db: DbSession) -> ProductResponse:
    return get_active_product(db, product_id)

@router.post("", response_model=ProductResponse, status_code=status.HTTP_201_CREATED)
def create_product_endpoint(
    data: ProductCreate,
    db: DbSession,
    seller: SellerUser,
) -> ProductResponse:
    return create_product(db, data, seller)

@router.patch("/{product_id}", response_model=ProductResponse)
def update_product_endpoint(
    product_id: uuid.UUID,
    data: ProductUpdate,
    db: DbSession,
    current_user: SellerOrAdminUser,
) -> ProductResponse:
    return update_product(db, product_id, data, current_user)
        
@router.delete("/{product_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_product_endpoint(
    product_id: uuid.UUID,
    db: DbSession,
    current_user: SellerOrAdminUser,
) -> None:
    delete_product(db, product_id, current_user)