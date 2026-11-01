"""Manuais, procedimentos, laudos e anexos."""
import mimetypes
import os
import uuid

from flask import (Blueprint, abort, current_app, flash, g, redirect, render_template,
                   request, send_from_directory, url_for)
from werkzeug.utils import secure_filename

from ..auth import audit, login_required, pode, requer
from ..db import execute, query, scalar
from ..dominio import CATEGORIAS_DOC
from ..util import Paginacao, f, f_int, pagina_atual

bp = Blueprint("documentos", __name__, url_prefix="/documentos")

EXTENSOES_BLOQUEADAS = {".php", ".phtml", ".exe", ".bat", ".cmd", ".sh", ".js", ".html", ".htm", ".svgz"}


def salvar_upload(arq, titulo, categoria="outro", descricao=None, abrigo_id=None, equipamento_id=None, ordem_id=None):
    nome_original = arq.filename
    ext = os.path.splitext(secure_filename(nome_original) or "")[1].lower()
    if ext in EXTENSOES_BLOQUEADAS:
        raise ValueError(f"Tipo de arquivo não permitido: {ext}")
    nome = f"{uuid.uuid4().hex}{ext}"
    sub = nome[:2]
    destino = os.path.join(current_app.config["UPLOAD_DIR"], sub)
    os.makedirs(destino, exist_ok=True)
    caminho = os.path.join(destino, nome)
    arq.save(caminho)
    tamanho = os.path.getsize(caminho)
    mime = arq.mimetype or mimetypes.guess_type(nome_original)[0]
    return execute(
        """INSERT INTO documentos(titulo, categoria, arquivo, nome_original, mime, tamanho, descricao,
                                  abrigo_id, equipamento_id, ordem_id, uploaded_by)
           VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
        (titulo, categoria if categoria in CATEGORIAS_DOC else "outro", f"{sub}/{nome}", nome_original, mime,
         tamanho, descricao, abrigo_id, equipamento_id, ordem_id, g.user["id"] if g.get("user") else None))


@bp.route("/")
@login_required
def lista():
    fl = {k: request.args.get(k, "").strip() for k in ("q", "categoria", "abrigo", "equipamento")}
    where, args = [], []
    if fl["q"]:
        where.append("(d.titulo LIKE ? OR d.nome_original LIKE ? OR d.descricao LIKE ? OR e.modelo LIKE ?)")
        args += [f"%{fl['q']}%"] * 4
    if fl["categoria"]:
        where.append("d.categoria=?")
        args.append(fl["categoria"])
    if fl["abrigo"]:
        where.append("d.abrigo_id=?")
        args.append(fl["abrigo"])
    if fl["equipamento"]:
        where.append("d.equipamento_id=?")
        args.append(fl["equipamento"])
    w = (" WHERE " + " AND ".join(where)) if where else ""
    base = f"""FROM documentos d LEFT JOIN abrigos a ON a.id=d.abrigo_id
               LEFT JOIN equipamentos e ON e.id=d.equipamento_id
               LEFT JOIN ordens o ON o.id=d.ordem_id
               LEFT JOIN users u ON u.id=d.uploaded_by{w}"""
    total = scalar("SELECT COUNT(*) " + base, args)
    pag = Paginacao(total, pagina_atual(), 30)
    docs = query("SELECT d.*, a.nome AS abrigo, e.nome AS equipamento, o.numero AS os_numero, u.nome AS autor "
                 + base + " ORDER BY d.id DESC LIMIT ? OFFSET ?", (*args, pag.por_pagina, pag.offset))
    abrigos = query("SELECT id, nome FROM abrigos ORDER BY prioridade, nome")
    equipamentos = query("SELECT id, nome FROM equipamentos ORDER BY nome")
    return render_template("documentos/lista.html", docs=docs, pag=pag, fl=fl, abrigos=abrigos,
                           equipamentos=equipamentos)


@bp.route("/enviar", methods=["POST"])
@requer("docs.enviar")
def enviar():
    arqs = [a for a in request.files.getlist("arquivo") if a and a.filename]
    if not arqs:
        flash("Selecione ao menos um arquivo.", "erro")
        return redirect(request.referrer or url_for("documentos.lista"))
    enviados = 0
    for arq in arqs:
        titulo = f("titulo") if len(arqs) == 1 and f("titulo") else os.path.splitext(arq.filename)[0]
        try:
            did = salvar_upload(arq, titulo, f("categoria") or "manual", f("descricao"),
                                f_int("abrigo_id"), f_int("equipamento_id"))
            audit("upload", "documentos", did, arq.filename)
            enviados += 1
        except ValueError as exc:
            flash(str(exc), "erro")
    if enviados:
        flash(f"{enviados} documento(s) enviado(s).", "ok")
    return redirect(request.referrer or url_for("documentos.lista"))


@bp.route("/<int:did>/baixar")
@login_required
def baixar(did):
    d = query("SELECT * FROM documentos WHERE id=?", (did,), one=True)
    if d is None:
        abort(404)
    pasta, nome = os.path.split(d["arquivo"])
    inline = request.args.get("ver") == "1" and (d["mime"] or "").startswith(("image/", "application/pdf"))
    return send_from_directory(os.path.join(current_app.config["UPLOAD_DIR"], pasta), nome,
                               as_attachment=not inline, download_name=d["nome_original"], mimetype=d["mime"])


@bp.route("/<int:did>/excluir", methods=["POST"])
@login_required
def excluir(did):
    d = query("SELECT * FROM documentos WHERE id=?", (did,), one=True)
    if d is None:
        abort(404)
    if not (pode("excluir") or (pode("docs.enviar") and d["uploaded_by"] == g.user["id"])):
        abort(403)
    execute("DELETE FROM documentos WHERE id=?", (did,))
    try:
        os.remove(os.path.join(current_app.config["UPLOAD_DIR"], d["arquivo"]))
    except OSError:
        pass
    audit("excluir", "documentos", did, d["nome_original"])
    flash("Documento excluído.", "ok")
    return redirect(request.referrer or url_for("documentos.lista"))
