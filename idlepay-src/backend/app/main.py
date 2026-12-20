from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware
from app.config import settings
from app.api.auth import router as auth_router
from app.api.earnings import router as earnings_router
from app.api.partner import router as partner_router
from app.api.payouts import admin_router as admin_payouts_router, router as payouts_router
from app.api.sharing import router as sharing_router
from app.services.audit import configure_audit_logging

configure_audit_logging()
is_development = settings.ENVIRONMENT == "development"
app = FastAPI(
    title="Idlepay API",
    version="1.0.0",
    docs_url="/docs" if is_development else None,
    redoc_url="/redoc" if is_development else None,
    openapi_url="/openapi.json" if is_development else None,
)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.allowed_hosts)
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins,
                   allow_credentials=False, allow_methods=["GET", "POST", "PUT", "OPTIONS"],
                   allow_headers=["Authorization", "Content-Type", "Idempotency-Key"])
@app.middleware("http")
async def security_headers(request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Cache-Control"] = "no-store"
    if settings.ENVIRONMENT != "development":
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        response.headers["Content-Security-Policy"] = "default-src 'none'; frame-ancestors 'none'"
    return response

app.include_router(auth_router)
app.include_router(sharing_router)
app.include_router(earnings_router)
app.include_router(payouts_router)
app.include_router(admin_payouts_router)
app.include_router(partner_router)

@app.get("/health", include_in_schema=False)
def health():
    return {"status": "ok"}
