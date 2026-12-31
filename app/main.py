from fastapi import FastAPI

from app.core.error_handlers import register_exception_handlers
from app.core.logging import configure_logging
from app.core.middleware import request_id_middleware
from app.routes import auth, categories, products, users

configure_logging()

app = FastAPI(title="Markethub API")

app.middleware("http")(request_id_middleware)
register_exception_handlers(app)

app.include_router(auth.router)
app.include_router(categories.router)
app.include_router(products.router)
app.include_router(users.router)

@app.get("/health", tags=["Health"])
def health_check() -> dict[str, str]:
    return {"status": "healthy"}