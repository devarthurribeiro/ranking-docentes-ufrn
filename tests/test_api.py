"""Testes automatizados dos endpoints FastAPI do Ranking dos Docentes da UFRN."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.main import app

SCHEMA_PATH = Path(__file__).resolve().parent.parent / "db" / "schema.sql"


def _seed_test_db(db_path: Path) -> None:
    """Cria banco SQLite de teste a partir do DDL oficial com massa realista."""
    schema_sql = SCHEMA_PATH.read_text(encoding="utf-8")
    conn = sqlite3.connect(db_path)
    conn.executescript(schema_sql)

    cortes = [
        {"estrelas": 5, "rotulo": "Excelência Institucional", "min_score": 80.0, "max_score": 100.0},
        {"estrelas": 4, "rotulo": "Alto Desempenho", "min_score": 65.0, "max_score": 80.0},
        {"estrelas": 3, "rotulo": "Desempenho Sólido", "min_score": 50.0, "max_score": 65.0},
        {"estrelas": 2, "rotulo": "Em Consolidação", "min_score": 35.0, "max_score": 50.0},
        {"estrelas": 1, "rotulo": "Baixa Atividade Registrada", "min_score": 0.0, "max_score": 35.0},
    ]
    manifesto = {"fontes": ["dados.ufrn.br", "SIGAA", "Novo Lattes", "OpenAlex", "ORCID"]}
    validacao = {"spearman_desempenho": 0.52, "kendall_tau_sensibilidade_min": 0.91}

    conn.execute(
        """
        INSERT INTO metodologia_versao (
            versao_id, janela_inicio, janela_fim, data_execucao_etl,
            peso_avaliacao, peso_ensino, peso_pesquisa, peso_extensao, peso_aberto,
            shrinkage_m, cortes_estrelas_json, fontes_manifesto_json, validacao_json, ativa
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            "v1.0",
            2022,
            2025,
            "2026-12-01T00:00:00Z",
            0.30,
            0.25,
            0.25,
            0.15,
            0.05,
            30,
            json.dumps(cortes),
            json.dumps(manifesto),
            json.dumps(validacao),
            1,
        ),
    )

    selos = [
        ("EXCELENCIA_DIDATICA", "Excelência Didática", "Avaliação", "Top 10% avaliação", "Top 10% >= 50 resp.", "award"),
        ("DESTAQUE_ENSINO", "Destaque em Ensino", "Ensino", "Top 10% ensino", "Top 10% Centro", "book-open"),
        ("PESQUISA_ATIVA", "Pesquisa Ativa", "Pesquisa", "Pesquisa forte", "Top 10% Centro", "flask-conical"),
        ("EXTENSIONISTA", "Extensionista", "Extensão", "Extensão forte", "Top 10% Centro", "globe"),
        ("CIENCIA_ABERTA", "Ciência Aberta", "Presença Aberta", "ORCID + OA", "ORCID e >=50% OA", "unlock"),
        ("GESTAO_ACADEMICA", "Gestão Acadêmica", "Gestão", "Função CD/FG", "Gestão na janela", "building-2"),
        ("TRIPE_EQUILIBRADO", "Tripé Equilibrado", "Excelência", "Ensino/Pesq/Ext >= 65", ">= 65 nos 3", "compass"),
        ("INOVACAO_TECNOLOGICA", "Inovação Tecnológica", "Pesquisa", "Patentes/Software", ">= 1 registro Lattes", "cpu"),
        ("PRODUCAO_CULTURAL", "Produção Cultural", "Pesquisa", "Arte/Cultura", ">= 1 prod. cultural", "palette"),
    ]
    conn.executemany(
        "INSERT INTO dim_selo VALUES (?, ?, ?, ?, ?, ?)",
        selos,
    )

    unidades = [
        (351, "11.00.00", "ESCOLA AGRÍCOLA DE JUNDIAÍ", "EAJ", "Macaíba", None, 351, "UNIDADE_ESPECIALIZADA", "Unidade Acadêmica", "Agrárias", ".351.", 1, 1, 1),
        (352, "11.01.00", "COORDENAÇÃO DE TECNOLOGIA DA INFORMAÇÃO EAJ", "EAJ-TI", "Macaíba", 351, 351, "DEPARTAMENTO", "Departamento", "Computação", ".351.352.", 0, 1, 1),
        (446, "12.00.00", "CENTRO DE TECNOLOGIA", "CT", "Natal", None, 446, "CENTRO", "Centro", "Engenharias", ".446.", 1, 0, 1),
        (447, "12.01.00", "DEPARTAMENTO DE ENGENHARIA DE COMPUTAÇÃO", "DCA", "Natal", 446, 446, "DEPARTAMENTO", "Departamento", "Engenharia", ".446.447.", 0, 0, 1),
    ]
    conn.executemany(
        "INSERT INTO dim_unidade VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        unidades,
    )

    docentes = [
        (
            "1375337", "JOSENALDE BARBOSA DE OLIVEIRA", "JOSENALDE BARBOSA DE OLIVEIRA", "M", "Doutorado",
            "Dedicação exclusiva", "Ativo Permanente", "Docente", "Associado", 352, "EAJ-TI", 351, 1,
            "2010-03-01", "eaj", "0503501772199456", "2026-11-30", 1, "Professor da EAJ/UFRN.",
            "https://openalex.org/A5000001", "0000-0001-2345-6789",
            "https://busca-cv-lattes.cnpq.br/curriculo/0503501772199456",
            "https://sigaa.ufrn.br/sigaa/public/docente/portal.jsf?siape=1375337",
            "https://scholar.google.com/citations?user=xyz", "ABC-1234", "https://github.com/josenalde",
            json.dumps([{"nome": "GitHub", "endereco": "https://github.com/josenalde"}]),
            1.0, 1, 1, "LATTES_E_OPENALEX", 1, "ELEGIVEL",
        ),
        (
            "2222222", "MARIA CLARA SANTOS", "MARIA CLARA SANTOS", "F", "Doutorado",
            "Dedicação exclusiva", "Ativo Permanente", "Docente", "Titular", 447, "DCA", 446, 0,
            "2012-05-10", "none", None, None, 0, None,
            None, None, None, "https://sigaa.ufrn.br/sigaa/public/docente/portal.jsf?siape=2222222",
            None, None, None, None, 0.9, 0, 0, "SIGAA_ONLY", 1, "ELEGIVEL",
        ),
        (
            "3333333", "CARLOS ALBERTO LIMA", "CARLOS ALBERTO LIMA", "M", "Doutorado",
            "40 horas semanais", "Ativo Permanente", "Docente", "Adjunto", 352, "EAJ-TI", 351, 1,
            "2018-02-01", "eaj", "1111222233334444", "2025-10-01", 1, "Pesquisador EAJ.",
            "https://openalex.org/A5000003", "0000-0002-9999-8888",
            "https://busca-cv-lattes.cnpq.br/curriculo/1111222233334444",
            "https://sigaa.ufrn.br/sigaa/public/docente/portal.jsf?siape=3333333",
            None, None, None, None, 1.0, 1, 1, "LATTES_E_OPENALEX", 1, "ELEGIVEL",
        ),
        (
            "4444444", "JOAO SUBSTITUTO SILVA", "JOAO SUBSTITUTO SILVA", "M", "Mestrado",
            "20 horas semanais", "Substituto", "Docente", "Substituto", 447, "DCA", 446, 0,
            "2024-06-01", "none", None, None, 0, None,
            None, None, None, None, None, None, None, None, None, 0, 0, "SIGAA_ONLY", 0, "Vínculo Substituto",
        ),
    ]
    conn.executemany(
        f"INSERT INTO dim_docente VALUES ({','.join('?' for _ in range(33))})",
        docentes,
    )

    # Scores:
    # 1375337: aval=90, ens=80, pesq=85, ext=70, aberto=90 -> 0.3*90+0.25*80+0.25*85+0.15*70+0.05*90 = 83.25 (Rank 1)
    # 2222222: aval=NULL, ens=95, pesq=60, ext=80, aberto=40 -> denom=0.70 -> (0.25*95+0.25*60+0.15*80+0.05*40)/0.7 = 75.36 (Rank 2)
    # 3333333: aval=60, ens=50, pesq=96, ext=40, aberto=80 -> 0.3*60+0.25*50+0.25*96+0.15*40+0.05*80 = 64.50 (Rank 3)
    # 4444444: nao elegivel, aval=85, ens=60, pesq=10, ext=0, aberto=0 -> 43.00
    scores = [
        (
            "1375337", "v1.0", 83.25, 5, 1, 1, 1, 100.0, 100.0, 4.0, 5,
            90.0, 80.0, 85.0, 70.0, 90.0,
            27.0, 20.0, 21.25, 10.5, 4.5,
            9.3, 9.1, 9.2, 9.4, 0.8, 180, 8,
            480.0, 120.0, 8, 220.0, 12, 8, 4, 2, 1,
            3, 2, 6, 1, 1, 12, 150, 75.0,
            10, 4, 3, 5, 2, 0, 4, 8, 6, 430,
            4, 6.0, 500, 12, 2,
            12.0, 1,
        ),
        (
            "2222222", "v1.0", 75.36, 4, 2, 1, 1, 50.0, 80.0, 4.0, 3,
            None, 95.0, 60.0, 80.0, 40.0,
            0.0, 33.93, 21.43, 17.14, 2.86,
            None, None, None, None, None, 0, 0,
            600.0, 150.0, 10, 300.0, 15, 10, 5, 3, 1,
            2, 1, 3, 0, 0, 0, 0, 0.0,
            0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
            5, 7.5, 800, 20, 1,
            24.0, 2,
        ),
        (
            "3333333", "v1.0", 64.50, 3, 3, 2, 2, 0.0, 100.0, 4.0, 2,
            60.0, 50.0, 96.0, 40.0, 80.0,
            18.0, 12.5, 24.0, 6.0, 4.0,
            6.5, 6.3, 6.4, 6.6, 1.5, 90, 4,
            300.0, 88.2, 4, 110.0, 4, 2, 2, 1, 1,
            4, 3, 8, 1, 1, 20, 300, 80.0,
            18, 8, 2, 2, 1, 0, 2, 10, 7, 500,
            1, 1.5, 50, 2, 0,
            0.0, 0,
        ),
        (
            "4444444", "v1.0", 43.00, 2, None, None, None, None, 60.0, 1.5, 2,
            85.0, 60.0, 10.0, 0.0, 0.0,
            25.5, 15.0, 2.5, 0.0, 0.0,
            8.8, 8.5, 8.7, 8.9, 1.0, 45, 2,
            120.0, 160.0, 2, 60.0, 0, 0, 0, 0, 0,
            0, 0, 0, 0, 0, 0, 0, 0.0,
            0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
            0, 0.0, 0, 0, 0,
            0.0, 0,
        ),
    ]
    conn.executemany(
        f"INSERT INTO fato_score_docente VALUES ({','.join('?' for _ in range(62))})",
        scores,
    )

    conn.executemany(
        "INSERT INTO docente_selo VALUES (?, ?, ?)",
        [
            ("1375337", "v1.0", "EXCELENCIA_DIDATICA"),
            ("1375337", "v1.0", "TRIPE_EQUILIBRADO"),
            ("1375337", "v1.0", "INOVACAO_TECNOLOGICA"),
            ("2222222", "v1.0", "DESTAQUE_ENSINO"),
            ("3333333", "v1.0", "PESQUISA_ATIVA"),
        ],
    )

    conn.executemany(
        "INSERT INTO dim_componente VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        [
            (101, "EAJ0030", "ALGORITMOS E PROGRAMAÇÃO", "DISCIPLINA", "GRADUAÇÃO", "Presencial", 60.0, 60.0, 352, "EAJ-TI"),
            (102, "DCA0101", "ARQUITETURA DE COMPUTADORES", "DISCIPLINA", "GRADUAÇÃO", "Presencial", 60.0, 60.0, 447, "DCA"),
        ],
    )

    conn.executemany(
        "INSERT INTO fato_turma_docente VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        [
            (9001, "1375337", 101, 2024, 1, "T01", "GRADUAÇÃO", 60.0, 0, 35, 35.0, 28, 9.3, 9.4, 0.7),
            (9002, "3333333", 101, 2023, 2, "T01", "GRADUAÇÃO", 60.0, 0, 30, 30.0, 20, 6.4, 6.6, 1.4),
            (9003, "2222222", 102, 2024, 2, "T01", "GRADUAÇÃO", 60.0, 0, 40, 40.0, None, None, None, None),
        ],
    )

    conn.execute(
        "INSERT INTO fato_avaliacao_semestral VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        ("1375337", 2024, 1, 2, 50, 9.3, 0.7, 9.4, 0.8, 8.9, 9.35, 9.10),
    )

    conn.execute(
        "INSERT INTO fato_producao_anual VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        ("1375337", 2024, 120.0, 2, 1, 1, 2, 4, 45, 5, 2, 0, 1, 2, 1, 120, 6.0),
    )

    conn.execute(
        """
        INSERT INTO fato_atividade_destaque (siape, pilar, subtipo, titulo, ano_inicio, ano_fim, situacao, metrica_chave, url_externa)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        ("1375337", "PESQUISA", "PATENTE_SOFTWARE", "CarminCount", 2024, 2024, "REGISTRADO", "Software INPI", None),
    )

    conn.executemany(
        "INSERT INTO agg_unidade_metricas VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        [
            (351, "v1.0", 1, 1, 2, 2, 2, 73.88, 73.88, 69.19, 78.56, 75.0, 65.0, 90.5, 55.0, 85.0, 1, 0, 1, 0, 0),
            (352, "v1.0", 0, 1, 2, 2, 2, 73.88, 73.88, 69.19, 78.56, 75.0, 65.0, 90.5, 55.0, 85.0, 1, 0, 1, 0, 0),
            (446, "v1.0", 1, 0, 2, 1, 0, 75.36, 75.36, 75.36, 75.36, None, 95.0, 60.0, 80.0, 40.0, 0, 1, 0, 0, 0),
            (447, "v1.0", 0, 0, 2, 1, 0, 75.36, 75.36, 75.36, 75.36, None, 95.0, 60.0, 80.0, 40.0, 0, 1, 0, 0, 0),
        ],
    )

    conn.executemany(
        "INSERT INTO fts_docente VALUES (?, ?, ?, ?, ?, ?, ?)",
        [
            ("1375337", "JOSENALDE BARBOSA DE OLIVEIRA", "JOSENALDE BARBOSA DE OLIVEIRA", "EAJ-TI", "ESCOLA AGRÍCOLA DE JUNDIAÍ", "EAJ", "Doutorado"),
            ("2222222", "MARIA CLARA SANTOS", "MARIA CLARA SANTOS", "DCA", "CENTRO DE TECNOLOGIA", "CT", "Doutorado"),
            ("3333333", "CARLOS ALBERTO LIMA", "CARLOS ALBERTO LIMA", "EAJ-TI", "ESCOLA AGRÍCOLA DE JUNDIAÍ", "EAJ", "Doutorado"),
            ("4444444", "JOAO SUBSTITUTO SILVA", "JOAO SUBSTITUTO SILVA", "DCA", "CENTRO DE TECNOLOGIA", "CT", "Mestrado"),
        ],
    )

    conn.executemany(
        "INSERT INTO fts_componente VALUES (?, ?, ?, ?)",
        [
            (101, "EAJ0030", "ALGORITMOS E PROGRAMAÇÃO", "EAJ-TI"),
            (102, "DCA0101", "ARQUITETURA DE COMPUTADORES", "DCA"),
        ],
    )

    conn.commit()
    conn.close()


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    db_file = tmp_path / "test_ranking.db"
    _seed_test_db(db_file)
    monkeypatch.setenv("RANKING_DB_PATH", str(db_file))
    return TestClient(app)


def test_health_endpoint(client: TestClient) -> None:
    resp = client.get("/api/v1/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ok"
    assert data["db_connected"] is True
    assert data["versao_ativa"] == "v1.0"
    assert data["total_docentes"] == 4


def test_list_docentes_default_and_eaj_filter(client: TestClient) -> None:
    resp = client.get("/api/v1/docentes")
    assert resp.status_code == 200
    data = resp.json()
    assert data["total"] == 3  # apenas elegíveis por padrão
    assert [d["siape"] for d in data["items"]] == ["1375337", "2222222", "3333333"]
    assert data["kpis"]["total_5_estrelas"] == 1
    assert data["pesos_aplicados"]["is_custom"] is False

    # Filtro EAJ + enriquecidos
    resp_eaj = client.get("/api/v1/docentes?apenas_eaj=true&apenas_enriquecidos=true")
    assert resp_eaj.status_code == 200
    eaj_data = resp_eaj.json()
    assert eaj_data["total"] == 2
    assert all(d["is_eaj"] is True for d in eaj_data["items"])

    # Incluindo não elegíveis (elegivel=false)
    resp_all = client.get("/api/v1/docentes?elegivel=false")
    assert resp_all.status_code == 200
    assert resp_all.json()["total"] == 4

    # Filtro por selo e estrelas
    resp_selo = client.get("/api/v1/docentes?selo=INOVACAO_TECNOLOGICA&estrelas=5")
    assert resp_selo.status_code == 200
    assert resp_selo.json()["total"] == 1
    assert resp_selo.json()["items"][0]["siape"] == "1375337"


def test_fts5_search_and_sanitization(client: TestClient) -> None:
    # Busca por nome com acento/parcial
    resp = client.get("/api/v1/docentes?q=Josenalde")
    assert resp.status_code == 200
    assert resp.json()["total"] == 1
    assert resp.json()["items"][0]["siape"] == "1375337"

    # Busca por código de disciplina no filtro principal
    resp_comp = client.get("/api/v1/docentes?q=EAJ0030")
    assert resp_comp.status_code == 200
    assert {d["siape"] for d in resp_comp.json()["items"]} == {"1375337", "3333333"}

    # Caracteres especiais FTS5 não podem causar erro 500
    resp_special = client.get('/api/v1/docentes?q=OR "teste":*(foo-bar)')
    assert resp_special.status_code == 200
    assert resp_special.json()["total"] == 0


def test_weight_simulator_renormalization_and_ranks(client: TestClient) -> None:
    # Pesos 100% em Pesquisa -> 3333333 (pesq=96) deve passar para rank_custom=1 (subindo de 3 para 1, delta=+2)
    resp = client.get("/api/v1/docentes?w_aval=0&w_ens=0&w_pesq=100&w_ext=0&w_aberto=0")
    assert resp.status_code == 200
    data = resp.json()
    assert data["pesos_aplicados"]["is_custom"] is True
    items = data["items"]
    assert items[0]["siape"] == "3333333"
    assert items[0]["score_custom"] == 96.0
    assert items[0]["score_final"] == 64.5  # score oficial preservado!
    assert items[0]["rank_geral"] == 3
    assert items[0]["rank_custom"] == 1
    assert items[0]["delta_rank"] == 2

    # Renormalização dinâmica quando score_avaliacao IS NULL (2222222):
    # w_aval=50, w_ens=50, demais=0 -> norm (0.5, 0.5, 0, 0, 0)
    # para 2222222 (aval=None, ens=95): denom = 0.5 -> score_custom = 95.0!
    resp_renorm = client.get("/api/v1/docentes?w_aval=50&w_ens=50&w_pesq=0&w_ext=0&w_aberto=0")
    assert resp_renorm.status_code == 200
    by_siape = {d["siape"]: d for d in resp_renorm.json()["items"]}
    assert by_siape["2222222"]["score_custom"] == 95.0
    assert by_siape["1375337"]["score_custom"] == 85.0  # (90+80)/2

    # Soma zero deve retornar 422
    resp_zero = client.get("/api/v1/docentes?w_aval=0&w_ens=0&w_pesq=0&w_ext=0&w_aberto=0")
    assert resp_zero.status_code == 422


def test_docente_profile_and_comparar(client: TestClient) -> None:
    resp = client.get("/api/v1/docentes/1375337")
    assert resp.status_code == 200
    profile = resp.json()
    assert profile["docente"]["id_lattes"] == "0503501772199456"
    assert profile["docente"]["has_lattes"] is True
    assert profile["score"]["lattes_patentes"] == 2
    assert len(profile["selos"]) == 3
    assert len(profile["links_publicos"]) >= 5
    assert profile["radar"]["departamento"]["ensino"] == 65.0
    assert profile["radar"]["ufrn"]["score_final"] > 0
    assert len(profile["avaliacao_semestral"]) == 1
    assert len(profile["turmas"]) == 1
    assert len(profile["producao_anual"]) == 1
    assert len(profile["atividades_destaque"]) == 1

    assert client.get("/api/v1/docentes/9999999").status_code == 404

    resp_cmp = client.get("/api/v1/comparar?siapes=1375337,3333333")
    assert resp_cmp.status_code == 200
    cmp_data = resp_cmp.json()
    assert len(cmp_data["docentes"]) == 2
    assert cmp_data["referencia_ufrn"]["score_final"] > 0

    assert client.get("/api/v1/comparar?siapes=1,2,3,4,5").status_code == 422


def test_unidades_componentes_and_metodologia(client: TestClient) -> None:
    resp_u = client.get("/api/v1/unidades?tipo=centro")
    assert resp_u.status_code == 200
    u_data = resp_u.json()
    assert u_data["total"] == 2
    assert any(u["is_eaj"] is True for u in u_data["items"])

    resp_u_det = client.get("/api/v1/unidades/351")
    assert resp_u_det.status_code == 200
    assert resp_u_det.json()["distribuicao_estrelas"]["5"] == 1
    assert len(resp_u_det.json()["top_docentes"]) == 2

    resp_c = client.get("/api/v1/componentes?q=Algoritmos")
    assert resp_c.status_code == 200
    c_data = resp_c.json()
    assert c_data["total"] == 1
    assert c_data["items"][0]["codigo"] == "EAJ0030"

    resp_c_det = client.get("/api/v1/componentes/EAJ0030")
    assert resp_c_det.status_code == 200
    assert len(resp_c_det.json()["docentes"]) == 2
    assert len(resp_c_det.json()["historico_ofertas"]) == 2

    resp_m = client.get("/api/v1/metodologia")
    assert resp_m.status_code == 200
    m_data = resp_m.json()
    assert m_data["versao_id"] == "v1.0"
    assert len(m_data["selos_catalogo"]) == 9
    assert m_data["cobertura_banco"]["total_eaj_com_lattes"] == 2
    assert m_data["validacao_estatistica"]["spearman_desempenho"] == 0.52
    assert len(m_data["banco_metadados"]) >= 16

    resp_etl = client.get("/api/v1/etl-progress")
    assert resp_etl.status_code == 200
    etl_data = resp_etl.json()
    assert "running" in etl_data
    assert "cache_counts" in etl_data


def test_docente_foto_cache_endpoint(client: TestClient, tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("RANKING_DATA_DIR", str(tmp_path))
    fotos_dir = tmp_path / "bronze" / "cache" / "fotos"
    fotos_dir.mkdir(parents=True, exist_ok=True)
    fake_png = b"\x89PNG\r\n\x1a\n" + b"0" * 600
    (fotos_dir / "1375337.bin").write_bytes(fake_png)
    (fotos_dir / "1375337.meta.json").write_text(
        '{"siape":"1375337","has_photo":true,"content_type":"image/png"}',
        encoding="utf-8",
    )

    resp_ok = client.get("/api/v1/docentes/1375337/foto")
    assert resp_ok.status_code == 200
    assert resp_ok.headers["content-type"].startswith("image/png")
    assert resp_ok.content == fake_png

    assert client.get("/api/v1/docentes/9999999/foto").status_code == 404
