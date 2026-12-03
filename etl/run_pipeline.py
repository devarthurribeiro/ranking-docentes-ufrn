"""Orquestrador ponta a ponta do pipeline Bronze -> Silver -> Gold -> SQLite -> Validação."""

from __future__ import annotations

import argparse
import logging
import time

from etl.bronze_enrichment import run_bronze_enrichment
from etl.bronze_ufrn import run_bronze_ufrn
from etl.gold_scoring import compute_gold_scores_from_silver
from etl.load_sqlite import load_gold_to_sqlite
from etl.silver_transform import run_silver_transform
from etl.validate import run_statistical_validation

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("etl.run_pipeline")


def run_pipeline(
    enrich_scope: str = "eaj",
    skip_download: bool = False,
    skip_enrichment: bool = False,
    force_download: bool = False,
    force_enrichment: bool = False,
    max_workers: int = 4,
) -> None:
    t0 = time.perf_counter()
    logger.info(
        "=== Iniciando Pipeline Ranking Docentes UFRN (enrich_scope=%s, skip_download=%s, skip_enrichment=%s, max_workers=%d) ===",
        enrich_scope,
        skip_download,
        skip_enrichment,
        max_workers,
    )

    if not skip_download:
        run_bronze_ufrn(force=force_download)
    else:
        logger.info("[SKIP] Etapa Bronze UFRN (--skip-download).")

    if not skip_enrichment and enrich_scope != "none":
        run_bronze_enrichment(
            enrich_scope=enrich_scope,
            force=force_enrichment,
            max_workers=max_workers,
        )
    else:
        logger.info("[SKIP] Etapa Bronze Enriquecimento (--skip-enrichment ou scope=none).")

    run_silver_transform()
    compute_gold_scores_from_silver()
    load_gold_to_sqlite()
    run_statistical_validation()

    elapsed = time.perf_counter() - t0
    logger.info("=== Pipeline concluído com sucesso em %.1fs ===", elapsed)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Executa o pipeline completo do Ranking dos Docentes da UFRN"
    )
    parser.add_argument(
        "--enrich-scope",
        choices=("eaj", "all", "none"),
        default="eaj",
        help="Escopo do enriquecimento externo SIGAA/Lattes/OpenAlex/ORCID (default: eaj)",
    )
    parser.add_argument(
        "--skip-download",
        action="store_true",
        help="Pula o download das bases do dados.ufrn.br (usa Bronze local já baixado)",
    )
    parser.add_argument(
        "--skip-enrichment",
        action="store_true",
        help="Pula novas chamadas HTTP de enriquecimento (usa cache local em data/bronze/cache)",
    )
    parser.add_argument(
        "--force-download",
        action="store_true",
        help="Força re-download dos CSVs do dados.ufrn.br",
    )
    parser.add_argument(
        "--force-enrichment",
        action="store_true",
        help="Força reconsulta das APIs externas ignorando cache local",
    )
    parser.add_argument(
        "--max-workers",
        type=int,
        default=4,
        help="Workers concorrentes para enriquecimento externo (default: 4)",
    )
    args = parser.parse_args()

    run_pipeline(
        enrich_scope=args.enrich_scope,
        skip_download=args.skip_download,
        skip_enrichment=args.skip_enrichment,
        force_download=args.force_download,
        force_enrichment=args.force_enrichment,
        max_workers=args.max_workers,
    )


if __name__ == "__main__":
    main()
