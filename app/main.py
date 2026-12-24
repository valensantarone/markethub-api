from fastapi import FastAPI

from app.routes import auth, categories, users

app = FastAPI(title="Markethub API")

app.include_router(auth.router)
app.include_router(users.router)
app.include_router(categories.router)

@app.get("/health", tags=["Health"])
def health_check() -> dict[str, str]:
    return {"status": "healthy"}