import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import require_role
from app.models.user import User, UserRole
from app.schemas.product import ProductCreate, ProductResponse, ProductUpdate
from app.services.category_services import CategoryNotFoundError
from app.services.product_service import (
    ProductNotFoundError,
    ProductPermissionError,
    create_product,
    delete_product,
    get_active_product,
    update_product,
)

router = APIRouter(prefix="/products", tags=["Products"])

DbSession = Annotated[Session, Depends(get_db)]
SellerUser = Annotated[User, Depends(require_role(UserRole.SELLER))]
SellerOrAdminUser = Annotated[User, Depends(require_role(UserRole.SELLER, UserRole.ADMIN))]

@router.get("/{product_id}", response_model=ProductResponse)
def get_product_endpoint(product_id: uuid.UUID, db: DbSession) -> ProductResponse:
    try:
        return get_active_product(db, product_id)
    except ProductNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc

@router.post("", response_model=ProductResponse, status_code=status.HTTP_201_CREATED)
def create_product_endpoint(
    data: ProductCreate,
    db: DbSession,
    seller: SellerUser,
) -> ProductResponse:
    try:
        return create_product(db, data, seller)
    except CategoryNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc

@router.patch("/{product_id}", response_model=ProductResponse)
def update_product_endpoint(
    product_id: uuid.UUID,
    data: ProductUpdate,
    db: DbSession,
    current_user: SellerOrAdminUser,
) -> ProductResponse:
    try:
        return update_product(db, product_id, data, current_user)
    except ProductNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    except CategoryNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    except ProductPermissionError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(exc),
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc
        
@router.delete("/{product_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_product_endpoint(
    product_id: uuid.UUID,
    db: DbSession,
    current_user: SellerOrAdminUser,
) -> None:
    try:
        delete_product(db, product_id, current_user)
    except ProductNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    except ProductPermissionError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(exc),
        ) from exc