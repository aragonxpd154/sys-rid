"""SYS-RID 2.0 — Gestão de manutenção, ativos e estoque da Transmissão."""
import os
import secrets
from datetime import timedelta

from flask import Flask, render_template
from werkzeug.middleware.proxy_fix import ProxyFix

__version__ = "2.0.0"


def _bool(v, default=False):
    if v is None:
        return default
    return str(v).strip().lower() in ("1", "true", "sim", "yes", "on")


def _carregar_env(caminho):
    """Carrega um arquivo KEY=VALUE simples (sem sobrescrever o ambiente)."""
    if not caminho or not os.path.isfile(caminho):
        return
    with open(caminho, encoding="utf-8") as fh:
        for linha in fh:
            linha = linha.strip()
            if not linha or linha.startswith("#") or "=" not in linha:
                continue
            k, v = linha.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def _secret_key(data_dir):
    chave = os.environ.get("SYSRID_SECRET_KEY")
    if chave:
        return chave
    caminho = os.path.join(data_dir, ".secret_key")
    if os.path.isfile(caminho):
        with open(caminho, encoding="utf-8") as fh:
            return fh.read().strip()
    os.makedirs(data_dir, exist_ok=True)
    chave = secrets.token_hex(32)
    with open(caminho, "w", encoding="utf-8") as fh:
        fh.write(chave)
    os.chmod(caminho, 0o600)
    return chave


def create_app(config=None):
    _carregar_env(os.environ.get("SYSRID_ENV_FILE", os.path.join(os.getcwd(), ".env")))

    app = Flask(__name__)
    data_dir = os.path.abspath(os.environ.get("SYSRID_DATA_DIR", os.path.join(os.getcwd(), "data")))
    app.config.update(
        DATA_DIR=data_dir,
        DATABASE=os.path.join(data_dir, "sysrid.db"),
        UPLOAD_DIR=os.path.join(data_dir, "uploads"),
        BACKUP_DIR=os.environ.get("SYSRID_BACKUP_DIR", os.path.join(data_dir, "backups")),
        BACKUP_RETENCAO_DIAS=int(os.environ.get("SYSRID_BACKUP_RETENCAO_DIAS", "30")),
        MAX_CONTENT_LENGTH=int(os.environ.get("SYSRID_MAX_UPLOAD_MB", "50")) * 1024 * 1024,
        SESSION_COOKIE_NAME="sysrid_session",
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=_bool(os.environ.get("SYSRID_COOKIE_SECURE"), False),
        PERMANENT_SESSION_LIFETIME=timedelta(hours=int(os.environ.get("SYSRID_SESSAO_HORAS", "12"))),
        ORG_NOME=os.environ.get("SYSRID_ORG_NOME", "Rede Gazeta"),
        ORG_SETOR=os.environ.get("SYSRID_ORG_SETOR", "Distribuição e Entrega de Sinais"),
        TILE_URL=os.environ.get("SYSRID_TILE_URL", "https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"),
        MAPA_CENTRO=os.environ.get("SYSRID_MAPA_CENTRO", "-20.32,-40.55"),
        TELEGRAM_TOKEN=os.environ.get("SYSRID_TELEGRAM_TOKEN", ""),
        TELEGRAM_CHAT_ID=os.environ.get("SYSRID_TELEGRAM_CHAT_ID", ""),
        URL_PUBLICA=os.environ.get("SYSRID_URL_PUBLICA", ""),
    )
    if config:
        app.config.update(config)
        if "DATA_DIR" in config and "DATABASE" not in config:
            app.config["DATABASE"] = os.path.join(config["DATA_DIR"], "sysrid.db")
            app.config["UPLOAD_DIR"] = os.path.join(config["DATA_DIR"], "uploads")
            app.config["BACKUP_DIR"] = os.path.join(config["DATA_DIR"], "backups")
    app.config.setdefault("SECRET_KEY", None)
    if not app.config["SECRET_KEY"]:
        app.config["SECRET_KEY"] = _secret_key(app.config["DATA_DIR"])

    for d in (app.config["DATA_DIR"], app.config["UPLOAD_DIR"], app.config["BACKUP_DIR"]):
        os.makedirs(d, exist_ok=True)

    # Atrás do nginx
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)

    from . import auth, db, util, dominio
    db.init_app(app)
    auth.init_app(app)

    with app.app_context():
        db.init_db()

    from .views import (abrigos, admin, api, documentos, equipamentos, estoque,
                        main, ordens, planos, relatorios)
    app.register_blueprint(auth.bp)
    app.register_blueprint(main.bp)
    app.register_blueprint(abrigos.bp)
    app.register_blueprint(equipamentos.bp)
    app.register_blueprint(ordens.bp)
    app.register_blueprint(planos.bp)
    app.register_blueprint(estoque.bp)
    app.register_blueprint(documentos.bp)
    app.register_blueprint(relatorios.bp)
    app.register_blueprint(admin.bp)
    app.register_blueprint(api.bp)

    from . import cli
    cli.init_app(app)

    app.jinja_env.filters.update(
        data=util.fmt_data,
        datahora=lambda v: util.fmt_data(v, True),
        moeda=util.fmt_moeda,
        num=util.fmt_num,
        bytes=util.fmt_bytes,
        relativo=util.tempo_relativo,
    )
    app.jinja_env.globals.update(D=dominio, VERSAO=__version__)
    app.jinja_env.trim_blocks = True
    app.jinja_env.lstrip_blocks = True

    @app.context_processor
    def _ctx():
        from flask import g
        ctx = {"cfg": app.config}
        if g.get("user"):
            ctx["nav_os_abertas"] = db.scalar(
                "SELECT COUNT(*) FROM ordens WHERE status IN ('aberta','andamento','aguardando')")
            ctx["nav_os_criticas"] = db.scalar(
                "SELECT COUNT(*) FROM ordens WHERE status IN ('aberta','andamento','aguardando') AND prioridade='critica'")
            ctx["nav_estoque_baixo"] = db.scalar(
                "SELECT COUNT(*) FROM estoque_itens WHERE minimo>0 AND quantidade<minimo")
        return ctx

    @app.after_request
    def _headers(resp):
        resp.headers.setdefault("X-Content-Type-Options", "nosniff")
        resp.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        resp.headers.setdefault("Referrer-Policy", "same-origin")
        return resp

    def _erro(codigo, titulo, msg):
        def handler(e):
            desc = getattr(e, "description", None)
            return render_template("erro.html", codigo=codigo, titulo=titulo,
                                   mensagem=desc if codigo == 400 and desc else msg), codigo
        return handler

    app.register_error_handler(400, _erro(400, "Requisição inválida", "Verifique os dados enviados."))
    app.register_error_handler(403, _erro(403, "Acesso negado", "Seu perfil não tem permissão para esta ação."))
    app.register_error_handler(404, _erro(404, "Não encontrado", "O registro ou a página não existe."))
    app.register_error_handler(413, _erro(413, "Arquivo muito grande", "O arquivo ultrapassa o limite configurado."))
    app.register_error_handler(500, _erro(500, "Erro interno", "Algo deu errado. O erro foi registrado no log."))

    return app
