"""Administração: usuários, auditoria, tokens de API e sistema."""
import hashlib
import os
import secrets
import platform

from flask import (Blueprint, abort, current_app, flash, g, redirect, render_template,
                   request, send_from_directory, url_for)

from .. import __version__, servicos
from ..auth import audit, hash_senha, requer, validar_senha
from ..db import execute, query, scalar
from ..dominio import ROLES
from ..util import Paginacao, f, pagina_atual
from ..backup import fazer_backup, listar_backups

bp = Blueprint("admin", __name__, url_prefix="/admin")


@bp.route("/usuarios")
@requer("admin")
def usuarios():
    users = query("""SELECT u.*, (SELECT COUNT(*) FROM ordens o WHERE o.executor_id=u.id
                       AND o.status IN ('aberta','andamento','aguardando')) AS os_abertas
                     FROM users u ORDER BY u.ativo DESC, u.nome""")
    return render_template("admin/usuarios.html", users=users)


@bp.route("/usuarios/novo", methods=["GET", "POST"])
@requer("admin")
def usuario_novo():
    if request.method == "POST":
        d = {"username": f("username"), "nome": f("nome"), "email": f("email"),
             "role": f("role") if f("role") in ROLES else "leitura"}
        senha = request.form.get("senha", "")
        erro = None
        if not d["username"] or not d["nome"]:
            erro = "Informe usuário e nome."
        elif scalar("SELECT 1 FROM users WHERE username=?", (d["username"],)):
            erro = "Esse nome de usuário já existe."
        else:
            erro = validar_senha(senha)
        if erro:
            flash(erro, "erro")
            return render_template("admin/usuario_form.html", u=d)
        uid = execute("INSERT INTO users(username, nome, email, role, password_hash) VALUES(?,?,?,?,?)",
                      (d["username"], d["nome"], d["email"], d["role"], hash_senha(senha)))
        audit("criar", "users", uid, f"{d['username']} ({d['role']})")
        flash("Usuário criado.", "ok")
        return redirect(url_for("admin.usuarios"))
    return render_template("admin/usuario_form.html", u={"role": "tecnico"})


@bp.route("/usuarios/<int:uid>", methods=["GET", "POST"])
@requer("admin")
def usuario_editar(uid):
    u = query("SELECT * FROM users WHERE id=?", (uid,), one=True)
    if u is None:
        abort(404)
    if request.method == "POST":
        role = f("role") if f("role") in ROLES else u["role"]
        ativo = 1 if f("ativo") else 0
        if uid == g.user["id"] and (role != "admin" or not ativo):
            flash("Você não pode remover seu próprio acesso de administrador.", "erro")
            return redirect(url_for("admin.usuario_editar", uid=uid))
        execute("UPDATE users SET nome=?, email=?, role=?, ativo=?, falhas_login=0, bloqueado_ate=NULL WHERE id=?",
                (f("nome") or u["nome"], f("email"), role, ativo, uid))
        senha = request.form.get("senha", "")
        if senha:
            erro = validar_senha(senha)
            if erro:
                flash(erro, "erro")
                return redirect(url_for("admin.usuario_editar", uid=uid))
            execute("UPDATE users SET password_hash=? WHERE id=?", (hash_senha(senha), uid))
            audit("senha_redefinida", "users", uid, u["username"])
        audit("editar", "users", uid, f"{u['username']} role={role} ativo={ativo}")
        flash("Usuário atualizado.", "ok")
        return redirect(url_for("admin.usuarios"))
    return render_template("admin/usuario_form.html", u=u)


@bp.route("/auditoria")
@requer("admin")
def auditoria():
    q = request.args.get("q", "").strip()
    where, args = "", ()
    if q:
        where = " WHERE a.acao LIKE ? OR a.entidade LIKE ? OR a.detalhe LIKE ? OR u.nome LIKE ?"
        args = (f"%{q}%",) * 4
    base = f"FROM auditoria a LEFT JOIN users u ON u.id=a.user_id{where}"
    pag = Paginacao(scalar("SELECT COUNT(*) " + base, args), pagina_atual(), 50)
    rows = query("SELECT a.*, u.nome AS usuario " + base + " ORDER BY a.id DESC LIMIT ? OFFSET ?",
                 (*args, pag.por_pagina, pag.offset))
    return render_template("admin/auditoria.html", rows=rows, pag=pag, q=q)


