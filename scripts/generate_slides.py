#!/usr/bin/env python3
"""Gera a apresentação widescreen 16:9 do Ranking dos Docentes da UFRN em:
1. PowerPoint editável (.pptx) com gráficos PNG (matplotlib), screenshots reais e Notas do Apresentador
2. PDF widescreen 16:9 (.pdf) via HTML/CSS + Google Chrome headless

Execução recomendada:
    uv run --with python-pptx --with matplotlib --with pillow python scripts/generate_slides.py
"""

from __future__ import annotations

import base64
import html
import json
import subprocess
import tempfile
from pathlib import Path
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from PIL import Image
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt

# ---------------------------------------------------------------------------
# Caminhos e constantes institucionais UFRN / EAJ
# ---------------------------------------------------------------------------
ROOT = Path(__file__).resolve().parent.parent
VALIDACAO_PATH = ROOT / "data" / "gold" / "validacao_estatistica.json"
ENRICH_PATH = ROOT / "data" / "bronze" / "manifest_enrichment.json"
SCREENSHOTS_DIR = ROOT / "docs" / "assets" / "screenshots"
OUT_DIR = ROOT / "docs" / "entrega"
PPTX_OUT = OUT_DIR / "apresentacao_ranking_docentes_ufrn.pptx"
PDF_OUT = OUT_DIR / "apresentacao_ranking_docentes_ufrn.pdf"
CHROME_BIN = Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")

# Paleta oficial UFRN
HEX_NAVY = "#082447"
HEX_DEEP = "#003B73"
HEX_BLUE = "#0077C8"
HEX_CYAN = "#0EA5E9"
HEX_GOLD = "#D99B00"
HEX_AMBER = "#F59E0B"
HEX_BG = "#F5F8FC"
HEX_BORDER = "#DCE6F2"
HEX_TEXT = "#0F172A"
HEX_MUTED = "#52657D"
HEX_INDIGO = "#6366F1"
HEX_GREEN = "#10B981"
HEX_WHITE = "#FFFFFF"

C_NAVY = RGBColor(0x08, 0x24, 0x47)
C_DEEP = RGBColor(0x00, 0x3B, 0x73)
C_BLUE = RGBColor(0x00, 0x77, 0xC8)
C_CYAN = RGBColor(0x0E, 0xA5, 0xE9)
C_GOLD = RGBColor(0xD9, 0x9B, 0x00)
C_AMBER = RGBColor(0xF5, 0x9E, 0x0B)
C_BG = RGBColor(0xF5, 0xF8, 0xFC)
C_BORDER = RGBColor(0xDC, 0xE6, 0xF2)
C_TEXT = RGBColor(0x0F, 0x17, 0x2A)
C_MUTED = RGBColor(0x52, 0x65, 0x7D)
C_INDIGO = RGBColor(0x63, 0x66, 0xF1)
C_GREEN = RGBColor(0x10, 0xB9, 0x81)
C_WHITE = RGBColor(0xFF, 0xFF, 0xFF)
C_LIGHT_SKY = RGBColor(0xE8, 0xF3, 0xFC)
C_LIGHT_GOLD = RGBColor(0xFE, 0xF6, 0xE0)
C_LIGHT_GREEN = RGBColor(0xE7, 0xF8, 0xF1)
C_LIGHT_ROSE = RGBColor(0xFD, 0xEC, 0xEE)
C_ROSE = RGBColor(0xBE, 0x12, 0x3C)

INSTITUICAO = "Universidade Federal do Rio Grande do Norte (UFRN) · Escola Agrícola de Jundiaí (EAJ)"
CURSO = "Tecnologia em Análise e Desenvolvimento de Sistemas (ADS)"
DISCIPLINA = "Fundamentos e Técnicas em Ciência de Dados"
DOCENTE = "Prof. Dr. Josenalde Barbosa de Oliveira"
EQUIPE = (
    "Arthur Vinicius Ribeiro Silva · Ayron Gabryew Dias da Costa Matos · "
    "Heitor Felipe Otaciano dos Santos"
)
LOCAL_SEMESTRE = "Macaíba - RN · 2026.2"
FOOTER_TEXT = "Ranking dos Docentes da UFRN · ADS / EAJ-UFRN · Fundamentos e Técnicas em Ciência de Dados · 2026.2"


def fmt_br(val: float, dec: int = 2) -> str:
    return f"{val:,.{dec}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def fmt_int(val: int) -> str:
    return f"{val:,}".replace(",", ".")


def load_metrics() -> dict[str, Any]:
    val = json.loads(VALIDACAO_PATH.read_text(encoding="utf-8"))
    enr = json.loads(ENRICH_PATH.read_text(encoding="utf-8"))
    return {"val": val, "enr": enr}


# ---------------------------------------------------------------------------
# 1. Geração de gráficos PNG nítidos via matplotlib
# ---------------------------------------------------------------------------
def generate_charts(metrics: dict[str, Any], tmp_dir: Path) -> dict[str, Path]:
    val = metrics["val"]
    plt.rcParams["font.sans-serif"] = ["DejaVu Sans", "Arial", "Helvetica"]
    plt.rcParams["axes.edgecolor"] = HEX_BORDER
    plt.rcParams["axes.linewidth"] = 0.9

    # Chart 1: Distribuição de Estrelas (UFRN Elegíveis)
    dist = val["resumo_ufrn"]["distribuicao_estrelas"]
    total_eleg = val["resumo_ufrn"]["total_elegiveis"]
    labels = ["5★\nExcelência", "4★\nAlto Desemp.", "3★\nSólido", "2★\nConsolidação", "1★\nInicial"]
    counts = [dist["5"], dist["4"], dist["3"], dist["2"], dist["1"]]
    colors = [HEX_GOLD, HEX_BLUE, HEX_CYAN, "#64748B", "#94A3B8"]

    fig, ax = plt.subplots(figsize=(6.2, 3.3), dpi=240)
    fig.patch.set_facecolor("white")
    ax.set_facecolor("white")
    bars = ax.bar(labels, counts, color=colors, width=0.58, edgecolor="none", zorder=3)
    ax.grid(axis="y", linestyle="--", alpha=0.45, color="#CBD5E1", zorder=0)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.set_ylim(0, max(counts) * 1.24)
    ax.set_ylabel("Docentes Elegíveis", fontsize=9.5, fontweight="bold", color=HEX_NAVY)
    ax.tick_params(axis="x", labelsize=8.8, colors=HEX_NAVY)
    ax.tick_params(axis="y", labelsize=8.5, colors=HEX_MUTED)
    ax.set_title(
        f"Distribuição de Estrelas — UFRN Elegíveis (n = {fmt_int(total_eleg)})",
        fontsize=10.5,
        fontweight="bold",
        color=HEX_NAVY,
        pad=10,
    )
    for bar, cnt in zip(bars, counts):
        pct = cnt / total_eleg * 100
        ax.text(
            bar.get_x() + bar.get_width() / 2,
            bar.get_height() + max(counts) * 0.03,
            f"{fmt_int(cnt)}\n({fmt_br(pct, 1)}%)",
            ha="center",
            va="bottom",
            fontsize=8.2,
            fontweight="bold",
            color=HEX_NAVY,
        )
    fig.tight_layout()
    p_estrelas = tmp_dir / "chart_estrelas.png"
    fig.savefig(p_estrelas, dpi=240)
    plt.close(fig)

    # Chart 2: Sensibilidade Kendall's tau (±5 p.p.)
    sens = val["sensibilidade_pesos"]
    tau_med = val["tau_medio_pesos_global"]
    s_labels = [s["cenario"].replace("avaliacao", "Avaliação").replace("ensino", "Ensino").replace("pesquisa", "Pesquisa").replace("extensao", "Extensão") for s in sens][::-1]
    s_vals = [s["kendall_tau_global"] for s in sens][::-1]
    s_colors = [HEX_BLUE if v >= 0.96 else HEX_CYAN for v in s_vals]

    fig, ax = plt.subplots(figsize=(6.2, 3.3), dpi=240)
    fig.patch.set_facecolor("white")
    ax.set_facecolor("white")
    y_pos = range(len(s_labels))
    bars = ax.barh(y_pos, s_vals, color=s_colors, height=0.6, zorder=3)
    ax.axvline(tau_med, color=HEX_GOLD, linestyle="--", linewidth=1.9, zorder=4)
    ax.text(
        tau_med + 0.003,
        0.55,
        f"Média τ = {fmt_br(tau_med, 4)}",
        fontsize=8.4,
        fontweight="bold",
        color="#92400E",
        va="center",
        ha="left",
        bbox={"boxstyle": "round,pad=0.32", "facecolor": "#FEF6E0", "edgecolor": HEX_GOLD, "linewidth": 1.0},
        zorder=5,
    )
    ax.set_yticks(list(y_pos))
    ax.set_yticklabels(s_labels, fontsize=8.5, color=HEX_NAVY)
    ax.set_xlim(0.90, 1.005)
    ax.grid(axis="x", linestyle="--", alpha=0.45, color="#CBD5E1", zorder=0)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.tick_params(axis="x", labelsize=8.3, colors=HEX_MUTED)
    ax.set_xlabel("Correlação de Ordem (Kendall's τ Global)", fontsize=9, fontweight="bold", color=HEX_NAVY)
    ax.set_title(
        "Estabilidade sob Perturbação de Pesos (±5 p.p.)",
        fontsize=10.5,
        fontweight="bold",
        color=HEX_NAVY,
        pad=10,
    )
    for bar, v in zip(bars, s_vals):
        ax.text(
            v - 0.002,
            bar.get_y() + bar.get_height() / 2,
            fmt_br(v, 4),
            ha="right",
            va="center",
            fontsize=8.0,
            fontweight="bold",
            color="white",
        )
    fig.tight_layout()
    p_sens = tmp_dir / "chart_sensibilidade.png"
    fig.savefig(p_sens, dpi=240)
    plt.close(fig)

    # Chart 3: Donut dos 5 Pilares
    p_names = ["Avaliação\n30%", "Ensino\n25%", "Pesquisa\n25%", "Extensão\n15%", "Aberto &\nGestão 5%"]
    p_weights = [30, 25, 25, 15, 5]
    p_colors = [HEX_BLUE, HEX_CYAN, HEX_INDIGO, HEX_GREEN, HEX_GOLD]

    fig, ax = plt.subplots(figsize=(4.8, 3.9), dpi=240)
    fig.patch.set_facecolor("white")
    wedges, texts = ax.pie(
        p_weights,
        labels=p_names,
        colors=p_colors,
        startangle=135,
        counterclock=False,
        wedgeprops={"width": 0.42, "edgecolor": "white", "linewidth": 2.4},
        textprops={"fontsize": 9.2, "fontweight": "bold", "color": HEX_NAVY},
        labeldistance=1.14,
    )
    ax.text(0, 0.08, "0 – 100", ha="center", va="center", fontsize=17, fontweight="bold", color=HEX_NAVY)
    ax.text(0, -0.14, "Score Oficial\n5 Pilares", ha="center", va="center", fontsize=9.2, color=HEX_MUTED, fontweight="bold")
    ax.set(aspect="equal")
    fig.tight_layout()
    p_donut = tmp_dir / "chart_pilares_donut.png"
    fig.savefig(p_donut, dpi=240)
    plt.close(fig)

    return {
        "estrelas": p_estrelas,
        "sensibilidade": p_sens,
        "donut": p_donut,
    }


# ---------------------------------------------------------------------------
# 2. Notas do Apresentador (todos os 12 slides)
# ---------------------------------------------------------------------------
PRESENTER_NOTES: list[str] = [
    (
        "SLIDE 1 — CAPA (Fala sugerida: Arthur · ~30s)\n"
        "• Cumprimentar o Prof. Dr. Josenalde Barbosa de Oliveira e a turma de ADS/EAJ-UFRN.\n"
        "• Apresentar os 3 integrantes do grupo e o objetivo central: construir de ponta a ponta um "
        "Ranking Multidimensional dos Docentes da UFRN com metodologia pública, dados reais e sistema web ao vivo."
    ),
    (
        "SLIDE 2 — PROBLEMA, BENCHMARKS & PROPOSTA (Fala sugerida: Arthur · ~50s)\n"
        "• Explicar por que rankings unidimensionais falham: amostra pequena na avaliação discente distorce resultados "
        "e ignora pesquisa, extensão e gestão.\n"
        "• Destacar o que absorvemos do Ranking dos Políticos (decomposição transparente, comparador, 'Meu Ranking') "
        "e do Circular UFRN (busca rápida por disciplina e aviso ético) e onde avançamos com 5 pilares + Novo Lattes + OpenAlex."
    ),
    (
        "SLIDE 3 — FONTES REAIS & DESCOBERTA DO NOVO LATTES (Fala sugerida: Ayron · ~60s)\n"
        "• Reforçar que trabalhamos com 17 bases reais de dados.ufrn.br (33 CSVs, 769,7 MB, janela 2022.1–2025.2).\n"
        "• Destacar o rigor de Ciência de Dados ao descartar 4 bases defeituosas/congeladas (ex.: projetos-de-pesquisa "
        "com coordenador vazio; indicadores-de-pesquisa congelado em 2020).\n"
        "• Explicar a descoberta ética do Novo Lattes: nunca burlamos o reCAPTCHA v3 da busca textual — extraímos o ID "
        "de 16 dígitos via portal público do SIGAA e consultamos apenas os 4 endpoints REST públicos do CNPq."
    ),
    (
        "SLIDE 4 — PIPELINE MEDALLION & RECORTE EAJ (Fala sugerida: Ayron · ~60s)\n"
        "• Percorrer o fluxo Bronze → Silver → Gold em Python + DuckDB, gerando o banco final SQLite de 37,61 MB em ~22s.\n"
        "• Citar saneamentos reais: rateio em codocência, recuperação de 33 departamentos faltantes em unidades.csv "
        "(elevando cobertura de centro para 98,6%) e remoção de ações de extensão canceladas.\n"
        "• Mostrar os números reais da EAJ-UFRN: 120 docentes ativos, 100% consultados no SIGAA, 63 Novo Lattes validados, "
        "88 OpenAlex e 60 ORCID."
    ),
    (
        "SLIDE 5 — METODOLOGIA DO SCORE: 5 PILARES & ELEGIBILIDADE (Fala sugerida: Heitor · ~60s)\n"
        "• Detalhar os 5 pesos oficiais: 30% Avaliação, 25% Ensino, 25% Pesquisa, 15% Extensão e 5% Presença Aberta & Gestão.\n"
        "• Explicar a renormalização protetiva: se um docente não tem avaliação discente no período, o denominador ajusta "
        "para 0,70 sem puni-lo com nota zero.\n"
        "• Explicar elegibilidade: 2.223 elegíveis de 2.865 ativos (recém-ingressos e substitutos continuam visíveis com aviso)."
    ),
    (
        "SLIDE 6 — CONTROLES ANTI-VIÉS, ESTRELAS & 9 SELOS (Fala sugerida: Heitor · ~60s)\n"
        "• Explicar intuitivamente o Shrinkage Bayesiano (m=30): uma turma com 5 respostas é puxada suavemente em direção "
        "à média do centro, enquanto 200 respostas prevalecem.\n"
        "• Explicar o operador híbrido 60% global / 40% intra-centro, a fusão MAX(Lattes, OpenAlex) sem dupla contagem e "
        "a Cláusula de Equilíbrio das 5★ (exige Score >= 80 E pelo menos 3 pilares >= 60).\n"
        "• Apresentar os 9 selos positivos de mérito (incluindo Inovação Tecnológica e Produção Cultural)."
    ),
    (
        "SLIDE 7 — MODELAGEM DO BANCO DE DADOS FINAL (Fala sugerida: Heitor · ~50s)\n"
        "• Mostrar a arquitetura relacional-dimensional híbrida: 13 tabelas normalizadas, 2 índices FTS5 (busca instantânea "
        "de docentes e disciplinas em < 5 ms) e 3 views analíticas.\n"
        "• Justificar a escolha do SQLite (37,61 MB, zero setup na demo ao vivo, PRAGMA integrity_check = ok, 0 erros de FK) "
        "com DDL ANSI 100% portável para PostgreSQL."
    ),
    (
        "SLIDE 8 — RESULTADOS EMPÍRICOS & VALIDAÇÃO ESTATÍSTICA (Fala sugerida: Ayron · ~60s)\n"
        "• Comentar a distribuição saudável de estrelas (apenas 4,8% atingem 5★; média 57,56 e mediana 58,47).\n"
        "• Destacar a validação externa contra a pontuação oficial de progressão da UFRN (Spearman rho = 0,6204, p = 2,92e-220, "
        "n = 2.068) — sem vazamento na fórmula!\n"
        "• Destacar a estabilidade de Kendall tau = 0,9605 sob perturbação de ±5 p.p. e apresentar o caso real do Prof. Josenalde "
        "(SIAPE 1375337, Score 67,65, 4★, #19 EAJ, 3 selos)."
    ),
    (
        "SLIDE 9 — SISTEMA WEB: RANKING GERAL, EAJ & MEU RANKING (Fala sugerida: Arthur · ~50s)\n"
        "• Mostrar as telas reais capturadas ao vivo: KPIs no topo, pílula rápida alternando UFRN inteira vs. EAJ-UFRN.\n"
        "• Destacar o Simulador de Pesos ('Meu Ranking'): recalcula Score Simulado e variação de posição (Δ Rank) em tempo real "
        "mantendo sempre o Score Oficial visível."
    ),
    (
        "SLIDE 10 — SISTEMA WEB: PERFIL DETALHADO & COMPARADOR (Fala sugerida: Arthur · ~50s)\n"
        "• Mostrar o perfil do Prof. Josenalde (/docentes/1375337) com resumo do Novo Lattes, links públicos verificados, "
        "Radar (Docente vs. Depto vs. UFRN), decomposição transparente de pontos e abas por pilar.\n"
        "• Mostrar o Comparador lado a lado (/comparar) com Radar sobreposto e matriz de indicadores do Top 3 EAJ."
    ),
    (
        "SLIDE 11 — SISTEMA WEB: UNIDADES, DISCIPLINAS & METODOLOGIA (Fala sugerida: Arthur · ~45s)\n"
        "• Percorrer rapidamente as 3 telas complementares: /unidades (agregado por Centro/Depto destacando EAJ), "
        "/componentes (consulta por disciplina inspirada no Circular UFRN) e /metodologia (fórmulas, histograma, validação e aviso ético)."
    ),
    (
        "SLIDE 12 — ARQUITETURA, DEMO AO VIVO & PRÓXIMOS PASSOS (Fala sugerida: Arthur / Todos · ~45s)\n"
        "• Resumir a stack enxuta (Python/DuckDB → SQLite → FastAPI → React/Vite) e os 13/13 testes automatizados passando.\n"
        "• Comando único para subir a demo ao vivo: uv run uvicorn backend.main:app --host 127.0.0.1 --port 8000.\n"
        "• Convidar para a demonstração ao vivo no browser e abrir para perguntas da banca."
    ),
]


