from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.config import get_settings
from app.deps import Db
from app.routers import auth, commandes, decodeurs, entrepots, exports, objectifs, points_de_vente, rapports, tableau, utilisateurs

app = FastAPI(title="EDERG Stock", version="0.1.0", docs_url="/api/docs", openapi_url="/api/openapi.json")

_origines = [o.strip() for o in get_settings().cors_origins.split(",") if o.strip()]
if _origines:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=_origines,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )


@app.exception_handler(RequestValidationError)
async def donnees_invalides(_: Request, exc: RequestValidationError) -> JSONResponse:
    """Même forme que les erreurs métier, avec le premier message lisible."""
    erreurs = exc.errors()
    premier = erreurs[0]["msg"].removeprefix("Value error, ") if erreurs else "Données invalides."
    champs = [".".join(str(p) for p in e["loc"][1:]) for e in erreurs]
    return JSONResponse(
        status_code=422,
        content={"detail": {"code": "DONNEES_INVALIDES", "message": premier, "champs": champs}},
    )


@app.get("/api/sante", tags=["système"])
def sante(db: Db) -> dict:
    db.execute(text("SELECT 1"))
    return {"etat": "ok"}


app.include_router(auth.router)
app.include_router(utilisateurs.router)
app.include_router(entrepots.router)
app.include_router(points_de_vente.router)
app.include_router(decodeurs.router)
app.include_router(rapports.router)
app.include_router(commandes.router)
app.include_router(objectifs.router)
app.include_router(tableau.router)
app.include_router(exports.router)
