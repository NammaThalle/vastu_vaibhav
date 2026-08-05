from fastapi import APIRouter, Depends

from app.api.deps import get_current_user
from app.api.api_v1.endpoints import (
    backups, catalog, clients, config, devtas, documents, home, login, properties, reports, stock, users,
)

signed_in = [Depends(get_current_user)]

api_router = APIRouter()
api_router.include_router(login.router, tags=["auth"])
api_router.include_router(config.router, prefix="/config", tags=["config"])
api_router.include_router(backups.router, prefix="/backups", tags=["backups"], dependencies=signed_in)
api_router.include_router(reports.router, prefix="/reports", tags=["reports"], dependencies=signed_in)
api_router.include_router(home.router, prefix="/home", tags=["home"], dependencies=signed_in)
api_router.include_router(clients.router, prefix="/clients", tags=["clients"], dependencies=signed_in)
api_router.include_router(properties.router, tags=["properties"], dependencies=signed_in)
api_router.include_router(documents.router, tags=["documents"], dependencies=signed_in)
api_router.include_router(stock.router, tags=["stock"], dependencies=signed_in)
api_router.include_router(catalog.router, prefix="/catalog", tags=["catalog"], dependencies=signed_in)
api_router.include_router(devtas.router, prefix="/devtas", tags=["devtas"], dependencies=signed_in)
api_router.include_router(users.router, prefix="/users", tags=["users"], dependencies=signed_in)
