"""Testes de fumaça e de regras principais do SYS-RID."""
import io
import re

import pytest

from sysrid import create_app
from sysrid.auth import hash_senha
from sysrid.cli import seed_demo
from sysrid.db import execute, query, scalar


@pytest.fixture()
def app(tmp_path):
    app = create_app({"DATA_DIR": str(tmp_path), "TESTING": True, "SECRET_KEY": "teste"})
    with app.app_context():
        execute("INSERT INTO users(username, nome, role, password_hash) VALUES('admin','Admin Teste','admin',?)",
                (hash_senha("senha1234"),))
        execute("INSERT INTO users(username, nome, role, password_hash) VALUES('tec','Técnico Teste','tecnico',?)",
                (hash_senha("senha1234"),))
        execute("INSERT INTO users(username, nome, role, password_hash) VALUES('ler','Leitor','leitura',?)",
                (hash_senha("senha1234"),))
        seed_demo()
    return app


def login(client, user="admin", senha="senha1234"):
    r = client.get("/login")
    token = re.search(r'name="_csrf" value="([^"]+)"', r.get_data(as_text=True)).group(1)
    r = client.post("/login", data={"username": user, "password": senha, "_csrf": token})
    return token


def csrf(client):
    with client.session_transaction() as s:
        return s["_csrf"]


def test_exige_login(app):
    c = app.test_client()
    r = c.get("/")
    assert r.status_code == 302 and "/login" in r.headers["Location"]


def test_login_errado_e_bloqueio(app):
    c = app.test_client()
    for _ in range(5):
        login(c, "admin", "errada")
    with app.app_context():
        assert scalar("SELECT bloqueado_ate FROM users WHERE username='admin'") is not None
    login(c, "admin", "senha1234")
    assert c.get("/").status_code == 302  # ainda bloqueado


def test_todas_as_telas_admin(app):
    c = app.test_client()
    login(c)
    with app.app_context():
        oid = scalar("SELECT id FROM ordens LIMIT 1")
        eid = scalar("SELECT id FROM equipamentos LIMIT 1")
        aid = scalar("SELECT id FROM abrigos LIMIT 1")
        iid = scalar("SELECT id FROM estoque_itens LIMIT 1")
        pid = scalar("SELECT id FROM planos LIMIT 1")
        uid = scalar("SELECT id FROM users LIMIT 1")
    urls = ["/", "/busca?q=trans", "/perfil", "/abrigos/", "/abrigos/novo", f"/abrigos/{aid}", f"/abrigos/{aid}/editar",
            "/equipamentos/", "/equipamentos/novo", f"/equipamentos/{eid}", f"/equipamentos/{eid}/editar",
            "/os/", "/os/?vista=atrasadas", "/os/?vista=minhas", "/os/?vista=todas&tipo=corretiva", "/os/nova",
            f"/os/{oid}", f"/os/{oid}/editar", f"/os/{oid}/imprimir", "/preventivas/", "/preventivas/novo",
            f"/preventivas/{pid}/editar", "/estoque/", "/estoque/?baixo=1", "/estoque/novo", f"/estoque/{iid}",
            f"/estoque/{iid}/editar", "/documentos/", "/relatorios/", "/relatorios/?de=2020-01-01&ate=2030-01-01",
            "/admin/usuarios", "/admin/usuarios/novo", f"/admin/usuarios/{uid}", "/admin/auditoria", "/admin/api",
            "/admin/sistema", "/saude", "/api/interno/mapa"]
    for u in urls:
        r = c.get(u)
        assert r.status_code == 200, (u, r.status_code)
    for u in ["/os/?formato=csv", "/equipamentos/?formato=csv", "/estoque/?formato=csv", "/abrigos/?formato=csv",
              "/relatorios/?formato=csv"]:
        r = c.get(u)
        assert r.status_code == 200 and r.mimetype == "text/csv", u


