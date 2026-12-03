"""Utilitários de limpeza de texto, parsing e cliente HTTP ético com cache."""

from __future__ import annotations

import json
import logging
import re
import ssl
import threading
import time
import unicodedata
from pathlib import Path
from typing import Any

import httpx
import truststore

logger = logging.getLogger(__name__)

_LATTES_ID_RE = re.compile(r"lattes\.cnpq\.br/(\d{16})", re.IGNORECASE)
_SIGAA_CURRICULO_ID_RE = re.compile(r'"numeroidentificador"\s*:\s*"(\d{16})"', re.IGNORECASE)
_SIGAA_PHOTO_RE = re.compile(
    r'class=["\']foto_professor["\'][^>]*>.*?<img[^>]+src=["\']([^"\']+)["\']',
    re.IGNORECASE | re.DOTALL,
)
_LATTES_KCODE_RE = re.compile(r"[?&]id=(K[0-9A-Z]{8,12})\b", re.IGNORECASE)
_ORCID_RE = re.compile(r"\b(\d{4}-\d{4}-\d{4}-\d{3}[0-9X])\b", re.IGNORECASE)
_WHITESPACE_RE = re.compile(r"\s+")
_TRIPLE_QUOTE_RE = re.compile(r'^"{2,3}|"{2,3}$')


def strip_triple_quotes(value: str | None) -> str:
    """Remove aspas duplas/triplas excedentes presentes em CSVs da UFRN."""
    if value is None:
        return ""
    s = str(value).strip()
    while len(s) >= 2 and s[0] == '"' and s[-1] == '"':
        s = s[1:-1].strip()
    return _TRIPLE_QUOTE_RE.sub("", s).strip()


def clean_str(value: str | None) -> str:
    """Normaliza espaços laterais (padding CHAR(N)) e aspas excedentes."""
    return strip_triple_quotes(value)


def norm_name(value: str | None) -> str:
    """Normaliza nome para junção: sem acentos, maiúsculo e espaços colapsados."""
    if not value:
        return ""
    cleaned = strip_triple_quotes(value)
    decomposed = unicodedata.normalize("NFKD", cleaned.upper())
    no_accents = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return _WHITESPACE_RE.sub(" ", no_accents).strip()


def parse_br_float(value: Any) -> float | None:
    """Converte número em formato BR ('1308,79') ou US ('9.17') para float."""
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    s = strip_triple_quotes(str(value))
    if not s or s.lower() in {"null", "none", "nan", "-"}:
        return None
    # Trata milhar + decimal BR (ex: "1.234,56") e decimal BR simples ("1308,79")
    if "," in s and "." in s:
        s = s.replace(".", "").replace(",", ".")
    elif "," in s:
        s = s.replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


def parse_int(value: Any) -> int | None:
    """Converte strings como '2022', '2022.0' ou '\"2022\"' para int."""
    f = parse_br_float(value)
    if f is None:
        return None
    return int(round(f))


def extract_lattes_id(text: str | None) -> str | None:
    """Extrai o identificador Lattes de 16 dígitos a partir de texto ou HTML."""
    if not text:
        return None
    match = _LATTES_ID_RE.search(text)
    return match.group(1) if match else None


def extract_lattes_id_from_sigaa(html: str | None) -> tuple[str | None, str | None]:
    """Extrai o ID Lattes de 16 dígitos do SIGAA via link direto ou JSON `var curriculo`."""
    if not html:
        return None, None
    id_link = extract_lattes_id(html)
    if id_link:
        return id_link, "sigaa_link"
    match_json = _SIGAA_CURRICULO_ID_RE.search(html)
    if match_json:
        return match_json.group(1), "sigaa_curriculo_json"
    return None, None


def extract_sigaa_photo_url(html: str | None) -> str | None:
    """Extrai a URL pública da foto do docente no SIGAA (ignorando placeholder `no_picture.png`)."""
    if not html:
        return None
    match = _SIGAA_PHOTO_RE.search(html)
    if not match:
        return None
    src = match.group(1).strip()
    if not src.startswith(("http://", "https://")) or "no_picture" in src.lower():
        return None
    return src


