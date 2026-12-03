#!/bin/sh
set -eu

DATA_DIR="${RANKING_DATA_DIR:-/app/data}"
DB_PATH="${RANKING_DB_PATH:-${DATA_DIR}/gold/ranking_docentes_ufrn.db}"
SEED_GZ="/app/seed/ranking_docentes_ufrn.db.gz"
PID_FILE="${DATA_DIR}/etl.pid"
LOG_FILE="${DATA_DIR}/etl_full.log"
STAMP_FILE="${DATA_DIR}/last_etl_scope.txt"

mkdir -p "${DATA_DIR}/gold" "${DATA_DIR}/bronze" "${DATA_DIR}/silver"

# Se o volume persistente ainda estiver vazio, inicializa o SQLite com o seed
if [ ! -s "${DB_PATH}" ] && [ -s "${SEED_GZ}" ]; then
  echo "[entrypoint] Inicializando banco SQLite a partir do seed em ${DB_PATH}..."
  gzip -dc "${SEED_GZ}" > "${DB_PATH}.init.tmp"
  mv "${DB_PATH}.init.tmp" "${DB_PATH}"
fi

# Define se deve rodar ETL pós-deploy e em qual escopo (default seguro: apenas eaj)
SHOULD_RUN="false"
TARGET_SCOPE="${AUTO_RUN_ETL_SCOPE:-eaj}"
if [ "${AUTO_RUN_ETL:-false}" = "true" ]; then
  SHOULD_RUN="true"
elif [ "${AUTO_RUN_FULL_ETL:-false}" = "true" ]; then
  SHOULD_RUN="true"
  TARGET_SCOPE="${AUTO_RUN_ETL_SCOPE:-all}"
fi

if [ "${SHOULD_RUN}" = "true" ]; then
  NEEDS_ETL=$(TARGET_SCOPE="${TARGET_SCOPE}" python - <<'PY'
import json, os, sqlite3
from pathlib import Path

data_dir = Path(os.environ.get("RANKING_DATA_DIR", "/app/data"))
db_path = Path(os.environ.get("RANKING_DB_PATH", str(data_dir / "gold" / "ranking_docentes_ufrn.db")))
manifest_path = data_dir / "bronze" / "manifest_enrichment.json"
pid_file = data_dir / "etl.pid"
stamp_file = data_dir / "last_etl_scope.txt"
target_scope = os.environ.get("TARGET_SCOPE", "eaj")

# 1. Evita disparo duplicado se houver ETL vivo
if pid_file.exists():
    try:
        pid = int(pid_file.read_text().strip())
        if pid > 1:
            os.kill(pid, 0)
            print("running")
            raise SystemExit(0)
    except Exception:
        pid_file.unlink(missing_ok=True)

# 2. Para scope=all, evita rodar novamente se o ciclo all já foi concluído
if target_scope == "all":
    manifest_ok = False
    if manifest_path.exists():
        try:
            m = json.loads(manifest_path.read_text(encoding="utf-8"))
            manifest_ok = (m.get("enrich_scope") == "all")
        except Exception:
            manifest_ok = False
    db_ok = False
    if db_path.exists():
        try:
            conn = sqlite3.connect(str(db_path))
            row = conn.execute("SELECT fontes_manifesto_json FROM metodologia_versao WHERE ativa = 1 LIMIT 1").fetchone()
            conn.close()
            if row and row[0]:
                fm = json.loads(row[0])
                db_ok = (fm.get("enrichment_scope") == "all")
        except Exception:
            db_ok = False
    if manifest_ok and db_ok:
        print("done")
        raise SystemExit(0)

# 3. Para scope=eaj, roda pós-deploy apenas uma vez por versão/build (ou quando stamp não bater)
print("run")
PY
)

  if [ "${NEEDS_ETL}" = "run" ]; then
    echo "[entrypoint] Iniciando ETL pós-deploy (--enrich-scope ${TARGET_SCOPE}) em segundo plano; log em ${LOG_FILE}"
    (
      trap 'rm -f "${PID_FILE}"' EXIT INT TERM
      python -u -m etl.run_pipeline --enrich-scope "${TARGET_SCOPE}" --max-workers "${ETL_MAX_WORKERS:-4}"
      echo "${TARGET_SCOPE}" > "${STAMP_FILE}"
    ) >> "${LOG_FILE}" 2>&1 &
    ETL_PID=$!
    echo "${ETL_PID}" > "${PID_FILE}"
  else
    echo "[entrypoint] ETL status=${NEEDS_ETL}; pulando disparo em background."
  fi
fi

exec uvicorn backend.main:app --host 0.0.0.0 --port 8000