# ---------------------------------------------------------------------------
# 3. Helpers para python-pptx (layout limpo, zero sobreposição)
# ---------------------------------------------------------------------------
def set_slide_bg(slide, color: RGBColor) -> None:
    bg = slide.background
    fill = bg.fill
    fill.solid()
    fill.fore_color.rgb = color


def add_rect(
    slide,
    left: float,
    top: float,
    width: float,
    height: float,
    fill_color: RGBColor,
    border_color: RGBColor | None = None,
    border_pt: float = 0.75,
    rounded: bool = False,
):
    shape_type = MSO_SHAPE.ROUNDED_RECTANGLE if rounded else MSO_SHAPE.RECTANGLE
    shape = slide.shapes.add_shape(
        shape_type, Inches(left), Inches(top), Inches(width), Inches(height)
    )
    shape.fill.solid()
    shape.fill.fore_color.rgb = fill_color
    if border_color is not None:
        shape.line.color.rgb = border_color
        shape.line.width = Pt(border_pt)
    else:
        shape.line.fill.background()
    if rounded and shape.adjustments:
        shape.adjustments[0] = 0.06
    return shape


def add_text_box(
    slide,
    left: float,
    top: float,
    width: float,
    height: float,
    text: str,
    font_size: float = 12,
    bold: bool = False,
    color: RGBColor = C_TEXT,
    align: PP_ALIGN = PP_ALIGN.LEFT,
    font_name: str = "Arial",
    valign: MSO_ANCHOR = MSO_ANCHOR.TOP,
):
    tb = slide.shapes.add_textbox(Inches(left), Inches(top), Inches(width), Inches(height))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = valign
    tf.margin_left = Inches(0.04)
    tf.margin_right = Inches(0.04)
    tf.margin_top = Inches(0.02)
    tf.margin_bottom = Inches(0.02)
    p = tf.paragraphs[0]
    p.alignment = align
    run = p.add_run()
    run.text = text
    run.font.name = font_name
    run.font.size = Pt(font_size)
    run.font.bold = bold
    run.font.color.rgb = color
    return tb


def add_bullets(
    slide,
    left: float,
    top: float,
    width: float,
    height: float,
    items: list[tuple[str, str]],
    font_size: float = 11.5,
    color: RGBColor = C_TEXT,
    lead_color: RGBColor = C_NAVY,
    space_after: float = 6,
):
    tb = slide.shapes.add_textbox(Inches(left), Inches(top), Inches(width), Inches(height))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = Inches(0.04)
    tf.margin_right = Inches(0.04)
    tf.margin_top = Inches(0.02)
    tf.margin_bottom = Inches(0.02)
    for idx, (lead, body) in enumerate(items):
        p = tf.paragraphs[0] if idx == 0 else tf.add_paragraph()
        p.space_after = Pt(space_after)
        p.line_spacing = 1.15
        r_dot = p.add_run()
        r_dot.text = "▸ "
        r_dot.font.name = "Arial"
        r_dot.font.size = Pt(font_size)
        r_dot.font.bold = True
        r_dot.font.color.rgb = C_BLUE
        if lead:
            r_lead = p.add_run()
            r_lead.text = lead + " "
            r_lead.font.name = "Arial"
            r_lead.font.size = Pt(font_size)
            r_lead.font.bold = True
            r_lead.font.color.rgb = lead_color
        r_body = p.add_run()
        r_body.text = body
        r_body.font.name = "Arial"
        r_body.font.size = Pt(font_size)
        r_body.font.color.rgb = color
    return tb


def add_picture_fitted(
    slide, img_path: Path, left: float, top: float, max_w: float, max_h: float, with_frame: bool = True
) -> None:
    with Image.open(img_path) as im:
        iw, ih = im.size
    scale = min(max_w / iw, max_h / ih)
    w = iw * scale
    h = ih * scale
    x = left + (max_w - w) / 2
    y = top + (max_h - h) / 2
    if with_frame:
        add_rect(slide, x - 0.04, y - 0.04, w + 0.08, h + 0.08, C_WHITE, C_BORDER, border_pt=1.0, rounded=False)
    slide.shapes.add_picture(str(img_path), Inches(x), Inches(y), width=Inches(w), height=Inches(h))


def add_chrome(slide, slide_num: int, eyebrow: str, title: str) -> None:
    set_slide_bg(slide, C_BG)
    # Top institutional stripe
    add_rect(slide, 0, 0, 13.333, 0.10, C_NAVY)
    add_rect(slide, 0, 0.10, 3.8, 0.04, C_GOLD)
    add_rect(slide, 3.8, 0.10, 9.533, 0.04, C_BLUE)

    # Eyebrow + Title
    add_text_box(slide, 0.55, 0.24, 10.2, 0.26, eyebrow.upper(), font_size=9.5, bold=True, color=C_BLUE)
    add_text_box(slide, 0.55, 0.48, 11.2, 0.48, title, font_size=22, bold=True, color=C_NAVY)

    # Slide number pill
    add_rect(slide, 12.05, 0.30, 0.78, 0.34, C_NAVY, rounded=True)
    add_text_box(
        slide, 12.05, 0.33, 0.78, 0.28, f"{slide_num:02d}/12",
        font_size=10, bold=True, color=C_WHITE, align=PP_ALIGN.CENTER
    )

    # Footer bar
    add_rect(slide, 0.55, 7.08, 12.23, 0.015, C_BORDER)
    add_text_box(slide, 0.55, 7.12, 10.5, 0.28, FOOTER_TEXT, font_size=8.5, color=C_MUTED)
    add_text_box(
        slide, 11.1, 7.12, 1.68, 0.28, "UFRN · EAJ · 2026.2",
        font_size=8.5, bold=True, color=C_DEEP, align=PP_ALIGN.RIGHT
    )


def add_kpi_card(
    slide, left: float, top: float, width: float, height: float, label: str, value: str, sub: str, accent: RGBColor = C_BLUE
) -> None:
    add_rect(slide, left, top, width, height, C_WHITE, C_BORDER, border_pt=0.9, rounded=True)
    add_rect(slide, left, top, 0.07, height, accent)
    add_text_box(slide, left + 0.16, top + 0.08, width - 0.24, 0.24, label.upper(), font_size=8.5, bold=True, color=C_MUTED)
    add_text_box(slide, left + 0.16, top + 0.30, width - 0.24, 0.38, value, font_size=20, bold=True, color=C_NAVY)
    add_text_box(slide, left + 0.16, top + 0.70, width - 0.24, 0.26, sub, font_size=8.8, color=C_MUTED)


def set_notes(slide, idx: int) -> None:
    notes_slide = slide.notes_slide
    tf = notes_slide.notes_text_frame
    tf.text = PRESENTER_NOTES[idx]