def test_fluxo_os_completo(app):
    c = app.test_client()
    login(c)
    t = csrf(c)
    with app.app_context():
        aid = scalar("SELECT id FROM abrigos WHERE nome='Fonte Grande'")
        item = query("SELECT * FROM estoque_itens WHERE quantidade >= 2 LIMIT 1", one=True)
    r = c.post("/os/nova", data={"_csrf": t, "titulo": "Teste de fluxo", "tipo": "corretiva", "prioridade": "alta",
                                 "abrigo_id": aid})
    assert r.status_code == 302
    oid = int(r.headers["Location"].rsplit("/", 1)[1])
    assert c.post(f"/os/{oid}/status", data={"_csrf": t, "status": "andamento"}).status_code == 302
    c.post(f"/os/{oid}/custo", data={"_csrf": t, "descricao": "Compra", "valor": "150,50", "categoria": "compra"})
    c.post(f"/os/{oid}/peca", data={"_csrf": t, "item_id": item["id"], "quantidade": "1"})
    c.post(f"/os/{oid}/comentario", data={"_csrf": t, "texto": "Medido VSWR 1.8"})
    c.post(f"/os/{oid}/anexo", data={"_csrf": t, "titulo": "foto", "arquivo": (io.BytesIO(b"abc"), "foto.jpg")},
           content_type="multipart/form-data")
    # concluir sem relatório é recusado
    c.post(f"/os/{oid}/status", data={"_csrf": t, "status": "concluida"})
    with app.app_context():
        assert scalar("SELECT status FROM ordens WHERE id=?", (oid,)) == "andamento"
    c.post(f"/os/{oid}/status", data={"_csrf": t, "status": "concluida", "relatorio": "Trocado conector", "horas_trabalhadas": "2,5"})
    with app.app_context():
        o = query("SELECT * FROM ordens WHERE id=?", (oid,), one=True)
        assert o["status"] == "concluida" and o["horas_trabalhadas"] == 2.5 and o["concluido_em"]
        assert scalar("SELECT SUM(valor) FROM os_custos WHERE ordem_id=?", (oid,)) == 150.5
        assert scalar("SELECT quantidade FROM estoque_itens WHERE id=?", (item["id"],)) == item["quantidade"] - 1
        assert scalar("SELECT COUNT(*) FROM documentos WHERE ordem_id=?", (oid,)) == 1
    assert c.get(f"/os/{oid}").status_code == 200


def test_estoque_nao_fica_negativo(app):
    c = app.test_client()
    login(c)
    t = csrf(c)
    with app.app_context():
        item = query("SELECT * FROM estoque_itens LIMIT 1", one=True)
    c.post(f"/estoque/{item['id']}/movimentar", data={"_csrf": t, "tipo": "saida", "quantidade": str(item["quantidade"] + 5)})
    with app.app_context():
        assert scalar("SELECT quantidade FROM estoque_itens WHERE id=?", (item["id"],)) == item["quantidade"]


def test_permissoes_tecnico_e_leitura(app):
    c = app.test_client()
    login(c, "tec")
    t = csrf(c)
    assert c.get("/abrigos/novo").status_code == 403
    assert c.get("/admin/usuarios").status_code == 403
    r = c.post("/os/nova", data={"_csrf": t, "titulo": "Demanda do técnico", "origem": "programada", "executor_id": 1})
    assert r.status_code == 302
    with app.app_context():
        o = query("SELECT * FROM ordens WHERE titulo='Demanda do técnico'", one=True)
        tec = scalar("SELECT id FROM users WHERE username='tec'")
        assert o["origem"] == "nao_programada" and o["executor_id"] == tec
        outra = scalar("SELECT id FROM ordens WHERE executor_id IS NOT ? LIMIT 1", (tec,))
    assert c.post(f"/os/{outra}/status", data={"_csrf": t, "status": "cancelada"}).status_code == 403
    c2 = app.test_client()
    login(c2, "ler")
    assert c2.get("/os/nova").status_code == 403
    assert c2.get("/").status_code == 200


def test_csrf_obrigatorio(app):
    c = app.test_client()
    login(c)
    r = c.post("/os/nova", data={"titulo": "sem csrf"})
    assert r.status_code == 400


def test_api_token(app):
    c = app.test_client()
    login(c)
    t = csrf(c)
    r = c.post("/admin/api", data={"_csrf": t, "nome": "Painel Tx"})
    token = re.search(r'id="tok"[^>]*>([^<]+)<', r.get_data(as_text=True)).group(1).strip()
    api = app.test_client()
    assert api.get("/api/v1/os").status_code == 401
    h = {"Authorization": f"Bearer {token}"}
    assert api.get("/api/v1/status", headers=h).json["sistema"] == "SYS-RID"
    assert len(api.get("/api/v1/abrigos", headers=h).json) >= 10
    r = api.post("/api/v1/os", headers=h, json={"titulo": "Alarme VSWR", "abrigo": "Fonte Grande", "prioridade": "critica"})
    assert r.status_code == 201 and r.json["numero"].startswith("OS-")


def test_preventivas_geradas_sem_duplicar(app):
    from sysrid import servicos
    with app.app_context():
        execute("UPDATE planos SET proxima_data='2000-01-01'")
        n1 = len(servicos.gerar_preventivas())
        n2 = len(servicos.gerar_preventivas())
        assert n1 == scalar("SELECT COUNT(*) FROM planos") and n2 == 0
