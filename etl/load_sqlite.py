"""Carga da camada Gold para o banco SQLite final + índices FTS5 + validação de integridade."""

from __future__ import annotations

import logging
import math
import sqlite3
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from etl.config import DB_PATH, GOLD_PARQUET_DIR, SCHEMA_PATH

logger = logging.getLogger(__name__)

# Ordem respeitando integridade referencial (FKs)
LOAD_ORDER: list[str] = [
    "dim_unidade",
    "dim_docente",
    "docente_id_bridge",
    "dim_componente",
    "metodologia_versao",
    "dim_selo",
    "fato_score_docente",
    "docente_selo",
    "fato_avaliacao_semestral",
    "fato_turma_docente",
    "fato_producao_anual",
    "fato_atividade_destaque",
    "agg_unidade_metricas",
]


def _to_sqlite_val(val: Any) -> Any:
    """Converte tipos pandas/numpy para nativos Python, mapeando NaN/NA para None."""
    if val is None or val is pd.NA:
        return None
    if isinstance(val, (float, np.floating)):
        if math.isnan(float(val)) or math.isinf(float(val)):
            return None
        return float(val)
    if isinstance(val, (int, np.integer)):
        return int(val)
    if isinstance(val, (bool, np.bool_)):
        return int(bool(val))
    try:
        if pd.isna(val):
            return None
    except (TypeError, ValueError):
        pass
    return str(val) if not isinstance(val, (str, bytes)) else val


def _insert_dataframe(conn: sqlite3.Connection, table_name: str, df: pd.DataFrame) -> int:
    """Insere um DataFrame na tabela SQLite usando apenas colunas presentes no schema."""
    if df.empty:
        return 0
    cursor = conn.execute(f"PRAGMA table_info({table_name})")
    schema_cols = [row[1] for row in cursor.fetchall()]
    cols = [c for c in schema_cols if c in df.columns]
    if not cols:
        raise ValueError(f"Nenhuma coluna compatível encontrada para {table_name}")

    placeholders = ", ".join(["?"] * len(cols))
    col_list = ", ".join(cols)
    sql = f"INSERT INTO {table_name} ({col_list}) VALUES ({placeholders})"

    # Usa itertuples para máxima performance
    rows = [
        tuple(_to_sqlite_val(v) for v in row)
        for row in df[cols].itertuples(index=False, name=None)
    ]
    conn.executemany(sql, rows)
    return len(rows)


def _populate_fts(conn: sqlite3.Connection) -> tuple[int, int]:
    """Popula índices FTS5 de docentes e componentes curriculares."""
    conn.execute("DELETE FROM fts_docente")
    conn.execute(
        """
        INSERT INTO fts_docente (siape, nome, nome_normalizado, lotacao, centro_nome, centro_sigla, formacao)
        SELECT
            d.siape,
            d.nome,
            d.nome_normalizado,
            COALESCE(u_lot.nome_unidade, d.lotacao, ''),
            COALESCE(u_cen.nome_unidade, ''),
            COALESCE(u_cen.sigla, ''),
            COALESCE(d.formacao, '')
        FROM dim_docente d
        LEFT JOIN dim_unidade u_lot ON u_lot.id_unidade = d.id_unidade_lotacao
        LEFT JOIN dim_unidade u_cen ON u_cen.id_unidade = d.id_centro
        """
    )
    n_fts_doc = int(conn.execute("SELECT COUNT(*) FROM fts_docente").fetchone()[0])

    conn.execute("DELETE FROM fts_componente")
    conn.execute(
        """
        INSERT INTO fts_componente (id_componente, codigo, nome, unidade_responsavel_nome)
        SELECT
            CAST(id_componente AS TEXT),
            COALESCE(codigo, ''),
            COALESCE(nome, ''),
            COALESCE(unidade_responsavel_nome, '')
        FROM dim_componente
        """
    )
    n_fts_comp = int(conn.execute("SELECT COUNT(*) FROM fts_componente").fetchone()[0])
    return n_fts_doc, n_fts_comp


