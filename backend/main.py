"""Aplicação principal FastAPI do Ranking dos Docentes da UFRN."""

from __future__ import annotations

import json
import os
import sqlite3
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from backend.db import PROJECT_ROOT, get_db_path, open_readonly_connection
from backend.routers import componentes, docentes, metodologia, unidades
from backend.schemas import HealthResponse

FRONTEND_DIST_DIR = PROJECT_ROOT / "frontend" / "dist"

app = FastAPI(
    title="Ranking dos Docentes da UFRN — API",
    description=(
        "API analítica somente leitura para consulta do Ranking Multidimensional dos Docentes "
        "da UFRN (Avaliação Discente, Ensino, Pesquisa, Extensão e Presença Aberta & Gestão)."
    ),
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["GET", "OPTIONS"],
    allow_headers=["*"],
)


@app.get("/api/v1/health", response_model=HealthResponse, tags=["sistema"])
def health_check() -> HealthResponse:
    """Verifica a saúde da API e a disponibilidade do banco SQLite curado."""
    db_path = get_db_path()
    if not db_path.exists():
        return HealthResponse(status="degraded", db_connected=False, versao_ativa=None, total_docentes=0)
    try:
        conn = open_readonly_connection(db_path)
    except HTTPException:
        return HealthResponse(status="degraded", db_connected=False, versao_ativa=None, total_docentes=0)

    try:
        v_row = conn.execute(
            "SELECT versao_id FROM metodologia_versao WHERE ativa = 1 ORDER BY data_execucao_etl DESC LIMIT 1"
        ).fetchone()
        cnt_row = conn.execute("SELECT COUNT(*) AS cnt FROM dim_docente").fetchone()
        return HealthResponse(
            status="ok",
            db_connected=True,
            versao_ativa=str(v_row["versao_id"]) if v_row else None,
            total_docentes=int(cnt_row["cnt"]) if cnt_row else 0,
        )
    except sqlite3.Error:
        return HealthResponse(status="degraded", db_connected=False, versao_ativa=None, total_docentes=0)
    finally:
        conn.close()


@app.get("/api/v1/etl-progress", tags=["sistema"])
def etl_progress() -> dict[str, Any]:
    """Retorna o progresso atual do enriquecimento e pipeline ETL no servidor."""
    data_dir = Path(os.environ.get("RANKING_DATA_DIR", PROJECT_ROOT / "data"))
    pid_file = data_dir / "etl.pid"
    log_file = data_dir / "etl_full.log"
    cache_dir = data_dir / "bronze" / "cache"
    manifest_path = data_dir / "bronze" / "manifest_enrichment.json"

    running = False
    pid: int | None = None
    if pid_file.exists():
        try:
            pid = int(pid_file.read_text(encoding="utf-8").strip())
            os.kill(pid, 0)
            running = True
        except Exception:
            running = False

    cache_counts: dict[str, int] = {}
    for sub in ("sigaa", "lattes", "openalex", "orcid"):
        sub_dir = cache_dir / sub
        cache_counts[sub] = sum(1 for p in sub_dir.glob("*.json")) if sub_dir.is_dir() else 0

    manifest_summary: dict[str, Any] | None = None
    if manifest_path.is_file():
        try:
            m = json.loads(manifest_path.read_text(encoding="utf-8"))
            manifest_summary = {
                "generated_at": m.get("generated_at"),
                "enrich_scope": m.get("enrich_scope"),
                "total_target_docentes": m.get("total_target_docentes"),
                "counts": m.get("counts"),
                "coverage_pct": m.get("coverage_pct"),
            }
        except Exception:
            manifest_summary = None

    db_counts: dict[str, Any] = {}
    db_path = get_db_path()
    if db_path.exists():
        try:
            conn = open_readonly_connection(db_path)
            try:
                row = conn.execute(
                    """
                    SELECT
                        COUNT(*) AS total_docentes,
                        SUM(CASE WHEN has_lattes = 1 THEN 1 ELSE 0 END) AS com_lattes,
                        SUM(CASE WHEN has_openalex = 1 THEN 1 ELSE 0 END) AS com_openalex,
                        SUM(CASE WHEN orcid IS NOT NULL AND orcid != '' THEN 1 ELSE 0 END) AS com_orcid
                    FROM dim_docente
                    """
                ).fetchone()
                mv_row = conn.execute(
                    "SELECT fontes_manifesto_json FROM metodologia_versao WHERE ativa = 1 LIMIT 1"
                ).fetchone()
                enrichment_scope = None
                if mv_row and mv_row["fontes_manifesto_json"]:
                    enrichment_scope = json.loads(mv_row["fontes_manifesto_json"]).get("enrichment_scope")
                db_counts = {
                    "total_docentes": int(row["total_docentes"] or 0),
                    "com_lattes": int(row["com_lattes"] or 0),
                    "com_openalex": int(row["com_openalex"] or 0),
                    "com_orcid": int(row["com_orcid"] or 0),
                    "enrichment_scope": enrichment_scope,
                }
            finally:
                conn.close()
        except Exception:
            db_counts = {}

    log_tail: list[str] = []
    if log_file.is_file():
        try:
            lines = log_file.read_text(encoding="utf-8", errors="replace").splitlines()
            log_tail = lines[-15:]
        except Exception:
            log_tail = []

    return {
        "running": running,
        "pid": pid,
        "cache_counts": cache_counts,
        "manifest_enrichment": manifest_summary,
        "db_coverage": db_counts,
        "log_tail": log_tail,
    }


app.include_router(docentes.router, prefix="/api/v1")
app.include_router(unidades.router, prefix="/api/v1")
app.include_router(componentes.router, prefix="/api/v1")
app.include_router(metodologia.router, prefix="/api/v1")


def _configure_spa_fallback(application: FastAPI, dist_dir: Path) -> None:
    """Serve `frontend/dist` quando disponível para execução unificada em um único uvicorn."""
    index_file = dist_dir / "index.html"
    if not index_file.is_file():
        return

    assets_dir = dist_dir / "assets"
    if assets_dir.is_dir():
        application.mount("/assets", StaticFiles(directory=str(assets_dir)), name="frontend-assets")

    resolved_dist = dist_dir.resolve()

    @application.get("/{full_path:path}", include_in_schema=False)
    def serve_spa(full_path: str) -> FileResponse:
        if full_path == "api" or full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="Endpoint da API não encontrado.")
        if full_path:
            candidate = (resolved_dist / full_path).resolve()
            if candidate.is_relative_to(resolved_dist) and candidate.is_file():
                return FileResponse(candidate)
        return FileResponse(index_file)


_configure_spa_fallback(app, FRONTEND_DIST_DIR)
