"""Coleta Bronze das bases oficiais do portal dados.ufrn.br via CKAN API."""

from __future__ import annotations

import argparse
import csv
import logging
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from etl.config import (
    BRONZE_UFRN_DIR,
    CKAN_API_BASE,
    DADOS_UFRN_DATASET_URL,
    EAJ_KEYWORDS,
    EAJ_REFERENCE_SIAPE,
    EAJ_SIAPES_PATH,
    JANELA_FIM,
    JANELA_INICIO,
    MANIFEST_UFRN_PATH,
    SEMESTRES_JANELA,
    UFRN_DATASETS_MULTI_ALL,
    UFRN_DATASETS_SEMESTRAL,
    UFRN_DATASETS_SINGLE,
)
from etl.utils import RateLimitedHTTPClient, clean_str, norm_name, write_json_cache

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("etl.bronze_ufrn")

_SEMESTER_RE = re.compile(r"(20\d{2})\.([1-6])")


def _slugify(name: str) -> str:
    s = norm_name(name).lower()
    s = re.sub(r"[^a-z0-9]+", "_", s).strip("_")
    return s or "resource"


def _select_resources(slug: str, pkg: dict[str, Any]) -> list[tuple[dict[str, Any], str]]:
    """Seleciona recursos CSV e define nome de arquivo determinístico em Bronze."""
    resources = pkg.get("resources", [])
    csv_resources = [r for r in resources if (r.get("format") or "").upper() == "CSV"]
    if not csv_resources:
        return []

    if slug in UFRN_DATASETS_SINGLE:
        chosen = sorted(
            csv_resources,
            key=lambda r: (r.get("name") or "", r.get("last_modified") or r.get("created") or ""),
        )[-1]
        return [(chosen, f"{slug}.csv")]

    if slug in UFRN_DATASETS_MULTI_ALL:
        selected: list[tuple[dict[str, Any], str]] = []
        seen_names: set[str] = set()
        for res in sorted(csv_resources, key=lambda r: r.get("name") or ""):
            fname = f"{_slugify(res.get('name') or slug)}.csv"
            if fname in seen_names:
                fname = f"{_slugify(res.get('name') or slug)}_{res.get('id', '')[:8]}.csv"
            seen_names.add(fname)
            selected.append((res, fname))
        return selected

    if slug in UFRN_DATASETS_SEMESTRAL:
        sem_set = set(SEMESTRES_JANELA)
        by_sem: dict[str, dict[str, Any]] = {}
        for res in csv_resources:
            rname = res.get("name") or ""
            m = _SEMESTER_RE.search(rname)
            if not m:
                continue
            sem_key = f"{m.group(1)}.{m.group(2)}"
            if sem_key in sem_set:
                # Se houver duplicata do mesmo semestre, fica com o mais recente
                prev = by_sem.get(sem_key)
                if prev is None or (res.get("last_modified") or "") >= (prev.get("last_modified") or ""):
                    by_sem[sem_key] = res
        return [
            (by_sem[sem], f"{slug}_{sem.replace('.', '_')}.csv")
            for sem in sorted(by_sem.keys())
        ]

    return []


