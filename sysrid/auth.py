"""Autenticação, sessão, CSRF, permissões e auditoria."""
import functools
import hmac
import secrets
from datetime import datetime, timedelta

from flask import (Blueprint, abort, flash, g, redirect, render_template,
                   request, session, url_for)
from werkzeug.security import check_password_hash, generate_password_hash

from .db import execute, now, query
from .dominio import PERMISSOES

bp = Blueprint("auth", __name__)

MAX_FALHAS = 5
BLOQUEIO_MIN = 10
SENHA_MIN = 8


# ---------------------------------------------------------------- helpers

def hash_senha(senha):
    return generate_password_hash(senha)


def validar_senha(senha):
    if len(senha or "") < SENHA_MIN:
        return f"A senha precisa ter pelo menos {SENHA_MIN} caracteres."
    if senha.isdigit() or senha.isalpha():
        return "Use letras e números na senha."
    return None


def pode(perm, user=None):
    user = user if user is not None else g.get("user")
    if not user:
        return False
    return user["role"] in PERMISSOES.get(perm, set())


def pode_editar_os(ordem, user=None):
    user = user if user is not None else g.get("user")
    if not user:
        return False
    if pode("os.editar_todas", user):
        return True
    return user["role"] == "tecnico" and ordem["executor_id"] == user["id"]


def audit(acao, entidade=None, entidade_id=None, detalhe=None):
    user = g.get("user")
    execute(
        "INSERT INTO auditoria(user_id, acao, entidade, entidade_id, detalhe, ip) "
        "VALUES(?,?,?,?,?,?)",
        (user["id"] if user else None, acao, entidade, entidade_id,
         (detalhe or "")[:1000], request.remote_addr if request else None),
    )


def login_required(view):
    @functools.wraps(view)
    def wrapped(*args, **kwargs):
        if g.get("user") is None:
            return redirect(url_for("auth.login", next=request.full_path))
        return view(*args, **kwargs)
    return wrapped


def requer(perm):
    def deco(view):
        @functools.wraps(view)
        @login_required
        def wrapped(*args, **kwargs):
            if not pode(perm):
                abort(403)
            return view(*args, **kwargs)
        return wrapped
    return deco


def csrf_token():
    if "_csrf" not in session:
        session["_csrf"] = secrets.token_urlsafe(32)
    return session["_csrf"]


def init_app(app):
    @app.before_request
    def carregar_usuario():
        uid = session.get("uid")
        g.user = None
        if uid is not None:
            u = query("SELECT * FROM users WHERE id=? AND ativo=1", (uid,), one=True)
            if u is None:
                session.clear()
            else:
                g.user = u

    @app.before_request
    def checar_csrf():
        if request.method in ("POST", "PUT", "PATCH", "DELETE"):
            if request.path.startswith("/api/"):
                return  # API usa token Bearer
            enviado = request.form.get("_csrf") or request.headers.get("X-CSRF-Token", "")
            esperado = session.get("_csrf", "")
            if not enviado or not esperado or not hmac.compare_digest(enviado, esperado):
                abort(400, description="Sessão expirada. Recarregue a página e tente novamente.")

    app.jinja_env.globals.update(csrf_token=csrf_token, pode=pode, pode_editar_os=pode_editar_os)


# ---------------------------------------------------------------- rotas

@bp.route("/login", methods=["GET", "POST"])
def login():
    if g.get("user"):
        return redirect(url_for("main.dashboard"))
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        senha = request.form.get("password", "")
        user = query("SELECT * FROM users WHERE username=?", (username,), one=True)
        erro = None
        if user and user["bloqueado_ate"] and user["bloqueado_ate"] > now():
            erro = "Usuário bloqueado temporariamente por excesso de tentativas. Tente em alguns minutos."
        elif user is None or not user["ativo"] or not check_password_hash(user["password_hash"], senha):
            erro = "Usuário ou senha inválidos."
            if user:
                falhas = user["falhas_login"] + 1
                bloqueio = None
                if falhas >= MAX_FALHAS:
                    bloqueio = (datetime.now() + timedelta(minutes=BLOQUEIO_MIN)).strftime("%Y-%m-%d %H:%M:%S")
                    falhas = 0
                execute("UPDATE users SET falhas_login=?, bloqueado_ate=? WHERE id=?",
                        (falhas, bloqueio, user["id"]))
        if erro:
            g.user = None
            audit("login_falhou", "users", user["id"] if user else None, username)
            flash(erro, "erro")
        else:
            session.clear()
            session.permanent = True
            session["uid"] = user["id"]
            session["_csrf"] = secrets.token_urlsafe(32)
            execute("UPDATE users SET falhas_login=0, bloqueado_ate=NULL, ultimo_login=? WHERE id=?",
                    (now(), user["id"]))
            g.user = user
            audit("login", "users", user["id"])
            nxt = request.args.get("next", "")
            if not nxt.startswith("/") or nxt.startswith("//"):
                nxt = url_for("main.dashboard")
            return redirect(nxt)
    return render_template("login.html")


@bp.route("/logout", methods=["POST"])
def logout():
    if g.get("user"):
        audit("logout", "users", g.user["id"])
    session.clear()
    flash("Sessão encerrada.", "ok")
    return redirect(url_for("auth.login"))


@bp.route("/perfil", methods=["GET", "POST"])
@login_required
def perfil():
    if request.method == "POST":
        atual = request.form.get("senha_atual", "")
        nova = request.form.get("senha_nova", "")
        conf = request.form.get("senha_conf", "")
        if not check_password_hash(g.user["password_hash"], atual):
            flash("Senha atual incorreta.", "erro")
        elif nova != conf:
            flash("A confirmação não confere.", "erro")
        elif (msg := validar_senha(nova)):
            flash(msg, "erro")
        else:
            execute("UPDATE users SET password_hash=? WHERE id=?", (hash_senha(nova), g.user["id"]))
            audit("senha_alterada", "users", g.user["id"])
            flash("Senha alterada com sucesso.", "ok")
            return redirect(url_for("auth.perfil"))
    return render_template("perfil.html")
