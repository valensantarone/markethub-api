import re
import unicodedata
import uuid

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.exceptions import BusinessRuleViolation, Conflict, NotFound
from app.models.category import Category
from app.models.product import Product
from app.schemas.category import CategoryCreate, CategoryUpdate


class CategoryAlreadyExistsError(Conflict):
    pass

class CategoryNotFoundError(NotFound):
    pass

class InvalidCategoryNameError(BusinessRuleViolation):
    pass

class CategoryHasProductsError(Conflict):
    pass

def generate_slug(name: str) -> str:
    normalized = unicodedata.normalize("NFKD", name)
    ascii_text = normalized.encode("ascii", "ignore").decode("ascii").lower()
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_text).strip("-")
    
    if not slug:
        raise InvalidCategoryNameError("El nombre de la categoría no genera un slug válido.")
    
    return slug

def list_categories(db: Session) -> list[Category]:
    stmt = select(Category).order_by(Category.name.asc())
    return list(db.execute(stmt).scalars().all())

def get_category_by_id(db: Session, category_id: uuid.UUID) -> Category:
    category = db.get(Category, category_id)
    
    if category is None:
        raise CategoryNotFoundError("Categoría no encontrada.")
    
    return category

def create_category(db: Session, data:CategoryCreate) -> Category:
    clean_name = data.name.strip()
    slug = generate_slug(clean_name)
    
    existing = db.execute(
        select(Category).where(
            or_(
                func.lower(Category.name) == clean_name.lower(),
                Category.slug == slug,
            )
        )
    ).scalar_one_or_none()
    
    if existing is not None:
        raise CategoryAlreadyExistsError("Ya existe una categoría con ese nombre.")
    
    category = Category(
        name=clean_name,
        slug=slug,
        description=data.description,
    )
    db.add(category)
    db.commit()
    db.refresh(category)
    
    return category

def update_category(db: Session, category_id: uuid.UUID, data: CategoryUpdate) -> Category:
    category = get_category_by_id(db, category_id)
    clean_name = data.name.strip()
    slug = generate_slug(clean_name)
    
    duplicate = db.execute(
        select(Category).where(
            Category.id != category_id,
            or_(
                func.lower(Category.name) == clean_name.lower(),
                Category.slug == slug,
            ),
        )
    ).scalar_one_or_none()
    
    if duplicate is not None:
        raise CategoryAlreadyExistsError("Ya existe otra categoría con ese nombre.")
    
    category.name = clean_name
    category.slug = slug
    category.description = data.description
    db.commit()
    db.refresh(category)
    
    return category

def delete_category(db: Session, category_id: uuid.UUID) -> None:
    category = get_category_by_id(db, category_id)

    has_products = db.execute(
        select(Product.id).where(Product.category_id == category_id).limit(1)
    ).first()
    if has_products is not None:
        raise CategoryHasProductsError(
            "No se puede eliminar una categoría que tiene productos asociados."
        )
    
    db.delete(category)
    db.commit()