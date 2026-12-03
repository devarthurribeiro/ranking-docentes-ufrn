"""Gera o Documento PDF Completo de Estudo do Grupo (Capa e Folha de Rosto ABNT UFRN/EAJ).

Lê dinamicamente os dados reais do projeto (`data/gold/validacao_estatistica.json`,
`data/gold/ranking_docentes_ufrn.db`, `data/bronze/manifest_*.json` e screenshots
reais em `docs/assets/screenshots/`), monta um HTML/CSS editorial nas cores da UFRN
e renderiza o PDF final em `docs/entrega/guia_estudo_ranking_docentes_ufrn.pdf`
via Google Chrome Headless.
"""

from __future__ import annotations

import base64
import html
import json
import re
import sqlite3
import subprocess
import tempfile
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
DB_PATH = DATA_DIR / "gold" / "ranking_docentes_ufrn.db"
VALIDACAO_PATH = DATA_DIR / "gold" / "validacao_estatistica.json"
MANIFEST_UFRN_PATH = DATA_DIR / "bronze" / "manifest_ufrn.json"
MANIFEST_ENRICH_PATH = DATA_DIR / "bronze" / "manifest_enrichment.json"
SCREENSHOTS_DIR = PROJECT_ROOT / "docs" / "assets" / "screenshots"
OUTPUT_PDF = PROJECT_ROOT / "docs" / "entrega" / "guia_estudo_ranking_docentes_ufrn.pdf"
CHROME_BIN = Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")


def _fmt_br(val: float | int | None, dec: int = 2) -> str:
    if val is None:
        return "—"
    if isinstance(val, int):
        return f"{val:,}".replace(",", ".")
    return f"{val:,.{dec}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _img_data_uri(path: Path) -> str:
    raw = path.read_bytes()
    b64 = base64.b64encode(raw).decode("ascii")
    return f"data:image/png;base64,{b64}"


def _load_real_context() -> dict[str, Any]:
    val = json.loads(VALIDACAO_PATH.read_text(encoding="utf-8"))
    m_ufrn = json.loads(MANIFEST_UFRN_PATH.read_text(encoding="utf-8"))
    m_enr = json.loads(MANIFEST_ENRICH_PATH.read_text(encoding="utf-8"))

    con = sqlite3.connect(str(DB_PATH))
    con.row_factory = sqlite3.Row
    try:
        josenalde = dict(
            con.execute("SELECT * FROM vw_ranking_atual WHERE siape = '1375337'").fetchone()
        )
        josenalde_selos = [
            r[0]
            for r in con.execute(
                """
                SELECT s.nome FROM docente_selo ds
                JOIN dim_selo s ON s.selo_codigo = ds.selo_codigo
                WHERE ds.siape = '1375337'
                ORDER BY s.nome
                """
            ).fetchall()
        ]
        top_centros = [
            dict(r)
            for r in con.execute(
                """
                SELECT u.sigla, u.nome_unidade, a.qtd_docentes_ativos, a.qtd_docentes_elegiveis,
                       a.score_medio, a.score_mediano, a.qtd_5_estrelas, a.is_eaj
                FROM agg_unidade_metricas a
                JOIN dim_unidade u ON u.id_unidade = a.id_unidade
                WHERE a.is_centro = 1 AND a.qtd_docentes_elegiveis >= 20
                ORDER BY a.score_medio DESC
                LIMIT 10
                """
            ).fetchall()
        ]
        eaj_centro = dict(
            con.execute(
                """
                SELECT u.sigla, u.nome_unidade, a.qtd_docentes_ativos, a.qtd_docentes_elegiveis,
                       a.score_medio, a.score_mediano, a.qtd_5_estrelas, a.qtd_4_estrelas,
                       a.qtd_3_estrelas, a.qtd_2_estrelas, a.qtd_1_estrela, a.qtd_enriquecidos_lattes
                FROM agg_unidade_metricas a
                JOIN dim_unidade u ON u.id_unidade = a.id_unidade
                WHERE u.id_unidade = 351
                """
            ).fetchone()
        )
        selos_catalogo = [
            dict(r)
            for r in con.execute(
                """
                SELECT s.selo_codigo, s.nome, s.categoria, s.criterio_regra,
                       COUNT(ds.siape) AS qtd_docentes
                FROM dim_selo s
                LEFT JOIN docente_selo ds ON ds.selo_codigo = s.selo_codigo
                GROUP BY s.selo_codigo, s.nome, s.categoria, s.criterio_regra
                ORDER BY qtd_docentes DESC, s.nome
                """
            ).fetchall()
        ]
        table_counts = {}
        for tbl in (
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
            "fts_docente",
            "fts_componente",
        ):
            table_counts[tbl] = int(con.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0])
        centros_mapeados = int(
            con.execute("SELECT COUNT(*) FROM dim_docente WHERE id_centro IS NOT NULL").fetchone()[0]
        )
    finally:
        con.close()

    return {
        "val": val,
        "m_ufrn": m_ufrn,
        "m_enr": m_enr,
        "josenalde": josenalde,
        "josenalde_selos": josenalde_selos,
        "top_centros": top_centros,
        "eaj_centro": eaj_centro,
        "selos_catalogo": selos_catalogo,
        "table_counts": table_counts,
        "centros_mapeados": centros_mapeados,
        "db_size_mb": round(DB_PATH.stat().st_size / (1024 * 1024), 2),
    }


def _svg_medallion_pipeline() -> str:
    return """
    <svg viewBox="0 0 820 225" width="100%" xmlns="http://www.w3.org/2000/svg" style="display:block;margin:10px 0;">
      <defs>
        <marker id="arr" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
          <path d="M 0 1 L 10 5 L 0 9 z" fill="#0077C8"/>
        </marker>
      </defs>
      <!-- Fontes -->
      <rect x="6" y="14" width="172" height="196" rx="10" fill="#F0F6FC" stroke="#003B73" stroke-width="1.5"/>
      <rect x="6" y="14" width="172" height="28" rx="10" fill="#003B73"/>
      <rect x="6" y="30" width="172" height="12" fill="#003B73"/>
      <text x="92" y="32" text-anchor="middle" fill="#FFFFFF" font-size="11" font-weight="700" font-family="Arial">FONTES ABERTAS</text>
      <rect x="16" y="52" width="152" height="36" rx="6" fill="#FFFFFF" stroke="#BBD3EB"/>
      <text x="92" y="67" text-anchor="middle" fill="#082447" font-size="10" font-weight="700" font-family="Arial">dados.ufrn.br (CKAN)</text>
      <text x="92" y="80" text-anchor="middle" fill="#475569" font-size="8.5" font-family="Arial">17 datasets · 33 CSVs · 769,7 MB</text>
      <rect x="16" y="96" width="152" height="36" rx="6" fill="#FFFFFF" stroke="#BBD3EB"/>
      <text x="92" y="111" text-anchor="middle" fill="#082447" font-size="10" font-weight="700" font-family="Arial">SIGAA + Novo Lattes REST</text>
      <text x="92" y="124" text-anchor="middle" fill="#475569" font-size="8.5" font-family="Arial">SIAPE → id16 · zero CAPTCHA</text>
      <rect x="16" y="140" width="152" height="36" rx="6" fill="#FFFFFF" stroke="#BBD3EB"/>
      <text x="92" y="155" text-anchor="middle" fill="#082447" font-size="10" font-weight="700" font-family="Arial">OpenAlex + ORCID APIs</text>
      <text x="92" y="168" text-anchor="middle" fill="#475569" font-size="8.5" font-family="Arial">UFRN I35046152 · is_oa · URLs</text>
      <text x="92" y="198" text-anchor="middle" fill="#0077C8" font-size="8.5" font-weight="700" font-family="Arial">Coleta ética + cache local</text>

      <!-- Seta 1 -->
      <line x1="178" y1="112" x2="206" y2="112" stroke="#0077C8" stroke-width="2" marker-end="url(#arr)"/>

      <!-- Bronze -->
      <rect x="210" y="14" width="132" height="196" rx="10" fill="#FFF9EC" stroke="#D99B00" stroke-width="1.5"/>
      <rect x="210" y="14" width="132" height="28" rx="10" fill="#B47B00"/>
      <rect x="210" y="30" width="132" height="12" fill="#B47B00"/>
      <text x="276" y="32" text-anchor="middle" fill="#FFFFFF" font-size="11" font-weight="700" font-family="Arial">1. BRONZE</text>
      <text x="276" y="64" text-anchor="middle" fill="#082447" font-size="9.5" font-weight="700" font-family="Arial">Ingestão Imutável</text>
      <text x="276" y="84" text-anchor="middle" fill="#475569" font-size="8.5" font-family="Arial">• bronze_ufrn.py</text>
      <text x="276" y="100" text-anchor="middle" fill="#475569" font-size="8.5" font-family="Arial">• bronze_enrichment.py</text>
      <text x="276" y="116" text-anchor="middle" fill="#475569" font-size="8.5" font-family="Arial">• Detecção 120 EAJ</text>
      <text x="276" y="132" text-anchor="middle" fill="#475569" font-size="8.5" font-family="Arial">• Manifestos JSON</text>
      <text x="276" y="148" text-anchor="middle" fill="#475569" font-size="8.5" font-family="Arial">• Cache SIGAA/Lattes</text>
      <text x="276" y="164" text-anchor="middle" fill="#475569" font-size="8.5" font-family="Arial">• OpenAlex + ORCID</text>
      <text x="276" y="196" text-anchor="middle" fill="#926300" font-size="8.5" font-weight="700" font-family="Arial">data/bronze/**</text>

      <!-- Seta 2 -->
      <line x1="342" y1="112" x2="370" y2="112" stroke="#0077C8" stroke-width="2" marker-end="url(#arr)"/>

      <!-- Silver -->
      <rect x="374" y="14" width="136" height="196" rx="10" fill="#F0F9FF" stroke="#0284C7" stroke-width="1.5"/>
      <rect x="374" y="14" width="136" height="28" rx="10" fill="#0284C7"/>
      <rect x="374" y="30" width="136" height="12" fill="#0284C7"/>
      <text x="442" y="32" text-anchor="middle" fill="#FFFFFF" font-size="11" font-weight="700" font-family="Arial">2. SILVER (DuckDB)</text>
      <text x="442" y="64" text-anchor="middle" fill="#082447" font-size="9.5" font-weight="700" font-family="Arial">Limpeza &amp; Bridge</text>
      <text x="442" y="84" text-anchor="middle" fill="#475569" font-size="8.5" font-family="Arial">• TRIM / Aspas / RFC-4180</text>
      <text x="442" y="100" text-anchor="middle" fill="#475569" font-size="8.5" font-family="Arial">• Rateio em codocência</text>
      <text x="442" y="116" text-anchor="middle" fill="#475569" font-size="8.5" font-family="Arial">• Árvore Depto → Centro</text>
      <text x="442" y="132" text-anchor="middle" fill="#475569" font-size="8.5" font-family="Arial">• 5.453 pontes de IDs</text>
      <text x="442" y="148" text-anchor="middle" fill="#475569" font-size="8.5" font-family="Arial">• Desambiguação homôn.</text>
      <text x="442" y="164" text-anchor="middle" fill="#475569" font-size="8.5" font-family="Arial">• Parse /indicadores/painel</text>
      <text x="442" y="196" text-anchor="middle" fill="#0369A1" font-size="8.5" font-weight="700" font-family="Arial">data/silver/*.parquet</text>

      <!-- Seta 3 -->
      <line x1="510" y1="112" x2="538" y2="112" stroke="#0077C8" stroke-width="2" marker-end="url(#arr)"/>

      <!-- Gold -->
      <rect x="542" y="14" width="136" height="196" rx="10" fill="#EEF2FF" stroke="#4F46E5" stroke-width="1.5"/>
      <rect x="542" y="14" width="136" height="28" rx="10" fill="#4338CA"/>
      <rect x="542" y="30" width="136" height="12" fill="#4338CA"/>
      <text x="610" y="32" text-anchor="middle" fill="#FFFFFF" font-size="11" font-weight="700" font-family="Arial">3. GOLD &amp; SCORE</text>
      <text x="610" y="64" text-anchor="middle" fill="#082447" font-size="9.5" font-weight="700" font-family="Arial">Estatística &amp; Carga</text>
      <text x="610" y="84" text-anchor="middle" fill="#475569" font-size="8.5" font-family="Arial">• Shrinkage Bayes (m=30)</text>
      <text x="610" y="100" text-anchor="middle" fill="#475569" font-size="8.5" font-family="Arial">• Operador Φc (60 / 40)</text>
      <text x="610" y="116" text-anchor="middle" fill="#475569" font-size="8.5" font-family="Arial">• Fusão MAX sem dupl.</text>
      <text x="610" y="132" text-anchor="middle" fill="#475569" font-size="8.5" font-family="Arial">• 1★–5★ + 9 Selos</text>
      <text x="610" y="148" text-anchor="middle" fill="#475569" font-size="8.5" font-family="Arial">• Spearman + Kendall τ</text>
      <text x="610" y="164" text-anchor="middle" fill="#475569" font-size="8.5" font-family="Arial">• SQLite 37,6 MB + FTS5</text>
      <text x="610" y="196" text-anchor="middle" fill="#3730A3" font-size="8.5" font-weight="700" font-family="Arial">ranking_docentes_ufrn.db</text>

      <!-- Seta 4 -->
      <line x1="678" y1="112" x2="704" y2="112" stroke="#0077C8" stroke-width="2" marker-end="url(#arr)"/>

      <!-- Serving -->
      <rect x="708" y="14" width="106" height="196" rx="10" fill="#ECFDF5" stroke="#059669" stroke-width="1.5"/>
      <rect x="708" y="14" width="106" height="28" rx="10" fill="#047857"/>
      <rect x="708" y="30" width="106" height="12" fill="#047857"/>
      <text x="761" y="32" text-anchor="middle" fill="#FFFFFF" font-size="11" font-weight="700" font-family="Arial">4. SISTEMA</text>
      <text x="761" y="70" text-anchor="middle" fill="#082447" font-size="9.5" font-weight="700" font-family="Arial">FastAPI</text>
      <text x="761" y="84" text-anchor="middle" fill="#475569" font-size="8.5" font-family="Arial">REST /api/v1/*</text>
      <text x="761" y="98" text-anchor="middle" fill="#475569" font-size="8.5" font-family="Arial">SQLite read-only</text>
      <line x1="720" y1="112" x2="802" y2="112" stroke="#A7F3D0" stroke-width="1"/>
      <text x="761" y="132" text-anchor="middle" fill="#082447" font-size="9.5" font-weight="700" font-family="Arial">React + Vite</text>
      <text x="761" y="146" text-anchor="middle" fill="#475569" font-size="8.5" font-family="Arial">6 telas UFRN</text>
      <text x="761" y="160" text-anchor="middle" fill="#475569" font-size="8.5" font-family="Arial">Recharts + Sim.</text>
      <text x="761" y="196" text-anchor="middle" fill="#047857" font-size="8.5" font-weight="700" font-family="Arial">uvicorn :8000</text>
    </svg>
    """