@bp.route("/api", methods=["GET", "POST"])
@requer("admin")
def tokens():
    novo = None
    if request.method == "POST":
        nome = f("nome") or "Integração"
        uid = int(f("user_id") or g.user["id"])
        token = "srid_" + secrets.token_urlsafe(32)
        execute("INSERT INTO api_tokens(user_id, nome, token_hash, prefixo) VALUES(?,?,?,?)",
                (uid, nome, hashlib.sha256(token.encode()).hexdigest(), token[:10]))
        audit("criar", "api_tokens", None, nome)
        novo = token
    rows = query("SELECT t.*, u.nome AS usuario, u.role FROM api_tokens t JOIN users u ON u.id=t.user_id ORDER BY t.id DESC")
    users = query("SELECT id, nome, role FROM users WHERE ativo=1 ORDER BY nome")
    return render_template("admin/api.html", rows=rows, users=users, novo=novo)


@bp.route("/api/<int:tid>/revogar", methods=["POST"])
@requer("admin")
def token_revogar(tid):
    execute("DELETE FROM api_tokens WHERE id=?", (tid,))
    audit("revogar", "api_tokens", tid)
    flash("Token revogado.", "ok")
    return redirect(url_for("admin.tokens"))


@bp.route("/sistema", methods=["GET", "POST"])
@requer("admin")
def sistema():
    if request.method == "POST":
        acao = f("acao")
        if acao == "backup":
            caminho = fazer_backup()
            audit("backup", None, None, os.path.basename(caminho))
            flash(f"Backup criado: {os.path.basename(caminho)}", "ok")
        elif acao == "telegram":
            ok = servicos.telegram("✅ SYS-RID: teste de notificação do Telegram.", sincrono=True)
            flash("Mensagem de teste enviada." if ok else "Telegram não configurado (SYSRID_TELEGRAM_TOKEN / CHAT_ID).",
                  "ok" if ok else "erro")
        return redirect(url_for("admin.sistema"))
    cfg = current_app.config
    uploads = 0
    for raiz, _d, arquivos in os.walk(cfg["UPLOAD_DIR"]):
        uploads += sum(os.path.getsize(os.path.join(raiz, a)) for a in arquivos)
    info = {
        "versao": __version__,
        "python": platform.python_version(),
        "host": platform.node(),
        "db": cfg["DATABASE"],
        "db_tamanho": os.path.getsize(cfg["DATABASE"]) if os.path.exists(cfg["DATABASE"]) else 0,
        "uploads": cfg["UPLOAD_DIR"],
        "uploads_tamanho": uploads,
        "backups_dir": cfg["BACKUP_DIR"],
        "telegram": bool(cfg.get("TELEGRAM_TOKEN") and cfg.get("TELEGRAM_CHAT_ID")),
        "contagens": {
            "Abrigos": scalar("SELECT COUNT(*) FROM abrigos"),
            "Equipamentos": scalar("SELECT COUNT(*) FROM equipamentos"),
            "Ordens de serviço": scalar("SELECT COUNT(*) FROM ordens"),
            "Itens de estoque": scalar("SELECT COUNT(*) FROM estoque_itens"),
            "Documentos": scalar("SELECT COUNT(*) FROM documentos"),
            "Usuários": scalar("SELECT COUNT(*) FROM users"),
        },
    }
    return render_template("admin/sistema.html", info=info, backups=listar_backups())


@bp.route("/sistema/backup/<nome>")
@requer("admin")
def backup_baixar(nome):
    if nome not in {b["nome"] for b in listar_backups()}:
        abort(404)
    audit("backup_download", None, None, nome)
    return send_from_directory(current_app.config["BACKUP_DIR"], nome, as_attachment=True)