def detect_eaj_siapes(bronze_ufrn_dir: Path = BRONZE_UFRN_DIR) -> dict[str, Any]:
    """Detecta automaticamente todos os SIAPEs vinculados à EAJ-UFRN."""
    unidades_path = bronze_ufrn_dir / "unidades" / "unidades.csv"
    uacad_path = bronze_ufrn_dir / "unidades-academicas" / "unidades-academicas.csv"
    docentes_path = bronze_ufrn_dir / "docentes" / "docentes.csv"

    def is_eaj_text(text: str | None) -> bool:
        nt = norm_name(text)
        if not nt:
            return False
        if "ESCOLA AGRICOLA DE JUNDIAI" in nt:
            return True
        tokens = re.split(r"[^A-Z0-9]+", nt)
        return "EAJ" in tokens

    eaj_root_ids: set[str] = set()
    all_units: list[dict[str, str]] = []

    if uacad_path.exists():
        with uacad_path.open("r", encoding="utf-8", errors="replace") as fh:
            for row in csv.DictReader(fh, delimiter=";"):
                uid = clean_str(row.get("id_unidade"))
                if any(
                    is_eaj_text(row.get(col))
                    for col in ("nome", "sigla", "sigla_academica", "unidade_responsavel", "unidade_gestora_academica")
                ):
                    if uid:
                        eaj_root_ids.add(uid)

    if unidades_path.exists():
        with unidades_path.open("r", encoding="utf-8", errors="replace") as fh:
            for row in csv.DictReader(fh, delimiter=";"):
                all_units.append(row)
                uid = clean_str(row.get("id_unidade"))
                if any(
                    is_eaj_text(row.get(col))
                    for col in ("nome_unidade", "sigla", "unidade_responsavel", "unidade_gestora")
                ):
                    if uid:
                        eaj_root_ids.add(uid)

    # Expande descendentes pela árvore hierarquia / id_unidade_responsavel / id_unidade_gestora
    eaj_unit_ids: set[str] = set(eaj_root_ids)
    changed = True
    while changed:
        changed = False
        for row in all_units:
            uid = clean_str(row.get("id_unidade"))
            if not uid or uid in eaj_unit_ids:
                continue
            resp_id = clean_str(row.get("id_unidade_responsavel"))
            gest_id = clean_str(row.get("id_unidade_gestora"))
            hier = clean_str(row.get("hierarquia"))
            hier_parts = {p for p in hier.split(".") if p}
            if (
                resp_id in eaj_unit_ids
                or gest_id in eaj_unit_ids
                or bool(hier_parts & eaj_root_ids)
            ):
                eaj_unit_ids.add(uid)
                changed = True

    eaj_units_meta = [
        {
            "id_unidade": clean_str(r.get("id_unidade")),
            "nome_unidade": clean_str(r.get("nome_unidade")),
            "sigla": clean_str(r.get("sigla")),
            "hierarquia": clean_str(r.get("hierarquia")),
        }
        for r in all_units
        if clean_str(r.get("id_unidade")) in eaj_unit_ids
    ]

    eaj_docentes: list[dict[str, str]] = []
    with docentes_path.open("r", encoding="utf-8", errors="replace") as fh:
        for row in csv.DictReader(fh, delimiter=";"):
            uid = clean_str(row.get("id_unidade_lotacao"))
            lot = clean_str(row.get("lotacao"))
            if uid in eaj_unit_ids or is_eaj_text(lot):
                siape = clean_str(row.get("siape"))
                if not siape:
                    continue
                eaj_docentes.append(
                    {
                        "siape": siape,
                        "nome": clean_str(row.get("nome")),
                        "nome_normalizado": norm_name(row.get("nome")),
                        "vinculo": clean_str(row.get("vinculo")),
                        "categoria": clean_str(row.get("categoria")),
                        "formacao": clean_str(row.get("formacao")),
                        "tipo_jornada_trabalho": clean_str(row.get("tipo_jornada_trabalho")),
                        "id_unidade_lotacao": uid,
                        "lotacao": lot,
                        "admissao": clean_str(row.get("admissao")),
                    }
                )

    eaj_docentes.sort(key=lambda d: d["nome_normalizado"])
    siapes = [d["siape"] for d in eaj_docentes]
    ativos_perm = sum(1 for d in eaj_docentes if d["vinculo"] == "Ativo Permanente")
    has_ref = EAJ_REFERENCE_SIAPE in set(siapes)

    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "keywords": list(EAJ_KEYWORDS),
        "eaj_root_unit_ids": sorted(eaj_root_ids),
        "eaj_unit_ids": sorted(eaj_unit_ids),
        "eaj_units": eaj_units_meta,
        "total_docentes_eaj": len(siapes),
        "total_ativos_permanentes_eaj": ativos_perm,
        "reference_siape": EAJ_REFERENCE_SIAPE,
        "reference_siape_present": has_ref,
        "siapes": siapes,
        "docentes": eaj_docentes,
    }
    write_json_cache(EAJ_SIAPES_PATH, payload)

    if len(siapes) < 15:
        raise RuntimeError(
            f"VERIFICAÇÃO CRÍTICA FALHOU: apenas {len(siapes)} docentes EAJ detectados (< 15)."
        )
    if not has_ref:
        raise RuntimeError(
            f"VERIFICAÇÃO CRÍTICA FALHOU: SIAPE de referência {EAJ_REFERENCE_SIAPE} ausente em eaj_siapes.json."
        )

    logger.info(
        "EAJ-UFRN detectada: %d docentes (%d Ativo Permanente), %d unidades, SIAPE %s presente=%s",
        len(siapes),
        ativos_perm,
        len(eaj_unit_ids),
        EAJ_REFERENCE_SIAPE,
        has_ref,
    )
    return payload


