from fastapi import FastAPI

from app.routes import auth

app = FastAPI(title="Markethub API")

app.include_router(auth.router)

@app.get("/health", tags=["Health"])
def health_check() -> dict[str, str]:
    return {"status": "healthy"}