def extract_lattes_kcode(html: str | None) -> str | None:
    """Extrai o código legado `K...` do link buscatextual.cnpq.br para fallback de foto."""
    if not html:
        return None
    match = _LATTES_KCODE_RE.search(html)
    return match.group(1) if match else None


def extract_orcid(text: str | None) -> str | None:
    """Extrai ORCID normalizado (0000-0000-0000-000X) de URL ou string."""
    if not text:
        return None
    match = _ORCID_RE.search(text)
    return match.group(1).upper() if match else None


def clean_social_url(url: str | None) -> str | None:
    """Higieniza URLs de redes sociais (remove sufixos ';,', '.', espaços)."""
    if not url:
        return None
    cleaned = strip_triple_quotes(url).strip(" ;,.\t\r\n")
    if not cleaned:
        return None
    # Alguns registros no Lattes trazem múltiplas URLs separadas por ';' ou ','
    for sep in (";", " "):
        if sep in cleaned:
            cleaned = cleaned.split(sep, 1)[0].strip(" ;,.")
    if not cleaned:
        return None
    if not cleaned.startswith(("http://", "https://")):
        if "." in cleaned and not cleaned.startswith("/"):
            cleaned = f"https://{cleaned}"
        else:
            return None
    return cleaned


_PUBLIC_CHANNEL_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("GitHub", re.compile(r"https?://(?:www\.)?github\.com/[A-Za-z0-9_.-]+/?", re.IGNORECASE)),
    ("YouTube", re.compile(r"https?://(?:www\.)?youtube\.com/(?:@[A-Za-z0-9_.-]+|channel/[A-Za-z0-9_-]+|c/[A-Za-z0-9_.-]+)/?", re.IGNORECASE)),
    ("LinkedIn", re.compile(r"https?://(?:[a-z]{2,3}\.)?linkedin\.com/in/[A-Za-z0-9_%.-]+/?", re.IGNORECASE)),
]


def extract_public_links_from_text(text: str | None) -> list[dict[str, str]]:
    """Extrai links públicos autodeclarados (GitHub/YouTube/LinkedIn) de texto livre."""
    if not text:
        return []
    found: list[dict[str, str]] = []
    seen: set[str] = set()
    for label, pattern in _PUBLIC_CHANNEL_PATTERNS:
        for match in pattern.finditer(text):
            url = clean_social_url(match.group(0))
            if url and url.lower() not in seen:
                seen.add(url.lower())
                found.append({"nome": label, "url": url})
    return found


def read_json_cache(path: Path) -> Any | None:
    """Lê arquivo JSON de cache se existir e for válido."""
    if not path.exists() or path.stat().st_size == 0:
        return None
    try:
        with path.open("r", encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, json.JSONDecodeError):
        return None