def run_bronze_ufrn(force: bool = False, max_workers: int = 4) -> dict[str, Any]:
    """Executa a ingestão completa das bases UFRN da camada Bronze."""
    all_slugs = UFRN_DATASETS_SINGLE + UFRN_DATASETS_MULTI_ALL + UFRN_DATASETS_SEMESTRAL
    BRONZE_UFRN_DIR.mkdir(parents=True, exist_ok=True)

    manifest_datasets: dict[str, Any] = {}
    download_jobs: list[tuple[str, dict[str, Any], Path]] = []

    with RateLimitedHTTPClient(min_interval=0.1, timeout=120.0, max_retries=4) as client:
        logger.info("Consultando metadados CKAN de %d datasets...", len(all_slugs))
        for slug in all_slugs:
            url = f"{CKAN_API_BASE}/package_show"
            code, payload = client.get_json(url, params={"id": slug})
            if code != 200 or not payload or not payload.get("success"):
                raise RuntimeError(f"Falha ao obter metadados CKAN para '{slug}': HTTP {code}")
            pkg = payload["result"]
            selected = _select_resources(slug, pkg)
            manifest_datasets[slug] = {
                "title": pkg.get("title"),
                "metadata_modified": pkg.get("metadata_modified"),
                "dataset_url": f"{DADOS_UFRN_DATASET_URL}/{slug}",
                "files": [],
            }
            for res, fname in selected:
                dest = BRONZE_UFRN_DIR / slug / fname
                download_jobs.append((slug, res, dest))

        logger.info(
            "Iniciando download/verificação de %d arquivos CSV (workers=%d, force=%s)...",
            len(download_jobs),
            max_workers,
            force,
        )

        def _worker(job: tuple[str, dict[str, Any], Path]) -> tuple[str, dict[str, Any]]:
            slug, res, dest = job
            res_url = res["url"]
            downloaded, size_bytes = client.download_file(res_url, dest, force=force)
            status = "DOWNLOADED" if downloaded else "CACHED"
            logger.info("[%s] %s/%s (%.2f MB)", status, slug, dest.name, size_bytes / (1024 * 1024))
            return slug, {
                "filename": dest.name,
                "path": str(dest.relative_to(BRONZE_UFRN_DIR.parent.parent)),
                "resource_id": res.get("id"),
                "resource_name": res.get("name"),
                "resource_url": res_url,
                "last_modified": res.get("last_modified") or res.get("created"),
                "size_bytes": size_bytes,
                "downloaded": downloaded,
            }

        with ThreadPoolExecutor(max_workers=max_workers) as pool:
            futures = [pool.submit(_worker, job) for job in download_jobs]
            for fut in as_completed(futures):
                slug, file_info = fut.result()
                manifest_datasets[slug]["files"].append(file_info)

    total_files = 0
    total_bytes = 0
    for slug_meta in manifest_datasets.values():
        slug_meta["files"].sort(key=lambda x: x["filename"])
        total_files += len(slug_meta["files"])
        total_bytes += sum(x["size_bytes"] for x in slug_meta["files"])

    eaj_payload = detect_eaj_siapes(BRONZE_UFRN_DIR)

    manifest = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "janela_inicio": JANELA_INICIO,
        "janela_fim": JANELA_FIM,
        "semestres_janela": SEMESTRES_JANELA,
        "total_datasets": len(manifest_datasets),
        "total_files": total_files,
        "total_bytes": total_bytes,
        "eaj_summary": {
            "total_docentes_eaj": eaj_payload["total_docentes_eaj"],
            "total_ativos_permanentes_eaj": eaj_payload["total_ativos_permanentes_eaj"],
            "reference_siape": eaj_payload["reference_siape"],
            "reference_siape_present": eaj_payload["reference_siape_present"],
        },
        "datasets": manifest_datasets,
    }
    write_json_cache(MANIFEST_UFRN_PATH, manifest)
    logger.info(
        "Bronze UFRN concluído: %d datasets, %d arquivos (%.1f MB). Manifesto em %s",
        len(manifest_datasets),
        total_files,
        total_bytes / (1024 * 1024),
        MANIFEST_UFRN_PATH,
    )
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description="Coleta Bronze das bases do dados.ufrn.br")
    parser.add_argument("--force", action="store_true", help="Rebaixa arquivos mesmo se já existirem")
    parser.add_argument("--max-workers", type=int, default=4, help="Número de downloads paralelos")
    args = parser.parse_args()
    run_bronze_ufrn(force=args.force, max_workers=args.max_workers)


if __name__ == "__main__":
    main()
