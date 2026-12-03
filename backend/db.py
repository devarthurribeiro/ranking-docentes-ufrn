"""Camada de acesso somente leitura ao banco SQLite curado (Gold)."""

from __future__ import annotations

import os
import re
import sqlite3
from collections.abc import Generator
from pathlib import Path
from urllib.parse import quote

from fastapi import HTTPException

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DB_PATH = PROJECT_ROOT / "data" / "gold" / "ranking_docentes_ufrn.db"

_FTS_TOKEN_RE = re.compile(r"[0-9A-Za-zÀ-ÿ]+", re.UNICODE)


def get_db_path() -> Path:
    """Retorna o caminho configurado para o banco SQLite."""
    env_path = os.environ.get("RANKING_DB_PATH")
    if env_path:
        return Path(env_path)
    return DEFAULT_DB_PATH


def open_readonly_connection(db_path: Path | None = None) -> sqlite3.Connection:
    """Abre conexão SQLite em modo somente leitura (`mode=ro`)."""
    path = (db_path or get_db_path()).resolve()
    if not path.exists():
        raise HTTPException(
            status_code=503,
            detail=f"Banco de dados não encontrado em {path}. Execute o pipeline ETL primeiro.",
        )
    uri = f"file:{quote(str(path))}?mode=ro"
    conn = sqlite3.connect(uri, uri=True, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA query_only = ON;")
    return conn


def get_db() -> Generator[sqlite3.Connection, None, None]:
    """Dependência FastAPI que fornece conexão SQLite read-only por requisição."""
    conn = open_readonly_connection()
    try:
        yield conn
    finally:
        conn.close()


def sanitize_fts_query(raw_query: str | None) -> str | None:
    """Sanitiza texto livre para consulta segura em índices SQLite FTS5.

    Extrai tokens alfanuméricos/acentuados, envolve cada token em aspas duplas
    e aplica correspondência por prefixo (`*`) para evitar erros de sintaxe
    com operadores FTS5 (`-`, `*`, `:`, `AND`, `OR`, `NOT`, parênteses).
    """
    if not raw_query:
        return None
    tokens = _FTS_TOKEN_RE.findall(raw_query.strip())
    if not tokens:
        return None
    # Limita quantidade de tokens para evitar queries patológicas
    safe_tokens = [f'"{tok}"*' for tok in tokens[:12]]
    return " ".join(safe_tokens)