def write_json_cache(path: Path, data: Any) -> None:
    """Grava arquivo JSON de forma atômica (temp + rename) criando diretórios."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(path.suffix + ".tmp")
    with tmp_path.open("w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)
    tmp_path.replace(path)


class RateLimitedHTTPClient:
    """Cliente HTTP síncrono thread-safe com rate-limit gentil e backoff exponencial."""

    def __init__(
        self,
        min_interval: float = 0.25,
        timeout: float = 30.0,
        max_retries: int = 3,
        user_agent: str = "RankingDocentesUFRN/1.0 (Academic Data Science Project; UFRN)",
    ) -> None:
        self.min_interval = min_interval
        self.max_retries = max_retries
        self._lock = threading.Lock()
        self._last_request_ts = 0.0
        self._client = httpx.Client(
            timeout=httpx.Timeout(timeout),
            follow_redirects=True,
            verify=truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT),
            headers={"User-Agent": user_agent},
            limits=httpx.Limits(max_connections=10, max_keepalive_connections=6),
        )

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> RateLimitedHTTPClient:
        return self

    def __exit__(self, *args: object) -> None:
        self.close()

    def _wait_slot(self) -> None:
        if self.min_interval <= 0:
            return
        with self._lock:
            now = time.monotonic()
            elapsed = now - self._last_request_ts
            if elapsed < self.min_interval:
                time.sleep(self.min_interval - elapsed)
            self._last_request_ts = time.monotonic()

    def get(
        self,
        url: str,
        params: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
    ) -> httpx.Response:
        last_exc: Exception | None = None
        for attempt in range(self.max_retries):
            self._wait_slot()
            try:
                resp = self._client.get(url, params=params, headers=headers)
                if resp.status_code in (429, 500, 502, 503, 504):
                    retry_after = resp.headers.get("Retry-After")
                    if resp.status_code == 429 and retry_after and retry_after.isdigit() and int(retry_after) > 30:
                        logger.warning(
                            "HTTP 429 com cota diária esgotada em %s (Retry-After=%ss); encerrando retries.",
                            url,
                            retry_after,
                        )
                        return resp
                    wait_s = min(2.0**attempt * 1.5, 15.0)
                    if retry_after and retry_after.isdigit():
                        wait_s = min(max(wait_s, float(retry_after)), 15.0)
                    logger.warning(
                        "HTTP %s em %s (tentativa %d/%d); aguardando %.1fs",
                        resp.status_code,
                        url,
                        attempt + 1,
                        self.max_retries,
                        wait_s,
                    )
                    time.sleep(wait_s)
                    continue
                return resp
            except (httpx.TimeoutException, httpx.TransportError) as exc:
                last_exc = exc
                wait_s = min(2.0**attempt * 1.5, 15.0)
                logger.warning(
                    "Erro de rede em %s (%s, tentativa %d/%d); aguardando %.1fs",
                    url,
                    exc,
                    attempt + 1,
                    self.max_retries,
                    wait_s,
                )
                time.sleep(wait_s)
        if last_exc is not None:
            raise last_exc
        return resp  # type: ignore[possibly-undefined]

    def get_json(
        self,
        url: str,
        params: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
    ) -> tuple[int, Any | None]:
        resp = self.get(url, params=params, headers=headers)
        if resp.status_code != 200 or not resp.content:
            return resp.status_code, None
        try:
            return resp.status_code, resp.json()
        except ValueError:
            return resp.status_code, None

    def download_file(self, url: str, dest: Path, force: bool = False) -> tuple[bool, int]:
        """Baixa arquivo via streaming; retorna (downloaded, size_bytes)."""
        if not force and dest.exists() and dest.stat().st_size > 0:
            return False, dest.stat().st_size
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = dest.with_suffix(dest.suffix + ".part")
        last_exc: Exception | None = None
        for attempt in range(self.max_retries):
            self._wait_slot()
            try:
                with self._client.stream("GET", url) as resp:
                    if resp.status_code in (429, 500, 502, 503, 504):
                        wait_s = min(2.0**attempt * 2.0, 20.0)
                        time.sleep(wait_s)
                        continue
                    resp.raise_for_status()
                    with tmp_path.open("wb") as fh:
                        for chunk in resp.iter_bytes(chunk_size=131072):
                            fh.write(chunk)
                tmp_path.replace(dest)
                return True, dest.stat().st_size
            except (httpx.HTTPError, OSError) as exc:
                last_exc = exc
                if tmp_path.exists():
                    tmp_path.unlink(missing_ok=True)
                wait_s = min(2.0**attempt * 2.0, 20.0)
                logger.warning(
                    "Falha ao baixar %s (%s, tentativa %d/%d); aguardando %.1fs",
                    url,
                    exc,
                    attempt + 1,
                    self.max_retries,
                    wait_s,
                )
                time.sleep(wait_s)
        raise RuntimeError(f"Falha definitiva ao baixar {url}: {last_exc}")