def verify_sqlite_integrity(db_path: Path = DB_PATH) -> dict[str, Any]:
    """Verifica integridade referencial, faixas numéricas, zero NaN/Inf e FTS5."""
    conn = sqlite3.connect(str(db_path))
    try:
        conn.execute("PRAGMA foreign_keys = ON")
        fk_errors = conn.execute("PRAGMA foreign_key_check").fetchall()
        if fk_errors:
            raise RuntimeError(f"Violações de Foreign Key detectadas: {fk_errors[:5]}")

        integrity = conn.execute("PRAGMA integrity_check").fetchone()[0]
        if integrity != "ok":
            raise RuntimeError(f"SQLite integrity_check falhou: {integrity}")

        # Verifica limites e ausência de NaN/Inf nos scores
        bad_scores = conn.execute(
            """
            SELECT COUNT(*) FROM fato_score_docente
            WHERE score_final < 0 OR score_final > 100
               OR estrelas < 1 OR estrelas > 5
               OR score_ensino < 0 OR score_ensino > 100
               OR score_pesquisa < 0 OR score_pesquisa > 100
               OR score_extensao < 0 OR score_extensao > 100
               OR score_aberto < 0 OR score_aberto > 100
               OR (score_avaliacao IS NOT NULL AND (score_avaliacao < 0 OR score_avaliacao > 100))
            """
        ).fetchone()[0]
        if bad_scores > 0:
            raise RuntimeError(f"Scores fora de faixa detectados: {bad_scores}")

        counts = {}
        for tbl in LOAD_ORDER:
            counts[tbl] = int(conn.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0])

        views_ok = {}
        for vw in ("vw_ranking_atual", "vw_componente_docentes", "vw_metodologia_distribuicao"):
            views_ok[vw] = int(conn.execute(f"SELECT COUNT(*) FROM {vw}").fetchone()[0])

        fts_doc = int(conn.execute("SELECT COUNT(*) FROM fts_docente").fetchone()[0])
        fts_comp = int(conn.execute("SELECT COUNT(*) FROM fts_componente").fetchone()[0])

        return {
            "integrity": integrity,
            "fk_violations": 0,
            "table_counts": counts,
            "view_counts": views_ok,
            "fts_docente": fts_doc,
            "fts_componente": fts_comp,
        }
    finally:
        conn.close()


def load_gold_to_sqlite(
    gold_parquet_dir: Path = GOLD_PARQUET_DIR,
    db_path: Path = DB_PATH,
    schema_path: Path = SCHEMA_PATH,
) -> dict[str, Any]:
    """Cria o banco SQLite a partir do schema, carrega os Parquets Gold e valida."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_db = db_path.with_suffix(".db.tmp")
    if tmp_db.exists():
        tmp_db.unlink()

    schema_sql = schema_path.read_text(encoding="utf-8")
    conn = sqlite3.connect(str(tmp_db))
    try:
        conn.execute("PRAGMA journal_mode = WAL")
        conn.execute("PRAGMA synchronous = NORMAL")
        # Carrega schema; desliga FK temporariamente apenas para auto-referência em dim_unidade
        conn.executescript(schema_sql)
        conn.execute("PRAGMA foreign_keys = OFF")

        for tbl in LOAD_ORDER:
            pq_path = gold_parquet_dir / f"{tbl}.parquet"
            if not pq_path.exists():
                raise FileNotFoundError(f"Parquet Gold ausente: {pq_path}")
            df = pd.read_parquet(pq_path)
            inserted = _insert_dataframe(conn, tbl, df)
            logger.info("Carregada tabela %-26s: %7d linhas", tbl, inserted)

        n_fts_doc, n_fts_comp = _populate_fts(conn)
        logger.info("FTS5 populado: fts_docente=%d | fts_componente=%d", n_fts_doc, n_fts_comp)

        conn.commit()
        conn.execute("PRAGMA foreign_keys = ON")
        fk_errors = conn.execute("PRAGMA foreign_key_check").fetchall()
        if fk_errors:
            raise RuntimeError(f"Violações de Foreign Key após carga: {fk_errors[:10]}")

        conn.execute("ANALYZE")
        conn.execute("PRAGMA journal_mode = DELETE")
        conn.commit()
    finally:
        conn.close()

    tmp_db.replace(db_path)
    summary = verify_sqlite_integrity(db_path)
    logger.info("SQLite validado com sucesso em %s (%.2f MB)", db_path, db_path.stat().st_size / (1024 * 1024))
    return summary


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    load_gold_to_sqlite()
