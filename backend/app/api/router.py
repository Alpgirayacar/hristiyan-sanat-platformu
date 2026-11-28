"""Collects every /api/v1 router. A new module adds its router here and its rows to permissions."""

from fastapi import APIRouter, Depends

from app.api.deps import authorize
from app.api.routes import applications, articles, auth, files, site, social, taxonomy, works

API_PREFIX = "/api"
API_V1_PREFIX = f"{API_PREFIX}/v1"

# Every endpoint goes through the guard, even one that forgets to ask for the caller.
router = APIRouter(prefix=API_V1_PREFIX, dependencies=[Depends(authorize)])
router.include_router(site.router)
router.include_router(auth.router)
router.include_router(files.router)
router.include_router(taxonomy.router)
router.include_router(articles.router)
router.include_router(works.router)
router.include_router(social.router)
router.include_router(applications.router)
