"""Enriquecimento Bronze ético (SIGAA Público + Novo Lattes + OpenAlex + ORCID).

Conformidade estrita:
- NUNCA acessa endpoints protegidos por reCAPTCHA (ex.: busca-curriculo/cv-list).
- Utiliza apenas endpoints públicos e abertos com rate-limit gentil e cache local.
"""

from __future__ import annotations

import argparse
import csv
import json
import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from etl.config import (
    BRONZE_CACHE_DIR,
    BRONZE_UFRN_DIR,
    EAJ_REFERENCE_LATTES,
    EAJ_REFERENCE_SIAPE,
    EAJ_SIAPES_PATH,
    FOTOS_CACHE_DIR,
    JANELA_FIM,
    JANELA_INICIO,
    LATTES_API_BASE,
    LATTES_PUBLIC_URL,
    MANIFEST_ENRICHMENT_PATH,
    OPENALEX_API_BASE,
    OPENALEX_API_KEY,
    OPENALEX_MAILTO,
    OPENALEX_UFRN_ID,
    ORCID_API_BASE,
    SIGAA_DOCENTE_URL,
)
from etl.utils import (
    RateLimitedHTTPClient,
    clean_social_url,
    clean_str,
    extract_lattes_id,
    extract_lattes_id_from_sigaa,
    extract_lattes_kcode,
    extract_orcid,
    extract_public_links_from_text,
    extract_sigaa_photo_url,
    norm_name,
    read_json_cache,
    write_json_cache,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("etl.bronze_enrichment")

SIGAA_CACHE_DIR = BRONZE_CACHE_DIR / "sigaa"
LATTES_CACHE_DIR = BRONZE_CACHE_DIR / "lattes"
OPENALEX_CACHE_DIR = BRONZE_CACHE_DIR / "openalex"
ORCID_CACHE_DIR = BRONZE_CACHE_DIR / "orcid"
ENRICHMENT_INDEX_PATH = BRONZE_CACHE_DIR / "enrichment_index.json"
OPENALEX_UFRN_AUTHORS_PATH = BRONZE_CACHE_DIR / "openalex_ufrn_authors.json"
OPENALEX_UFRN_WORKS_PATH = BRONZE_CACHE_DIR / "openalex_ufrn_works_2022_2025.json"
SIGAA_EXTRACTOR_VERSION = 3


def _load_target_docentes(enrich_scope: str) -> list[dict[str, str]]:
    """Carrega a lista de docentes alvo conforme --enrich-scope."""
    if enrich_scope == "none":
        return []

    if enrich_scope == "eaj":
        eaj = read_json_cache(EAJ_SIAPES_PATH)
        if not eaj or not eaj.get("docentes"):
            raise FileNotFoundError(
                f"{EAJ_SIAPES_PATH} não encontrado. Execute `uv run python -m etl.bronze_ufrn` primeiro."
            )
        return eaj["docentes"]

    if enrich_scope == "all":
        docentes_path = BRONZE_UFRN_DIR / "docentes" / "docentes.csv"
        if not docentes_path.exists():
            raise FileNotFoundError(
                f"{docentes_path} não encontrado. Execute `uv run python -m etl.bronze_ufrn` primeiro."
            )
        rows: list[dict[str, str]] = []
        with docentes_path.open("r", encoding="utf-8", errors="replace") as fh:
            for row in csv.DictReader(fh, delimiter=";"):
                siape = clean_str(row.get("siape"))
                if not siape:
                    continue
                rows.append(
                    {
                        "siape": siape,
                        "nome": clean_str(row.get("nome")),
                        "nome_normalizado": norm_name(row.get("nome")),
                        "vinculo": clean_str(row.get("vinculo")),
                        "id_unidade_lotacao": clean_str(row.get("id_unidade_lotacao")),
                        "lotacao": clean_str(row.get("lotacao")),
                    }
                )
        return rows

    raise ValueError(f"Escopo inválido: {enrich_scope}. Use 'eaj', 'all' ou 'none'.")


def _cache_docente_photo(
    client: RateLimitedHTTPClient,
    siape: str,
    photo_url: str | None,
    lattes_kcode: str | None = None,
    force: bool = False,
) -> bool:
    """Baixa e cacheia a foto pública do docente em FOTOS_CACHE_DIR."""
    meta_path = FOTOS_CACHE_DIR / f"{siape}.meta.json"
    bin_path = FOTOS_CACHE_DIR / f"{siape}.bin"
    if not force and meta_path.exists():
        meta = read_json_cache(meta_path)
        if isinstance(meta, dict):
            if meta.get("has_photo") and bin_path.exists() and bin_path.stat().st_size > 0:
                return True
            if meta.get("has_photo") is False:
                return False

    candidates: list[tuple[str, str]] = []
    if photo_url:
        candidates.append(("sigaa", photo_url))
    if lattes_kcode:
        candidates.append(("lattes_kcode", f"https://servicosweb.cnpq.br/wspessoa/servletrecuperafoto?tipo=1&id={lattes_kcode}"))

    for source, url in candidates:
        try:
            resp = client.get(url)
            ctype = (resp.headers.get("content-type") or "").split(";", 1)[0].strip().lower()
            if resp.status_code == 200 and ctype.startswith("image/") and len(resp.content) > 500:
                FOTOS_CACHE_DIR.mkdir(parents=True, exist_ok=True)
                tmp_bin = bin_path.with_suffix(".bin.tmp")
                tmp_bin.write_bytes(resp.content)
                tmp_bin.replace(bin_path)
                write_json_cache(
                    meta_path,
                    {
                        "siape": siape,
                        "has_photo": True,
                        "source": source,
                        "content_type": ctype,
                        "size_bytes": len(resp.content),
                        "fetched_at": datetime.now(timezone.utc).isoformat(),
                    },
                )
                return True
        except Exception:
            continue

    write_json_cache(
        meta_path,
        {
            "siape": siape,
            "has_photo": False,
            "fetched_at": datetime.now(timezone.utc).isoformat(),
        },
    )
    return False


def _fetch_sigaa_docente(
    client: RateLimitedHTTPClient, siape: str, force: bool = False
) -> dict[str, Any]:
    cache_path = SIGAA_CACHE_DIR / f"{siape}.json"
    if not force:
        cached = read_json_cache(cache_path)
        if cached is not None:
            has_id = bool(cached.get("id_lattes"))
            ver = int(cached.get("extractor_version") or 1)
            if ver >= SIGAA_EXTRACTOR_VERSION:
                return cached
            if has_id and ver >= 2 and (FOTOS_CACHE_DIR / f"{siape}.meta.json").exists():
                return cached

    url = f"{SIGAA_DOCENTE_URL}?siape={siape}"
    try:
        resp = client.get(url)
        html = resp.content.decode("latin-1", errors="replace") if resp.status_code == 200 else ""
        id_lattes, id_lattes_source = extract_lattes_id_from_sigaa(html)
        orcid = extract_orcid(html)
        photo_url = extract_sigaa_photo_url(html)
        lattes_kcode = extract_lattes_kcode(html)
        has_photo = _cache_docente_photo(client, siape, photo_url, lattes_kcode, force=force) if resp.status_code == 200 else False
        data = {
            "siape": siape,
            "portal_sigaa_url": url,
            "http_status": resp.status_code,
            "id_lattes": id_lattes,
            "id_lattes_source": id_lattes_source,
            "photo_url": photo_url,
            "lattes_kcode": lattes_kcode,
            "has_photo": has_photo,
            "extractor_version": SIGAA_EXTRACTOR_VERSION,
            "lattes_url": f"{LATTES_PUBLIC_URL}/{id_lattes}" if id_lattes else None,
            "orcid": orcid,
            "fetched_at": datetime.now(timezone.utc).isoformat(),
        }
    except Exception as exc:
        logger.warning("Erro ao consultar SIGAA para SIAPE %s: %s", siape, exc)
        data = {
            "siape": siape,
            "portal_sigaa_url": url,
            "http_status": None,
            "error": str(exc),
            "id_lattes": None,
            "id_lattes_source": None,
            "photo_url": None,
            "lattes_kcode": None,
            "has_photo": False,
            "extractor_version": SIGAA_EXTRACTOR_VERSION,
            "lattes_url": None,
            "orcid": None,
            "fetched_at": datetime.now(timezone.utc).isoformat(),
        }

    write_json_cache(cache_path, data)
    return data


def _parse_lattes_date(raw_ddmmyyyy: str | None) -> str | None:
    """Converte '30112026' (DDMMYYYY) para '2026-11-30'."""
    if not raw_ddmmyyyy:
        return None
    s = str(raw_ddmmyyyy).strip()
    if len(s) == 8 and s.isdigit():
        return f"{s[4:8]}-{s[2:4]}-{s[0:2]}"
    return None


def _fetch_novo_lattes(
    client: RateLimitedHTTPClient, id_lattes: str, force: bool = False
) -> dict[str, Any]:
    """Coleta os 4 endpoints públicos leves do Novo Lattes com suporte incremental."""
    cache_path = LATTES_CACHE_DIR / f"{id_lattes}.json"
    cached = read_json_cache(cache_path)

    if not force and cached and cached.get("http_status") == 200 and cached.get("painel") is not None:
        return cached

    # 1. Estrutura (também serve como checagem incremental via DATA-ATUALIZACAO)
    est_code, est_json = client.get_json(f"{LATTES_API_BASE}/busca-curriculo/cv/{id_lattes}/estrutura")
    if est_code != 200 or not isinstance(est_json, dict) or not est_json.get("cvdoc"):
        result = {
            "id_lattes": id_lattes,
            "lattes_url": f"{LATTES_PUBLIC_URL}/{id_lattes}",
            "http_status": est_code,
            "fetched_at": datetime.now(timezone.utc).isoformat(),
        }
        write_json_cache(cache_path, result)
        return result

    raw_cvdoc = est_json["cvdoc"]
    cvdoc = json.loads(raw_cvdoc) if isinstance(raw_cvdoc, str) else raw_cvdoc
    data_upd_raw = cvdoc.get("DATA-ATUALIZACAO")
    data_upd_iso = _parse_lattes_date(data_upd_raw)

    # Se for incremental (--force) e DATA-ATUALIZACAO não mudou, reaproveita demais blocos
    if (
        cached
        and cached.get("data_atualizacao_raw") == data_upd_raw
        and cached.get("painel") is not None
        and cached.get("citacoes") is not None
        and cached.get("redes_sociais") is not None
    ):
        cached["checked_at"] = datetime.now(timezone.utc).isoformat()
        write_json_cache(cache_path, cached)
        return cached

    dg = cvdoc.get("DADOS-GERAIS") or {}
    orcid = extract_orcid(dg.get("ORCID-ID"))
    resumo_cv_obj = dg.get("RESUMO-CV")
    if isinstance(resumo_cv_obj, dict):
        resumo_cv = resumo_cv_obj.get("TEXTO-RESUMO-CV-RH") or ""
    elif isinstance(resumo_cv_obj, str):
        resumo_cv = resumo_cv_obj
    else:
        resumo_cv = ""

    # 2. Painel de indicadores na janela oficial 2022–2025
    painel_code, painel_json = client.get_json(
        f"{LATTES_API_BASE}/indicadores/painel",
        params={"idLattes": id_lattes, "anoInicio": JANELA_INICIO, "anoFim": JANELA_FIM},
    )

    # 3. Citações e perfis bibliométricos (Google Scholar / WoS / Scopus)
    cit_code, cit_json = client.get_json(
        f"{LATTES_API_BASE}/busca-curriculo/cv/{id_lattes}/citacoes"
    )
    citacoes_list = cit_json if cit_code == 200 and isinstance(cit_json, list) else []

    # 4. Redes sociais declaradas no Novo Lattes
    rs_code, rs_json = client.get_json(
        f"{LATTES_API_BASE}/busca-curriculo/cv/{id_lattes}/redes-sociais"
    )
    redes_clean: list[dict[str, str]] = []
    seen_urls: set[str] = set()
    if rs_code == 200 and isinstance(rs_json, list):
        for item in rs_json:
            if not isinstance(item, dict):
                continue
            url = clean_social_url(item.get("endereco"))
            if url and url.lower() not in seen_urls:
                seen_urls.add(url.lower())
                redes_clean.append(
                    {
                        "nome": clean_str(item.get("nome")) or "Link",
                        "url": url,
                    }
                )
    for item in extract_public_links_from_text(resumo_cv):
        if item["url"].lower() not in seen_urls:
            seen_urls.add(item["url"].lower())
            redes_clean.append(item)

    google_scholar_url: str | None = None
    google_scholar_citacoes: int | None = None
    wos_researcher_id: str | None = None
    for c in citacoes_list:
        if not isinstance(c, dict):
            continue
        base_name = (c.get("nomeBase") or "").lower()
        arg = str(c.get("txtArgumento") or "").strip()
        uri = str(c.get("txtUriPesquisadorBase") or "").strip()
        if "scholar" in base_name:
            if arg.startswith("http"):
                google_scholar_url = clean_social_url(arg)
            elif uri.startswith("http"):
                google_scholar_url = clean_social_url(uri)
            if isinstance(c.get("nroCitacoes"), int):
                google_scholar_citacoes = c["nroCitacoes"]
        elif "web of science" in base_name and uri:
            wos_researcher_id = clean_social_url(uri) or uri

    result = {
        "id_lattes": id_lattes,
        "lattes_url": f"{LATTES_PUBLIC_URL}/{id_lattes}",
        "http_status": 200,
        "data_atualizacao_raw": data_upd_raw,
        "data_atualizacao": data_upd_iso,
        "hora_atualizacao": cvdoc.get("HORA-ATUALIZACAO"),
        "in_dgp": bool(cvdoc.get("IN-DGP")),
        "nome_completo": clean_str(dg.get("NOME-COMPLETO")),
        "nome_citacoes": clean_str(dg.get("NOME-EM-CITACOES-BIBLIOGRAFICAS")),
        "orcid": orcid,
        "resumo_cv": resumo_cv.strip() if resumo_cv else None,
        "atuacao_profissional": cvdoc.get("ATUACAO-PROFISSIONAL"),
        "painel_http_status": painel_code,
        "painel": painel_json if painel_code == 200 else None,
        "citacoes": citacoes_list,
        "google_scholar_url": google_scholar_url,
        "google_scholar_citacoes": google_scholar_citacoes,
        "wos_researcher_id": wos_researcher_id,
        "redes_sociais": redes_clean,
        "fetched_at": datetime.now(timezone.utc).isoformat(),
    }
    write_json_cache(cache_path, result)
    return result


def _summarize_openalex_works(works: list[dict[str, Any]]) -> dict[str, Any]:
    total_works = len(works)
    total_citations = 0
    total_oa = 0
    by_year: dict[str, dict[str, int]] = {
        str(y): {"obras": 0, "citacoes": 0, "obras_oa": 0}
        for y in range(JANELA_INICIO, JANELA_FIM + 1)
    }
    top_works: list[dict[str, Any]] = []

    for w in works:
        yr = w.get("publication_year")
        cits = int(w.get("cited_by_count") or 0)
        is_oa = bool((w.get("open_access") or {}).get("is_oa"))
        total_citations += cits
        if is_oa:
            total_oa += 1
        yr_key = str(yr)
        if yr_key in by_year:
            by_year[yr_key]["obras"] += 1
            by_year[yr_key]["citacoes"] += cits
            if is_oa:
                by_year[yr_key]["obras_oa"] += 1
        top_works.append(
            {
                "id": w.get("id"),
                "title": w.get("title"),
                "publication_year": yr,
                "cited_by_count": cits,
                "is_oa": is_oa,
                "doi": w.get("doi"),
            }
        )

    top_works.sort(key=lambda x: (x["cited_by_count"], x["publication_year"] or 0), reverse=True)
    return {
        "obras_janela": total_works,
        "citacoes_janela": total_citations,
        "obras_oa_janela": total_oa,
        "taxa_oa_janela": round(total_oa / total_works, 4) if total_works > 0 else 0.0,
        "por_ano": by_year,
        "top_works": top_works[:10],
    }


def _openalex_params(extra: dict[str, Any] | None = None) -> dict[str, Any]:
    params: dict[str, Any] = {"mailto": OPENALEX_MAILTO}
    if OPENALEX_API_KEY:
        params["api_key"] = OPENALEX_API_KEY
    if extra:
        params.update(extra)
    return params


def _build_openalex_author_lookup(authors: list[dict[str, Any]]) -> dict[str, Any]:
    """Indexa autores da UFRN no OpenAlex por ORCID e nome normalizado em memória."""
    by_orcid: dict[str, dict[str, Any]] = {}
    by_norm_name: dict[str, list[dict[str, Any]]] = {}

    for cand in authors:
        if not isinstance(cand, dict) or not cand.get("id"):
            continue
        orcid = extract_orcid(cand.get("orcid"))
        if orcid:
            prev = by_orcid.get(orcid)
            if prev is None or int(cand.get("works_count") or 0) > int(prev.get("works_count") or 0):
                by_orcid[orcid] = cand

        names_seen: set[str] = set()
        for raw_name in [cand.get("display_name"), *(cand.get("display_name_alternatives") or [])]:
            nn = norm_name(raw_name)
            if nn and nn not in names_seen:
                names_seen.add(nn)
                by_norm_name.setdefault(nn, []).append(cand)

    for nn, cands in by_norm_name.items():
        cands.sort(key=lambda c: int(c.get("works_count") or 0), reverse=True)

    return {"by_orcid": by_orcid, "by_norm_name": by_norm_name, "total_authors": len(authors)}


def _load_or_fetch_ufrn_openalex_authors(
    client: RateLimitedHTTPClient,
    force: bool = False,
) -> dict[str, Any] | None:
    """Baixa uma única vez os autores afiliados à UFRN (I35046152) via cursor."""
    if not force:
        cached = read_json_cache(OPENALEX_UFRN_AUTHORS_PATH)
        if isinstance(cached, dict) and isinstance(cached.get("authors"), list) and cached["authors"]:
            logger.info("Catálogo OpenAlex UFRN carregado do cache (%d autores).", len(cached["authors"]))
            return _build_openalex_author_lookup(cached["authors"])

    logger.info("Baixando catálogo de autores UFRN no OpenAlex via paginação por cursor...")
    authors: list[dict[str, Any]] = []
    cursor = "*"
    pages = 0
    while cursor:
        code, payload = client.get_json(
            f"{OPENALEX_API_BASE}/authors",
            params=_openalex_params(
                {
                    "filter": f"affiliations.institution.id:{OPENALEX_UFRN_ID}",
                    "per-page": 200,
                    "cursor": cursor,
                    "select": "id,orcid,display_name,display_name_alternatives,works_count,cited_by_count,summary_stats",
                }
            ),
        )
        if code != 200 or not isinstance(payload, dict):
            logger.warning("Falha ao paginar autores OpenAlex UFRN (HTTP %s, página %d).", code, pages + 1)
            break
        results = payload.get("results") or []
        if not results:
            break
        authors.extend(results)
        pages += 1
        next_cursor = (payload.get("meta") or {}).get("next_cursor")
        if not next_cursor or next_cursor == cursor:
            break
        cursor = next_cursor
        if pages % 25 == 0:
            logger.info("OpenAlex UFRN catálogo: %d páginas (%d autores)...", pages, len(authors))

    if not authors:
        return None

    write_json_cache(
        OPENALEX_UFRN_AUTHORS_PATH,
        {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "institution_id": OPENALEX_UFRN_ID,
            "total_authors": len(authors),
            "authors": authors,
        },
    )
    logger.info("Catálogo OpenAlex UFRN salvo: %d autores em %d páginas.", len(authors), pages)
    return _build_openalex_author_lookup(authors)


def _index_works_by_author(works: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    """Agrupa obras em memória por OpenAlex author_short_id (A...)."""
    by_author: dict[str, list[dict[str, Any]]] = {}
    seen_pairs: set[tuple[str, str]] = set()
    for w in works:
        if not isinstance(w, dict) or not w.get("id"):
            continue
        wid = str(w["id"])
        compact = {
            "id": wid,
            "title": w.get("title"),
            "publication_year": w.get("publication_year"),
            "cited_by_count": w.get("cited_by_count"),
            "open_access": w.get("open_access"),
            "doi": w.get("doi"),
        }
        for au in w.get("authorships") or []:
            author_obj = au.get("author") if isinstance(au, dict) else None
            aid = author_obj.get("id") if isinstance(author_obj, dict) else None
            if not aid:
                continue
            short_id = str(aid).rsplit("/", 1)[-1]
            pair = (short_id, wid)
            if pair not in seen_pairs:
                seen_pairs.add(pair)
                by_author.setdefault(short_id, []).append(compact)
    return by_author


def _load_or_fetch_ufrn_openalex_works(
    client: RateLimitedHTTPClient,
    force: bool = False,
) -> dict[str, list[dict[str, Any]]] | None:
    """Baixa em lote (~75 reqs) todas as obras da UFRN em 2022–2025 para evitar 429."""
    if not force:
        cached = read_json_cache(OPENALEX_UFRN_WORKS_PATH)
        if isinstance(cached, dict) and isinstance(cached.get("by_author"), dict) and cached["by_author"]:
            logger.info(
                "Catálogo OpenAlex Obras UFRN (%d–%d) carregado do cache (%d autores).",
                JANELA_INICIO,
                JANELA_FIM,
                len(cached["by_author"]),
            )
            return cached["by_author"]

    logger.info("Baixando obras UFRN %d–%d no OpenAlex em lote via cursor...", JANELA_INICIO, JANELA_FIM)
    works: list[dict[str, Any]] = []
    cursor = "*"
    pages = 0
    completed = True
    while cursor:
        code, payload = client.get_json(
            f"{OPENALEX_API_BASE}/works",
            params=_openalex_params(
                {
                    "filter": f"institutions.id:{OPENALEX_UFRN_ID},publication_year:{JANELA_INICIO}-{JANELA_FIM}",
                    "per-page": 200,
                    "cursor": cursor,
                    "select": "id,title,publication_year,cited_by_count,open_access,doi,authorships",
                }
            ),
        )
        if code != 200 or not isinstance(payload, dict):
            logger.warning("Falha ao paginar obras OpenAlex UFRN (HTTP %s, página %d).", code, pages + 1)
            completed = False
            break
        results = payload.get("results") or []
        if not results:
            break
        works.extend(results)
        pages += 1
        next_cursor = (payload.get("meta") or {}).get("next_cursor")
        if not next_cursor or next_cursor == cursor:
            break
        cursor = next_cursor
        if pages % 25 == 0:
            logger.info("OpenAlex Obras UFRN: %d páginas (%d obras)...", pages, len(works))

    if not works or not completed:
        if not completed:
            logger.warning("Catálogo OpenAlex Obras UFRN incompleto; não será persistido como completo.")
        return None

    by_author = _index_works_by_author(works)
    write_json_cache(
        OPENALEX_UFRN_WORKS_PATH,
        {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "institution_id": OPENALEX_UFRN_ID,
            "janela": f"{JANELA_INICIO}-{JANELA_FIM}",
            "total_works": len(works),
            "total_authors": len(by_author),
            "by_author": by_author,
        },
    )
    logger.info("Catálogo OpenAlex Obras UFRN salvo: %d obras, %d autores (%d páginas).", len(works), len(by_author), pages)
    return by_author


def _fetch_openalex(
    client: RateLimitedHTTPClient,
    siape: str,
    nome: str,
    orcid: str | None,
    force: bool = False,
    ufrn_lookup: dict[str, Any] | None = None,
    ufrn_works_lookup: dict[str, list[dict[str, Any]]] | None = None,
) -> dict[str, Any]:
    cache_path = OPENALEX_CACHE_DIR / f"{siape}.json"
    if not force:
        cached = read_json_cache(cache_path)
        if cached is not None:
            if cached.get("matched"):
                cached_aid = cached.get("openalex_author_id")
                cached_obras = (cached.get("janela") or {}).get("obras_janela", 0)
                if (
                    ufrn_works_lookup is not None
                    and cached_aid
                    and cached_obras == 0
                    and ufrn_works_lookup.get(cached_aid)
                ):
                    cached["janela"] = _summarize_openalex_works(ufrn_works_lookup[cached_aid])
                    cached["fetched_at"] = datetime.now(timezone.utc).isoformat()
                    write_json_cache(cache_path, cached)
                return cached
            if not orcid and ufrn_lookup is None:
                return cached

    author: dict[str, Any] | None = None
    match_method: str | None = None
    match_confidence: float = 0.0

    # 1. Busca exata por ORCID (catálogo em memória ou endpoint direto, confidence = 1.00)
    if orcid:
        if ufrn_lookup and orcid in ufrn_lookup["by_orcid"]:
            author = ufrn_lookup["by_orcid"][orcid]
            match_method = "orcid_exact"
            match_confidence = 1.0
        else:
            code, payload = client.get_json(
                f"{OPENALEX_API_BASE}/authors/orcid:{orcid}",
                params=_openalex_params(),
            )
            if code == 200 and isinstance(payload, dict) and payload.get("id"):
                author = payload
                match_method = "orcid_exact"
                match_confidence = 1.0

    # 2. Fallback por nome normalizado + instituição UFRN (confidence = 0.90)
    if author is None and nome:
        target_norm = norm_name(nome)
        if ufrn_lookup is not None:
            exact_cands = ufrn_lookup["by_norm_name"].get(target_norm) or []
            if exact_cands:
                author = exact_cands[0]
                match_method = "ufrn_catalog_exact_name"
                match_confidence = 0.90
        else:
            code, payload = client.get_json(
                f"{OPENALEX_API_BASE}/authors",
                params=_openalex_params(
                    {
                        "filter": f"affiliations.institution.id:{OPENALEX_UFRN_ID},display_name.search:{nome}",
                        "per-page": 5,
                    }
                ),
            )
            if code == 200 and isinstance(payload, dict):
                candidates = payload.get("results") or []
                for cand in candidates:
                    cand_names = [norm_name(cand.get("display_name"))] + [
                        norm_name(alt) for alt in (cand.get("display_name_alternatives") or [])
                    ]
                    if target_norm in cand_names:
                        author = cand
                        match_method = "ufrn_exact_name"
                        match_confidence = 0.90
                        break
                if author is None and len(candidates) == 1:
                    parts = target_norm.split()
                    c_parts = norm_name(candidates[0].get("display_name")).split()
                    if len(parts) >= 2 and len(c_parts) >= 2 and parts[0] == c_parts[0] and parts[-1] == c_parts[-1]:
                        author = candidates[0]
                        match_method = "ufrn_unique_first_last"
                        match_confidence = 0.90

    if author is None:
        result = {
            "siape": siape,
            "matched": False,
            "match_method": None,
            "match_confidence": 0.0,
            "fetched_at": datetime.now(timezone.utc).isoformat(),
        }
        write_json_cache(cache_path, result)
        return result

    author_id_url = author["id"]
    author_short_id = author_id_url.rsplit("/", 1)[-1]
    author_orcid = extract_orcid(author.get("orcid")) or orcid
    summary_stats = author.get("summary_stats") or {}

    if ufrn_works_lookup is not None:
        works_list = ufrn_works_lookup.get(author_short_id, [])
    else:
        works_code, works_payload = client.get_json(
            f"{OPENALEX_API_BASE}/works",
            params=_openalex_params(
                {
                    "filter": f"authorships.author.id:{author_short_id},publication_year:{JANELA_INICIO}-{JANELA_FIM}",
                    "per-page": 200,
                    "select": "id,title,publication_year,cited_by_count,open_access,doi",
                }
            ),
        )
        works_list = (
            (works_payload.get("results") or [])
            if works_code == 200 and isinstance(works_payload, dict)
            else []
        )
    works_summary = _summarize_openalex_works(works_list)

    result = {
        "siape": siape,
        "matched": True,
        "match_method": match_method,
        "match_confidence": match_confidence,
        "openalex_author_id": author_short_id,
        "openalex_url": author_id_url,
        "display_name": author.get("display_name"),
        "orcid": author_orcid,
        "works_count_total": author.get("works_count"),
        "cited_by_count_total": author.get("cited_by_count"),
        "h_index": summary_stats.get("h_index"),
        "i10_index": summary_stats.get("i10_index"),
        "janela": works_summary,
        "fetched_at": datetime.now(timezone.utc).isoformat(),
    }
    write_json_cache(cache_path, result)
    return result


def _fetch_orcid_urls(
    client: RateLimitedHTTPClient, siape: str, orcid: str | None, force: bool = False
) -> dict[str, Any]:
    cache_path = ORCID_CACHE_DIR / f"{siape}.json"
    if not force:
        cached = read_json_cache(cache_path)
        if cached is not None and cached.get("orcid") == orcid:
            return cached

    if not orcid:
        result = {
            "siape": siape,
            "orcid": None,
            "researcher_urls": [],
            "lattes_id_from_orcid": None,
            "fetched_at": datetime.now(timezone.utc).isoformat(),
        }
        write_json_cache(cache_path, result)
        return result

    code, payload = client.get_json(
        f"{ORCID_API_BASE}/{orcid}/researcher-urls",
        headers={"Accept": "application/json"},
    )
    urls_out: list[dict[str, str]] = []
    lattes_fallback: str | None = None
    if code == 200 and isinstance(payload, dict):
        for item in payload.get("researcher-url") or []:
            raw_url = (item.get("url") or {}).get("value")
            cleaned = clean_social_url(raw_url)
            if not cleaned:
                continue
            urls_out.append(
                {
                    "name": clean_str(item.get("url-name")) or "Website",
                    "url": cleaned,
                }
            )
            if lattes_fallback is None:
                lattes_fallback = extract_lattes_id(cleaned)

    result = {
        "siape": siape,
        "orcid": orcid,
        "http_status": code,
        "researcher_urls": urls_out,
        "lattes_id_from_orcid": lattes_fallback,
        "fetched_at": datetime.now(timezone.utc).isoformat(),
    }
    write_json_cache(cache_path, result)
    return result


def run_bronze_enrichment(
    enrich_scope: str = "eaj",
    force: bool = False,
    max_workers: int = 3,
) -> dict[str, Any]:
    """Orquestra o enriquecimento SIGAA -> Novo Lattes -> OpenAlex -> ORCID."""
    targets = _load_target_docentes(enrich_scope)
    if not targets:
        manifest = {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "enrich_scope": enrich_scope,
            "total_target_docentes": 0,
            "counts": {},
            "coverage_pct": {},
        }
        write_json_cache(MANIFEST_ENRICHMENT_PATH, manifest)
        write_json_cache(ENRICHMENT_INDEX_PATH, {})
        logger.info("Enriquecimento ignorado (--enrich-scope none).")
        return manifest

    logger.info(
        "Iniciando enriquecimento Bronze (escopo=%s, docentes=%d, workers=%d, force=%s)...",
        enrich_scope,
        len(targets),
        max_workers,
        force,
    )

    sigaa_client = RateLimitedHTTPClient(min_interval=0.25, timeout=30.0, max_retries=3)
    lattes_client = RateLimitedHTTPClient(min_interval=0.30, timeout=40.0, max_retries=3)
    openalex_client = RateLimitedHTTPClient(min_interval=0.12, timeout=30.0, max_retries=3)
    orcid_client = RateLimitedHTTPClient(min_interval=0.15, timeout=25.0, max_retries=3)

    ufrn_lookup = _load_or_fetch_ufrn_openalex_authors(openalex_client, force=force)
    ufrn_works_lookup = _load_or_fetch_ufrn_openalex_works(openalex_client, force=force)

    index_map: dict[str, dict[str, Any]] = {}
    counts = {
        "sigaa_ok": 0,
        "lattes_from_sigaa": 0,
        "lattes_from_orcid_fallback": 0,
        "lattes_api_ok": 0,
        "orcid_found": 0,
        "openalex_matched_orcid": 0,
        "openalex_matched_name": 0,
        "orcid_urls_found": 0,
    }

    def _process_docente(doc: dict[str, str]) -> dict[str, Any]:
        siape = doc["siape"]
        nome = doc["nome"]

        # 1. SIGAA Público
        sigaa = _fetch_sigaa_docente(sigaa_client, siape, force=force)
        id_lattes = sigaa.get("id_lattes")
        lattes_match_method = "sigaa_portal" if id_lattes else None
        orcid = sigaa.get("orcid")

        # 2. Novo Lattes (quando já temos id_lattes do SIGAA)
        lattes_data: dict[str, Any] | None = None
        if id_lattes:
            lattes_data = _fetch_novo_lattes(lattes_client, id_lattes, force=force)
            if lattes_data.get("orcid"):
                orcid = lattes_data["orcid"]

        # 3. OpenAlex (por ORCID exato ou fallback nome + catálogo UFRN I35046152)
        oa = _fetch_openalex(
            openalex_client,
            siape,
            nome,
            orcid,
            force=force,
            ufrn_lookup=ufrn_lookup,
            ufrn_works_lookup=ufrn_works_lookup,
        )
        if not orcid and oa.get("orcid"):
            orcid = oa["orcid"]

        # 4. ORCID Public API (researcher-urls + fallback reverso para Lattes)
        orcid_data = _fetch_orcid_urls(orcid_client, siape, orcid, force=force)
        if not id_lattes and orcid_data.get("lattes_id_from_orcid"):
            id_lattes = orcid_data["lattes_id_from_orcid"]
            lattes_match_method = "orcid_url"
            lattes_data = _fetch_novo_lattes(lattes_client, id_lattes, force=force)
            # Se o Lattes trouxe ORCID diferente/novo e OpenAlex ainda não tinha casado por ORCID:
            if lattes_data.get("orcid") and oa.get("match_method") != "orcid_exact":
                orcid = lattes_data["orcid"]
                oa = _fetch_openalex(
                    openalex_client,
                    siape,
                    nome,
                    orcid,
                    force=True,
                    ufrn_lookup=ufrn_lookup,
                    ufrn_works_lookup=ufrn_works_lookup,
                )

        return {
            "siape": siape,
            "nome": nome,
            "sigaa_ok": sigaa.get("http_status") == 200,
            "id_lattes": id_lattes,
            "lattes_match_method": lattes_match_method,
            "lattes_api_ok": bool(lattes_data and lattes_data.get("http_status") == 200),
            "lattes_data_atualizacao": lattes_data.get("data_atualizacao") if lattes_data else None,
            "orcid": orcid,
            "openalex_matched": bool(oa.get("matched")),
            "openalex_match_method": oa.get("match_method"),
            "openalex_match_confidence": oa.get("match_confidence", 0.0),
            "openalex_author_id": oa.get("openalex_author_id"),
            "orcid_urls_count": len(orcid_data.get("researcher_urls") or []),
            "cache_files": {
                "sigaa": str((SIGAA_CACHE_DIR / f"{siape}.json").relative_to(BRONZE_CACHE_DIR.parent.parent)),
                "lattes": (
                    str((LATTES_CACHE_DIR / f"{id_lattes}.json").relative_to(BRONZE_CACHE_DIR.parent.parent))
                    if id_lattes
                    else None
                ),
                "openalex": str((OPENALEX_CACHE_DIR / f"{siape}.json").relative_to(BRONZE_CACHE_DIR.parent.parent)),
                "orcid": str((ORCID_CACHE_DIR / f"{siape}.json").relative_to(BRONZE_CACHE_DIR.parent.parent)),
            },
        }

    try:
        with ThreadPoolExecutor(max_workers=max_workers) as pool:
            futures = {pool.submit(_process_docente, d): d["siape"] for d in targets}
            done_n = 0
            for fut in as_completed(futures):
                rec = fut.result()
                done_n += 1
                index_map[rec["siape"]] = rec
                if rec["sigaa_ok"]:
                    counts["sigaa_ok"] += 1
                if rec["lattes_match_method"] == "sigaa_portal":
                    counts["lattes_from_sigaa"] += 1
                elif rec["lattes_match_method"] == "orcid_url":
                    counts["lattes_from_orcid_fallback"] += 1
                if rec["lattes_api_ok"]:
                    counts["lattes_api_ok"] += 1
                if rec["orcid"]:
                    counts["orcid_found"] += 1
                if rec["openalex_matched"]:
                    if rec["openalex_match_method"] == "orcid_exact":
                        counts["openalex_matched_orcid"] += 1
                    else:
                        counts["openalex_matched_name"] += 1
                if rec["orcid_urls_count"] > 0:
                    counts["orcid_urls_found"] += 1
                log_step = 50 if len(targets) > 200 else 15
                if done_n % log_step == 0 or done_n == len(targets):
                    logger.info(
                        "Progresso enriquecimento: %d/%d (Lattes OK=%d, ORCID=%d, OpenAlex=%d)",
                        done_n,
                        len(targets),
                        counts["lattes_api_ok"],
                        counts["orcid_found"],
                        counts["openalex_matched_orcid"] + counts["openalex_matched_name"],
                    )
    finally:
        sigaa_client.close()
        lattes_client.close()
        openalex_client.close()
        orcid_client.close()

    total = len(targets)
    lattes_total = counts["lattes_from_sigaa"] + counts["lattes_from_orcid_fallback"]
    openalex_total = counts["openalex_matched_orcid"] + counts["openalex_matched_name"]
    counts["lattes_total"] = lattes_total
    counts["openalex_total"] = openalex_total

    coverage_pct = {
        "sigaa_ok_pct": round(100.0 * counts["sigaa_ok"] / total, 2),
        "lattes_mapped_pct": round(100.0 * lattes_total / total, 2),
        "lattes_api_ok_pct": round(100.0 * counts["lattes_api_ok"] / total, 2),
        "orcid_pct": round(100.0 * counts["orcid_found"] / total, 2),
        "openalex_pct": round(100.0 * openalex_total / total, 2),
    }

    ref_rec = index_map.get(EAJ_REFERENCE_SIAPE)
    reference_check = {
        "siape": EAJ_REFERENCE_SIAPE,
        "expected_id_lattes": EAJ_REFERENCE_LATTES,
        "found_in_scope": ref_rec is not None,
        "id_lattes_match": bool(ref_rec and ref_rec.get("id_lattes") == EAJ_REFERENCE_LATTES),
        "lattes_api_ok": bool(ref_rec and ref_rec.get("lattes_api_ok")),
        "orcid": ref_rec.get("orcid") if ref_rec else None,
        "openalex_matched": bool(ref_rec and ref_rec.get("openalex_matched")),
    }

    existing_index = read_json_cache(ENRICHMENT_INDEX_PATH)
    merged_index = dict(existing_index) if isinstance(existing_index, dict) else {}
    merged_index.update(index_map)
    effective_scope = "all" if len(merged_index) >= 1000 else enrich_scope

    manifest = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "enrich_scope": effective_scope,
        "last_run_scope": enrich_scope,
        "janela_inicio": JANELA_INICIO,
        "janela_fim": JANELA_FIM,
        "total_target_docentes": total,
        "total_cached_index": len(merged_index),
        "counts": counts,
        "coverage_pct": coverage_pct,
        "reference_check": reference_check,
        "compliance_note": (
            "Coleta ética restrita a endpoints públicos sem CAPTCHA "
            "(SIGAA público, Novo Lattes GET por id16, OpenAlex Polite Pool, ORCID Public API). "
            "Endpoint busca-curriculo/cv-list (reCAPTCHA v3) nunca é chamado."
        ),
    }
    write_json_cache(ENRICHMENT_INDEX_PATH, merged_index)
    write_json_cache(MANIFEST_ENRICHMENT_PATH, manifest)
    logger.info(
        "Enriquecimento concluído (%s): %d docentes | Lattes=%d (%.1f%%) | ORCID=%d (%.1f%%) | OpenAlex=%d (%.1f%%)",
        enrich_scope,
        total,
        counts["lattes_api_ok"],
        coverage_pct["lattes_api_ok_pct"],
        counts["orcid_found"],
        coverage_pct["orcid_pct"],
        openalex_total,
        coverage_pct["openalex_pct"],
    )
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description="Enriquecimento Bronze (SIGAA, Novo Lattes, OpenAlex, ORCID)")
    parser.add_argument(
        "--enrich-scope",
        choices=("eaj", "all", "none"),
        default="eaj",
        help="Escopo de docentes a enriquecer (default: eaj)",
    )
    parser.add_argument("--force", action="store_true", help="Ignora cache local e reconsulta APIs")
    parser.add_argument("--max-workers", type=int, default=3, help="Workers concorrentes (default: 3)")
    args = parser.parse_args()
    run_bronze_enrichment(
        enrich_scope=args.enrich_scope,
        force=args.force,
        max_workers=args.max_workers,
    )


if __name__ == "__main__":
    main()
