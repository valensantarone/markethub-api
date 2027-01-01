import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import require_role
from app.models.user import User, UserRole
from app.schemas.category import CategoryCreate, CategoryResponse, CategoryUpdate
from app.services.category_services import (
    create_category,
    delete_category,
    get_category_by_id,
    list_categories,
    update_category,
)

router = APIRouter(prefix="/categories", tags=["Categories"])

DbSession = Annotated[Session, Depends(get_db)]
AdminUser = Annotated[User, Depends(require_role(UserRole.ADMIN))]

@router.get("", response_model=list[CategoryResponse])
def get_categories(db: DbSession) -> list[CategoryResponse]:
    return list_categories(db)

@router.get("/{category_id}", response_model=CategoryResponse)
def get_category(category_id: uuid.UUID, db: DbSession) -> CategoryResponse:
    return get_category_by_id(db, category_id)

@router.post("", response_model=CategoryResponse, status_code=status.HTTP_201_CREATED)
def create_category_endpoint(
    data: CategoryCreate,
    db: DbSession,
    _admin: AdminUser,
) -> CategoryResponse:
    return create_category(db, data)

@router.put("/{category_id}", response_model=CategoryResponse)
def update_category_endpoint(
    category_id: uuid.UUID,
    data: CategoryUpdate,
    db: DbSession,
    _admin: AdminUser,
) -> CategoryResponse:
    return update_category(db, category_id, data)
        
@router.delete("/{category_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_category_endpoint(
    category_id: uuid.UUID,
    db: DbSession,
    _admin: AdminUser,
) -> None:
    delete_category(db, category_id)