# ---------------------------------------------------------------------------
# 4. Construção do deck PPTX (12 slides)
# ---------------------------------------------------------------------------
def build_pptx(metrics: dict[str, Any], charts: dict[str, Path]) -> None:
    val = metrics["val"]
    enr = metrics["enr"]
    ufrn = val["resumo_ufrn"]
    eaj = val["resumo_eaj"]
    ref = eaj["docente_referencia"]
    ext = val["validacao_externa"]

    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    blank = prs.slide_layouts[6]

    # ---- SLIDE 1: CAPA INSTITUCIONAL ----
    s1 = prs.slides.add_slide(blank)
    set_slide_bg(s1, C_NAVY)
    # Decorative geometric accent blocks
    add_rect(s1, 0, 0, 0.22, 7.5, C_GOLD)
    add_rect(s1, 9.35, 0, 3.983, 7.5, C_DEEP)
    add_rect(s1, 9.35, 0, 0.06, 7.5, C_CYAN)

    # Top institutional badge
    add_rect(s1, 0.72, 0.58, 7.95, 0.40, C_DEEP, C_CYAN, border_pt=0.9, rounded=True)
    add_text_box(s1, 0.86, 0.65, 7.70, 0.28, INSTITUICAO, font_size=10.5, bold=True, color=C_WHITE)

    # Main Title
    add_text_box(s1, 0.72, 1.38, 8.2, 0.42, "PROJETO DE CIÊNCIA DE DADOS · SISTEMA WEB", font_size=12, bold=True, color=C_AMBER)
    add_text_box(s1, 0.72, 1.82, 8.3, 1.35, "Ranking dos Docentes\nda UFRN", font_size=40, bold=True, color=C_WHITE)
    add_text_box(
        s1, 0.72, 3.25, 8.2, 0.92,
        "Metodologia Multidimensional, Pipeline de Ciência de Dados,\nModelagem Relacional e Sistema Web de Consulta Pública",
        font_size=16, color=RGBColor(0xCB, 0xE2, 0xF7),
    )

    # Divider line
    add_rect(s1, 0.72, 4.35, 2.2, 0.05, C_GOLD)

    # Course / Discipline / Team metadata
    add_text_box(s1, 0.72, 4.52, 8.2, 0.28, CURSO, font_size=11.5, bold=True, color=C_WHITE)
    add_text_box(s1, 0.72, 4.82, 8.2, 0.28, f"Disciplina: {DISCIPLINA}  ·  Docente: {DOCENTE}", font_size=10.8, color=RGBColor(0xE2, 0xEE, 0xFA))
    add_text_box(s1, 0.72, 5.26, 8.2, 0.24, "EQUIPE (ORDEM ALFABÉTICA)", font_size=9, bold=True, color=C_AMBER)
    add_text_box(s1, 0.72, 5.52, 8.2, 0.52, EQUIPE, font_size=11.5, bold=True, color=C_WHITE)
    add_text_box(s1, 0.72, 6.62, 8.2, 0.32, LOCAL_SEMESTRE, font_size=11, bold=True, color=RGBColor(0x93, 0xC5, 0xFD))

    # Right panel: live project highlights
    add_text_box(s1, 9.75, 0.72, 3.2, 0.34, "ESCOPO REAL ENTREGUE", font_size=10.5, bold=True, color=C_AMBER)
    right_kpis = [
        ("2.865 docentes ativos", "2.223 elegíveis no ranking 2022–2025", C_CYAN),
        ("17 bases dados.ufrn.br", "33 CSVs · 769,7 MB + Novo Lattes + OpenAlex", C_BLUE),
        ("5 pilares · 1★ a 5★", "9 selos positivos · Metodologia pública", C_GOLD),
        ("Spearman ρ = 0,6204", "Kendall τ = 0,9605 · 13 tabelas + FTS5", C_GREEN),
        ("6 telas Web ao vivo", "FastAPI + React/Vite + Simulador Meu Ranking", C_INDIGO),
    ]
    for i, (head, desc, col) in enumerate(right_kpis):
        y = 1.25 + i * 1.12
        add_rect(s1, 9.75, y, 3.15, 0.94, C_NAVY, RGBColor(0x1E, 0x4E, 0x82), border_pt=0.8, rounded=True)
        add_rect(s1, 9.75, y, 0.08, 0.94, col)
        add_text_box(s1, 9.93, y + 0.12, 2.85, 0.32, head, font_size=13.5, bold=True, color=C_WHITE)
        add_text_box(s1, 9.93, y + 0.46, 2.85, 0.40, desc, font_size=9.5, color=RGBColor(0xBD, 0xD7, 0xF2))
    set_notes(s1, 0)

    # ---- SLIDE 2: PROBLEMA, BENCHMARKS & PROPOSTA ----
    s2 = prs.slides.add_slide(blank)
    add_chrome(s2, 2, "Contexto & Referências", "Problema, Benchmarks & Nossa Proposta")

    # Problem banner
    add_rect(s2, 0.55, 1.12, 12.23, 0.88, C_NAVY, rounded=True)
    add_text_box(s2, 0.78, 1.20, 2.1, 0.28, "PROBLEMA CENTRAL", font_size=9.5, bold=True, color=C_AMBER)
    add_text_box(
        s2, 0.78, 1.46, 11.75, 0.46,
        "Rankings docentes unidimensionais (só avaliação discente) distorcem amostras pequenas e invisibilizam Ensino, Pesquisa, Extensão e Gestão.",
        font_size=12.5, bold=True, color=C_WHITE,
    )

    # 3 comparative columns
    cols_s2 = [
        (
            "Benchmark 1 · Ranking dos Políticos",
            "ranking.org.br",
            C_BLUE,
            C_WHITE,
            [
                ("Escala 0–10 decomposta:", "mostra exatamente quanto cada pilar somou à nota."),
                ("Comparador lado a lado:", "facilita contraste direto de indicadores."),
                ("Recurso 'Meu Ranking':", "usuário personaliza pesos sem perder transparência."),
                ("Metodologia pública:", "fontes oficiais e regras de bônus/penalidades abertas."),
            ],
        ),
        (
            "Benchmark 2 · Circular UFRN",
            "circular-ufrn.netlify.app/home/rating",
            C_CYAN,
            C_WHITE,
            [
                ("Dupla entrada útil:", "busca rápida por docente e por componente curricular."),
                ("Aviso ético claro:", "explicita uso exclusivo de relatórios oficiais do SIGAA."),
                ("Lacuna 1 (Unidimensional):", "ignora Pesquisa, Extensão, CH de ensino e Lattes."),
                ("Lacuna 2 (Sem anti-viés):", "não corrige amostras pequenas nem diferenças por centro."),
            ],
        ),
        (
            "Nossa Proposta · Ranking UFRN",
            "Multidimensional, Auditável e Ao Vivo",
            C_GOLD,
            C_LIGHT_GOLD,
            [
                ("5 Pilares integrados:", "Avaliação, Ensino, Pesquisa, Extensão e Aberto/Gestão."),
                ("Estatística robusta:", "Shrinkage Bayesiano (m=30) + Normalização Híbrida 60/40."),
                ("Enriquecimento aberto:", "Novo Lattes REST (sem CAPTCHA) + ORCID + OpenAlex."),
                ("Produto web completo:", "6 telas, Simulador de Pesos, 9 selos e banco curado."),
            ],
        ),
    ]
    for i, (h, sub, accent, bg, bullets) in enumerate(cols_s2):
        x = 0.55 + i * 4.18
        add_rect(s2, x, 2.22, 3.88, 4.62, bg, C_BORDER, border_pt=1.0, rounded=True)
        add_rect(s2, x, 2.22, 3.88, 0.09, accent)
        add_text_box(s2, x + 0.18, 2.40, 3.52, 0.34, h, font_size=13.5, bold=True, color=C_NAVY)
        add_text_box(s2, x + 0.18, 2.74, 3.52, 0.26, sub, font_size=9.5, bold=True, color=accent if accent != C_GOLD else RGBColor(0x9A, 0x6B, 0x00))
        add_bullets(s2, x + 0.16, 3.12, 3.56, 3.55, bullets, font_size=11.0, space_after=10)
    set_notes(s2, 1)

    # ---- SLIDE 3: FONTES REAIS & DESCOBERTA DO NOVO LATTES ----
    s3 = prs.slides.add_slide(blank)
    add_chrome(s3, 3, "Item (a) · Aquisição de Dados", "Fontes Reais (dados.ufrn.br) & Descoberta do Novo Lattes")

    # Left: 17 bases + 4 discarded
    add_rect(s3, 0.55, 1.12, 6.20, 3.45, C_WHITE, C_BORDER, rounded=True)
    add_rect(s3, 0.55, 1.12, 6.20, 0.08, C_BLUE)
    add_text_box(s3, 0.75, 1.28, 5.8, 0.34, "17 Bases Oficiais do dados.ufrn.br (33 CSVs · 769,7 MB)", font_size=13.5, bold=True, color=C_NAVY)
    add_bullets(
        s3, 0.72, 1.68, 5.85, 2.75,
        [
            ("Núcleo Pessoas/Unidades:", "docentes (2.865), unidades (2.148), unidades-academicas (34), funcoes, afastamentos."),
            ("Avaliação Discente:", "avaliacoes-de-docencia (205.908 reg.; 94,3% cobertura) + desempenho (validação externa)."),
            ("Ensino (2022.1–2025.2):", "turmas (8 CSVs), matriculas-componentes (8 CSVs), componentes (3 CSVs), TCC, projetos-de-ensino."),
            ("Pesquisa & Extensão:", "pesquisadores, bolsistas-ic, grupos-de-pesquisa, atividades e produtos-de-extensao."),
        ],
        font_size=10.8,
        space_after=8,
    )

    add_rect(s3, 0.55, 4.75, 6.20, 2.12, C_LIGHT_ROSE, RGBColor(0xF5, 0xC2, 0xC7), rounded=True)
    add_text_box(s3, 0.75, 4.88, 5.8, 0.30, "Descarte Consciente de 4 Bases Defeituosas / Congeladas", font_size=12, bold=True, color=C_ROSE)
    add_bullets(
        s3, 0.72, 5.22, 5.85, 1.55,
        [
            ("projetos-de-pesquisa:", "coluna de coordenador vazia/corrompida na exportação do portal."),
            ("indicadores-de-pesquisa & orientacoes-docentes:", "congeladas em 2020/2021 (fora da janela 2022–2025)."),
            ("producao-intelectual legada:", "substituída por Novo Lattes + OpenAlex com dados até 2025/2026."),
        ],
        font_size=10.2,
        lead_color=C_ROSE,
        space_after=5,
    )

    # Right: Deterministic Identity Chain + Novo Lattes Discovery
    add_rect(s3, 6.95, 1.12, 5.83, 5.75, C_WHITE, C_BORDER, rounded=True)
    add_rect(s3, 6.95, 1.12, 5.83, 0.08, C_GREEN)
    add_text_box(s3, 7.15, 1.28, 5.45, 0.34, "Cadeia Determinística de Identidade (Zero CAPTCHA)", font_size=13.5, bold=True, color=C_NAVY)

    chain_steps = [
        ("1. SIAPE (dados.ufrn.br)", "Chave primária única dos 2.865 docentes ativos.", C_NAVY),
        ("2. Portal Público SIGAA", "GET /portal.jsf?siape=... → extrai id_lattes (16 dígitos) sem homônimos.", C_BLUE),
        ("3. Novo Lattes REST API (CNPq)", "4 endpoints públicos sem CAPTCHA: /estrutura, /indicadores/painel, /citacoes, /redes-sociais.", C_GREEN),
        ("4. ORCID + OpenAlex (I35046152)", "ORCID exato (conf. 1,00) + fallback nome/UFRN → obras, citações e % Open Access.", C_INDIGO),
    ]
    for i, (st, sd, col) in enumerate(chain_steps):
        y = 1.75 + i * 0.98
        add_rect(s3, 7.15, y, 5.43, 0.84, C_BG, C_BORDER, rounded=True)
        add_rect(s3, 7.15, y, 0.08, 0.84, col)
        add_text_box(s3, 7.32, y + 0.08, 5.15, 0.26, st, font_size=11, bold=True, color=C_NAVY)
        add_text_box(s3, 7.32, y + 0.34, 5.15, 0.44, sd, font_size=9.5, color=C_MUTED)

    add_rect(s3, 7.15, 5.74, 5.43, 0.95, C_LIGHT_GREEN, RGBColor(0xA7, 0xF3, 0xD0), rounded=True)
    add_text_box(s3, 7.30, 5.82, 5.15, 0.24, "CONFORMIDADE ÉTICA VERIFICADA", font_size=9.2, bold=True, color=RGBColor(0x06, 0x5F, 0x46))
    add_text_box(
        s3, 7.30, 6.06, 5.15, 0.56,
        "O endpoint busca-curriculo/cv-list (reCAPTCHA v3) NUNCA é chamado. Coleta 100% restrita a APIs públicas com rate-limit gentil e cache local.",
        font_size=9.5, color=RGBColor(0x06, 0x4E, 0x3B),
    )
    set_notes(s3, 2)

    # ---- SLIDE 4: PIPELINE MEDALLION & RECORTE EAJ ----
    s4 = prs.slides.add_slide(blank)
    add_chrome(s4, 4, "Item (a) · Engenharia de Dados", "Pipeline Medallion (Bronze → Silver → Gold) & Recorte EAJ")

    # 3 Medallion stages
    stages = [
        (
            "CAMADA BRONZE",
            "Ingestão & Cache (769,7 MB)",
            C_GOLD,
            [
                ("CKAN API UFRN:", "download automático dos 17 datasets (33 CSVs) + manifesto."),
                ("Detecção EAJ:", "árvore hierárquica detecta 120 docentes em 101 unidades EAJ."),
                ("Enriquecimento:", "cache JSON em disco (SIGAA, Novo Lattes, OpenAlex, ORCID)."),
            ],
        ),
        (
            "CAMADA SILVER",
            "Saneamento DuckDB + Parquet",
            C_BLUE,
            [
                ("Codocência:", "rateio proporcional de discentes em turmas compartilhadas."),
                ("Hierarquia 98,6%:", "recuperação de 33 departamentos ausentes em unidades.csv."),
                ("Higienização:", "remoção de aspas triplas, extensão cancelada e validação nominal de links Lattes."),
            ],
        ),
        (
            "CAMADA GOLD",
            "Scoring, SQLite & Validação (22s)",
            C_NAVY,
            [
                ("Score & Selos:", "cálculo dos 5 pilares, 1★–5★, 9 selos e agregados por unidade."),
                ("Banco Curado:", "ranking_docentes_ufrn.db (37,61 MB, FTS5, 0 erros FK)."),
                ("Auditoria:", "Spearman externo + Kendall sensibilidade gravados no banco."),
            ],
        ),
    ]
    for i, (tag, sub, col, blts) in enumerate(stages):
        x = 0.55 + i * 4.18
        add_rect(s4, x, 1.15, 3.88, 3.25, C_WHITE, C_BORDER, rounded=True)
        add_rect(s4, x, 1.15, 3.88, 0.42, col)
        add_text_box(s4, x + 0.16, 1.22, 3.56, 0.28, tag, font_size=11, bold=True, color=C_WHITE)
        add_text_box(s4, x + 0.16, 1.66, 3.56, 0.28, sub, font_size=12, bold=True, color=C_NAVY)
        add_bullets(s4, x + 0.14, 2.02, 3.60, 2.28, blts, font_size=10.3, space_after=7)
        if i < 2:
            add_text_box(s4, x + 3.89, 2.45, 0.28, 0.4, "➔", font_size=18, bold=True, color=C_BLUE, align=PP_ALIGN.CENTER)

    # Bottom EAJ Coverage Showcase
    add_rect(s4, 0.55, 4.65, 12.23, 2.22, C_WHITE, RGBColor(0xA7, 0xF3, 0xD0), border_pt=1.2, rounded=True)
    add_rect(s4, 0.55, 4.65, 12.23, 0.40, C_GREEN)
    add_text_box(
        s4, 0.75, 4.72, 11.8, 0.28,
        "RECORTE PRIORITÁRIO ENRIQUECIDO — EAJ (ESCOLA AGRÍCOLA DE JUNDIAÍ · UFRN)",
        font_size=11, bold=True, color=C_WHITE,
    )
    eaj_cards = [
        ("Docentes EAJ", f"{eaj['total_docentes_eaj']}", f"{eaj['total_elegiveis_eaj']} elegíveis · 101 unidades", C_NAVY),
        ("SIGAA Público", "120 / 120", "100,0% verificados por SIAPE", C_BLUE),
        ("Novo Lattes (CNPq)", f"{eaj['com_lattes']} / 120", f"{fmt_br(eaj['cobertura_lattes_pct'], 1)}% validados (4 endpoints)", C_GREEN),
        ("OpenAlex (2022–25)", f"{eaj['com_openalex']} / 120", f"{fmt_br(eaj['cobertura_openalex_pct'], 1)}% pareados (UFRN I35046152)", C_INDIGO),
        ("ORCID Verificado", f"{enr['counts']['orcid_found']} / 120", "50,0% com identificador persistente", C_GOLD),
    ]
    for i, (lbl, v, sub, acc) in enumerate(eaj_cards):
        add_kpi_card(s4, 0.72 + i * 2.40, 5.22, 2.28, 1.46, lbl, v, sub, acc)
    set_notes(s4, 3)

    # ---- SLIDE 5: METODOLOGIA DO SCORE — 5 PILARES & ELEGIBILIDADE ----
    s5 = prs.slides.add_slide(blank)
    add_chrome(s5, 5, "Item (b) · Fórmula Matemática", "Metodologia do Score: 5 Pilares & Elegibilidade")

    # Left: Donut chart + Formula box
    add_rect(s5, 0.55, 1.12, 4.85, 4.15, C_WHITE, C_BORDER, rounded=True)
    add_picture_fitted(s5, charts["donut"], 0.65, 1.20, 4.65, 3.98, with_frame=False)

    add_rect(s5, 0.55, 5.42, 4.85, 1.46, C_NAVY, rounded=True)
    add_text_box(s5, 0.72, 5.50, 4.50, 0.24, "FÓRMULA OFICIAL (ESCALA 0–100)", font_size=9.2, bold=True, color=C_AMBER)
    add_text_box(
        s5, 0.72, 5.76, 4.50, 0.54,
        "Score = 0,30·S_aval + 0,25·S_ens + 0,25·S_pesq\n           + 0,15·S_ext + 0,05·S_aberto",
        font_size=11.2, bold=True, color=C_WHITE, font_name="Courier New",
    )
    add_text_box(
        s5, 0.72, 6.36, 4.50, 0.44,
        "Sem avaliação discente → renormalização protetiva nos 4 pilares (÷ 0,70), sem punir com nota zero.",
        font_size=9.2, color=RGBColor(0xBD, 0xD7, 0xF2),
    )

    # Right: 5 Pillar details + Eligibility
    pillars_desc = [
        ("Avaliação Discente (30%)", "Postura e atuação profissional nas turmas (SIGAA 2022–2025) com Shrinkage Bayesiano (m=30).", C_BLUE),
        ("Ensino & Formação (25%)", "CH anual ajustada por regime, turmas consolidadas, discentes rateados, orientações grad/pós e projetos.", C_CYAN),
        ("Pesquisa & Produção (25%)", "Grupos/bolsistas IC (SIGAA) + fusão MAX(Lattes, OpenAlex) + JCR, livros, patentes, software e cultura.", C_INDIGO),
        ("Extensão Universitária (15%)", "Ações válidas ponderadas (coordenação vs. membro), público externo, bolsistas e produtos de extensão.", C_GREEN),
        ("Presença Aberta & Gestão (5%)", "ORCID, % Open Access, Lattes atualizado, canais públicos verificados e funções CD/FG/FCC.", C_GOLD),
    ]
    for i, (title_p, desc_p, col) in enumerate(pillars_desc):
        y = 1.12 + i * 0.90
        add_rect(s5, 5.62, y, 7.16, 0.80, C_WHITE, C_BORDER, rounded=True)
        add_rect(s5, 5.62, y, 0.10, 0.80, col)
        add_text_box(s5, 5.84, y + 0.08, 6.80, 0.26, title_p, font_size=11.5, bold=True, color=C_NAVY)
        add_text_box(s5, 5.84, y + 0.35, 6.80, 0.40, desc_p, font_size=9.8, color=C_MUTED)

    add_rect(s5, 5.62, 5.72, 7.16, 1.16, C_LIGHT_SKY, C_BLUE, border_pt=0.9, rounded=True)
    add_text_box(s5, 5.82, 5.80, 6.76, 0.26, "REGRA TRANSPARENTE DE ELEGIBILIDADE (2.223 DE 2.865 ATIVOS)", font_size=10, bold=True, color=C_DEEP)
    add_text_box(
        s5, 5.82, 6.08, 6.76, 0.72,
        "Elegíveis: vínculo permanente/visitante com atividade registrada na janela 2022–2025 e tempo mínimo ativo (T_i). "
        "Docentes substitutos, temporários ou recém-ingressos permanecem consultáveis no portal com selo explícito, sem distorcer o ranking.",
        font_size=9.8, color=C_TEXT,
    )
    set_notes(s5, 4)

    # ---- SLIDE 6: CONTROLES ANTI-VIÉS, ESTRELAS & 9 SELOS ----
    s6 = prs.slides.add_slide(blank)
    add_chrome(s6, 6, "Item (b) · Equidade & Classificação", "Controles Anti-Viés, Estrelas (1★–5★) & 9 Selos de Mérito")

    # Top row: 4 anti-bias cards
    anti_bias = [
        ("Shrinkage Bayesiano (m=30)", "μ_b = (n·μ_i + 30·μ_centro) / (n + 30). Impede que 1 turma com 5 respostas supere 300 avaliações.", C_BLUE),
        ("Operador Híbrido Φ_c (60/40)", "log(1+x) + percentil 60% Global / 40% Intra-Centro. Compara áreas humanas, exatas e agrárias com justiça.", C_INDIGO),
        ("Fusão MAX & Equidade", "Artigos = max(Lattes, OpenAlex) sem dupla contagem; inclui livros, patentes, software e cultura sem punir ausência.", C_GREEN),
        ("Ajuste por Regime & Tempo", "CH ajustada por jornada (DE 1,00 · 40h 0,85 · 20h 0,50) e anos ativos na janela (T_i).", C_GOLD),
    ]
    for i, (t, d, col) in enumerate(anti_bias):
        x = 0.55 + i * 3.10
        add_rect(s6, x, 1.12, 2.93, 1.72, C_WHITE, C_BORDER, rounded=True)
        add_rect(s6, x, 1.12, 2.93, 0.08, col)
        add_text_box(s6, x + 0.14, 1.28, 2.65, 0.34, t, font_size=11, bold=True, color=C_NAVY)
        add_text_box(s6, x + 0.14, 1.66, 2.65, 1.08, d, font_size=9.5, color=C_MUTED)

    # Bottom Left: 1★ to 5★ Table
    add_rect(s6, 0.55, 3.06, 5.75, 3.82, C_WHITE, C_BORDER, rounded=True)
    add_text_box(s6, 0.75, 3.18, 5.35, 0.32, "Faixas Calibradas de Estrelas (1★ a 5★)", font_size=13, bold=True, color=C_NAVY)
    tiers = [
        ("★★★★★  5★", "80 – 100", "Excelência Institucional · Cláusula: ≥ 3 pilares ≥ 60", C_LIGHT_GOLD, C_GOLD),
        ("★★★★☆  4★", "65 – 79,9", "Alto Desempenho (inclui ≥ 80 sem cláusula)", C_LIGHT_SKY, C_BLUE),
        ("★★★☆☆  3★", "50 – 64,9", "Desempenho Sólido", C_BG, C_CYAN),
        ("★★☆☆☆  2★", "35 – 49,9", "Em Consolidação", C_BG, C_MUTED),
        ("★☆☆☆☆  1★", "0 – 34,9", "Baixa Atividade Registrada na Janela", C_BG, C_MUTED),
    ]
    for i, (st, rng, desc, bg, col) in enumerate(tiers):
        y = 3.60 + i * 0.62
        add_rect(s6, 0.75, y, 5.35, 0.52, bg, C_BORDER, rounded=True)
        add_text_box(s6, 0.85, y + 0.10, 1.30, 0.30, st, font_size=10, bold=True, color=col)
        add_text_box(s6, 2.15, y + 0.10, 0.95, 0.30, rng, font_size=10, bold=True, color=C_NAVY, font_name="Courier New")
        add_text_box(s6, 3.12, y + 0.10, 2.90, 0.34, desc, font_size=9.2, color=C_TEXT)

    # Bottom Right: 9 Positive Seals Grid (3x3)
    add_rect(s6, 6.50, 3.06, 6.28, 3.82, C_WHITE, C_BORDER, rounded=True)
    add_text_box(s6, 6.70, 3.18, 5.90, 0.32, "9 Selos Positivos de Mérito (2.579 atribuídos na UFRN)", font_size=13, bold=True, color=C_NAVY)
    seals = [
        ("Excelência Didática", "Top 10% Aval. (≥50 resp.)", C_BLUE),
        ("Destaque em Ensino", "Top 10% Ensino no Centro", C_CYAN),
        ("Pesquisa Ativa", "Top 10% Pesq. ou Líder DGP", C_INDIGO),
        ("Extensionista", "Top 10% Ext. (≥2 ações)", C_GREEN),
        ("Ciência Aberta", "ORCID + ≥50% Open Access", C_GOLD),
        ("Gestão Acadêmica", "Função CD/FG/FCC 2022–25", C_MUTED),
        ("Tripé Equilibrado", "Ens., Pesq. e Ext. ≥ 65", C_AMBER),
        ("Inovação Tecnológica", "Patente/Software no Lattes", C_INDIGO),
        ("Produção Cultural", "Obra cultural no Lattes", C_ROSE),
    ]
    for idx, (sn, sc, col) in enumerate(seals):
        r, c = divmod(idx, 3)
        sx = 6.70 + c * 1.99
        sy = 3.60 + r * 1.06
        add_rect(s6, sx, sy, 1.88, 0.94, C_BG, C_BORDER, rounded=True)
        add_rect(s6, sx, sy, 1.88, 0.07, col)
        add_text_box(s6, sx + 0.10, sy + 0.14, 1.68, 0.36, sn, font_size=9.8, bold=True, color=C_NAVY)
        add_text_box(s6, sx + 0.10, sy + 0.50, 1.68, 0.38, sc, font_size=8.6, color=C_MUTED)
    set_notes(s6, 5)

    # ---- SLIDE 7: MODELAGEM DO BANCO DE DADOS FINAL ----
    s7 = prs.slides.add_slide(blank)
    add_chrome(s7, 7, "Item (d) · Persistência & Performance", "Modelagem do Banco de Dados Final (Relacional + FTS5)")

    # Top KPI strip
    db_kpis = [
        ("Estrutura Curada", "13 Tabelas", "6 dimensões + 6 fatos + 1 agregado", C_NAVY),
        ("Busca Instantânea", "2 Índices FTS5", "fts_docente (2.865) · fts_componente (48.310)", C_BLUE),
        ("Views Analíticas", "3 Views SQL", "vw_ranking_atual · componente · metodologia", C_CYAN),
        ("Arquivo Único", "37,61 MB", "SQLite < 5 ms · 0 FK errors · ANSI PostgreSQL", C_GREEN),
    ]
    for i, (lbl, v, sub, acc) in enumerate(db_kpis):
        add_kpi_card(s7, 0.55 + i * 3.10, 1.12, 2.93, 1.06, lbl, v, sub, acc)

    # 3 Schema groups
    groups = [
        (
            "DIMENSÕES & IDENTIDADE (6 tabelas)",
            C_NAVY,
            [
                ("dim_docente (2.865):", "PK siape, lotação, centro, is_eaj, id_lattes, orcid, openalex, elegibilidade."),
                ("dim_unidade (2.194):", "hierarquia Departamento → Centro (34 centros, 101 unidades EAJ)."),
                ("dim_componente (48.310):", "catálogo de disciplinas presenciais, semi e EAD."),
                ("docente_id_bridge (5.453):", "ponte auditável SIAPE ↔ SIGAA ↔ Lattes ↔ ORCID ↔ OpenAlex."),
                ("dim_selo (9) & metodologia_versao (1):", "pesos, faixas, manifesto de fontes e JSON de validação."),
            ],
        ),
        (
            "FATOS ANALÍTICOS & SÉRIES (6 tabelas)",
            C_BLUE,
            [
                ("fato_score_docente (2.865):", "score_final, 1★–5★, 3 ranks, 5 scores, 5 contribuições e ~35 KPIs brutos."),
                ("fato_avaliacao_semestral (42.465):", "série histórica bruta vs. bayesiana por semestre."),
                ("fato_turma_docente (78.620):", "ofertas, CH dedicada, codocência e avaliação por turma."),
                ("fato_producao_anual (11.460):", "série anual 2022–2025 (ensino, IC, Lattes, OpenAlex, extensão)."),
                ("fato_atividade_destaque (11.584) & docente_selo (2.579):", "evidências rastreáveis e selos."),
            ],
        ),
        (
            "AGREGADOS, FTS5 & VIEWS DE SERVING",
            C_GREEN,
            [
                ("agg_unidade_metricas (131):", "média, mediana, IQR, 5 pilares e 1★–5★ por Centro e Depto."),
                ("fts_docente & fts_componente:", "tokenização unicode61 sem acentos para busca em tempo real."),
                ("vw_ranking_atual:", "alimenta / e /comparar em 1 consulta indexada."),
                ("vw_componente_docentes:", "histórico por disciplina em /componentes."),
                ("vw_metodologia_distribuicao:", "histograma global (faixas de 5 pts) em /metodologia."),
            ],
        ),
    ]
    for i, (gh, col, items) in enumerate(groups):
        x = 0.55 + i * 4.18
        add_rect(s7, x, 2.38, 3.88, 4.48, C_WHITE, C_BORDER, rounded=True)
        add_rect(s7, x, 2.38, 3.88, 0.40, col)
        add_text_box(s7, x + 0.14, 2.45, 3.60, 0.26, gh, font_size=10, bold=True, color=C_WHITE)
        add_bullets(s7, x + 0.14, 2.88, 3.60, 3.85, items, font_size=9.9, space_after=8)
    set_notes(s7, 6)

    # ---- SLIDE 8: RESULTADOS EMPÍRICOS & VALIDAÇÃO ESTATÍSTICA ----
    s8 = prs.slides.add_slide(blank)
    add_chrome(s8, 8, "Validação Científica", "Resultados Empíricos, Validação Estatística & Caso EAJ")

    # Top KPI strip
    val_kpis = [
        ("Score UFRN (Elegíveis)", f"{fmt_br(ufrn['score_medio'], 2)}", f"Mediana {fmt_br(ufrn['score_mediano'], 2)} · DP {fmt_br(ufrn['score_dp'], 2)}", C_NAVY),
        ("Spearman Externo", f"ρ = {fmt_br(ext['spearman_rho'], 4)}", f"n = {fmt_int(ext['n_pareados'])} · p = 2,92×10⁻²²⁰", C_GREEN),
        ("Kendall Pesos (±5 p.p.)", f"τ = {fmt_br(val['tau_medio_pesos_global'], 4)}", "Sobreposição Top 100: 88%–99%", C_BLUE),
        ("Shrinkage (m=15/30/50)", "τ ≥ 0,9951", "Altíssima estabilidade de ordem", C_INDIGO),
    ]
    for i, (lbl, v, sub, acc) in enumerate(val_kpis):
        add_kpi_card(s8, 0.55 + i * 3.10, 1.10, 2.93, 1.02, lbl, v, sub, acc)

    # Middle: 2 matplotlib PNG charts side-by-side
    add_rect(s8, 0.55, 2.26, 6.00, 3.36, C_WHITE, C_BORDER, rounded=True)
    add_picture_fitted(s8, charts["estrelas"], 0.62, 2.32, 5.86, 3.24, with_frame=False)

    add_rect(s8, 6.78, 2.26, 6.00, 3.36, C_WHITE, C_BORDER, rounded=True)
    add_picture_fitted(s8, charts["sensibilidade"], 6.85, 2.32, 5.86, 3.24, with_frame=False)

    # Bottom: Reference Case Prof. Josenalde
    add_rect(s8, 0.55, 5.76, 12.23, 1.14, C_NAVY, rounded=True)
    add_rect(s8, 0.55, 5.76, 0.12, 1.14, C_GOLD)
    add_text_box(
        s8, 0.80, 5.84, 11.8, 0.26,
        f"ESTUDO DE CASO REAL (EAJ-UFRN) — PROF. DR. JOSENALDE BARBOSA DE OLIVEIRA (SIAPE {ref['siape']})",
        font_size=10.5, bold=True, color=C_AMBER,
    )
    add_text_box(
        s8, 0.80, 6.14, 11.8, 0.68,
        f"Novo Lattes: {ref['id_lattes']} · ORCID: 0000-0001-8297-9678 · OpenAlex: A5042650124 (8 obras, 87,5% Open Access) · "
        f"Score Oficial: {fmt_br(ref['score_final'], 2)} pts ({ref['estrelas']}★) · #{ref['rank_centro']} EAJ · #{ref['rank_geral']} UFRN · "
        "Selos: Ciência Aberta, Inovação Tecnológica e Pesquisa Ativa.",
        font_size=10.5, color=C_WHITE,
    )
    set_notes(s8, 7)

    # ---- SLIDE 9: WEB — RANKING GERAL, EAJ & SIMULADOR ----
    s9 = prs.slides.add_slide(blank)
    add_chrome(s9, 9, "Item (c) · Sistema Web ao Vivo", "Ranking Geral, Filtro EAJ & Simulador \"Meu Ranking\"")

    # Left screenshot
    add_rect(s9, 0.55, 1.12, 5.95, 4.55, C_WHITE, C_BORDER, rounded=True)
    add_text_box(s9, 0.72, 1.20, 5.60, 0.28, "1. Ranking Geral UFRN (/) — KPIs, Filtros & 5 Pilares", font_size=11, bold=True, color=C_NAVY)
    add_picture_fitted(s9, SCREENSHOTS_DIR / "01_ranking_geral.png", 0.68, 1.52, 5.70, 4.02, with_frame=True)

    # Right screenshot
    add_rect(s9, 6.83, 1.12, 5.95, 4.55, C_WHITE, C_BORDER, rounded=True)
    add_text_box(s9, 7.00, 1.20, 5.60, 0.28, "2. Recorte EAJ-UFRN + Simulador de Pesos \"Meu Ranking\"", font_size=11, bold=True, color=C_GREEN)
    add_picture_fitted(s9, SCREENSHOTS_DIR / "02_ranking_eaj_simulador.png", 6.96, 1.52, 5.70, 4.02, with_frame=True)

    # Bottom highlights
    s9_notes = [
        ("Busca FTS5 Instantânea", "Filtra por nome, departamento, SIAPE ou código de disciplina em < 5 ms.", C_BLUE),
        ("Alternância UFRN ↔ EAJ", "1 clique destaca os 120 docentes da EAJ com badges Novo Lattes e OpenAlex.", C_GREEN),
        ("Simulador 'Meu Ranking'", "5 presets + sliders recalculam Score Simulado e Δ Rank preservando o Score Oficial.", C_GOLD),
    ]
    for i, (h, d, col) in enumerate(s9_notes):
        x = 0.55 + i * 4.18
        add_rect(s9, x, 5.82, 3.88, 1.08, C_WHITE, C_BORDER, rounded=True)
        add_rect(s9, x, 5.82, 0.08, 1.08, col)
        add_text_box(s9, x + 0.16, 5.90, 3.60, 0.26, h, font_size=10.8, bold=True, color=C_NAVY)
        add_text_box(s9, x + 0.16, 6.18, 3.60, 0.64, d, font_size=9.5, color=C_MUTED)
    set_notes(s9, 8)

    # ---- SLIDE 10: WEB — PERFIL DETALHADO & COMPARADOR ----
    s10 = prs.slides.add_slide(blank)
    add_chrome(s10, 10, "Item (c) · Sistema Web ao Vivo", "Perfil Individual Detalhado (1375337) & Comparador EAJ")

    add_rect(s10, 0.55, 1.12, 5.95, 4.55, C_WHITE, C_BORDER, rounded=True)
    add_text_box(s10, 0.72, 1.20, 5.60, 0.28, "3. Perfil Prof. Josenalde (/docentes/1375337)", font_size=11, bold=True, color=C_NAVY)
    add_picture_fitted(s10, SCREENSHOTS_DIR / "03_perfil_josenalde.png", 0.68, 1.52, 5.70, 4.02, with_frame=True)

    add_rect(s10, 6.83, 1.12, 5.95, 4.55, C_WHITE, C_BORDER, rounded=True)
    add_text_box(s10, 7.00, 1.20, 5.60, 0.28, "4. Comparador Lado a Lado (/comparar — Top 3 EAJ)", font_size=11, bold=True, color=C_BLUE)
    add_picture_fitted(s10, SCREENSHOTS_DIR / "04_comparar_eaj.png", 6.96, 1.52, 5.70, 4.02, with_frame=True)

    s10_notes = [
        ("Radar & Decomposição", "Compara Docente vs. Média Depto vs. UFRN e mostra a soma exata dos 5 pilares.", C_NAVY),
        ("5 Abas Rastreáveis", "Evolução semestral da avaliação, turmas, produção Lattes/OpenAlex, extensão e fontes.", C_INDIGO),
        ("Comparação até 4 Docentes", "Bandeja persistente + Radar sobreposto + barras agrupadas + matriz completa de KPIs.", C_CYAN),
    ]
    for i, (h, d, col) in enumerate(s10_notes):
        x = 0.55 + i * 4.18
        add_rect(s10, x, 5.82, 3.88, 1.08, C_WHITE, C_BORDER, rounded=True)
        add_rect(s10, x, 5.82, 0.08, 1.08, col)
        add_text_box(s10, x + 0.16, 5.90, 3.60, 0.26, h, font_size=10.8, bold=True, color=C_NAVY)
        add_text_box(s10, x + 0.16, 6.18, 3.60, 0.64, d, font_size=9.5, color=C_MUTED)
    set_notes(s10, 9)

    # ---- SLIDE 11: WEB — UNIDADES, COMPONENTES & METODOLOGIA ----
    s11 = prs.slides.add_slide(blank)
    add_chrome(s11, 11, "Item (c) · Transparência & Visões Complementares", "Unidades, Componentes Curriculares & Metodologia Pública")

    tri = [
        (
            "5. Centros & Deptos (/unidades)",
            "05_unidades.png",
            "Ranking agregado por Centro e Departamento destacando a EAJ, distribuição 1★–5★ e Raio-X inline.",
            C_BLUE,
        ),
        (
            "6. Disciplinas (/componentes)",
            "06_componentes.png",
            "Busca FTS5 em 48.310 componentes com histórico docente e avaliação específica naquela turma.",
            C_CYAN,
        ),
        (
            "7. Metodologia (/metodologia)",
            "07_metodologia.png",
            "Fórmulas públicas, cobertura real, histograma global, Spearman/Kendall, banco e Aviso Ético.",
            C_GOLD,
        ),
    ]
    for i, (title_t, fname, desc_t, col) in enumerate(tri):
        x = 0.55 + i * 4.18
        add_rect(s11, x, 1.15, 3.88, 5.72, C_WHITE, C_BORDER, rounded=True)
        add_rect(s11, x, 1.15, 3.88, 0.08, col)
        add_text_box(s11, x + 0.14, 1.30, 3.60, 0.30, title_t, font_size=11.2, bold=True, color=C_NAVY)
        add_picture_fitted(s11, SCREENSHOTS_DIR / fname, x + 0.14, 1.72, 3.60, 3.55, with_frame=True)
        add_text_box(s11, x + 0.16, 5.45, 3.56, 1.25, desc_t, font_size=10.2, color=C_MUTED)
    set_notes(s11, 10)

    # ---- SLIDE 12: ARQUITETURA, DEMO AO VIVO & PRÓXIMOS PASSOS ----
    s12 = prs.slides.add_slide(blank)
    add_chrome(s12, 12, "Entrega & Demonstração", "Arquitetura Técnica, Demo ao Vivo & Próximos Passos")

    # 4-layer architecture strip
    arch = [
        ("1. Pipeline ETL", "Python 3.12 + DuckDB + Polars", "Bronze → Silver → Gold reprodutível", C_GOLD),
        ("2. Banco Curado", "SQLite 37,61 MB + FTS5", "13 tabelas + 3 views (ANSI PostgreSQL)", C_BLUE),
        ("3. API Backend", "FastAPI + Pydantic v2", "OpenAPI /docs · 13/13 pytest OK", C_CYAN),
        ("4. Frontend Web", "React + TypeScript + Vite", "Tailwind + Recharts · 6 telas UFRN", C_GREEN),
    ]
    for i, (t, st, d, col) in enumerate(arch):
        x = 0.55 + i * 3.10
        add_rect(s12, x, 1.15, 2.93, 1.48, C_WHITE, C_BORDER, rounded=True)
        add_rect(s12, x, 1.15, 2.93, 0.34, col)
        add_text_box(s12, x + 0.12, 1.20, 2.68, 0.24, t, font_size=10.5, bold=True, color=C_WHITE)
        add_text_box(s12, x + 0.12, 1.58, 2.68, 0.32, st, font_size=11, bold=True, color=C_NAVY)
        add_text_box(s12, x + 0.12, 1.94, 2.68, 0.58, d, font_size=9.5, color=C_MUTED)

    # Bottom Left: Live Demo command box
    add_rect(s12, 0.55, 2.86, 6.20, 2.38, C_NAVY, rounded=True)
    add_text_box(s12, 0.76, 2.98, 5.80, 0.28, "DEMONSTRAÇÃO AO VIVO EM 1 ÚNICO COMANDO", font_size=10.5, bold=True, color=C_AMBER)
    add_rect(s12, 0.76, 3.36, 5.78, 0.62, C_DEEP, C_CYAN, border_pt=0.8, rounded=True)
    add_text_box(
        s12, 0.88, 3.48, 5.55, 0.40,
        "uv run uvicorn backend.main:app --host 127.0.0.1 --port 8000",
        font_size=10.2, bold=True, color=C_WHITE, font_name="Courier New",
    )
    add_bullets(
        s12, 0.76, 4.10, 5.80, 1.05,
        [
            ("Portal SPA integrado:", "http://localhost:8000 (todas as 6 telas sobre dados reais)."),
            ("Documentação interativa:", "http://localhost:8000/docs (OpenAPI / Swagger automático)."),
            ("Qualidade validada:", "uv run pytest (13/13 OK) · npm run build (0 erros TS/Vite)."),
        ],
        font_size=9.8,
        color=RGBColor(0xDC, 0xEC, 0xFA),
        lead_color=C_AMBER,
        space_after=4,
    )

    # Bottom Right: Roadmap / Next steps
    add_rect(s12, 6.95, 2.86, 5.83, 2.38, C_WHITE, C_BORDER, rounded=True)
    add_rect(s12, 6.95, 2.86, 5.83, 0.08, C_BLUE)
    add_text_box(s12, 7.15, 3.02, 5.45, 0.30, "Próximos Passos & Evolução do Projeto", font_size=13, bold=True, color=C_NAVY)
    add_bullets(
        s12, 7.12, 3.40, 5.48, 1.75,
        [
            ("Enriquecimento UFRN completo:", "executar --enrich-scope all (~2.865 docentes) com cache incremental."),
            ("Atualização semestral automática:", "reexecução do pipeline a cada novo período em dados.ufrn.br."),
            ("Exportação aberta:", "download CSV/JSON do recorte filtrado e ficha PDF por docente."),
            ("Deploy institucional:", "publicação gratuita em container único + PostgreSQL gerenciado."),
        ],
        font_size=10.2,
        space_after=6,
    )

    # Closing Banner
    add_rect(s12, 0.55, 5.46, 12.23, 1.44, C_DEEP, C_GOLD, border_pt=1.5, rounded=True)
    add_text_box(s12, 0.80, 5.58, 7.5, 0.44, "Obrigado! Vamos à demonstração ao vivo?", font_size=22, bold=True, color=C_WHITE)
    add_text_box(s12, 0.80, 6.08, 11.7, 0.30, EQUIPE, font_size=11.5, bold=True, color=C_AMBER)
    add_text_box(
        s12, 0.80, 6.40, 11.7, 0.32,
        f"{INSTITUICAO}  ·  {DISCIPLINA} ({DOCENTE})  ·  {LOCAL_SEMESTRE}",
        font_size=9.8, color=RGBColor(0xCB, 0xE2, 0xF7),
    )
    set_notes(s12, 11)

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    prs.save(str(PPTX_OUT))


