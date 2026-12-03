import argparse
import getpass
import sys

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.core.security import hash_password
from app.models.user import User, UserRole


def create_admin_user(db: Session, email: str, password: str) -> User:
    normalized_email = email.lower().strip()
    if not normalized_email or "@" not in normalized_email:
        raise ValueError("El email ingresado no es válido.")
    
    if len(password) < 8:
        raise ValueError("La contraseña debe tener al menos 8 caracteres")
    
    existing_user = db.execute(
        select(User).where(User.email == normalized_email)
    ).scalar_one_or_none()
    
    if existing_user is not None:
        raise ValueError(f"Ya existe un usuario con el mail {normalized_email}.")
    
    admin = User(
        email=normalized_email,
        hashed_password=hash_password(password),
        role=UserRole.ADMIN,
    )
    db.add(admin)
    db.commit()
    db.refresh(admin)
    return admin

def main() -> None:
    parser = argparse.ArgumentParser(description="Crear un usuario administrador.")
    parser.add_argument("--email", help="Email del administrador")
    parser.add_argument("--password", help="Contraseña del administrador")
    args = parser.parse_args()
    
    email = args.email or input("Email del admin: ")
    password = args.password or getpass.getpass("Contraseña del admin: ")
    
    db = SessionLocal()
    try:
        admin = create_admin_user(db, email=email, password=password)
        print(f"Administrador creado con éxito: {admin.email} (id={admin.id})")
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        sys.exit(1)
    finally:
        db.close()
        
if __name__ == "__main__":
    main()