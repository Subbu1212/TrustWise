from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.routes import router as v1_router
from app.core.config import settings
from app.core.database import init_db
from app.core.seed import seed_default_trust_and_admin


@asynccontextmanager
async def lifespan(_: FastAPI):
    await init_db()
    await seed_default_trust_and_admin()
    yield


app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description="Zero-Cloud Trust Management ERP & Local Wi-Fi P2P Document Mesh",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(v1_router)