# ---------------------------------------------------------------------------
# 5. Construção do deck HTML/CSS 16:9 → PDF via Chrome Headless
# ---------------------------------------------------------------------------
def img_to_data_uri(path: Path) -> str:
    b64 = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:image/png;base64,{b64}"


def build_pdf(metrics: dict[str, Any], charts: dict[str, Path], tmp_dir: Path) -> None:
    val = metrics["val"]
    enr = metrics["enr"]
    ufrn = val["resumo_ufrn"]
    eaj = val["resumo_eaj"]
    ref = eaj["docente_referencia"]
    ext = val["validacao_externa"]

    img_estrelas = img_to_data_uri(charts["estrelas"])
    img_sens = img_to_data_uri(charts["sensibilidade"])
    img_donut = img_to_data_uri(charts["donut"])
    shots = {
        f"0{i}": img_to_data_uri(SCREENSHOTS_DIR / fname)
        for i, fname in enumerate(
            [
                "01_ranking_geral.png",
                "02_ranking_eaj_simulador.png",
                "03_perfil_josenalde.png",
                "04_comparar_eaj.png",
                "05_unidades.png",
                "06_componentes.png",
                "07_metodologia.png",
            ],
            start=1,
        )
    }

    def slide_wrap(num: int, eyebrow: str, title: str, body_html: str, is_last: bool = False) -> str:
        last_cls = " slide-last" if is_last else ""
        return f"""
        <section class="slide content-slide{last_cls}">
          <div class="top-bar"><span class="bar-gold"></span><span class="bar-blue"></span></div>
          <header class="slide-header">
            <div>
              <div class="eyebrow">{html.escape(eyebrow)}</div>
              <h1>{html.escape(title)}</h1>
            </div>
            <div class="page-pill">{num:02d}/12</div>
          </header>
          <div class="slide-body">{body_html}</div>
          <footer class="slide-footer">
            <span>{html.escape(FOOTER_TEXT)}</span>
            <strong>UFRN · EAJ · 2026.2</strong>
          </footer>
        </section>
        """

    slide1 = f"""
    <section class="slide cover-slide">
      <div class="cover-gold-bar"></div>
      <div class="cover-left">
        <div class="inst-pill">{html.escape(INSTITUICAO)}</div>
        <div class="cover-kicker">PROJETO DE CIÊNCIA DE DADOS · SISTEMA WEB</div>
        <h1 class="cover-title">Ranking dos Docentes<br/>da UFRN</h1>
        <p class="cover-sub">
          Metodologia Multidimensional, Pipeline de Ciência de Dados,<br/>
          Modelagem Relacional e Sistema Web de Consulta Pública
        </p>
        <div class="cover-divider"></div>
        <div class="cover-meta">
          <div class="meta-strong">{html.escape(CURSO)}</div>
          <div class="meta-docente">Disciplina: {html.escape(DISCIPLINA)} &nbsp;·&nbsp; Docente: {html.escape(DOCENTE)}</div>
          <div class="meta-team-label">EQUIPE (ORDEM ALFABÉTICA)</div>
          <div class="meta-team">{html.escape(EQUIPE)}</div>
        </div>
        <div class="cover-loc">{html.escape(LOCAL_SEMESTRE)}</div>
      </div>
      <div class="cover-right">
        <div class="cover-right-kicker">ESCOPO REAL ENTREGUE</div>
        <div class="cover-stat" style="--acc:{HEX_CYAN}"><strong>2.865 docentes ativos</strong><span>2.223 elegíveis no ranking 2022–2025</span></div>
        <div class="cover-stat" style="--acc:{HEX_BLUE}"><strong>17 bases dados.ufrn.br</strong><span>33 CSVs · 769,7 MB + Novo Lattes + OpenAlex</span></div>
        <div class="cover-stat" style="--acc:{HEX_GOLD}"><strong>5 pilares · 1★ a 5★</strong><span>9 selos positivos · Metodologia pública</span></div>
        <div class="cover-stat" style="--acc:{HEX_GREEN}"><strong>Spearman ρ = 0,6204</strong><span>Kendall τ = 0,9605 · 13 tabelas + FTS5</span></div>
        <div class="cover-stat" style="--acc:{HEX_INDIGO}"><strong>6 telas Web ao vivo</strong><span>FastAPI + React/Vite + Simulador Meu Ranking</span></div>
      </div>
    </section>
    """

    slide2 = slide_wrap(
        2,
        "Contexto & Referências",
        "Problema, Benchmarks & Nossa Proposta",
        f"""
        <div class="navy-banner">
          <div class="banner-kicker">PROBLEMA CENTRAL</div>
          <div class="banner-text">Rankings docentes unidimensionais (só avaliação discente) distorcem amostras pequenas e invisibilizam Ensino, Pesquisa, Extensão e Gestão.</div>
        </div>
        <div class="grid-3 gap-lg mt-md flex-1">
          <div class="card top-accent" style="--acc:{HEX_BLUE}">
            <h3>Benchmark 1 · Ranking dos Políticos</h3>
            <div class="card-sub" style="color:{HEX_BLUE}">ranking.org.br</div>
            <ul class="blist">
              <li><strong>Escala 0–10 decomposta:</strong> mostra exatamente quanto cada pilar somou à nota.</li>
              <li><strong>Comparador lado a lado:</strong> facilita contraste direto de indicadores.</li>
              <li><strong>Recurso “Meu Ranking”:</strong> usuário personaliza pesos sem perder transparência.</li>
              <li><strong>Metodologia pública:</strong> fontes oficiais e regras de bônus/penalidades abertas.</li>
            </ul>
          </div>
          <div class="card top-accent" style="--acc:{HEX_CYAN}">
            <h3>Benchmark 2 · Circular UFRN</h3>
            <div class="card-sub" style="color:{HEX_CYAN}">circular-ufrn.netlify.app/home/rating</div>
            <ul class="blist">
              <li><strong>Dupla entrada útil:</strong> busca rápida por docente e por componente curricular.</li>
              <li><strong>Aviso ético claro:</strong> explicita uso exclusivo de relatórios oficiais do SIGAA.</li>
              <li><strong>Lacuna 1 (Unidimensional):</strong> ignora Pesquisa, Extensão, CH de ensino e Lattes.</li>
              <li><strong>Lacuna 2 (Sem anti-viés):</strong> não corrige amostras pequenas nem diferenças por centro.</li>
            </ul>
          </div>
          <div class="card top-accent gold-tint" style="--acc:{HEX_GOLD}">
            <h3>Nossa Proposta · Ranking UFRN</h3>
            <div class="card-sub" style="color:#9A6B00">Multidimensional, Auditável e Ao Vivo</div>
            <ul class="blist">
              <li><strong>5 Pilares integrados:</strong> Avaliação, Ensino, Pesquisa, Extensão e Aberto/Gestão.</li>
              <li><strong>Estatística robusta:</strong> Shrinkage Bayesiano (m=30) + Normalização Híbrida 60/40.</li>
              <li><strong>Enriquecimento aberto:</strong> Novo Lattes REST (sem CAPTCHA) + ORCID + OpenAlex.</li>
              <li><strong>Produto web completo:</strong> 6 telas, Simulador de Pesos, 9 selos e banco curado.</li>
            </ul>
          </div>
        </div>
        """,
    )

    slide3 = slide_wrap(
        3,
        "Item (a) · Aquisição de Dados",
        "Fontes Reais (dados.ufrn.br) & Descoberta do Novo Lattes",
        f"""
        <div class="grid-2 gap-lg flex-1">
          <div class="col-stack">
            <div class="card top-accent" style="--acc:{HEX_BLUE}">
              <h3>17 Bases Oficiais do dados.ufrn.br (33 CSVs · 769,7 MB)</h3>
              <ul class="blist mt-xs">
                <li><strong>Núcleo Pessoas/Unidades:</strong> docentes (2.865), unidades (2.148), unidades-academicas (34), funcoes, afastamentos.</li>
                <li><strong>Avaliação Discente:</strong> avaliacoes-de-docencia (205.908 reg.; 94,3% cobertura) + desempenho (validação externa).</li>
                <li><strong>Ensino (2022.1–2025.2):</strong> turmas (8 CSVs), matriculas-componentes (8 CSVs), componentes (3 CSVs), TCC, projetos-de-ensino.</li>
                <li><strong>Pesquisa &amp; Extensão:</strong> pesquisadores, bolsistas-ic, grupos-de-pesquisa, atividades e produtos-de-extensao.</li>
              </ul>
            </div>
            <div class="card rose-tint flex-1">
              <h3 style="color:#BE123C">Descarte Consciente de 4 Bases Defeituosas / Congeladas</h3>
              <ul class="blist compact mt-xs">
                <li><strong style="color:#BE123C">projetos-de-pesquisa:</strong> coluna de coordenador vazia/corrompida na exportação do portal.</li>
                <li><strong style="color:#BE123C">indicadores-de-pesquisa &amp; orientacoes-docentes:</strong> congeladas em 2020/2021 (fora da janela 2022–2025).</li>
                <li><strong style="color:#BE123C">producao-intelectual legada:</strong> substituída por Novo Lattes + OpenAlex com dados até 2025/2026.</li>
              </ul>
            </div>
          </div>
          <div class="card top-accent col-stack" style="--acc:{HEX_GREEN}">
            <h3>Cadeia Determinística de Identidade (Zero CAPTCHA)</h3>
            <div class="step-box" style="--acc:{HEX_NAVY}"><strong>1. SIAPE (dados.ufrn.br)</strong><span>Chave primária única dos 2.865 docentes ativos.</span></div>
            <div class="step-box" style="--acc:{HEX_BLUE}"><strong>2. Portal Público SIGAA</strong><span>GET /portal.jsf?siape=... → extrai id_lattes (16 dígitos) sem homônimos.</span></div>
            <div class="step-box" style="--acc:{HEX_GREEN}"><strong>3. Novo Lattes REST API (CNPq)</strong><span>4 endpoints públicos sem CAPTCHA: /estrutura, /indicadores/painel, /citacoes, /redes-sociais.</span></div>
            <div class="step-box" style="--acc:{HEX_INDIGO}"><strong>4. ORCID + OpenAlex (I35046152)</strong><span>ORCID exato (conf. 1,00) + fallback nome/UFRN → obras, citações e % Open Access.</span></div>
            <div class="green-callout">
              <strong>CONFORMIDADE ÉTICA VERIFICADA</strong>
              <span>O endpoint busca-curriculo/cv-list (reCAPTCHA v3) NUNCA é chamado. Coleta 100% restrita a APIs públicas com rate-limit gentil e cache local.</span>
            </div>
          </div>
        </div>
        """,
    )

    slide4 = slide_wrap(
        4,
        "Item (a) · Engenharia de Dados",
        "Pipeline Medallion (Bronze → Silver → Gold) & Recorte EAJ",
        f"""
        <div class="medallion-row">
          <div class="card p-0 overflow-hidden">
            <div class="card-head" style="background:{HEX_GOLD}">CAMADA BRONZE</div>
            <div class="card-pad">
              <h4>Ingestão &amp; Cache (769,7 MB)</h4>
              <ul class="blist compact">
                <li><strong>CKAN API UFRN:</strong> download automático dos 17 datasets (33 CSVs) + manifesto.</li>
                <li><strong>Detecção EAJ:</strong> árvore hierárquica detecta 120 docentes em 101 unidades EAJ.</li>
                <li><strong>Enriquecimento:</strong> cache JSON em disco (SIGAA, Novo Lattes, OpenAlex, ORCID).</li>
              </ul>
            </div>
          </div>
          <div class="arrow-sep">➔</div>
          <div class="card p-0 overflow-hidden">
            <div class="card-head" style="background:{HEX_BLUE}">CAMADA SILVER</div>
            <div class="card-pad">
              <h4>Saneamento DuckDB + Parquet</h4>
              <ul class="blist compact">
                <li><strong>Codocência:</strong> rateio proporcional de discentes em turmas compartilhadas.</li>
                <li><strong>Hierarquia 98,6%:</strong> recuperação de 33 departamentos ausentes em unidades.csv.</li>
                <li><strong>Higienização:</strong> remoção de aspas triplas, extensão cancelada e validação nominal de links Lattes.</li>
              </ul>
            </div>
          </div>
          <div class="arrow-sep">➔</div>
          <div class="card p-0 overflow-hidden">
            <div class="card-head" style="background:{HEX_NAVY}">CAMADA GOLD</div>
            <div class="card-pad">
              <h4>Scoring, SQLite &amp; Validação (22s)</h4>
              <ul class="blist compact">
                <li><strong>Score &amp; Selos:</strong> cálculo dos 5 pilares, 1★–5★, 9 selos e agregados por unidade.</li>
                <li><strong>Banco Curado:</strong> ranking_docentes_ufrn.db (37,61 MB, FTS5, 0 erros FK).</li>
                <li><strong>Auditoria:</strong> Spearman externo + Kendall sensibilidade gravados no banco.</li>
              </ul>
            </div>
          </div>
        </div>
        <div class="card p-0 overflow-hidden mt-md eaj-box">
          <div class="card-head" style="background:{HEX_GREEN}">RECORTE PRIORITÁRIO ENRIQUECIDO — EAJ (ESCOLA AGRÍCOLA DE JUNDIAÍ · UFRN)</div>
          <div class="grid-5 gap-sm card-pad">
            <div class="kpi-mini" style="--acc:{HEX_NAVY}"><em>Docentes EAJ</em><strong>{eaj['total_docentes_eaj']}</strong><span>{eaj['total_elegiveis_eaj']} elegíveis · 101 unidades</span></div>
            <div class="kpi-mini" style="--acc:{HEX_BLUE}"><em>SIGAA Público</em><strong>120 / 120</strong><span>100,0% verificados por SIAPE</span></div>
            <div class="kpi-mini" style="--acc:{HEX_GREEN}"><em>Novo Lattes (CNPq)</em><strong>{eaj['com_lattes']} / 120</strong><span>{fmt_br(eaj['cobertura_lattes_pct'], 1)}% validados (4 endpoints)</span></div>
            <div class="kpi-mini" style="--acc:{HEX_INDIGO}"><em>OpenAlex (2022–25)</em><strong>{eaj['com_openalex']} / 120</strong><span>{fmt_br(eaj['cobertura_openalex_pct'], 1)}% pareados (UFRN I35046152)</span></div>
            <div class="kpi-mini" style="--acc:{HEX_GOLD}"><em>ORCID Verificado</em><strong>{enr['counts']['orcid_found']} / 120</strong><span>50,0% com identificador persistente</span></div>
          </div>
        </div>
        """,
    )

    slide5 = slide_wrap(
        5,
        "Item (b) · Fórmula Matemática",
        "Metodologia do Score: 5 Pilares & Elegibilidade",
        f"""
        <div class="split-40-60 flex-1">
          <div class="col-stack">
            <div class="card center-chart flex-1">
              <img src="{img_donut}" alt="Pesos dos 5 Pilares" class="chart-img"/>
            </div>
            <div class="formula-box">
              <div class="banner-kicker">FÓRMULA OFICIAL (ESCALA 0–100)</div>
              <code>Score = 0,30·S_aval + 0,25·S_ens + 0,25·S_pesq<br/>&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;+ 0,15·S_ext + 0,05·S_aberto</code>
              <p>Sem avaliação discente → renormalização protetiva nos 4 pilares (÷ 0,70), sem punir com nota zero.</p>
            </div>
          </div>
          <div class="col-stack justify-between">
            <div class="pillar-row" style="--acc:{HEX_BLUE}"><strong>Avaliação Discente (30%)</strong><span>Postura e atuação profissional nas turmas (SIGAA 2022–2025) com Shrinkage Bayesiano (m=30).</span></div>
            <div class="pillar-row" style="--acc:{HEX_CYAN}"><strong>Ensino &amp; Formação (25%)</strong><span>CH anual ajustada por regime, turmas consolidadas, discentes rateados, orientações grad/pós e projetos.</span></div>
            <div class="pillar-row" style="--acc:{HEX_INDIGO}"><strong>Pesquisa &amp; Produção (25%)</strong><span>Grupos/bolsistas IC (SIGAA) + fusão MAX(Lattes, OpenAlex) + JCR, livros, patentes, software e cultura.</span></div>
            <div class="pillar-row" style="--acc:{HEX_GREEN}"><strong>Extensão Universitária (15%)</strong><span>Ações válidas ponderadas (coordenação vs. membro), público externo, bolsistas e produtos de extensão.</span></div>
            <div class="pillar-row" style="--acc:{HEX_GOLD}"><strong>Presença Aberta &amp; Gestão (5%)</strong><span>ORCID, % Open Access, Lattes atualizado, canais públicos verificados e funções CD/FG/FCC.</span></div>
            <div class="sky-callout">
              <strong>REGRA TRANSPARENTE DE ELEGIBILIDADE (2.223 DE 2.865 ATIVOS)</strong>
              <span>Elegíveis: vínculo permanente/visitante com atividade registrada na janela 2022–2025 e tempo mínimo ativo (T_i). Substitutos, temporários ou recém-ingressos permanecem consultáveis no portal com selo explícito, sem distorcer o ranking.</span>
            </div>
          </div>
        </div>
        """,
    )

    slide6 = slide_wrap(
        6,
        "Item (b) · Equidade & Classificação",
        "Controles Anti-Viés, Estrelas (1★–5★) & 9 Selos de Mérito",
        f"""
        <div class="grid-4 gap-md">
          <div class="card top-accent sm-pad" style="--acc:{HEX_BLUE}">
            <h4>Shrinkage Bayesiano (m=30)</h4>
            <p class="muted-sm">μ_b = (n·μ_i + 30·μ_centro) / (n + 30). Impede que 1 turma com 5 respostas supere 300 avaliações.</p>
          </div>
          <div class="card top-accent sm-pad" style="--acc:{HEX_INDIGO}">
            <h4>Operador Híbrido Φ_c (60/40)</h4>
            <p class="muted-sm">log(1+x) + percentil 60% Global / 40% Intra-Centro. Compara áreas humanas, exatas e agrárias com justiça.</p>
          </div>
          <div class="card top-accent sm-pad" style="--acc:{HEX_GREEN}">
            <h4>Fusão MAX &amp; Equidade</h4>
            <p class="muted-sm">Artigos = max(Lattes, OpenAlex) sem dupla contagem; inclui livros, patentes, software e cultura sem punir ausência.</p>
          </div>
          <div class="card top-accent sm-pad" style="--acc:{HEX_GOLD}">
            <h4>Ajuste por Regime &amp; Tempo</h4>
            <p class="muted-sm">CH ajustada por jornada (DE 1,00 · 40h 0,85 · 20h 0,50) e anos ativos na janela (T_i).</p>
          </div>
        </div>
        <div class="grid-2 gap-lg mt-md flex-1">
          <div class="card">
            <h3>Faixas Calibradas de Estrelas (1★ a 5★)</h3>
            <div class="tier-list mt-xs">
              <div class="tier-item gold-tint"><span class="stars" style="color:{HEX_GOLD}">★★★★★ 5★</span><code>80 – 100</code><em>Excelência Institucional · Cláusula: ≥ 3 pilares ≥ 60</em></div>
              <div class="tier-item sky-tint"><span class="stars" style="color:{HEX_BLUE}">★★★★☆ 4★</span><code>65 – 79,9</code><em>Alto Desempenho (inclui ≥ 80 sem cláusula)</em></div>
              <div class="tier-item"><span class="stars" style="color:{HEX_CYAN}">★★★☆☆ 3★</span><code>50 – 64,9</code><em>Desempenho Sólido</em></div>
              <div class="tier-item"><span class="stars" style="color:{HEX_MUTED}">★★☆☆☆ 2★</span><code>35 – 49,9</code><em>Em Consolidação</em></div>
              <div class="tier-item"><span class="stars" style="color:{HEX_MUTED}">★☆☆☆☆ 1★</span><code>0 – 34,9</code><em>Baixa Atividade Registrada na Janela</em></div>
            </div>
          </div>
          <div class="card">
            <h3>9 Selos Positivos de Mérito (2.579 atribuídos na UFRN)</h3>
            <div class="seals-grid mt-xs">
              <div class="seal-card" style="--acc:{HEX_BLUE}"><strong>Excelência Didática</strong><span>Top 10% Aval. (≥50 resp.)</span></div>
              <div class="seal-card" style="--acc:{HEX_CYAN}"><strong>Destaque em Ensino</strong><span>Top 10% Ensino no Centro</span></div>
              <div class="seal-card" style="--acc:{HEX_INDIGO}"><strong>Pesquisa Ativa</strong><span>Top 10% Pesq. ou Líder DGP</span></div>
              <div class="seal-card" style="--acc:{HEX_GREEN}"><strong>Extensionista</strong><span>Top 10% Ext. (≥2 ações)</span></div>
              <div class="seal-card" style="--acc:{HEX_GOLD}"><strong>Ciência Aberta</strong><span>ORCID + ≥50% Open Access</span></div>
              <div class="seal-card" style="--acc:{HEX_MUTED}"><strong>Gestão Acadêmica</strong><span>Função CD/FG/FCC 2022–25</span></div>
              <div class="seal-card" style="--acc:{HEX_AMBER}"><strong>Tripé Equilibrado</strong><span>Ens., Pesq. e Ext. ≥ 65</span></div>
              <div class="seal-card" style="--acc:{HEX_INDIGO}"><strong>Inovação Tecnológica</strong><span>Patente/Software no Lattes</span></div>
              <div class="seal-card" style="--acc:#BE123C"><strong>Produção Cultural</strong><span>Obra cultural no Lattes</span></div>
            </div>
          </div>
        </div>
        """,
    )

    slide7 = slide_wrap(
        7,
        "Item (d) · Persistência & Performance",
        "Modelagem do Banco de Dados Final (Relacional + FTS5)",
        f"""
        <div class="grid-4 gap-md">
          <div class="kpi-mini white-card" style="--acc:{HEX_NAVY}"><em>Estrutura Curada</em><strong>13 Tabelas</strong><span>6 dimensões + 6 fatos + 1 agregado</span></div>
          <div class="kpi-mini white-card" style="--acc:{HEX_BLUE}"><em>Busca Instantânea</em><strong>2 Índices FTS5</strong><span>fts_docente (2.865) · fts_componente (48.310)</span></div>
          <div class="kpi-mini white-card" style="--acc:{HEX_CYAN}"><em>Views Analíticas</em><strong>3 Views SQL</strong><span>vw_ranking_atual · componente · metodologia</span></div>
          <div class="kpi-mini white-card" style="--acc:{HEX_GREEN}"><em>Arquivo Único</em><strong>37,61 MB</strong><span>SQLite &lt; 5 ms · 0 FK errors · ANSI PostgreSQL</span></div>
        </div>
        <div class="grid-3 gap-lg mt-md flex-1">
          <div class="card p-0 overflow-hidden">
            <div class="card-head" style="background:{HEX_NAVY}">DIMENSÕES &amp; IDENTIDADE (6 tabelas)</div>
            <div class="card-pad">
              <ul class="blist compact">
                <li><strong>dim_docente (2.865):</strong> PK siape, lotação, centro, is_eaj, id_lattes, orcid, openalex, elegibilidade.</li>
                <li><strong>dim_unidade (2.194):</strong> hierarquia Departamento → Centro (34 centros, 101 unidades EAJ).</li>
                <li><strong>dim_componente (48.310):</strong> catálogo de disciplinas presenciais, semi e EAD.</li>
                <li><strong>docente_id_bridge (5.453):</strong> ponte auditável SIAPE ↔ SIGAA ↔ Lattes ↔ ORCID ↔ OpenAlex.</li>
                <li><strong>dim_selo (9) &amp; metodologia_versao (1):</strong> pesos, faixas, manifesto e JSON de validação.</li>
              </ul>
            </div>
          </div>
          <div class="card p-0 overflow-hidden">
            <div class="card-head" style="background:{HEX_BLUE}">FATOS ANALÍTICOS &amp; SÉRIES (6 tabelas)</div>
            <div class="card-pad">
              <ul class="blist compact">
                <li><strong>fato_score_docente (2.865):</strong> score_final, 1★–5★, 3 ranks, 5 scores, 5 contribuições e ~35 KPIs brutos.</li>
                <li><strong>fato_avaliacao_semestral (42.465):</strong> série histórica bruta vs. bayesiana por semestre.</li>
                <li><strong>fato_turma_docente (78.620):</strong> ofertas, CH dedicada, codocência e avaliação por turma.</li>
                <li><strong>fato_producao_anual (11.460):</strong> série anual 2022–2025 (ensino, IC, Lattes, OpenAlex, extensão).</li>
                <li><strong>fato_atividade_destaque (11.584) &amp; docente_selo (2.579):</strong> evidências rastreáveis e selos.</li>
              </ul>
            </div>
          </div>
          <div class="card p-0 overflow-hidden">
            <div class="card-head" style="background:{HEX_GREEN}">AGREGADOS, FTS5 &amp; VIEWS DE SERVING</div>
            <div class="card-pad">
              <ul class="blist compact">
                <li><strong>agg_unidade_metricas (131):</strong> média, mediana, IQR, 5 pilares e 1★–5★ por Centro e Depto.</li>
                <li><strong>fts_docente &amp; fts_componente:</strong> tokenização unicode61 sem acentos para busca em tempo real.</li>
                <li><strong>vw_ranking_atual:</strong> alimenta / e /comparar em 1 consulta indexada.</li>
                <li><strong>vw_componente_docentes:</strong> histórico por disciplina em /componentes.</li>
                <li><strong>vw_metodologia_distribuicao:</strong> histograma global (faixas de 5 pts) em /metodologia.</li>
              </ul>
            </div>
          </div>
        </div>
        """,
    )

    slide8 = slide_wrap(
        8,
        "Validação Científica",
        "Resultados Empíricos, Validação Estatística & Caso EAJ",
        f"""
        <div class="grid-4 gap-md">
          <div class="kpi-mini white-card" style="--acc:{HEX_NAVY}"><em>Score UFRN (Elegíveis)</em><strong>{fmt_br(ufrn['score_medio'], 2)}</strong><span>Mediana {fmt_br(ufrn['score_mediano'], 2)} · DP {fmt_br(ufrn['score_dp'], 2)}</span></div>
          <div class="kpi-mini white-card" style="--acc:{HEX_GREEN}"><em>Spearman Externo</em><strong>ρ = {fmt_br(ext['spearman_rho'], 4)}</strong><span>n = {fmt_int(ext['n_pareados'])} · p = 2,92×10⁻²²⁰</span></div>
          <div class="kpi-mini white-card" style="--acc:{HEX_BLUE}"><em>Kendall Pesos (±5 p.p.)</em><strong>τ = {fmt_br(val['tau_medio_pesos_global'], 4)}</strong><span>Sobreposição Top 100: 88%–99%</span></div>
          <div class="kpi-mini white-card" style="--acc:{HEX_INDIGO}"><em>Shrinkage (m=15/30/50)</em><strong>τ ≥ 0,9951</strong><span>Altíssima estabilidade de ordem</span></div>
        </div>
        <div class="grid-2 gap-lg mt-sm flex-1">
          <div class="card center-chart"><img src="{img_estrelas}" alt="Distribuição de Estrelas" class="chart-img"/></div>
          <div class="card center-chart"><img src="{img_sens}" alt="Sensibilidade Kendall" class="chart-img"/></div>
        </div>
        <div class="navy-banner gold-left mt-sm">
          <div class="banner-kicker">ESTUDO DE CASO REAL (EAJ-UFRN) — PROF. DR. JOSENALDE BARBOSA DE OLIVEIRA (SIAPE {ref['siape']})</div>
          <div class="banner-text sm">
            Novo Lattes: <strong>{ref['id_lattes']}</strong> · ORCID: 0000-0001-8297-9678 · OpenAlex: A5042650124 (8 obras, 87,5% Open Access) ·
            Score Oficial: <strong>{fmt_br(ref['score_final'], 2)} pts ({ref['estrelas']}★)</strong> · <strong>#{ref['rank_centro']} EAJ</strong> · #{ref['rank_geral']} UFRN ·
            Selos: Ciência Aberta, Inovação Tecnológica e Pesquisa Ativa.
          </div>
        </div>
        """,
    )

    slide9 = slide_wrap(
        9,
        "Item (c) · Sistema Web ao Vivo",
        "Ranking Geral, Filtro EAJ & Simulador \"Meu Ranking\"",
        f"""
        <div class="grid-2 gap-lg flex-1">
          <div class="card shot-card">
            <div class="shot-title">1. Ranking Geral UFRN (/) — KPIs, Filtros &amp; 5 Pilares</div>
            <div class="shot-frame"><img src="{shots['01']}" alt="Ranking Geral"/></div>
          </div>
          <div class="card shot-card">
            <div class="shot-title" style="color:#047857">2. Recorte EAJ-UFRN + Simulador de Pesos “Meu Ranking”</div>
            <div class="shot-frame"><img src="{shots['02']}" alt="Recorte EAJ e Simulador"/></div>
          </div>
        </div>
        <div class="grid-3 gap-lg mt-sm">
          <div class="note-pill" style="--acc:{HEX_BLUE}"><strong>Busca FTS5 Instantânea</strong><span>Filtra por nome, departamento, SIAPE ou código de disciplina em &lt; 5 ms.</span></div>
          <div class="note-pill" style="--acc:{HEX_GREEN}"><strong>Alternância UFRN ↔ EAJ</strong><span>1 clique destaca os 120 docentes da EAJ com badges Novo Lattes e OpenAlex.</span></div>
          <div class="note-pill" style="--acc:{HEX_GOLD}"><strong>Simulador “Meu Ranking”</strong><span>5 presets + sliders recalculam Score Simulado e Δ Rank preservando o Score Oficial.</span></div>
        </div>
        """,
    )

    slide10 = slide_wrap(
        10,
        "Item (c) · Sistema Web ao Vivo",
        "Perfil Individual Detalhado (1375337) & Comparador EAJ",
        f"""
        <div class="grid-2 gap-lg flex-1">
          <div class="card shot-card">
            <div class="shot-title">3. Perfil Prof. Josenalde (/docentes/1375337)</div>
            <div class="shot-frame"><img src="{shots['03']}" alt="Perfil Josenalde"/></div>
          </div>
          <div class="card shot-card">
            <div class="shot-title" style="color:{HEX_BLUE}">4. Comparador Lado a Lado (/comparar — Top 3 EAJ)</div>
            <div class="shot-frame"><img src="{shots['04']}" alt="Comparador EAJ"/></div>
          </div>
        </div>
        <div class="grid-3 gap-lg mt-sm">
          <div class="note-pill" style="--acc:{HEX_NAVY}"><strong>Radar &amp; Decomposição</strong><span>Compara Docente vs. Média Depto vs. UFRN e mostra a soma exata dos 5 pilares.</span></div>
          <div class="note-pill" style="--acc:{HEX_INDIGO}"><strong>5 Abas Rastreáveis</strong><span>Evolução semestral da avaliação, turmas, produção Lattes/OpenAlex, extensão e fontes.</span></div>
          <div class="note-pill" style="--acc:{HEX_CYAN}"><strong>Comparação até 4 Docentes</strong><span>Bandeja persistente + Radar sobreposto + barras agrupadas + matriz completa de KPIs.</span></div>
        </div>
        """,
    )

    slide11 = slide_wrap(
        11,
        "Item (c) · Transparência & Visões Complementares",
        "Unidades, Componentes Curriculares & Metodologia Pública",
        f"""
        <div class="grid-3 gap-lg flex-1">
          <div class="card top-accent tri-shot" style="--acc:{HEX_BLUE}">
            <h4>5. Centros &amp; Deptos (/unidades)</h4>
            <div class="shot-frame sm"><img src="{shots['05']}" alt="Unidades"/></div>
            <p class="muted-sm mt-xs">Ranking agregado por Centro e Departamento destacando a EAJ, distribuição 1★–5★ e Raio-X inline.</p>
          </div>
          <div class="card top-accent tri-shot" style="--acc:{HEX_CYAN}">
            <h4>6. Disciplinas (/componentes)</h4>
            <div class="shot-frame sm"><img src="{shots['06']}" alt="Componentes"/></div>
            <p class="muted-sm mt-xs">Busca FTS5 em 48.310 componentes com histórico docente e avaliação específica naquela turma.</p>
          </div>
          <div class="card top-accent tri-shot" style="--acc:{HEX_GOLD}">
            <h4>7. Metodologia (/metodologia)</h4>
            <div class="shot-frame sm"><img src="{shots['07']}" alt="Metodologia"/></div>
            <p class="muted-sm mt-xs">Fórmulas públicas, cobertura real, histograma global, Spearman/Kendall, banco e Aviso Ético.</p>
          </div>
        </div>
        """,
    )

    slide12 = slide_wrap(
        12,
        "Entrega & Demonstração",
        "Arquitetura Técnica, Demo ao Vivo & Próximos Passos",
        f"""
        <div class="grid-4 gap-md">
          <div class="card p-0 overflow-hidden"><div class="card-head" style="background:{HEX_GOLD}">1. Pipeline ETL</div><div class="card-pad"><strong>Python 3.12 + DuckDB</strong><p class="muted-sm">Bronze → Silver → Gold reprodutível</p></div></div>
          <div class="card p-0 overflow-hidden"><div class="card-head" style="background:{HEX_BLUE}">2. Banco Curado</div><div class="card-pad"><strong>SQLite 37,61 MB + FTS5</strong><p class="muted-sm">13 tabelas + 3 views (ANSI PostgreSQL)</p></div></div>
          <div class="card p-0 overflow-hidden"><div class="card-head" style="background:{HEX_CYAN}">3. API Backend</div><div class="card-pad"><strong>FastAPI + Pydantic v2</strong><p class="muted-sm">OpenAPI /docs · 13/13 pytest OK</p></div></div>
          <div class="card p-0 overflow-hidden"><div class="card-head" style="background:{HEX_GREEN}">4. Frontend Web</div><div class="card-pad"><strong>React + TypeScript + Vite</strong><p class="muted-sm">Tailwind + Recharts · 6 telas UFRN</p></div></div>
        </div>
        <div class="grid-2 gap-lg mt-md flex-1">
          <div class="demo-box">
            <div class="banner-kicker">DEMONSTRAÇÃO AO VIVO EM 1 ÚNICO COMANDO</div>
            <div class="cmd-pill">uv run uvicorn backend.main:app --host 127.0.0.1 --port 8000</div>
            <ul class="blist dark compact mt-xs">
              <li><strong>Portal SPA integrado:</strong> http://localhost:8000 (todas as 6 telas sobre dados reais).</li>
              <li><strong>Documentação interativa:</strong> http://localhost:8000/docs (OpenAPI / Swagger automático).</li>
              <li><strong>Qualidade validada:</strong> uv run pytest (13/13 OK) · npm run build (0 erros TS/Vite).</li>
            </ul>
          </div>
          <div class="card top-accent" style="--acc:{HEX_BLUE}">
            <h3>Próximos Passos &amp; Evolução do Projeto</h3>
            <ul class="blist compact mt-xs">
              <li><strong>Enriquecimento UFRN completo:</strong> executar --enrich-scope all (~2.865 docentes) com cache incremental.</li>
              <li><strong>Atualização semestral automática:</strong> reexecução do pipeline a cada novo período em dados.ufrn.br.</li>
              <li><strong>Exportação aberta:</strong> download CSV/JSON do recorte filtrado e ficha PDF por docente.</li>
              <li><strong>Deploy institucional:</strong> publicação gratuita em container único + PostgreSQL gerenciado.</li>
            </ul>
          </div>
        </div>
        <div class="closing-banner mt-md">
          <h2>Obrigado! Vamos à demonstração ao vivo?</h2>
          <div class="closing-team">{html.escape(EQUIPE)}</div>
          <div class="closing-inst">{html.escape(INSTITUICAO)} &nbsp;·&nbsp; {html.escape(DISCIPLINA)} ({html.escape(DOCENTE)}) &nbsp;·&nbsp; {html.escape(LOCAL_SEMESTRE)}</div>
        </div>
        """,
        is_last=True,
    )

    full_html = f"""<!doctype html>
<html lang="pt-BR">
<head>
<meta charset="utf-8"/>
<title>Apresentação — Ranking dos Docentes da UFRN</title>
<style>
  @page {{ size: 13.333in 7.5in; margin: 0; }}
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  html, body {{
    width: 13.333in;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "Helvetica Neue", Arial, sans-serif;
    background: {HEX_BG};
    color: {HEX_TEXT};
    -webkit-print-color-adjust: exact;
    print-color-adjust: exact;
  }}
  .slide {{
    width: 13.333in;
    height: 7.5in;
    overflow: hidden;
    position: relative;
    page-break-after: always;
    break-after: page;
  }}
  .slide-last {{ page-break-after: auto; break-after: auto; }}

  /* Cover */
  .cover-slide {{
    background: linear-gradient(135deg, {HEX_NAVY} 0%, #052D5A 68%, {HEX_DEEP} 100%);
    color: white;
    display: flex;
  }}
  .cover-gold-bar {{ width: 0.22in; background: {HEX_GOLD}; flex-shrink: 0; }}
  .cover-left {{ flex: 1; padding: 0.56in 0.55in 0.52in 0.52in; display: flex; flex-direction: column; }}
  .cover-right {{
    width: 3.98in;
    background: {HEX_DEEP};
    border-left: 0.06in solid {HEX_CYAN};
    padding: 0.65in 0.36in;
    display: flex;
    flex-direction: column;
    gap: 0.16in;
  }}
  .inst-pill {{
    display: inline-block;
    align-self: flex-start;
    background: rgba(255,255,255,0.08);
    border: 1px solid rgba(14,165,233,0.55);
    border-radius: 8px;
    padding: 0.09in 0.18in;
    font-size: 10.5pt;
    font-weight: 700;
    color: #FFFFFF;
  }}
  .cover-kicker {{ margin-top: 0.42in; font-size: 11.5pt; font-weight: 800; letter-spacing: 0.07em; color: {HEX_AMBER}; }}
  .cover-title {{ margin-top: 0.12in; font-size: 40pt; font-weight: 800; line-height: 1.07; letter-spacing: -0.02em; }}
  .cover-sub {{ margin-top: 0.22in; font-size: 15.5pt; line-height: 1.38; color: #CBE2F7; }}
  .cover-divider {{ width: 2.2in; height: 0.05in; background: {HEX_GOLD}; margin: 0.26in 0; border-radius: 99px; }}
  .cover-meta {{ display: flex; flex-direction: column; gap: 0.09in; }}
  .meta-strong {{ font-size: 11.5pt; font-weight: 700; color: #FFFFFF; }}
  .meta-docente {{ font-size: 11.5pt; color: #E2EEFA; }}
  .meta-team-label {{ margin-top: 0.10in; font-size: 9pt; font-weight: 800; letter-spacing: 0.08em; color: {HEX_AMBER}; }}
  .meta-team {{ font-size: 11.5pt; font-weight: 700; color: #FFFFFF; line-height: 1.3; }}
  .cover-loc {{ margin-top: auto; font-size: 11pt; font-weight: 700; color: #93C5FD; }}
  .cover-right-kicker {{ font-size: 10.5pt; font-weight: 800; letter-spacing: 0.08em; color: {HEX_AMBER}; margin-bottom: 0.06in; }}
  .cover-stat {{
    background: {HEX_NAVY};
    border: 1px solid #1E4E82;
    border-left: 0.08in solid var(--acc);
    border-radius: 10px;
    padding: 0.15in 0.18in;
    display: flex;
    flex-direction: column;
    gap: 0.04in;
  }}
  .cover-stat strong {{ font-size: 13pt; color: #FFFFFF; }}
  .cover-stat span {{ font-size: 9.2pt; color: #BDD7F2; line-height: 1.25; }}

  /* Content slide chrome */
  .content-slide {{
    background: {HEX_BG};
    display: flex;
    flex-direction: column;
  }}
  .top-bar {{ height: 0.14in; display: flex; flex-shrink: 0; background: {HEX_NAVY}; position: relative; }}
  .bar-gold {{ position: absolute; left: 0; bottom: 0; width: 3.8in; height: 0.04in; background: {HEX_GOLD}; }}
  .bar-blue {{ position: absolute; left: 3.8in; right: 0; bottom: 0; height: 0.04in; background: {HEX_BLUE}; }}
  .slide-header {{
    padding: 0.16in 0.55in 0.12in 0.55in;
    display: flex;
    align-items: flex-start;
    justify-content: space-between;
    flex-shrink: 0;
  }}
  .eyebrow {{ font-size: 9.5pt; font-weight: 800; letter-spacing: 0.07em; text-transform: uppercase; color: {HEX_BLUE}; }}
  .slide-header h1 {{ font-size: 22pt; font-weight: 800; color: {HEX_NAVY}; margin-top: 0.02in; letter-spacing: -0.015em; }}
  .page-pill {{
    background: {HEX_NAVY};
    color: white;
    font-size: 10pt;
    font-weight: 800;
    padding: 0.07in 0.16in;
    border-radius: 8px;
    font-variant-numeric: tabular-nums;
  }}
  .slide-body {{
    flex: 1;
    padding: 0 0.55in 0.14in 0.55in;
    display: flex;
    flex-direction: column;
    min-height: 0;
  }}
  .slide-footer {{
    height: 0.38in;
    margin: 0 0.55in;
    border-top: 1px solid {HEX_BORDER};
    display: flex;
    align-items: center;
    justify-content: space-between;
    font-size: 8.5pt;
    color: {HEX_MUTED};
    flex-shrink: 0;
  }}
  .slide-footer strong {{ color: {HEX_DEEP}; }}

  /* Layout helpers */
  .flex-1 {{ flex: 1; min-height: 0; }}
  .mt-xs {{ margin-top: 0.08in; }}
  .mt-sm {{ margin-top: 0.14in; }}
  .mt-md {{ margin-top: 0.18in; }}
  .gap-sm {{ gap: 0.12in; }}
  .gap-md {{ gap: 0.16in; }}
  .gap-lg {{ gap: 0.22in; }}
  .grid-2 {{ display: grid; grid-template-columns: 1fr 1fr; }}
  .grid-3 {{ display: grid; grid-template-columns: repeat(3, 1fr); }}
  .grid-4 {{ display: grid; grid-template-columns: repeat(4, 1fr); }}
  .grid-5 {{ display: grid; grid-template-columns: repeat(5, 1fr); }}
  .split-40-60 {{ display: grid; grid-template-columns: 4.85in 1fr; gap: 0.22in; }}
  .col-stack {{ display: flex; flex-direction: column; gap: 0.14in; min-height: 0; }}
  .justify-between {{ justify-content: space-between; }}

  /* Cards & banners */
  .card {{
    background: #FFFFFF;
    border: 1px solid {HEX_BORDER};
    border-radius: 12px;
    padding: 0.18in 0.20in;
    box-shadow: 0 2px 8px rgba(8, 36, 71, 0.04);
  }}
  .card.p-0 {{ padding: 0; }}
  .card.overflow-hidden {{ overflow: hidden; }}
  .card.sm-pad {{ padding: 0.14in 0.16in; }}
  .card-pad {{ padding: 0.14in 0.18in; }}
  .card-head {{
    color: white;
    font-size: 10pt;
    font-weight: 800;
    letter-spacing: 0.04em;
    padding: 0.09in 0.18in;
  }}
  .top-accent {{ border-top: 0.08in solid var(--acc); }}
  .card h3 {{ font-size: 13pt; font-weight: 800; color: {HEX_NAVY}; }}
  .card h4 {{ font-size: 11pt; font-weight: 800; color: {HEX_NAVY}; margin-bottom: 0.05in; }}
  .card-sub {{ font-size: 9.5pt; font-weight: 700; margin: 0.04in 0 0.10in 0; }}
  .gold-tint {{ background: #FEF9EC; border-color: #F3D99B; }}
  .sky-tint {{ background: #EDF6FD; border-color: #BFDBFE; }}
  .rose-tint {{ background: #FDECEE; border-color: #F5C2C7; }}
  .eaj-box {{ border: 1.5px solid #A7F3D0; }}

  .navy-banner {{
    background: {HEX_NAVY};
    color: white;
    border-radius: 12px;
    padding: 0.14in 0.22in;
  }}
  .navy-banner.gold-left {{ border-left: 0.12in solid {HEX_GOLD}; }}
  .banner-kicker {{ font-size: 9.2pt; font-weight: 800; letter-spacing: 0.06em; color: {HEX_AMBER}; margin-bottom: 0.04in; }}
  .banner-text {{ font-size: 12.2pt; font-weight: 700; line-height: 1.3; }}
  .banner-text.sm {{ font-size: 10.2pt; font-weight: 500; line-height: 1.35; }}

  .blist {{ list-style: none; display: flex; flex-direction: column; gap: 0.10in; font-size: 10.5pt; line-height: 1.32; color: {HEX_TEXT}; }}
  .blist.compact {{ gap: 0.07in; font-size: 9.8pt; line-height: 1.28; }}
  .blist li {{ position: relative; padding-left: 0.18in; }}
  .blist li::before {{ content: "▸"; position: absolute; left: 0; color: {HEX_BLUE}; font-weight: 800; }}
  .blist li strong {{ color: {HEX_NAVY}; }}
  .blist.dark {{ color: #DCECF9; }}
  .blist.dark li::before {{ color: {HEX_AMBER}; }}
  .blist.dark li strong {{ color: {HEX_AMBER}; }}

  .step-box {{
    background: {HEX_BG};
    border: 1px solid {HEX_BORDER};
    border-left: 0.08in solid var(--acc);
    border-radius: 10px;
    padding: 0.10in 0.14in;
    display: flex;
    flex-direction: column;
    gap: 0.03in;
  }}
  .step-box strong {{ font-size: 10.8pt; color: {HEX_NAVY}; }}
  .step-box span {{ font-size: 9.3pt; color: {HEX_MUTED}; line-height: 1.25; }}

  .green-callout {{
    background: #E7F8F1;
    border: 1px solid #A7F3D0;
    border-radius: 10px;
    padding: 0.11in 0.14in;
    margin-top: auto;
    display: flex;
    flex-direction: column;
    gap: 0.03in;
  }}
  .green-callout strong {{ font-size: 9.2pt; color: #065F46; }}
  .green-callout span {{ font-size: 9.3pt; color: #064E3B; line-height: 1.28; }}

  .medallion-row {{ display: grid; grid-template-columns: 1fr 0.34in 1fr 0.34in 1fr; align-items: stretch; flex: 1; }}
  .arrow-sep {{ display: flex; align-items: center; justify-content: center; font-size: 20pt; font-weight: 800; color: {HEX_BLUE}; }}

  .kpi-mini {{
    background: {HEX_BG};
    border: 1px solid {HEX_BORDER};
    border-left: 0.07in solid var(--acc);
    border-radius: 10px;
    padding: 0.10in 0.14in;
    display: flex;
    flex-direction: column;
    gap: 0.03in;
  }}
  .kpi-mini.white-card {{ background: #FFFFFF; }}
  .kpi-mini em {{ font-style: normal; font-size: 8.3pt; font-weight: 800; text-transform: uppercase; color: {HEX_MUTED}; }}
  .kpi-mini strong {{ font-size: 19pt; font-weight: 800; color: {HEX_NAVY}; font-variant-numeric: tabular-nums; }}
  .kpi-mini span {{ font-size: 8.5pt; color: {HEX_MUTED}; line-height: 1.2; }}

  .center-chart {{ display: flex; align-items: center; justify-content: center; padding: 0.10in; min-height: 0; }}
  .chart-img {{ max-width: 100%; max-height: 100%; object-fit: contain; }}

  .formula-box {{
    background: {HEX_NAVY};
    color: white;
    border-radius: 12px;
    padding: 0.14in 0.18in;
  }}
  .formula-box code {{ display: block; font-family: "SF Mono", "Courier New", monospace; font-size: 10.8pt; font-weight: 700; color: #FFFFFF; margin: 0.05in 0; line-height: 1.35; }}
  .formula-box p {{ font-size: 9pt; color: #BDD7F2; line-height: 1.28; }}

  .pillar-row {{
    background: #FFFFFF;
    border: 1px solid {HEX_BORDER};
    border-left: 0.10in solid var(--acc);
    border-radius: 10px;
    padding: 0.09in 0.16in;
    display: flex;
    flex-direction: column;
    gap: 0.02in;
  }}
  .pillar-row strong {{ font-size: 11pt; color: {HEX_NAVY}; }}
  .pillar-row span {{ font-size: 9.5pt; color: {HEX_MUTED}; line-height: 1.25; }}

  .sky-callout {{
    background: #E8F3FC;
    border: 1px solid {HEX_BLUE};
    border-radius: 10px;
    padding: 0.11in 0.16in;
    display: flex;
    flex-direction: column;
    gap: 0.04in;
  }}
  .sky-callout strong {{ font-size: 9.5pt; color: {HEX_DEEP}; }}
  .sky-callout span {{ font-size: 9.4pt; color: {HEX_TEXT}; line-height: 1.28; }}

  .muted-sm {{ font-size: 9.3pt; color: {HEX_MUTED}; line-height: 1.3; }}

  .tier-list {{ display: flex; flex-direction: column; gap: 0.09in; }}
  .tier-item {{
    display: grid;
    grid-template-columns: 1.15in 0.85in 1fr;
    align-items: center;
    gap: 0.10in;
    background: {HEX_BG};
    border: 1px solid {HEX_BORDER};
    border-radius: 9px;
    padding: 0.09in 0.12in;
    font-size: 9.2pt;
  }}
  .tier-item .stars {{ font-weight: 800; font-size: 9.6pt; }}
  .tier-item code {{ font-family: "SF Mono", "Courier New", monospace; font-weight: 800; color: {HEX_NAVY}; }}
  .tier-item em {{ font-style: normal; color: {HEX_TEXT}; }}

  .seals-grid {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 0.10in; }}
  .seal-card {{
    background: {HEX_BG};
    border: 1px solid {HEX_BORDER};
    border-top: 0.06in solid var(--acc);
    border-radius: 9px;
    padding: 0.09in 0.10in;
    display: flex;
    flex-direction: column;
    gap: 0.03in;
  }}
  .seal-card strong {{ font-size: 9.4pt; color: {HEX_NAVY}; }}
  .seal-card span {{ font-size: 8.3pt; color: {HEX_MUTED}; line-height: 1.22; }}

  /* Screenshots */
  .shot-card {{ display: flex; flex-direction: column; padding: 0.14in 0.16in; min-height: 0; }}
  .shot-title {{ font-size: 10.8pt; font-weight: 800; color: {HEX_NAVY}; margin-bottom: 0.09in; }}
  .shot-frame {{
    flex: 1;
    min-height: 0;
    border: 1px solid {HEX_BORDER};
    border-radius: 8px;
    overflow: hidden;
    background: #FFFFFF;
    display: flex;
    align-items: center;
    justify-content: center;
  }}
  .shot-frame img {{ width: 100%; height: 100%; object-fit: contain; display: block; }}
  .tri-shot {{ display: flex; flex-direction: column; min-height: 0; }}
  .shot-frame.sm {{ flex: 0 0 3.35in; }}

  .note-pill {{
    background: #FFFFFF;
    border: 1px solid {HEX_BORDER};
    border-left: 0.08in solid var(--acc);
    border-radius: 10px;
    padding: 0.11in 0.15in;
    display: flex;
    flex-direction: column;
    gap: 0.03in;
  }}
  .note-pill strong {{ font-size: 10.4pt; color: {HEX_NAVY}; }}
  .note-pill span {{ font-size: 9.2pt; color: {HEX_MUTED}; line-height: 1.28; }}

  /* Slide 12 */
  .demo-box {{
    background: {HEX_NAVY};
    color: white;
    border-radius: 12px;
    padding: 0.16in 0.20in;
    display: flex;
    flex-direction: column;
  }}
  .cmd-pill {{
    background: {HEX_DEEP};
    border: 1px solid {HEX_CYAN};
    border-radius: 8px;
    padding: 0.11in 0.14in;
    font-family: "SF Mono", "Courier New", monospace;
    font-size: 9.8pt;
    font-weight: 700;
    color: #FFFFFF;
    margin: 0.06in 0 0.10in 0;
  }}
  .closing-banner {{
    background: {HEX_DEEP};
    border: 2px solid {HEX_GOLD};
    border-radius: 12px;
    padding: 0.16in 0.24in;
    color: white;
  }}
  .closing-banner h2 {{ font-size: 21pt; font-weight: 800; color: #FFFFFF; }}
  .closing-team {{ margin-top: 0.06in; font-size: 11.2pt; font-weight: 700; color: {HEX_AMBER}; }}
  .closing-inst {{ margin-top: 0.04in; font-size: 9.5pt; color: #CBE2F7; }}
</style>
</head>
<body>
{slide1}
{slide2}
{slide3}
{slide4}
{slide5}
{slide6}
{slide7}
{slide8}
{slide9}
{slide10}
{slide11}
{slide12}
</body>
</html>
"""

    html_path = tmp_dir / "slides.html"
    html_path.write_text(full_html, encoding="utf-8")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    cmd = [
        str(CHROME_BIN),
        "--headless=new",
        "--disable-gpu",
        "--no-pdf-header-footer",
        f"--print-to-pdf={PDF_OUT}",
        html_path.as_uri(),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if res.returncode != 0 or not PDF_OUT.exists():
        raise RuntimeError(f"Falha ao gerar PDF via Chrome ({res.returncode}): {res.stderr}")


def main() -> None:
    metrics = load_metrics()
    with tempfile.TemporaryDirectory(prefix="ufrn_slides_") as tmp:
        tmp_dir = Path(tmp)
        charts = generate_charts(metrics, tmp_dir)
        build_pptx(metrics, charts)
        build_pdf(metrics, charts, tmp_dir)
    print(f"PPTX gerado: {PPTX_OUT} ({PPTX_OUT.stat().st_size / 1024:.1f} KB)")
    print(f"PDF gerado:  {PDF_OUT} ({PDF_OUT.stat().st_size / 1024:.1f} KB)")


if __name__ == "__main__":
    main()