def _svg_der_schema(table_counts: dict[str, int]) -> str:
    tc = table_counts
    return f"""
    <svg viewBox="0 0 820 355" width="100%" xmlns="http://www.w3.org/2000/svg" style="display:block;margin:8px 0;">
      <rect x="2" y="2" width="816" height="351" rx="10" fill="#F8FAFC" stroke="#DCE6F2" stroke-width="1.2"/>
      <!-- Linhas de relacionamento -->
      <line x1="190" y1="72" x2="295" y2="72" stroke="#64748B" stroke-width="1.4"/>
      <line x1="190" y1="190" x2="295" y2="120" stroke="#64748B" stroke-width="1.2" stroke-dasharray="4,3"/>
      <line x1="485" y1="75" x2="575" y2="75" stroke="#0077C8" stroke-width="1.8"/>
      <line x1="485" y1="95" x2="575" y2="145" stroke="#0077C8" stroke-width="1.4"/>
      <line x1="485" y1="115" x2="575" y2="210" stroke="#0077C8" stroke-width="1.4"/>
      <line x1="485" y1="130" x2="575" y2="275" stroke="#0077C8" stroke-width="1.4"/>
      <line x1="390" y1="168" x2="390" y2="205" stroke="#0077C8" stroke-width="1.6"/>
      <line x1="190" y1="265" x2="295" y2="265" stroke="#64748B" stroke-width="1.4"/>
      <line x1="485" y1="265" x2="575" y2="210" stroke="#D99B00" stroke-width="1.4"/>
      <line x1="100" y1="116" x2="100" y2="150" stroke="#64748B" stroke-width="1.4"/>
      <line x1="690" y1="116" x2="690" y2="125" stroke="#0077C8" stroke-width="1.4"/>

      <!-- Coluna Esquerda: Dimensoes Auxiliares -->
      <rect x="18" y="22" width="172" height="94" rx="8" fill="#FFFFFF" stroke="#003B73" stroke-width="1.5"/>
      <rect x="18" y="22" width="172" height="22" rx="8" fill="#003B73"/>
      <rect x="18" y="34" width="172" height="10" fill="#003B73"/>
      <text x="104" y="37" text-anchor="middle" fill="#FFF" font-size="10" font-weight="700" font-family="Arial">dim_unidade ({_fmt_br(tc['dim_unidade'])})</text>
      <text x="26" y="59" fill="#082447" font-size="8.5" font-weight="700" font-family="Arial">PK id_unidade</text>
      <text x="26" y="72" fill="#475569" font-size="8.5" font-family="Arial">FK id_unidade_pai, id_centro</text>
      <text x="26" y="85" fill="#475569" font-size="8.5" font-family="Arial">sigla, nome_unidade, tipo</text>
      <text x="26" y="98" fill="#0077C8" font-size="8.5" font-weight="700" font-family="Arial">is_centro, is_eaj (351 = EAJ)</text>

      <rect x="18" y="148" width="172" height="72" rx="8" fill="#FFFFFF" stroke="#003B73" stroke-width="1.2"/>
      <rect x="18" y="148" width="172" height="20" rx="8" fill="#1E40AF"/>
      <rect x="18" y="158" width="172" height="10" fill="#1E40AF"/>
      <text x="104" y="162" text-anchor="middle" fill="#FFF" font-size="9.5" font-weight="700" font-family="Arial">agg_unidade_metricas ({_fmt_br(tc['agg_unidade_metricas'])})</text>
      <text x="26" y="182" fill="#082447" font-size="8.5" font-weight="700" font-family="Arial">PK (id_unidade, versao_id)</text>
      <text x="26" y="195" fill="#475569" font-size="8.5" font-family="Arial">score_medio, mediano, P25/P75</text>
      <text x="26" y="208" fill="#475569" font-size="8.5" font-family="Arial">médias 5 pilares, qtd 1★–5★</text>

      <rect x="18" y="236" width="172" height="68" rx="8" fill="#FFFFFF" stroke="#0284C7" stroke-width="1.2"/>
      <rect x="18" y="236" width="172" height="20" rx="8" fill="#0284C7"/>
      <rect x="18" y="246" width="172" height="10" fill="#0284C7"/>
      <text x="104" y="250" text-anchor="middle" fill="#FFF" font-size="9.5" font-weight="700" font-family="Arial">dim_componente ({_fmt_br(tc['dim_componente'])})</text>
      <text x="26" y="270" fill="#082447" font-size="8.5" font-weight="700" font-family="Arial">PK id_componente</text>
      <text x="26" y="283" fill="#475569" font-size="8.5" font-family="Arial">codigo, nome, nivel, modalidade</text>
      <text x="26" y="296" fill="#0284C7" font-size="8.5" font-weight="700" font-family="Arial">+ fts_componente (FTS5)</text>

      <!-- Coluna Central: Nucleo Docente + Governanca -->
      <rect x="295" y="20" width="190" height="148" rx="8" fill="#FFFFFF" stroke="#003B73" stroke-width="2"/>
      <rect x="295" y="20" width="190" height="24" rx="8" fill="#082447"/>
      <rect x="295" y="34" width="190" height="10" fill="#082447"/>
      <text x="390" y="36" text-anchor="middle" fill="#FFF" font-size="10.5" font-weight="700" font-family="Arial">dim_docente ({_fmt_br(tc['dim_docente'])})</text>
      <text x="304" y="58" fill="#082447" font-size="8.5" font-weight="700" font-family="Arial">PK siape · UK id_lattes (16 díg.)</text>
      <text x="304" y="72" fill="#475569" font-size="8.5" font-family="Arial">FK id_unidade_lotacao, id_centro</text>
      <text x="304" y="86" fill="#475569" font-size="8.5" font-family="Arial">nome, formacao, jornada, vinculo</text>
      <text x="304" y="100" fill="#475569" font-size="8.5" font-family="Arial">orcid, openalex_id, resumo_cv</text>
      <text x="304" y="114" fill="#475569" font-size="8.5" font-family="Arial">has_lattes, has_openalex, fonte_prod</text>
      <text x="304" y="128" fill="#0077C8" font-size="8.5" font-weight="700" font-family="Arial">is_eaj, is_elegivel_ranking</text>
      <text x="304" y="142" fill="#475569" font-size="8.5" font-family="Arial">+ docente_id_bridge ({_fmt_br(tc['docente_id_bridge'])})</text>
      <text x="304" y="156" fill="#0284C7" font-size="8.5" font-weight="700" font-family="Arial">+ fts_docente (FTS5)</text>

      <rect x="295" y="205" width="190" height="99" rx="8" fill="#FFFDF5" stroke="#D99B00" stroke-width="1.5"/>
      <rect x="295" y="205" width="190" height="22" rx="8" fill="#B47B00"/>
      <rect x="295" y="217" width="190" height="10" fill="#B47B00"/>
      <text x="390" y="220" text-anchor="middle" fill="#FFF" font-size="9.5" font-weight="700" font-family="Arial">metodologia_versao &amp; dim_selo</text>
      <text x="304" y="241" fill="#082447" font-size="8.5" font-weight="700" font-family="Arial">PK versao_id (v1.0) · 2022–2025</text>
      <text x="304" y="254" fill="#475569" font-size="8.5" font-family="Arial">pesos oficiais, shrinkage_m = 30</text>
      <text x="304" y="267" fill="#475569" font-size="8.5" font-family="Arial">cortes_estrelas, validacao_json</text>
      <text x="304" y="280" fill="#475569" font-size="8.5" font-family="Arial">dim_selo ({tc['dim_selo']} selos positivos)</text>
      <text x="304" y="293" fill="#926300" font-size="8.5" font-weight="700" font-family="Arial">docente_selo ({_fmt_br(tc['docente_selo'])} vínculos)</text>

      <!-- Coluna Direita: Tabelas Fato -->
      <rect x="575" y="20" width="228" height="96" rx="8" fill="#FFFFFF" stroke="#0077C8" stroke-width="2"/>
      <rect x="575" y="20" width="228" height="22" rx="8" fill="#0077C8"/>
      <rect x="575" y="32" width="228" height="10" fill="#0077C8"/>
      <text x="689" y="35" text-anchor="middle" fill="#FFF" font-size="10" font-weight="700" font-family="Arial">fato_score_docente ({_fmt_br(tc['fato_score_docente'])})</text>
      <text x="584" y="56" fill="#082447" font-size="8.5" font-weight="700" font-family="Arial">PK (siape, versao_id)</text>
      <text x="584" y="69" fill="#475569" font-size="8.5" font-family="Arial">score_final, estrelas (1..5), ranks</text>
      <text x="584" y="82" fill="#475569" font-size="8.5" font-family="Arial">5 notas score_* + 5 contrib_*</text>
      <text x="584" y="95" fill="#475569" font-size="8.5" font-family="Arial">~35 KPIs brutos UFRN + Lattes + OpenAlex</text>
      <text x="584" y="108" fill="#0077C8" font-size="8.5" font-weight="700" font-family="Arial">cobertura_dados_pct, pilares_acima_60</text>

      <rect x="575" y="128" width="228" height="52" rx="8" fill="#FFFFFF" stroke="#6366F1" stroke-width="1.2"/>
      <text x="584" y="145" fill="#4338CA" font-size="9.5" font-weight="700" font-family="Arial">fato_avaliacao_semestral ({_fmt_br(tc['fato_avaliacao_semestral'])})</text>
      <text x="584" y="159" fill="#475569" font-size="8.3" font-family="Arial">PK (siape, ano, periodo) · série 2013–2026.1</text>
      <text x="584" y="171" fill="#475569" font-size="8.3" font-family="Arial">médias/DPs ponderados, bruta vs. bayesiana</text>

      <rect x="575" y="190" width="228" height="52" rx="8" fill="#FFFFFF" stroke="#0EA5E9" stroke-width="1.2"/>
      <text x="584" y="207" fill="#0369A1" font-size="9.5" font-weight="700" font-family="Arial">fato_turma_docente ({_fmt_br(tc['fato_turma_docente'])})</text>
      <text x="584" y="221" fill="#475569" font-size="8.3" font-family="Arial">PK (id_turma, siape) · FK id_componente</text>
      <text x="584" y="233" fill="#475569" font-size="8.3" font-family="Arial">ch_dedicada, is_codocencia, discentes_rateado</text>

      <rect x="575" y="252" width="228" height="52" rx="8" fill="#FFFFFF" stroke="#10B981" stroke-width="1.2"/>
      <text x="583" y="269" fill="#047857" font-size="8.6" font-weight="700" font-family="Arial">fato_producao_anual ({_fmt_br(tc['fato_producao_anual'])}) &amp; destaques ({_fmt_br(tc['fato_atividade_destaque'])})</text>
      <text x="584" y="283" fill="#475569" font-size="8.3" font-family="Arial">séries anuais 2022–2025 (SIGAA + Lattes + OpenAlex)</text>
      <text x="584" y="295" fill="#475569" font-size="8.3" font-family="Arial">+ evidências rastreáveis com URL/DOI por pilar</text>

      <!-- Barra inferior de Views Analiticas -->
      <rect x="18" y="316" width="785" height="28" rx="6" fill="#E6F1FA" stroke="#0077C8" stroke-width="1"/>
      <text x="410" y="334" text-anchor="middle" fill="#082447" font-size="9.2" font-weight="700" font-family="Arial">3 VIEWS ANALÍTICAS:  vw_ranking_atual (Ranking / Comparador)   ·   vw_componente_docentes (Disciplinas)   ·   vw_metodologia_distribuicao (Histograma)</text>
    </svg>
    """


def _svg_star_distribution(dist: dict[str, int], total: int) -> str:
    colors = {"5": "#D99B00", "4": "#0077C8", "3": "#0EA5E9", "2": "#64748B", "1": "#94A3B8"}
    labels = {
        "5": "5★ Excelência (≥80 + equil.)",
        "4": "4★ Alto Desempenho (65–80)",
        "3": "3★ Desempenho Sólido (50–65)",
        "2": "2★ Em Consolidação (35–50)",
        "1": "1★ Baixa Atividade (<35)",
    }
    max_v = max(dist.values()) if dist else 1
    bars = []
    y = 28
    for star in ("5", "4", "3", "2", "1"):
        cnt = int(dist.get(star, 0))
        pct = 100.0 * cnt / max(1, total)
        bw = max(6.0, 380.0 * cnt / max(1, max_v))
        bars.append(
            f'<text x="208" y="{y + 15}" text-anchor="end" fill="#082447" font-size="10.5" font-weight="700" font-family="Arial">{labels[star]}</text>'
            f'<rect x="218" y="{y}" width="{bw:.1f}" height="22" rx="5" fill="{colors[star]}"/>'
            f'<text x="{226 + bw:.1f}" y="{y + 15}" fill="#0F172A" font-size="10.5" font-weight="700" font-family="Arial">{_fmt_br(cnt)} ({_fmt_br(pct, 1)}%)</text>'
        )
        y += 32
    return f"""
    <svg viewBox="0 0 720 198" width="100%" xmlns="http://www.w3.org/2000/svg" style="display:block;margin:6px 0;">
      <rect x="1" y="1" width="718" height="196" rx="8" fill="#FFFFFF" stroke="#DCE6F2"/>
      <text x="16" y="20" fill="#003B73" font-size="11.5" font-weight="700" font-family="Arial">Distribuição de Estrelas — Docentes Elegíveis UFRN (n = {_fmt_br(total)} · Janela 2022–2025)</text>
      {''.join(bars)}
    </svg>
    """


def _svg_sensitivity_chart(sens_list: list[dict[str, Any]]) -> str:
    rows = []
    y = 30
    for item in sens_list:
        tau = float(item["kendall_tau_global"])
        ov = float(item["sobreposicao_top100_pct"])
        bw = max(10.0, 320.0 * max(0.0, (tau - 0.85) / 0.15))
        rows.append(
            f'<text x="145" y="{y + 13}" text-anchor="end" fill="#082447" font-size="9.5" font-weight="700" font-family="Arial">{html.escape(item["cenario"])}</text>'
            f'<rect x="155" y="{y}" width="320" height="17" rx="4" fill="#EEF4FB"/>'
            f'<rect x="155" y="{y}" width="{bw:.1f}" height="17" rx="4" fill="#0077C8"/>'
            f'<text x="485" y="{y + 12.5}" fill="#082447" font-size="9.5" font-weight="700" font-family="Arial">τ = {_fmt_br(tau, 4)}  ·  Top 100: {_fmt_br(ov, 0)}%</text>'
        )
        y += 23
    h = y + 12
    return f"""
    <svg viewBox="0 0 680 {h}" width="100%" xmlns="http://www.w3.org/2000/svg" style="display:block;margin:6px 0;">
      <rect x="1" y="1" width="678" height="{h - 2}" rx="8" fill="#FFFFFF" stroke="#DCE6F2"/>
      <text x="16" y="20" fill="#003B73" font-size="11" font-weight="700" font-family="Arial">Sensibilidade Ordinal (±5 p.p. nos Pesos) — Escala visual de τ em [0,85 ; 1,00]</text>
      {''.join(rows)}
    </svg>
    """


def _svg_josenalde_pillars(j: dict[str, Any]) -> str:
    items = [
        ("Avaliação Discente (30%)", float(j["score_avaliacao"] or 0), float(j["contrib_avaliacao"] or 0), "#0077C8"),
        ("Ensino & Formação (25%)", float(j["score_ensino"] or 0), float(j["contrib_ensino"] or 0), "#0EA5E9"),
        ("Pesquisa & Produção (25%)", float(j["score_pesquisa"] or 0), float(j["contrib_pesquisa"] or 0), "#6366F1"),
        ("Extensão Universitária (15%)", float(j["score_extensao"] or 0), float(j["contrib_extensao"] or 0), "#10B981"),
        ("Presença Aberta & Gestão (5%)", float(j["score_aberto"] or 0), float(j["contrib_aberto"] or 0), "#D99B00"),
    ]
    bars = []
    y = 30
    for label, sc, contrib, col in items:
        bw = max(4.0, 3.0 * sc)
        bars.append(
            f'<text x="195" y="{y + 14}" text-anchor="end" fill="#082447" font-size="10" font-weight="700" font-family="Arial">{label}</text>'
            f'<rect x="205" y="{y}" width="300" height="20" rx="5" fill="#F1F5F9"/>'
            f'<rect x="205" y="{y}" width="{bw:.1f}" height="20" rx="5" fill="{col}"/>'
            f'<text x="515" y="{y + 14}" fill="#082447" font-size="10" font-weight="700" font-family="Arial">{_fmt_br(sc)} pts  (+{_fmt_br(contrib)} no final)</text>'
        )
        y += 28
    return f"""
    <svg viewBox="0 0 700 180" width="100%" xmlns="http://www.w3.org/2000/svg" style="display:block;margin:6px 0;">
      <rect x="1" y="1" width="698" height="178" rx="8" fill="#FFFFFF" stroke="#DCE6F2"/>
      <text x="16" y="20" fill="#003B73" font-size="11" font-weight="700" font-family="Arial">Decomposição Auditável do Score — Prof. Dr. Josenalde B. de Oliveira (SIAPE 1375337 · Total = {_fmt_br(j['score_final'])})</text>
      {''.join(bars)}
    </svg>
    """


def build_html(ctx: dict[str, Any]) -> str:
    val = ctx["val"]
    ru = val["resumo_ufrn"]
    reaj = val["resumo_eaj"]
    vext = val["validacao_externa"]
    j = ctx["josenalde"]
    tc = ctx["table_counts"]
    m_enr = ctx["m_enr"]

    # Screenshots embutidos como Data URI para 100% portabilidade no Chrome Headless
    shots = [
        ("01_ranking_geral.png", "Tela 1 — Ranking Geral UFRN (/)", "KPIs consolidados no topo, busca FTS5 instantânea, filtros combináveis por centro/departamento/titulação/regime/estrelas/selos e mini-barras dos 5 pilares."),
        ("02_ranking_eaj_simulador.png", "Tela 1b — Pílula EAJ-UFRN & Simulador 'Meu Ranking'", "Alternância imediata para os 120 docentes da EAJ (enriquecidos com Novo Lattes + OpenAlex) e gaveta interativa de pesos customizados exibindo Score Simulado e Δ Rank."),
        ("03_perfil_josenalde.png", "Tela 2 — Perfil do Docente (/docentes/1375337)", "Cabeçalho com ranks (geral/centro/depto), 4★, 3 selos (Ciência Aberta, Inovação Tecnológica, Pesquisa Ativa), links verificados (SIGAA, Novo Lattes, ORCID, Scholar, OpenAlex) e Radar comparativo."),
        ("04_comparar_eaj.png", "Tela 3 — Comparador Lado a Lado (/comparar)", "Comparação de até 4 docentes com gráfico Radar sobreposto, barras agrupadas por dimensão e matriz completa de indicadores brutos."),
        ("05_unidades.png", "Tela 4 — Painel de Centros & Departamentos (/unidades)", "Ranking agregado de 131 unidades acadêmicas (destacando a EAJ), distribuição de estrelas 1★–5★ e acesso em 1 clique aos docentes da unidade."),
        ("06_componentes.png", "Tela 5 — Busca por Disciplina / Componente (/componentes)", "Inspirada no Circular UFRN: busca FTS5 em 48.310 componentes curriculares exibindo histórico de docentes e avaliações específicas na disciplina."),
        ("07_metodologia.png", "Tela 6 — Metodologia Pública & Dados (/metodologia)", "Transparência total exigida pelo trabalho: fórmulas explícitas, histograma global, validação estatística (Spearman/Kendall), estrutura do banco e Aviso Ético."),
    ]
    shot_cards_html = []
    for idx, (fname, title, caption) in enumerate(shots, start=1):
        p = SCREENSHOTS_DIR / fname
        uri = _img_data_uri(p) if p.exists() else ""
        shot_cards_html.append(
            f"""
            <div class="shot-card">
              <div class="shot-header"><span class="shot-num">Figura {idx}</span> {html.escape(title)}</div>
              <img src="{uri}" alt="{html.escape(title)}" class="shot-img"/>
              <div class="shot-cap">{html.escape(caption)}</div>
            </div>
            """
        )

    selos_rows = "".join(
        f"""
        <tr>
          <td><strong>{html.escape(s['nome'])}</strong><br/><span class="muted mono">{html.escape(s['selo_codigo'])}</span></td>
          <td>{html.escape(s['categoria'])}</td>
          <td>{html.escape(s['criterio_regra'])}</td>
          <td class="num"><strong>{_fmt_br(s['qtd_docentes'])}</strong></td>
        </tr>
        """
        for s in ctx["selos_catalogo"]
    )

    centros_rows = "".join(
        f"""
        <tr class="{'eaj-row' if c['is_eaj'] else ''}">
          <td><strong>{html.escape(c['sigla'] or '—')}</strong></td>
          <td>{html.escape(c['nome_unidade'])}</td>
          <td class="num">{_fmt_br(c['qtd_docentes_elegiveis'])}</td>
          <td class="num"><strong>{_fmt_br(c['score_medio'])}</strong></td>
          <td class="num">{_fmt_br(c['score_mediano'])}</td>
          <td class="num">{_fmt_br(c['qtd_5_estrelas'])}</td>
        </tr>
        """
        for c in ctx["top_centros"]
    )
    eaj_c = ctx["eaj_centro"]
    centros_rows += f"""
        <tr class="eaj-row">
          <td><strong>{html.escape(eaj_c['sigla'])}</strong></td>
          <td>{html.escape(eaj_c['nome_unidade'])} <em>(Escopo Prioritário Lattes + OpenAlex)</em></td>
          <td class="num">{_fmt_br(eaj_c['qtd_docentes_elegiveis'])}</td>
          <td class="num"><strong>{_fmt_br(eaj_c['score_medio'])}</strong></td>
          <td class="num">{_fmt_br(eaj_c['score_mediano'])}</td>
          <td class="num">{_fmt_br(eaj_c['qtd_5_estrelas'])}</td>
        </tr>
    """

    shrink_rows = "".join(
        f"""
        <tr>
          <td class="num"><strong>m = {s['shrinkage_m']}</strong> {'(Oficial)' if s['referencia_oficial'] else ''}</td>
          <td class="num"><strong>{_fmt_br(s['kendall_tau_score_final'], 4)}</strong></td>
          <td>{'Referência adotada na metodologia v1.0 (~1 turma típica).' if s['referencia_oficial'] else 'Altíssima concordância ordinal (> 0,995) em relação ao modelo oficial.'}</td>
        </tr>
        """
        for s in val["sensibilidade_shrinkage"]
    )

    return f"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
<meta charset="UTF-8"/>
<title>Ranking dos Docentes da UFRN — Guia Completo de Estudo</title>
<style>
  /* ================= PAGINACAO ABNT + CONTEUDO ================= */
  @page {{
    size: A4 portrait;
    margin: 2.1cm 1.8cm 2.1cm 2.1cm;
    @top-left {{
      content: "RANKING DOS DOCENTES DA UFRN · GUIA DE ESTUDO (ADS / EAJ-UFRN)";
      font-family: Arial, Helvetica, sans-serif;
      font-size: 7.5pt;
      color: #64748B;
      letter-spacing: 0.4px;
    }}
    @bottom-left {{
      content: "Fundamentos e Técnicas em Ciência de Dados · 2026.2";
      font-family: Arial, Helvetica, sans-serif;
      font-size: 7.5pt;
      color: #64748B;
    }}
    @bottom-right {{
      content: "Página " counter(page);
      font-family: Arial, Helvetica, sans-serif;
      font-size: 8pt;
      font-weight: bold;
      color: #003B73;
    }}
  }}

  @page cover {{
    size: A4 portrait;
    margin: 3cm 2cm 2cm 3cm;
    @top-left {{ content: none; }}
    @bottom-left {{ content: none; }}
    @bottom-right {{ content: none; }}
  }}

  * {{ box-sizing: border-box; }}
  body {{
    margin: 0;
    padding: 0;
    font-family: "Helvetica Neue", Arial, Helvetica, sans-serif;
    font-size: 9.8pt;
    line-height: 1.48;
    color: #1E293B;
    -webkit-print-color-adjust: exact;
    print-color-adjust: exact;
  }}

  /* ================= CAPA E FOLHA DE ROSTO ABNT ================= */
  .abnt-page {{
    page: cover;
    page-break-after: always;
    height: 24.7cm; /* 29.7cm - 3cm - 2cm */
    display: flex;
    flex-direction: column;
    justify-content: space-between;
    font-family: Arial, Helvetica, sans-serif;
    font-size: 12pt;
    line-height: 1.5;
    color: #000000;
    text-align: center;
  }}
  .abnt-page p {{
    text-align: center;
  }}
  .abnt-inst p, .abnt-authors p, .abnt-authors-top p, .abnt-footer p {{
    margin: 0;
    text-transform: uppercase;
    text-align: center;
  }}
  .abnt-page .abnt-natureza p {{
    margin: 0 0 10px 0;
    text-align: justify;
  }}
  .abnt-inst {{
    font-weight: 700;
    letter-spacing: 0.2px;
  }}
  .abnt-authors {{
    margin-top: 2.2cm;
    font-weight: 400;
  }}
  .abnt-authors-top {{
    margin-top: 0;
    font-weight: 400;
  }}
  .abnt-title-block {{
    margin: auto 0;
    padding: 0 0.4cm;
  }}
  .abnt-title {{
    font-size: 12.5pt;
    font-weight: 700;
    text-transform: uppercase;
    margin: 0 0 6px 0;
  }}
  .abnt-subtitle {{
    font-size: 12pt;
    font-weight: 400;
    text-transform: uppercase;
    margin: 0;
  }}
  .abnt-natureza {{
    margin-left: 7.5cm;
    margin-top: 1.4cm;
    margin-bottom: auto;
    text-align: justify;
    font-size: 10.5pt;
    line-height: 1.28;
    color: #111111;
  }}
  .abnt-natureza p {{
    margin: 0 0 10px 0;
  }}
  .abnt-footer {{
    font-weight: 400;
  }}

  /* ================= CONTEUDO EDITORIAL UFRN ================= */
  .content-start {{
    counter-reset: page 3;
  }}
  .section-banner {{
    background: linear-gradient(135deg, #082447 0%, #003B73 65%, #0077C8 100%);
    color: #FFFFFF;
    padding: 11px 16px;
    border-radius: 8px;
    margin: 16px 0 11px 0;
    break-inside: avoid;
    page-break-inside: avoid;
    break-after: avoid;
    page-break-after: avoid;
    border-left: 5px solid #D99B00;
  }}
  .section-banner .sec-kicker {{
    font-size: 7.8pt;
    text-transform: uppercase;
    letter-spacing: 1px;
    color: #FCD34D;
    font-weight: 700;
    margin-bottom: 2px;
  }}
  .section-banner h2 {{
    margin: 0;
    font-size: 13.5pt;
    font-weight: 700;
    color: #FFFFFF;
  }}

  h3 {{
    color: #003B73;
    font-size: 11pt;
    margin: 13px 0 6px 0;
    padding-bottom: 3px;
    border-bottom: 1.5px solid #DCE6F2;
    break-after: avoid;
    page-break-after: avoid;
  }}
  h4 {{
    color: #0077C8;
    font-size: 10pt;
    margin: 10px 0 4px 0;
    break-after: avoid;
  }}
  p {{ margin: 0 0 7px 0; text-align: justify; }}
  ul, ol {{ margin: 4px 0 8px 0; padding-left: 18px; }}
  li {{ margin-bottom: 3px; }}

  .page-break {{ page-break-before: always; break-before: page; }}

  /* KPI Grid */
  .kpi-grid {{
    display: grid;
    grid-template-columns: repeat(4, 1fr);
    gap: 8px;
    margin: 10px 0 12px 0;
    break-inside: avoid;
  }}
  .kpi-card {{
    background: #F5F8FC;
    border: 1px solid #DCE6F2;
    border-top: 3px solid #0077C8;
    border-radius: 7px;
    padding: 8px 10px;
  }}
  .kpi-card.gold {{ border-top-color: #D99B00; }}
  .kpi-card.navy {{ border-top-color: #003B73; }}
  .kpi-card.green {{ border-top-color: #10B981; }}
  .kpi-val {{
    font-size: 14.5pt;
    font-weight: 800;
    color: #082447;
    line-height: 1.15;
  }}
  .kpi-lbl {{
    font-size: 7.8pt;
    color: #475569;
    margin-top: 2px;
    text-transform: uppercase;
    letter-spacing: 0.3px;
    font-weight: 700;
  }}
  .kpi-sub {{
    font-size: 7.5pt;
    color: #64748B;
    margin-top: 2px;
  }}

  /* Sumario */
  .toc-box {{
    background: #F8FAFC;
    border: 1px solid #DCE6F2;
    border-radius: 8px;
    padding: 12px 16px;
    margin: 8px 0 14px 0;
    break-inside: avoid;
  }}
  .toc-title {{
    font-size: 11pt;
    font-weight: 800;
    color: #003B73;
    margin-bottom: 8px;
    text-transform: uppercase;
    letter-spacing: 0.6px;
  }}
  .toc-grid {{
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 6px 18px;
    font-size: 9.2pt;
  }}
  .toc-item {{
    padding: 3px 0;
    border-bottom: 1px dotted #CBD5E1;
  }}
  .toc-item strong {{ color: #0077C8; }}

  /* Tabelas */
  table {{
    width: 100%;
    border-collapse: collapse;
    margin: 7px 0 11px 0;
    font-size: 8.6pt;
  }}
  thead {{ display: table-header-group; }}
  tr {{ break-inside: avoid; page-break-inside: avoid; }}
  th {{
    background: #003B73;
    color: #FFFFFF;
    text-align: left;
    padding: 6px 7px;
    font-weight: 700;
    border: 1px solid #003B73;
  }}
  td {{
    padding: 4.2px 6.5px;
    border: 1px solid #DCE6F2;
    vertical-align: top;
  }}
  tbody tr:nth-child(even) {{ background: #F8FAFC; }}
  tr.eaj-row {{ background: #FFFBEB !important; }}
  .num {{ text-align: right; white-space: nowrap; }}
  .muted {{ color: #64748B; font-size: 7.8pt; }}
  .mono {{ font-family: "SFMono-Regular", Menlo, Consolas, monospace; font-size: 8pt; }}
  code.inline-code {{
    font-family: "SFMono-Regular", Menlo, Consolas, monospace;
    font-size: 8.1pt;
    background: #EEF4FB;
    color: #003B73;
    padding: 0.5px 4px;
    border-radius: 3px;
    border: 0.5px solid #D3E3F5;
  }}

  /* Callouts & Formulas */
  .callout {{
    background: #F0F6FC;
    border-left: 4px solid #0077C8;
    border-radius: 0 7px 7px 0;
    padding: 9px 12px;
    margin: 8px 0 10px 0;
    break-inside: avoid;
  }}
  .callout.gold {{
    background: #FFFBEB;
    border-left-color: #D99B00;
  }}
  .callout.green {{
    background: #ECFDF5;
    border-left-color: #10B981;
  }}
  .callout-title {{
    font-weight: 800;
    color: #082447;
    font-size: 9.2pt;
    margin-bottom: 4px;
  }}

  .formula-box {{
    background: #FFFFFF;
    border: 1px solid #BBD3EB;
    border-left: 4px solid #003B73;
    border-radius: 6px;
    padding: 8px 12px;
    margin: 7px 0 9px 0;
    font-family: "Georgia", "Times New Roman", serif;
    font-size: 10.2pt;
    color: #082447;
    break-inside: avoid;
  }}
  .formula-box .f-label {{
    font-family: Arial, sans-serif;
    font-size: 7.8pt;
    font-weight: 700;
    text-transform: uppercase;
    color: #0077C8;
    letter-spacing: 0.4px;
    margin-bottom: 4px;
  }}
  .formula-math {{
    text-align: center;
    padding: 3px 0;
    font-size: 10.8pt;
  }}
  .frac {{
    display: inline-flex;
    flex-direction: column;
    vertical-align: middle;
    text-align: center;
    margin: 0 3px;
    font-size: 9.5pt;
  }}
  .frac .top {{ border-bottom: 1px solid #082447; padding: 0 4px 1px 4px; }}
  .frac .bot {{ padding: 1px 4px 0 4px; }}

  /* Badges */
  .badge {{
    display: inline-block;
    padding: 2px 7px;
    border-radius: 12px;
    font-size: 7.8pt;
    font-weight: 700;
    margin-right: 4px;
    background: #E6F1FA;
    color: #003B73;
    border: 1px solid #BBD3EB;
  }}
  .badge.gold {{ background: #FEF3C7; color: #92400E; border-color: #F59E0B; }}
  .badge.green {{ background: #D1FAE5; color: #065F46; border-color: #10B981; }}

  /* Screenshots Gallery */
  .shot-card {{
    border: 1px solid #CBD5E1;
    border-radius: 8px;
    overflow: hidden;
    background: #FFFFFF;
    margin: 0 0 12px 0;
    break-inside: avoid;
    page-break-inside: avoid;
  }}
  .shot-header {{
    background: #082447;
    color: #FFFFFF;
    padding: 6px 11px;
    font-size: 9pt;
    font-weight: 700;
  }}
  .shot-num {{
    background: #D99B00;
    color: #082447;
    padding: 1px 6px;
    border-radius: 4px;
    margin-right: 6px;
    font-size: 8pt;
  }}
  .shot-img {{
    display: block;
    width: 100%;
    height: auto;
    max-height: 9.6cm;
    object-fit: contain;
    background: #F8FAFC;
    border-bottom: 1px solid #E2E8F0;
  }}
  .shot-cap {{
    padding: 6px 11px;
    font-size: 8.4pt;
    color: #334155;
    background: #F8FAFC;
  }}

  /* FAQ & Code */
  .faq-card {{
    border: 1px solid #DCE6F2;
    border-left: 4px solid #003B73;
    border-radius: 6px;
    padding: 7px 11px;
    margin-bottom: 7px;
    background: #FFFFFF;
    break-inside: avoid;
  }}
  .faq-q {{
    font-weight: 800;
    color: #003B73;
    font-size: 9.2pt;
    margin-bottom: 3px;
  }}
  .faq-a {{
    font-size: 8.8pt;
    color: #334155;
    margin: 0;
  }}
  pre.cmd {{
    background: #0F172A;
    color: #E2E8F0;
    padding: 9px 12px;
    border-radius: 7px;
    font-family: "SFMono-Regular", Menlo, Consolas, monospace;
    font-size: 8.2pt;
    line-height: 1.45;
    overflow-x: auto;
    break-inside: avoid;
  }}
  .two-col {{
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 10px;
    break-inside: avoid;
  }}
  .mini-card {{
    background: #F8FAFC;
    border: 1px solid #DCE6F2;
    border-radius: 7px;
    padding: 9px 11px;
  }}
  .mini-card h4 {{ margin-top: 0; }}
</style>
</head>
<body>

<!-- =========================================================================
     PAGINA 1 — CAPA ABNT NBR 14724 (UFRN / EAJ / ADS)
     ========================================================================= -->
<section class="abnt-page">
  <div>
    <div class="abnt-inst">
      <p>UNIVERSIDADE FEDERAL DO RIO GRANDE DO NORTE</p>
      <p>ESCOLA AGRÍCOLA DE JUNDIAÍ</p>
      <p>CURSO SUPERIOR DE TECNOLOGIA EM ANÁLISE E DESENVOLVIMENTO DE SISTEMAS</p>
    </div>
    <div class="abnt-authors">
      <p>ARTHUR VINICIUS RIBEIRO SILVA</p>
      <p>AYRON GABRYEW DIAS DA COSTA MATOS</p>
      <p>HEITOR FELIPE OTACIANO DOS SANTOS</p>
    </div>
  </div>

  <div class="abnt-title-block">
    <p class="abnt-title">RANKING DOS DOCENTES DA UFRN:</p>
    <p class="abnt-subtitle">METODOLOGIA MULTIDIMENSIONAL, PIPELINE DE CIÊNCIA DE DADOS, MODELAGEM RELACIONAL E SISTEMA WEB DE CONSULTA PÚBLICA</p>
  </div>

  <div class="abnt-footer">
    <p>MACAÍBA - RN</p>
    <p>2026.2</p>
  </div>
</section>

<!-- =========================================================================
     PAGINA 2 — FOLHA DE ROSTO ABNT NBR 14724
     ========================================================================= -->
<section class="abnt-page">
  <div class="abnt-authors-top">
    <p>ARTHUR VINICIUS RIBEIRO SILVA</p>
    <p>AYRON GABRYEW DIAS DA COSTA MATOS</p>
    <p>HEITOR FELIPE OTACIANO DOS SANTOS</p>
  </div>

  <div class="abnt-title-block" style="margin-top: 3.2cm; margin-bottom: 0;">
    <p class="abnt-title">RANKING DOS DOCENTES DA UFRN:</p>
    <p class="abnt-subtitle">METODOLOGIA MULTIDIMENSIONAL, PIPELINE DE CIÊNCIA DE DADOS, MODELAGEM RELACIONAL E SISTEMA WEB DE CONSULTA PÚBLICA</p>
  </div>

  <div class="abnt-natureza">
    <p>
      Trabalho acadêmico e guia técnico de estudo apresentado à disciplina
      <strong>Fundamentos e Técnicas em Ciência de Dados</strong>, do Curso Superior
      de Tecnologia em Análise e Desenvolvimento de Sistemas da Escola Agrícola de
      Jundiaí (EAJ), Universidade Federal do Rio Grande do Norte (UFRN), como
      requisito parcial de avaliação.
    </p>
    <p>
      <strong>Docente:</strong> Prof. Dr. Josenalde Barbosa de Oliveira
    </p>
  </div>

  <div class="abnt-footer">
    <p>MACAÍBA - RN</p>
    <p>2026.2</p>
  </div>
</section>

<!-- =========================================================================
     PAGINA 3+ — CONTEUDO DO GUIA DE ESTUDO
     ========================================================================= -->
<div class="content-start">

  <div class="section-banner" style="margin-top:0;">
    <div class="sec-kicker">Seção 1 · Visão Geral do Projeto</div>
    <h2>Sumário &amp; Resumo Executivo</h2>
  </div>

  <div class="toc-box">
    <div class="toc-title">Sumário do Guia de Estudo</div>
    <div class="toc-grid">
      <div class="toc-item"><strong>1.</strong> Resumo Executivo &amp; Aderência ao Enunciado</div>
      <div class="toc-item"><strong>5.</strong> Modelagem do Banco de Dados Final [Item d]</div>
      <div class="toc-item"><strong>2.</strong> Contexto, Problema &amp; Benchmarks</div>
      <div class="toc-item"><strong>6.</strong> Resultados Empíricos, Validação &amp; Caso EAJ</div>
      <div class="toc-item"><strong>3.</strong> Preparação dos Dados &amp; Pipeline ETL [Item a]</div>
      <div class="toc-item"><strong>7.</strong> Sistema Web, API &amp; Galeria de Telas [Item c]</div>
      <div class="toc-item"><strong>4.</strong> Metodologia Matemática, Estrelas &amp; Selos [Item b]</div>
      <div class="toc-item"><strong>8.</strong> Roteiro de Apresentação &amp; FAQ da Banca</div>
    </div>
  </div>

  <p>
    Este documento consolida todo o embasamento técnico, estatístico e arquitetural do projeto
    <strong>Ranking dos Docentes da UFRN</strong>, concebido como um produto completo de Ciência de Dados
    — da ingestão de bases públicas heterogêneas até a entrega de um sistema web interativo, auditável e
    reprodutível. Ele foi estruturado tanto como relatório técnico quanto como <strong>guia direto de estudo</strong>
    para que todos os integrantes do grupo dominem cada decisão do projeto na apresentação à banca.
  </p>

  <div class="kpi-grid">
    <div class="kpi-card navy">
      <div class="kpi-val">{_fmt_br(ru['total_docentes_ativos'])}</div>
      <div class="kpi-lbl">Docentes Ativos UFRN</div>
      <div class="kpi-sub">{_fmt_br(ru['total_elegiveis'])} elegíveis · 98,6% com Centro</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-val">17 bases</div>
      <div class="kpi-lbl">dados.ufrn.br (769,7 MB)</div>
      <div class="kpi-sub">+ SIGAA, Novo Lattes, OpenAlex &amp; ORCID</div>
    </div>
    <div class="kpi-card gold">
      <div class="kpi-val">{_fmt_br(reaj['total_docentes_eaj'])} EAJ</div>
      <div class="kpi-lbl">Recorte Prioritário</div>
      <div class="kpi-sub">{reaj['com_lattes']} Lattes · {reaj['com_openalex']} OpenAlex · 60 ORCID</div>
    </div>
    <div class="kpi-card green">
      <div class="kpi-val">ρ = {_fmt_br(vext['spearman_rho'], 4)}</div>
      <div class="kpi-lbl">Validação Externa</div>
      <div class="kpi-sub">Spearman (n={_fmt_br(vext['n_pareados'])}) · τ = {_fmt_br(val['tau_medio_pesos_global'], 4)}</div>
    </div>
  </div>

  <h3>Aderência Integral aos Requisitos do Trabalho</h3>
  <table>
    <thead>
      <tr>
        <th style="width:12%;">Requisito</th>
        <th style="width:28%;">Escopo Solicitado</th>
        <th>Solução Entregue no Projeto</th>
      </tr>
    </thead>
    <tbody>
      <tr>
        <td><strong>Item (a)</strong></td>
        <td>Preparação dos dados (ETL/ELT), junção de bases e base curada final</td>
        <td>Pipeline Medallion <strong>Bronze → Silver → Gold</strong> em Python 3.12 + DuckDB (`22,0 s`), integrando 17 bases do `dados.ufrn.br` (janela `2022–2025`), Portal Público SIGAA, <strong>Novo Lattes REST API (sem CAPTCHA)</strong>, OpenAlex e ORCID, com resolução auditável de `5.453` pontes de IDs.</td>
      </tr>
      <tr>
        <td><strong>Item (b)</strong></td>
        <td>Fórmula do score, faixa, estrelas/selos e metodologia pública</td>
        <td>Score modular `0,00–100,00` em <strong>5 pilares</strong> (`30/25/25/15/5%`), <strong>Shrinkage Bayesiano ($m=30$)</strong>, normalização híbrida <strong>60% global / 40% intra-centro</strong>, fusão `MAX` sem dupla contagem, classificação `1★–5★` com cláusula de equilíbrio, <strong>9 selos positivos</strong> e página `/metodologia`.</td>
      </tr>
      <tr>
        <td><strong>Item (c)</strong></td>
        <td>Sistema web de consulta, filtros e exploração pública</td>
        <td>SPA moderna nas cores oficiais da UFRN (`React + TypeScript + Vite + Tailwind + Recharts`) com <strong>6 telas</strong>: Ranking Geral + Simulador *"Meu Ranking"*, Perfil Individual com Radar, Comparador (até 4 docentes), Unidades, Componentes Curriculares e Metodologia Pública.</td>
      </tr>
      <tr>
        <td><strong>Item (d)</strong></td>
        <td>Modelagem do banco de dados final</td>
        <td>Modelo relacional-dimensional curado em <strong>SQLite 3</strong> (`37,61 MB`, portável para PostgreSQL): <strong>13 tabelas</strong> + <strong>2 índices FTS5</strong> (`fts_docente`, `fts_componente`) + <strong>3 views analíticas</strong>, servido por API `FastAPI` em modo read-only (`&lt; 5 ms`).</td>
      </tr>
    </tbody>
  </table>

  <!-- =========================================================================
       SECAO 2 — CONTEXTO, PROBLEMA E BENCHMARKS
       ========================================================================= -->
  <div class="section-banner page-break">
    <div class="sec-kicker">Seção 2 · Fundamentação &amp; Produto</div>
    <h2>Contexto, Problema e Análise de Benchmarks</h2>
  </div>

  <p>
    Avaliar a atuação docente em uma universidade federal é um desafio clássico de Ciência de Dados:
    a Constituição Federal (Art. 207) define a indissociabilidade entre <strong>Ensino, Pesquisa e Extensão</strong>,
    porém ferramentas públicas existentes costumam reduzir o docente a um único número (como a média bruta da avaliação
    discente), gerando distorções severas por <strong>amostras pequenas</strong>, diferenças entre <strong>áreas do
    conhecimento</strong>, regimes de trabalho (`DE`, `40h`, `20h`) e dados ausentes.
  </p>

  <table>
    <thead>
      <tr>
        <th style="width:20%;">Referência</th>
        <th style="width:36%;">Boas Práticas Aproveitadas</th>
        <th style="width:44%;">Lacunas Superadas no Nosso Projeto</th>
      </tr>
    </thead>
    <tbody>
      <tr>
        <td><strong>Ranking dos Políticos</strong><br/><span class="muted">ranking.org.br</span></td>
        <td>Decomposição transparente por pilares, comparador lado a lado, visão agregada por partido/UF, recurso interativo <em>"Meu Ranking"</em> (pesos customizáveis) e página pública de metodologia.</td>
        <td>Substituímos julgamentos subjetivos por critérios 100% quantitativos de fontes oficiais abertas; adicionamos controles estatísticos (Shrinkage Bayesiano e normalização intra-centro) e validação convergente externa.</td>
      </tr>
      <tr>
        <td><strong>Ranking Circular UFRN</strong><br/><span class="muted">circular-ufrn.netlify.app</span></td>
        <td>Dupla entrada de busca (por docente e por componente curricular/disciplina), interface direta focada na dor real do estudante e aviso ético de isenção em destaque.</td>
        <td>O Circular UFRN é <strong>unidimensional</strong> (só avaliação discente), não corrige viés de poucas respostas (`29,8%` das turmas têm &lt;10 alunos), usa snapshot estático e ignora ensino, pesquisa, extensão e canais abertos.</td>
      </tr>
    </tbody>
  </table>

  <div class="callout">
    <div class="callout-title">Síntese de Produto: 5 Diferenciais que Adotamos a Partir dos Benchmarks</div>
    <ol style="margin-bottom:0;">
      <li><strong>Decomposição transparente do score</strong> (inspirado em <em>ranking.org.br</em>): cada docente mostra exatamente quantos pontos cada um dos 5 pilares contribuiu, comparado à média do Departamento e da UFRN.</li>
      <li><strong>Simulador "Meu Ranking"</strong>: sliders e presets interativos permitem reponderar os pilares em tempo real com recálculo de posição (`Δ Rank`), preservando sempre o <strong>Score Oficial</strong> visível.</li>
      <li><strong>Busca por Disciplina / Componente Curricular</strong> (inspirado no <em>Circular UFRN</em>): consulta instantânea sobre 48.310 disciplinas exibindo histórico docente e avaliações específicas naquela disciplina.</li>
      <li><strong>Justiça estatística multidimensional</strong>: combinação de Shrinkage Bayesiano (`m = 30`), normalização híbrida intra-centro (`60/40`), anualização (`T_i`) e cláusula de equilíbrio nas 5★.</li>
      <li><strong>Rastreabilidade pública e governança ética</strong>: página `/metodologia` completa, zero burla de CAPTCHA e aviso explícito de isenção de juízo pessoal.</li>
    </ol>
  </div>

  <!-- =========================================================================
       SECAO 3 — PREPARACAO DOS DADOS E PIPELINE MEDALLION [ITEM A]
       ========================================================================= -->
  <div class="section-banner page-break">
    <div class="sec-kicker">Seção 3 · Engenharia de Dados [Item a]</div>
    <h2>Preparação dos Dados e Pipeline Medallion (Bronze → Silver → Gold)</h2>
  </div>

  <p>
    A preparação dos dados foi construída de forma 100% automatizada e reprodutível (`uv run python -m etl.run_pipeline`),
    utilizando <strong>DuckDB</strong> para processamento colunar rápido dos CSVs pesados (incluindo milhões de registros
    de `matriculas-componentes`) combinado com validações determinísticas em Python. A janela oficial adotada é
    <strong>2022.1 a 2025.2 (4 anos / 8 semestres fechados)</strong>, garantindo sincronia entre `turmas` (até `2025.2`)
    e todas as demais bases, evitando a distorção pandêmica de 2020.
  </p>

  {_svg_medallion_pipeline()}

  <h3>3.1 Inventário das 17 Bases Oficiais Ingeridas (`dados.ufrn.br` · 33 CSVs · 769,7 MB)</h3>
  <table>
    <thead>
      <tr>
        <th style="width:16%;">Dimensão</th>
        <th style="width:34%;">Datasets Reais (Slugs CKAN)</th>
        <th style="width:18%;">Recorte / Volume</th>
        <th>Papel no Pipeline</th>
      </tr>
    </thead>
    <tbody>
      <tr>
        <td><strong>Núcleo &amp; Gestão</strong></td>
        <td><span class="mono">docentes</span>, <span class="mono">unidades</span>, <span class="mono">unidades-academicas</span>, <span class="mono">avaliacoes-de-docencia</span>, <span class="mono">funcoes</span>, <span class="mono">solicitacoes-de-afastamentos</span>, <span class="mono">avaliacoes-de-desempenho-de-docentes</span></td>
        <td>2.865 docentes · 205,9k aval. · 14,2k funções</td>
        <td>Cadastro mestre (`siape`), árvore organizacional, pilar Avaliação (2013–2026.1 no perfil; 2022–2025 no score), gestão CD/FG/FCC, descontos de afastamento longo e validação externa.</td>
      </tr>
      <tr>
        <td><strong>Ensino</strong></td>
        <td><span class="mono">turmas</span> (8 CSVs), <span class="mono">componentes-curriculares</span> (3 CSVs), <span class="mono">matriculas-componentes</span> (8 CSVs), <span class="mono">projetos-de-ensino</span>, <span class="mono">trabalhos-de-conclusao-de-curso</span></td>
        <td>78.620 turmas · 48.310 comp. · 93,2k TCCs</td>
        <td>Carga horária dedicada, volume real de discentes (rateado em codocência), busca por disciplina, orientações de graduação/pós e ponte determinística `siape ↔ id_servidor`.</td>
      </tr>
      <tr>
        <td><strong>Pesquisa</strong></td>
        <td><span class="mono">pesquisadores</span>, <span class="mono">bolsistas-de-iniciacao-cientifica</span>, <span class="mono">grupos-de-pesquisa</span></td>
        <td>1.816 pesq. · 51,9k bolsistas · 587 grupos</td>
        <td>Projetos coordenados/participações, orientação de IC/IT (PIBIC/PIBITI) na janela 2022–2025 e liderança de grupos consolidados.</td>
      </tr>
      <tr>
        <td><strong>Extensão</strong></td>
        <td><span class="mono">atividades-de-extensao</span>, <span class="mono">produtos-de-extensao</span></td>
        <td>56,1k ações · 1.063 produtos</td>
        <td>Ações concluídas ou em execução (2022–2025), público externo (winsorizado), engajamento discente/bolsas e produtos gerados.</td>
      </tr>
    </tbody>
  </table>

  <div class="callout gold">
    <div class="callout-title">Por que 4 bases do portal foram descartadas conscientemente? (Ponto forte para a banca!)</div>
    <ul>
      <li><strong>`projetos-de-pesquisa`:</strong> auditoria empírica revelou que `id_coordenador` e `coordenador` estão <strong>vazios em &gt;99% das linhas</strong> e a série praticamente cessa em 2019 (substituída por `pesquisadores` + `bolsistas-ic` + `grupos-de-pesquisa` + OpenAlex/Novo Lattes).</li>
      <li><strong>`indicadores-de-pesquisa` e `orientacoes-docentes`:</strong> séries congeladas em <strong>2020</strong> — puniriam docentes admitidos pós-2020 (substituídas por Novo Lattes, OpenAlex e `trabalhos-de-conclusao-de-curso`).</li>
      <li><strong>`planos-individuais-docentes`:</strong> série congelada em <strong>2021.2</strong>.</li>
    </ul>
  </div>

  <h3>3.2 Descoberta do Novo Lattes &amp; Cadeia Determinística de Identidade (Zero CAPTCHA)</h3>
  <p>
    Uma contribuição técnica marcante do projeto foi mapear a arquitetura real do <strong>Novo Lattes</strong>
    (`busca-cv-lattes.cnpq.br`): enquanto o endpoint de busca textual (`POST busca-curriculo/cv-list`) exige
    <strong>Google reCAPTCHA v3</strong> (e por conformidade ética <strong>nunca é automatizado</strong>), os endpoints
    de leitura direta por identificador de 16 dígitos (`busca-cv-lattes-api.cnpq.br/busca-textual-api/v1/`) são
    <strong>100% públicos, abertos e retornam JSON estruturado</strong> (`/estrutura`, `/indicadores/painel?anoInicio=2022&amp;anoFim=2025`,
    `/citacoes` e `/redes-sociais`).
  </p>

  <div class="callout green">
    <div class="callout-title">Cadeia Determinística: SIAPE → Portal Público SIGAA → Novo Lattes (id16) → ORCID → OpenAlex</div>
    <p style="margin-bottom:4px;">
      O Portal Público do SIGAA (`portal.jsf?siape=&lt;siape&gt;`) expõe o link do Lattes diretamente pelo `siape`,
      eliminando risco de homônimos. Ao consultar `/estrutura`, obtemos o <strong>ORCID-ID oficial</strong>, que conecta
      com confiança `1,00` ao <strong>OpenAlex</strong> (`I35046152`). No escopo prioritário <strong>EAJ-UFRN (`120` docentes)</strong>:
      <span class="badge">SIGAA: 120/120 (100%)</span>
      <span class="badge gold">Novo Lattes validado: {reaj['com_lattes']}/120 ({_fmt_br(reaj['cobertura_lattes_pct'], 1)}%)</span>
      <span class="badge">ORCID: {m_enr['counts']['orcid_found']}/120 (50,0%)</span>
      <span class="badge green">OpenAlex: {reaj['com_openalex']}/120 ({_fmt_br(reaj['cobertura_openalex_pct'], 1)}%)</span>
    </p>
  </div>

  <h3>3.3 Anomalias Reais Detectadas e Regras de Saneamento (Camada Silver)</h3>
  <table>
    <thead>
      <tr>
        <th style="width:28%;">Problema Real Encontrado</th>
        <th style="width:24%;">Onde Ocorre</th>
        <th>Correção Implementada em etl/silver_transform.py</th>
      </tr>
    </thead>
    <tbody>
      <tr>
        <td>Fragmentação de IDs (`siape`, `id_docente`, `id_servidor`, texto livre) + 28 divergências de ID</td>
        <td>Avaliação, Pesquisa, Extensão, TCC</td>
        <td>Tabela-ponte `docente_id_bridge` (`5.453` elos auditados) em cascata: `(id_turma, nome_norm)` em turmas, ponte exata `projetos-de-ensino (siape↔id_coordenador)` e desambiguação por unidade para os 5 homônimos ativos.</td>
      </tr>
      <tr>
        <td>Codocência em turmas (dupla contagem de alunos)</td>
        <td>`turmas` (`id_turma, siape`)</td>
        <td>Filtrar `situacao_turma = 'CONSOLIDADA'` e ratear `COUNT(DISTINCT discente)` de `matriculas-componentes` pela fração de `ch_dedicada_periodo` de cada docente na turma.</td>
      </tr>
      <tr>
        <td>Quebras de linha e aspas irregulares quebrando o sniffer</td>
        <td>`atividades-de-extensao`, `componentes-curriculares`, `produtos-de-extensao`</td>
        <td>Fallback automático RFC-4180 em Python (`csv.DictReader`, `utf-8-sig`) quando o sniffer DuckDB falha + `strip_triple_quotes()` para `&quot;&quot;&quot;10001&quot;&quot;&quot;` e `TRIM()` em campos `CHAR(N)`.</td>
      </tr>
      <tr>
        <td>Ações canceladas/removidas e outliers de público</td>
        <td>`atividades-de-extensao`</td>
        <td>Contabilizar apenas `situacao IN ('CONCLUÍDA', 'EM EXECUÇÃO')` (excluindo 4.406 removidas e 1.920 canceladas) e winsorizar `publico_externo` no P99 por ação antes da soma.</td>
      </tr>
      <tr>
        <td>33 departamentos ausentes em `unidades.csv` e sigla legada `TAD` na EAJ</td>
        <td>`unidades` / `unidades-academicas`</td>
        <td>Recuperação automática via `pesquisadores` + árvore `hierarquia` de subunidades (elevando cobertura de Centro de `73,8%` para <strong>98,6%</strong>) e priorização de `sigla` (`EAJ`) sobre `sigla_academica` (`TAD`).</td>
      </tr>
      <tr>
        <td>Datas corrompidas (`6202/09/02`, ano `3013.0`), decimais `,` e link Lattes trocado</td>
        <td>`tcc`, `avaliacoes-de-desempenho`, SIGAA</td>
        <td>Filtro estrito `1990 &lt;= ano &lt;= 2026`, `parse_br_float()` + deduplicação por interstício e validação de compatibilidade nominal ao vincular `id_lattes` (evitando erro quando um docente cola o link de um colega no SIGAA).</td>
      </tr>
    </tbody>
  </table>

  <!-- =========================================================================
       SECAO 4 — METODOLOGIA MATEMATICA DO SCORE, ESTRELAS E SELOS [ITEM B]
       ========================================================================= -->
  <div class="section-banner page-break">
    <div class="sec-kicker">Seção 4 · Estatística &amp; Modelagem Matemática [Item b]</div>
    <h2>Fórmula do Score, Controles Anti-Viés, Estrelas e 9 Selos</h2>
  </div>

  <p>
    A metodologia foi desenhada para ser <strong>pública, explicável em sala de aula e resistente a manipulações</strong>.
    O escore final varia de <strong>0,00 a 100,00</strong> e resulta da média ponderada de <strong>5 pilares</strong>,
    com renormalização dinâmica quando `score_avaliacao` é `NULL` (ex.: docentes exclusivos de pós-graduação sem turmas
    avaliadas na graduação).
  </p>

  <table>
    <thead>
      <tr>
        <th style="width:24%;">Pilar</th>
        <th style="width:10%;" class="num">Peso</th>
        <th>Sub-indicadores &amp; Composição Interna</th>
      </tr>
    </thead>
    <tbody>
      <tr>
        <td><strong>1. Avaliação Discente</strong><br/><span class="mono">S_aval</span></td>
        <td class="num"><strong>30%</strong></td>
        <td>Nota da turma = `0,45 · postura + 0,55 · atuação` (autoavaliação do aluno fica só como contexto). Média ponderada por `qtd_discentes`, suavizada via <strong>Shrinkage Bayesiano ($m=30$)</strong> para a média do Centro e penalidade leve (teto 5 pts) para dispersão extrema acima da mediana.</td>
      </tr>
      <tr>
        <td><strong>2. Ensino &amp; Formação</strong><br/><span class="mono">S_ens</span></td>
        <td class="num"><strong>25%</strong></td>
        <td><strong>40%</strong> CH anual ajustada por jornada (`DE=1,00`, `40h=0,85`, `20h=0,50`) + <strong>15%</strong> discentes rateados/ano + <strong>30%</strong> orientações concluídas ponderadas (`Grad=1,0`, `Esp=0,75`, `Mest=2,0`, `Dout/Pós-Doc=3,5`, fusão `MAX` SIGAA/Lattes) + <strong>15%</strong> projetos de ensino e atuação multínivel.</td>
      </tr>
      <tr>
        <td><strong>3. Pesquisa &amp; Produção</strong><br/><span class="mono">S_pesq</span></td>
        <td class="num"><strong>25%</strong></td>
        <td><strong>25%</strong> projetos + grupos consolidados (SIGAA) + <strong>25%</strong> bolsistas IC (2022–2025) + <strong>30%</strong> produção 2022–2025 (fusão `MAX(Lattes, OpenAlex)` + bônus JCR até +20% + livros, capítulos, técnica, patentes e cultural) + <strong>20%</strong> impacto (citações OpenAlex / h-index Scopus-WoS). <em>(Fora do escopo externo, renormaliza sobre 50% q1 + 50% q2.)</em></td>
      </tr>
      <tr>
        <td><strong>4. Extensão Universitária</strong><br/><span class="mono">S_ext</span></td>
        <td class="num"><strong>15%</strong></td>
        <td><strong>45%</strong> ações concluídas/em execução ponderadas (`Programa=2,0`, `Projeto=1,5`, `Prest. Serviço=1,2`, `Curso=1,0`, `Evento=0,8`) + <strong>25%</strong> público externo winsorizado + <strong>20%</strong> engajamento discente/bolsas + <strong>10%</strong> produtos de extensão.</td>
      </tr>
      <tr>
        <td><strong>5. Presença Aberta &amp; Gestão</strong><br/><span class="mono">S_aberto</span></td>
        <td class="num"><strong>5%</strong></td>
        <td><strong>60 pts Ciência Aberta:</strong> ORCID (+20), proporção Acesso Aberto `is_oa` (até +20), Lattes atualizado ≥2024 (+10), perfis/canais públicos (+10) + <strong>40 pts Gestão:</strong> meses em função CD/FG/FCC (até +40 para ≥24 meses). <em>(Fora do escopo externo, escala gestão 0–100.)</em></td>
      </tr>
    </tbody>
  </table>

  <h3>4.1 Equações Fundamentais (Para Estudar e Explicar na Banca)</h3>

  <div class="formula-box">
    <div class="f-label">1. Anualização por Tempo Efetivo na Janela (Tᵢ) — Protege recém-ingressos e licenciados</div>
    <div class="formula-math">
      T<sub>i</sub> = clip<big>(</big>
      <span class="frac"><span class="top">dias_ativos<sub>2022–2025</sub> − dias_afastamento_longo<sub>i</sub></span><span class="bot">365,25</span></span>
      ; 1,0 ; 4,0<big>)</big>
    </div>
  </div>

  <div class="formula-box">
    <div class="f-label">2. Shrinkage Bayesiano Empírico em Avaliação Discente (m = 30) — Corrige amostras pequenas</div>
    <div class="formula-math">
      r̂<sub>i</sub> =
      <span class="frac"><span class="top">N<sub>i</sub> · r̄<sub>i</sub> + 30 · μ<sub>0,c</sub></span><span class="bot">N<sub>i</sub> + 30</span></span>
      &nbsp;&nbsp;&nbsp;⇒&nbsp;&nbsp;&nbsp;
      S<sub>aval,i</sub> = clip<big>(</big>10 · r̂<sub>i</sub> − min(5 ; 2 · max(0 ; σ̄<sub>i</sub> − σ<sub>med</sub>)) ; 0 ; 100<big>)</big>
    </div>
  </div>

  <div class="callout">
    <div class="callout-title">Exemplo Numérico Passo a Passo do Shrinkage Bayesiano (Ótimo para explicar oralmente!)</div>
    <p style="margin:0;">
      Suponha que a média do Centro seja <strong>μ<sub>0,c</sub> = 8,50</strong> e <strong>m = 30</strong>.
      • <strong>Docente A</strong> (1 turma pequena, N = 5 respostas, média bruta <strong>10,00</strong>):
      r̂<sub>A</sub> = (5 × 10,0 + 30 × 8,5) / (5 + 30) = 305 / 35 = <strong>8,71</strong> (nota 87,1).<br/>
      • <strong>Docente B</strong> (várias turmas, N = 200 respostas, média bruta <strong>9,70</strong>):
      r̂<sub>B</sub> = (200 × 9,7 + 30 × 8,5) / (200 + 30) = 2195 / 230 = <strong>9,54</strong> (nota 95,4).<br/>
      <strong>Conclusão:</strong> sem o shrinkage, o Docente A (com apenas 5 votos) venceria o Docente B (consistente em 200 avaliações). O estimador bayesiano puxa estimativas frágeis para a média do centro e confia na média observada quando há volume estatístico!
    </p>
  </div>

  <div class="formula-box">
    <div class="f-label">3. Operador Robusto Híbrido Φ<sub>c</sub>(xᵢ) — Anti-Outlier, Anti-Gaming e Justiça entre Áreas</div>
    <div class="formula-math">
      v<sub>i</sub> = x<sub>i</sub> / T<sub>i</sub> &nbsp;·&nbsp;
      y<sub>i</sub> = ln(1 + v<sub>i</sub>) &nbsp;·&nbsp;
      y<sub>i</sub><sup>*</sup> = min(y<sub>i</sub> ; P<sub>99</sub>) &nbsp;&nbsp;⇒&nbsp;&nbsp;
      Φ<sub>c</sub>(x<sub>i</sub>) = 0,60 · min<big>(</big>100 ; 100 · <span class="frac"><span class="top">y<sub>i</sub><sup>*</sup></span><span class="bot">P<sub>95,UFRN</sub></span></span><big>)</big>
      + 0,40 · (100 · ECDF<sub>c</sub>(y<sub>i</sub><sup>*</sup>))
    </div>
  </div>

  <div class="formula-box">
    <div class="f-label">4. Score Final com Renormalização Dinâmica (Usado também no Simulador "Meu Ranking")</div>
    <div class="formula-math">
      S<sub>i</sub> =
      <span class="frac"><span class="top">∑<sub>k ∈ Kᵢ</sub> w<sub>k</sub> · S<sub>k,i</sub></span><span class="bot">∑<sub>k ∈ Kᵢ</sub> w<sub>k</sub></span></span>
      &nbsp;&nbsp;(onde K<sub>i</sub> contém os pilares observados; apenas S<sub>aval</sub> pode ser NULL)
    </div>
  </div>

  <h3>4.2 Critérios de Elegibilidade, Estrelas (1★–5★) e os 9 Selos Positivos</h3>
  <div class="two-col">
    <div class="mini-card">
      <h4>Elegibilidade ao Ranking Principal</h4>
      <p style="font-size:8.6pt;margin-bottom:4px;">Dos <strong>2.865</strong> docentes ativos, <strong>2.223</strong> são elegíveis ao ranking oficial por cumprirem simultaneamente:</p>
      <ul style="font-size:8.4pt;margin-bottom:0;">
        <li>`vinculo = 'Ativo Permanente'` (quadro efetivo);</li>
        <li>`admissao &lt;= 2024-12-31` e ≥ 180 dias não afastados;</li>
        <li>≥ 1 atividade acadêmica e evidência em ≥ 2 pilares.</li>
      </ul>
      <p style="font-size:8.2pt;color:#475569;margin:4px 0 0 0;">Substitutos, visitantes e recém-ingressos continuam consultáveis com motivo explícito, nunca recebendo 1★ injustamente.</p>
    </div>
    <div class="mini-card">
      <h4>Faixas de Estrelas + Cláusula de Equilíbrio</h4>
      <ul style="font-size:8.5pt;margin-bottom:0;">
        <li><strong>5★ Excelência Institucional:</strong> S ≥ 80,0 <strong>E ≥ 3 pilares ≥ 60,0</strong> (impede hiper-especialização extrema!).</li>
        <li><strong>4★ Alto Desempenho:</strong> 65,0 ≤ S &lt; 80,0 (ou ≥ 80 sem equilíbrio).</li>
        <li><strong>3★ Desempenho Sólido:</strong> 50,0 ≤ S &lt; 65,0.</li>
        <li><strong>2★ Em Consolidação:</strong> 35,0 ≤ S &lt; 50,0.</li>
        <li><strong>1★ Baixa Atividade Registrada:</strong> S &lt; 35,0.</li>
      </ul>
    </div>
  </div>

  <h4>Catálogo dos 9 Selos Positivos de Mérito ({_fmt_br(tc['docente_selo'])} selos atribuídos na UFRN)</h4>
  <table>
    <thead>
      <tr>
        <th style="width:24%;">Selo / Código</th>
        <th style="width:14%;">Categoria</th>
        <th>Regra Objetiva de Concessão</th>
        <th style="width:11%;" class="num">Docentes</th>
      </tr>
    </thead>
    <tbody>
      {selos_rows}
    </tbody>
  </table>

  <!-- =========================================================================
       SECAO 5 — MODELAGEM DO BANCO DE DADOS FINAL [ITEM D]
       ========================================================================= -->
  <div class="section-banner page-break">
    <div class="sec-kicker">Seção 5 · Arquitetura de Dados [Item d]</div>
    <h2>Modelagem do Banco de Dados Final (Curado)</h2>
  </div>

  <p>
    A camada Gold materializa um modelo <strong>Relacional-Dimensional Híbrido (Star/Snowflake Curado)</strong> em
    <strong>SQLite 3</strong> (`data/gold/ranking_docentes_ufrn.db`, <strong>{_fmt_br(ctx['db_size_mb'])} MB</strong>),
    escrito em DDL ANSI-SQL (`db/schema.sql`) diretamente portável para <strong>PostgreSQL 16</strong>. A escolha do SQLite
    em modo <em>read-only</em> (`PRAGMA query_only = ON`) é ideal para um portal público de consulta analítica: elimina
    dependência de servidor externo na demonstração ao vivo, entrega respostas em <strong>&lt; 5 ms</strong> e suporta busca
    textual instantânea insensível a acentos via <strong>FTS5 (`unicode61 remove_diacritics 2`)</strong>.
  </p>

  {_svg_der_schema(tc)}

  <h3>Dicionário Resumido das 13 Tabelas, 2 Índices FTS5 e 3 Views</h3>
  <table>
    <thead>
      <tr>
        <th style="width:24%;">Objeto</th>
        <th style="width:18%;">Granularidade / PK</th>
        <th style="width:11%;" class="num">Linhas</th>
        <th>Finalidade no Sistema e nos Relatórios</th>
      </tr>
    </thead>
    <tbody>
      <tr><td><span class="mono">dim_unidade</span></td><td>`id_unidade`</td><td class="num">{_fmt_br(tc['dim_unidade'])}</td><td>Hierarquia Departamento → Centro (`34` centros, `101` unidades EAJ, `351 = EAJ`).</td></tr>
      <tr><td><span class="mono">dim_docente</span></td><td>`siape`</td><td class="num">{_fmt_br(tc['dim_docente'])}</td><td>Cadastro ativo enriquecido com `id_lattes` (UK), `orcid`, `openalex_author_id`, `resumo_cv`, `is_eaj` e elegibilidade.</td></tr>
      <tr><td><span class="mono">docente_id_bridge</span></td><td>`(source, ext_id)`</td><td class="num">{_fmt_br(tc['docente_id_bridge'])}</td><td>Rastreabilidade de todas as junções multi-namespace com `match_method` e `match_confidence`.</td></tr>
      <tr><td><span class="mono">dim_componente</span></td><td>`id_componente`</td><td class="num">{_fmt_br(tc['dim_componente'])}</td><td>Disciplinas presenciais, semipresenciais e EAD para a tela `/componentes`.</td></tr>
      <tr><td><span class="mono">metodologia_versao</span></td><td>`versao_id`</td><td class="num">{tc['metodologia_versao']}</td><td>Versionamento da fórmula `v1.0`, pesos, cortes, manifesto de cobertura e `validacao_json`.</td></tr>
      <tr><td><span class="mono">dim_selo</span> / <span class="mono">docente_selo</span></td><td>`selo_codigo` / N:M</td><td class="num">{tc['dim_selo']} / {_fmt_br(tc['docente_selo'])}</td><td>Catálogo público e associação dos 9 selos positivos conquistados por docente.</td></tr>
      <tr><td><span class="mono">fato_score_docente</span></td><td>`(siape, versao)`</td><td class="num">{_fmt_br(tc['fato_score_docente'])}</td><td>Tabela central do ranking: `score_final`, `estrelas`, ranks, 5 notas/contribuições e ~35 KPIs brutos (UFRN + Lattes + OpenAlex).</td></tr>
      <tr><td><span class="mono">fato_avaliacao_semestral</span></td><td>`(siape, ano, per)`</td><td class="num">{_fmt_br(tc['fato_avaliacao_semestral'])}</td><td>Série temporal `2013–2026.1` de avaliação discente (bruta vs. bayesiana) para o gráfico de evolução.</td></tr>
      <tr><td><span class="mono">fato_turma_docente</span></td><td>`(id_turma, siape)`</td><td class="num">{_fmt_br(tc['fato_turma_docente'])}</td><td>Turmas consolidadas `2022–2025` com flag de codocência, discentes rateados e notas da turma.</td></tr>
      <tr><td><span class="mono">fato_producao_anual</span></td><td>`(siape, ano)`</td><td class="num">{_fmt_br(tc['fato_producao_anual'])}</td><td>Série anual unificada (CH, orientações, IC, OpenAlex, painel Novo Lattes, extensão e gestão).</td></tr>
      <tr><td><span class="mono">fato_atividade_destaque</span></td><td>`id_evidencia`</td><td class="num">{_fmt_br(tc['fato_atividade_destaque'])}</td><td>Evidências auditáveis por pilar (projetos, grupos, extensão, obras OpenAlex, artigos JCR, funções).</td></tr>
      <tr><td><span class="mono">agg_unidade_metricas</span></td><td>`(id_unid, versao)`</td><td class="num">{_fmt_br(tc['agg_unidade_metricas'])}</td><td>Médias, medianas, P25/P75, distribuição `1★–5★` e referência do Radar por Centro/Departamento.</td></tr>
      <tr><td><span class="mono">fts_docente</span> / <span class="mono">fts_componente</span></td><td>FTS5 virtual</td><td class="num">{_fmt_br(tc['fts_docente'])} / {_fmt_br(tc['fts_componente'])}</td><td>Busca instantânea full-text sem acentos + 3 views (`vw_ranking_atual`, `vw_componente_docentes`, `vw_metodologia_distribuicao`).</td></tr>
    </tbody>
  </table>

  <!-- =========================================================================
       SECAO 6 — RESULTADOS EMPIRICOS, VALIDACAO E CASO EAJ
       ========================================================================= -->
  <div class="section-banner page-break">
    <div class="sec-kicker">Seção 6 · Ciência de Dados Aplicada</div>
    <h2>Resultados Empíricos, Validação Estatística e Estudo de Caso EAJ</h2>
  </div>

  <p>
    A distribuição empírica dos escores nos <strong>{_fmt_br(ru['total_elegiveis'])}</strong> docentes elegíveis da UFRN
    apresenta formato aproximadamente simétrico e bem calibrado: média <strong>{_fmt_br(ru['score_medio'])}</strong>,
    mediana <strong>{_fmt_br(ru['score_mediano'])}</strong>, desvio-padrão <strong>{_fmt_br(ru['score_dp'])}</strong>,
    P25 = <strong>{_fmt_br(ru['score_p25'])}</strong> e P75 = <strong>{_fmt_br(ru['score_p75'])}</strong>, com
    <strong>{_fmt_br(ru['pct_com_avaliacao_discente'], 1)}%</strong> cobertos por avaliação discente na janela.
  </p>

  {_svg_star_distribution(ru['distribuicao_estrelas'], ru['total_elegiveis'])}

  <h3>6.1 Validação Convergente Externa e Análise de Sensibilidade</h3>
  <div class="two-col">
    <div class="callout green" style="margin:0;">
      <div class="callout-title">Validação Externa (Sem Leakage!)</div>
      <p style="font-size:8.6pt;margin:0;">
        Cruzamos nosso `score_final` com a <strong>pontuação oficial de progressão docente da UFRN</strong>
        (`avaliacoes-de-desempenho-de-docentes.pontuacao_total`, mantida 100% fora da fórmula).
        Nos <strong>{_fmt_br(vext['n_pareados'])} docentes pareados</strong>, obtivemos correlação de Spearman
        <strong>ρ = {_fmt_br(vext['spearman_rho'], 4)}</strong> (<em>p</em> = {vext['p_value']:.2e}), confirmando forte
        validade convergente com a avaliação institucional oficial!
      </p>
    </div>
    <div class="callout" style="margin:0;">
      <div class="callout-title">Robustez Ordinal (Kendall's τ)</div>
      <p style="font-size:8.6pt;margin:0;">
        Ao perturbar os pesos oficiais em <strong>±5 pontos percentuais</strong> em cada pilar principal,
        o coeficiente médio de Kendall foi <strong>τ = {_fmt_br(val['tau_medio_pesos_global'], 4)}</strong>,
        com sobreposição do Top 100 entre <strong>88% e 99%</strong>. Variando o shrinkage (<em>m</em> ∈ {{15, 30, 50}}),
        a concordância permaneceu <strong>τ ≥ 0,9951</strong>.
      </p>
    </div>
  </div>

  {_svg_sensitivity_chart(val['sensibilidade_pesos'])}

  <table>
    <thead>
      <tr>
        <th style="width:24%;">Parâmetro de Shrinkage</th>
        <th style="width:20%;" class="num">Kendall's τ (Final)</th>
        <th>Interpretação Estatística</th>
      </tr>
    </thead>
    <tbody>
      {shrink_rows}
    </tbody>
  </table>

  <h3>6.2 Desempenho Comparativo por Centro Acadêmico (Top 10 + Destaque EAJ)</h3>
  <table>
    <thead>
      <tr>
        <th style="width:13%;">Sigla</th>
        <th>Centro / Unidade Acadêmica Especializada</th>
        <th style="width:11%;" class="num">Elegíveis</th>
        <th style="width:11%;" class="num">Média</th>
        <th style="width:11%;" class="num">Mediana</th>
        <th style="width:9%;" class="num">5★</th>
      </tr>
    </thead>
    <tbody>
      {centros_rows}
    </tbody>
  </table>

  <h3>6.3 Estudo de Caso Auditável: Prof. Dr. Josenalde Barbosa de Oliveira (EAJ-UFRN)</h3>
  <p>
    Para demonstrar a rastreabilidade ponta a ponta (SIGAA + Novo Lattes + OpenAlex + ORCID), analisamos o perfil do
    docente de referência da disciplina — <strong>Prof. Dr. Josenalde Barbosa de Oliveira</strong>
    (`siape = 1375337`, `id_lattes = 0503501772199456`, ORCID `0000-0001-8297-9678`, OpenAlex `A5042650124`):
    <strong>Score {_fmt_br(j['score_final'])} · {j['estrelas']}★ · #{j['rank_centro']} na EAJ · #{j['rank_geral']} na UFRN</strong>,
    com <strong>3 pilares ≥ 60</strong> e <strong>3 selos</strong>:
    {''.join(f'<span class="badge gold">{html.escape(s)}</span>' for s in ctx['josenalde_selos'])}.
  </p>

  {_svg_josenalde_pillars(j)}

  <table>
    <thead>
      <tr>
        <th>Avaliação Discente</th>
        <th>Ensino &amp; Formação</th>
        <th>Pesquisa (SIGAA + Lattes + OpenAlex)</th>
        <th>Extensão &amp; Aberto</th>
      </tr>
    </thead>
    <tbody>
      <tr>
        <td>Média bruta: <strong>{_fmt_br(j['aval_media_bruta'], 3)}</strong><br/>Bayesiana: <strong>{_fmt_br(j['aval_media_bayesiana'], 3)}</strong><br/>Respondentes: <strong>{_fmt_br(j['aval_qtd_discentes'])}</strong></td>
        <td>CH total: <strong>{_fmt_br(j['ens_ch_total'], 0)}h</strong><br/>Turmas: <strong>{j['ens_qtd_turmas']}</strong><br/>Orientações: <strong>{j['ens_orientacoes_total']}</strong></td>
        <td>Projetos coord.: <strong>{j['pesq_projetos_coord']}</strong> · IC: <strong>{j['pesq_bolsistas_ic']}</strong><br/>OpenAlex: <strong>{j['pesq_obras_openalex']} obras</strong> ({j['pesq_citacoes_openalex']} cit.)<br/>Lattes: <strong>{j['lattes_artigos_periodicos']} art. JCR</strong> · <strong>{j['lattes_patentes']} patente</strong></td>
        <td>Ações extensão: <strong>{j['ext_acoes_total']}</strong><br/>Lattes atual.: <strong>2026-11-30</strong><br/>ORCID + 87,5% Open Access</td>
      </tr>
    </tbody>
  </table>

  <!-- =========================================================================
       SECAO 7 — SISTEMA WEB, ARQUITETURA E GALERIA [ITEM C]
       ========================================================================= -->
  <div class="section-banner page-break">
    <div class="sec-kicker">Seção 7 · Engenharia de Software &amp; Produto [Item c]</div>
    <h2>Sistema Web, Arquitetura da API e Galeria das 6 Telas</h2>
  </div>

  <div class="two-col" style="margin-bottom:8px;">
    <div class="mini-card">
      <h4>Mapa de Diretórios do Repositório</h4>
      <pre class="cmd" style="margin:4px 0 0 0;font-size:7.6pt;padding:7px 9px;">projeto-ranking/
├── db/          schema.sql, DER.md
├── etl/         bronze_*, silver_transform,
│                gold_scoring, load_sqlite, validate
├── backend/     main.py, db.py, schemas.py, routers/
├── frontend/    React + TS + Vite + Tailwind + Recharts
├── tests/       test_etl_scoring.py (7) + test_api.py (6)
├── scripts/     generate_study_pdf.py, generate_slides.py
└── docs/        metodologia_publica.md, entrega/</pre>
    </div>
    <div class="mini-card">
      <h4>Endpoints REST FastAPI (`/api/v1/*`)</h4>
      <ul style="font-size:8.2pt;margin-bottom:0;">
        <li><span class="mono">GET /api/v1/health</span> — saúde e versão ativa do banco;</li>
        <li><span class="mono">GET /api/v1/docentes</span> — busca FTS5, 12+ filtros, paginação e <strong>Simulador de Pesos</strong> (`w_aval..w_aberto`);</li>
        <li><span class="mono">GET /api/v1/docentes/{{siape}}</span> — perfil, Radar, séries e evidências;</li>
        <li><span class="mono">GET /api/v1/comparar?siapes=...</span> — até 4 docentes lado a lado;</li>
        <li><span class="mono">GET /api/v1/unidades[/id]</span> — ranking de Centros/Deptos;</li>
        <li><span class="mono">GET /api/v1/componentes[/cod]</span> — busca por disciplina;</li>
        <li><span class="mono">GET /api/v1/metodologia</span> — fórmulas, histograma e validação.</li>
      </ul>
    </div>
  </div>

  <h3>Galeria Comentada do Sistema em Produção (Screenshots Reais `1440×900`)</h3>
  {''.join(shot_cards_html)}

  <!-- =========================================================================
       SECAO 8 — GUIA DE ESTUDO PARA A APRESENTACAO & FAQ DA BANCA
       ========================================================================= -->
  <div class="section-banner page-break">
    <div class="sec-kicker">Seção 8 · Preparação da Equipe</div>
    <h2>Roteiro de Apresentação (10 min), FAQ da Banca &amp; Comandos</h2>
  </div>

  <h3>8.1 Divisão Sugerida de Falas da Equipe (10 minutos totais)</h3>
  <table>
    <thead>
      <tr>
        <th style="width:24%;">Integrante</th>
        <th style="width:12%;">Tempo</th>
        <th style="width:26%;">Bloco / Slides</th>
        <th>Pontos-Chave para Destacar na Fala</th>
      </tr>
    </thead>
    <tbody>
      <tr>
        <td><strong>Arthur Vinicius Ribeiro Silva</strong></td>
        <td>~3,5 min</td>
        <td>Contexto, Dados Reais, Novo Lattes &amp; ETL (Slides 1–4)</td>
        <td>Benchmark (*Ranking dos Políticos* + *Circular UFRN*); 17 bases `dados.ufrn.br` (769,7 MB); por que descartamos `projetos-de-pesquisa` e bases de 2020; descoberta dos endpoints abertos do <strong>Novo Lattes</strong> sem burlar reCAPTCHA; pipeline `Bronze → Silver → Gold` em DuckDB (22s).</td>
      </tr>
      <tr>
        <td><strong>Ayron Gabryew Dias da Costa Matos</strong></td>
        <td>~3,5 min</td>
        <td>Metodologia do Score, Anti-Viés, Banco &amp; Validação (Slides 5–8)</td>
        <td>5 pilares (`30/25/25/15/5%`), elegibilidade (`2.223`/`2.865`), <strong>Shrinkage Bayesiano ($m=30$)</strong> (dar o exemplo de 5 vs. 200 alunos!), operador híbrido 60/40, cláusula de equilíbrio das 5★, DER (`13 tabelas + 2 FTS5 + 3 views`), Spearman `0,6204` e Kendall `0,9605`.</td>
      </tr>
      <tr>
        <td><strong>Heitor Felipe Otaciano dos Santos</strong></td>
        <td>~3,0 min</td>
        <td>Sistema Web ao Vivo, Caso Prof. Josenalde &amp; Conclusão (Slides 9–12)</td>
        <td>Demo ao vivo em `http://localhost:8000`: filtro EAJ, <strong>Simulador "Meu Ranking"</strong>, perfil `/docentes/1375337` (Prof. Josenalde com Radar + Novo Lattes + 3 selos), Comparador Top 3 EAJ, Unidades, Componentes e `/metodologia`.</td>
      </tr>
    </tbody>
  </table>

  <h3>8.2 8 Perguntas Difíceis da Banca (com Respostas Prontas para Estudar!)</h3>

  <div class="faq-card">
    <div class="faq-q">1. "Os pesos (30/25/25/15/5%) não são arbitrários? E se eu der mais valor à pesquisa ou à didática?"</div>
    <p class="faq-a"><strong>Resposta:</strong> Os pesos refletem o tripé constitucional da universidade pública (Ensino + Avaliação = 55%, Pesquisa = 25%, Extensão = 15%, Presença Aberta/Gestão = 5%), e comprovamos via <strong>análise de sensibilidade (±5 p.p.)</strong> que o ranking é altamente estável (<strong>Kendall's τ = 0,9605</strong>, 88%–99% de sobreposição no Top 100). Além disso, o sistema oferece o simulador interativo <strong>"Meu Ranking"</strong> para o usuário testar seus próprios pesos sem perder o score oficial de referência.</p>
  </div>

  <div class="faq-card">
    <div class="faq-q">2. "Um professor que deu 1 turma com 5 alunos nota 10 não vai para o topo injustamente?"</div>
    <p class="faq-a"><strong>Resposta:</strong> Não! Aplicamos <strong>Shrinkage Bayesiano Empírico com m = 30</strong> para a média do Centro (`μ₀,c`). Com apenas 5 respostas, a estimativa é fortemente regularizada para a média do centro; já com 200 respostas, prevalece a média real observada. Além disso, o selo <em>Excelência Didática</em> exige no mínimo 50 discentes avaliadores.</p>
  </div>

  <div class="faq-card">
    <div class="faq-q">3. "Vocês não puniram docentes de Humanas/Artes ao usar OpenAlex ou docentes de fora da EAJ que não tiveram Lattes coletado?"</div>
    <p class="faq-a"><strong>Resposta:</strong> Tratamos ambos os vieses explicitamente: (i) o operador <strong>Φc</strong> combina 60% escala global + <strong>40% percentil intra-centro</strong>, comparando cada docente com pares da sua própria área, e o Novo Lattes contabiliza livros, capítulos e produção cultural/artística; (ii) para docentes fora do escopo externo (`--enrich-scope eaj`), o pilar Pesquisa renormaliza sobre os indicadores universais do SIGAA (`q1+q2`), evitando qualquer vantagem artificial da EAJ — tanto que o Top 10 geral da UFRN reúne CCHLA, CCS, CERES, CCSA, CE e CT.</p>
  </div>

  <div class="faq-card">
    <div class="faq-q">4. "Como vocês coletaram o Lattes se o CNPq possui CAPTCHA?"</div>
    <p class="faq-a"><strong>Resposta:</strong> <strong>Nunca burlamos CAPTCHA.</strong> Apenas a busca textual do Novo Lattes (`cv-list`) exige reCAPTCHA v3. Nós obtemos o `id_lattes` de 16 dígitos de forma determinística pelo <strong>Portal Público do SIGAA</strong> indexado por `siape` (sem CAPTCHA e sem homônimos) e consultamos exclusivamente os 4 endpoints REST públicos de leitura por `id16` (`/estrutura`, `/indicadores/painel`, `/citacoes`, `/redes-sociais`) com rate-limit respeitoso e cache local.</p>
  </div>

  <div class="faq-card">
    <div class="faq-q">5. "Por que não usaram a taxa de aprovação dos alunos (`matriculas-componentes`) na pontuação?"</div>
    <p class="faq-a"><strong>Resposta:</strong> Por decisão ética e metodológica: premiar alta taxa de aprovação criaria um incentivo perverso à "aprovação fácil" (Lei de Goodhart), degradando o rigor acadêmico. Usamos `matriculas-componentes` exclusivamente para medir o volume real de discentes atendidos por turma, rateado proporcionalmente em caso de codocência.</p>
  </div>

  <div class="faq-card">
    <div class="faq-q">6. "Como vocês validaram se esse score faz sentido na vida real da UFRN?"</div>
    <p class="faq-a"><strong>Resposta:</strong> Mantivemos a base oficial `avaliacoes-de-desempenho-de-docentes` (usada nas progressões de carreira da UFRN) 100% fora da fórmula e calculamos a correlação de Spearman entre ela e nosso score final. Nos <strong>2.068 docentes pareados</strong>, obtivemos <strong>ρ = 0,6204 (p &lt; 10⁻²¹⁹)</strong> — forte validação convergente externa sem data leakage.</p>
  </div>

  <div class="faq-card">
    <div class="faq-q">7. "Por que escolheram SQLite + DuckDB em vez de PostgreSQL ou MongoDB?"</div>
    <p class="faq-a"><strong>Resposta:</strong> O fluxo é analítico batch (`DuckDB` processa 770 MB de CSVs em 22 segundos) seguido de um portal 100% <em>read-heavy</em> (`~37,6 MB`). O <strong>SQLite em modo read-only com FTS5</strong> entrega consultas em &lt; 5 ms, zera risco de falha de infraestrutura na apresentação ao vivo e o `db/schema.sql` é ANSI-SQL diretamente portável para PostgreSQL em deploy corporativo.</p>
  </div>

  <div class="faq-card">
    <div class="faq-q">8. "É possível expandir o enriquecimento Novo Lattes + OpenAlex para todos os 2.865 docentes da UFRN?"</div>
    <p class="faq-a"><strong>Resposta:</strong> Sim! O pipeline já implementa o parâmetro `--enrich-scope all` com cache incremental guiado por `DATA-ATUALIZACAO` do Novo Lattes. A primeira execução completa para toda a UFRN leva ~40–50 minutos respeitando rate-limits éticos, e atualizações subsequentes levam menos de 5 minutos.</p>
  </div>

  <h3>8.3 Comandos para Executar o Projeto ao Vivo</h3>
  <pre class="cmd"># 1. Reconstruir Silver → Gold → SQLite → Validação (usando Bronze/cache já baixado, ~22s)
uv run python -m etl.run_pipeline --skip-download --skip-enrichment

# 2. Rodar toda a suíte de testes automatizados (ETL + Fórmulas + API FastAPI: 13/13)
uv run pytest -v

# 3. Subir o sistema completo (API FastAPI + Frontend React buildado) em um único comando
uv run uvicorn backend.main:app --host 127.0.0.1 --port 8000
# Abrir no navegador: http://localhost:8000  (e Swagger em http://localhost:8000/docs)</pre>

</div>
</body>
</html>
"""


def _polish_html_inline(raw_html: str) -> str:
    """Converte eventuais marcadores inline (`codigo`, $m=...$, *italico*) em HTML limpo."""
    s = raw_html
    s = s.replace("($m=30$)", "(<em>m</em> = 30)")
    s = s.replace("($m \\in {15, 30, 50}$)", "(<em>m</em> ∈ {15, 30, 50})")
    s = s.replace('*"Meu Ranking"*', '<em>"Meu Ranking"</em>')
    s = s.replace("*Ranking dos Políticos*", "<em>Ranking dos Políticos</em>")
    s = s.replace("*Circular UFRN*", "<em>Circular UFRN</em>")
    # Converte crases `...` fora de blocos <pre> em <code class="inline-code">
    parts = re.split(r"(<pre\b.*?</pre>)", s, flags=re.DOTALL)
    for i in range(0, len(parts), 2):
        parts[i] = re.sub(r"`([^`]+)`", r'<code class="inline-code">\1</code>', parts[i])
    return "".join(parts)


def generate_study_pdf(output_pdf: Path = OUTPUT_PDF) -> tuple[Path, int]:
    if not CHROME_BIN.exists():
        raise FileNotFoundError(f"Google Chrome não encontrado em {CHROME_BIN}")

    ctx = _load_real_context()
    html_str = _polish_html_inline(build_html(ctx))
    output_pdf.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.NamedTemporaryFile("w", suffix=".html", encoding="utf-8", delete=False) as tf:
        tf.write(html_str)
        html_path = Path(tf.name)

    try:
        cmd = [
            str(CHROME_BIN),
            "--headless=new",
            "--disable-gpu",
            "--no-sandbox",
            "--no-pdf-header-footer",
            f"--print-to-pdf={output_pdf}",
            html_path.as_uri(),
        ]
        res = subprocess.run(cmd, capture_output=True, text=True, check=False)
        if res.returncode != 0 or not output_pdf.exists():
            raise RuntimeError(f"Falha ao gerar PDF via Chrome: {res.stderr}")
    finally:
        html_path.unlink(missing_ok=True)

    raw = output_pdf.read_bytes()
    page_count = len(re.findall(rb"/Type\s*/Page\b", raw))
    return output_pdf, page_count


if __name__ == "__main__":
    pdf_path, n_pages = generate_study_pdf()
    size_mb = pdf_path.stat().st_size / (1024 * 1024)
    print(f"PDF gerado com sucesso: {pdf_path} ({n_pages} páginas, {size_mb:.2f} MB)")
