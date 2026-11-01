"""Planos de manutenção preventiva/inspeção recorrentes."""
from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for

from .. import servicos
from ..auth import audit, login_required, requer
from ..db import execute, query, today
from ..dominio import PRIORIDADES
from ..util import f, f_int

bp = Blueprint("planos", __name__, url_prefix="/preventivas")


def _opcoes():
    return {
        "abrigos": query("SELECT id, nome FROM abrigos ORDER BY prioridade, nome"),
        "equipamentos": query("""SELECT e.id, e.nome, e.abrigo_id, a.nome AS abrigo FROM equipamentos e
                                 LEFT JOIN abrigos a ON a.id=e.abrigo_id ORDER BY a.prioridade, e.nome"""),
        "usuarios": query("SELECT id, nome FROM users WHERE ativo=1 AND role!='leitura' ORDER BY nome"),
    }


def _ler_form():
    d = {
        "titulo": f("titulo"),
        "tipo": f("tipo") if f("tipo") in ("preventiva", "preditiva", "inspecao") else "preventiva",
        "abrigo_id": f_int("abrigo_id"),
        "equipamento_id": f_int("equipamento_id"),
        "periodicidade_dias": max(1, f_int("periodicidade_dias", 30)),
        "antecedencia_dias": max(0, f_int("antecedencia_dias", 7)),
        "proxima_data": f("proxima_data") or today(),
        "checklist": f("checklist"),
        "responsavel_id": f_int("responsavel_id"),
        "prioridade": f("prioridade") if f("prioridade") in PRIORIDADES else "media",
        "ativo": 1 if f("ativo") else 0,
    }
    return d


@bp.route("/")
@login_required
def lista():
    planos = query("""SELECT p.*, a.nome AS abrigo, e.nome AS equipamento, u.nome AS responsavel,
                        (SELECT o.id FROM ordens o WHERE o.plano_id=p.id AND o.status IN ('aberta','andamento','aguardando')
                          ORDER BY o.id DESC LIMIT 1) AS os_aberta_id,
                        (SELECT o.numero FROM ordens o WHERE o.plano_id=p.id AND o.status IN ('aberta','andamento','aguardando')
                          ORDER BY o.id DESC LIMIT 1) AS os_aberta,
                        (SELECT MAX(o.concluido_em) FROM ordens o WHERE o.plano_id=p.id AND o.status='concluida') AS ultima
                      FROM planos p LEFT JOIN abrigos a ON a.id=p.abrigo_id
                      LEFT JOIN equipamentos e ON e.id=p.equipamento_id
                      LEFT JOIN users u ON u.id=p.responsavel_id
                      ORDER BY p.ativo DESC, p.proxima_data""")
    return render_template("planos/lista.html", planos=planos, hoje=today())


@bp.route("/novo", methods=["GET", "POST"])
@requer("planos.editar")
def novo():
    if request.method == "POST":
        d = _ler_form()
        if not d["titulo"]:
            flash("Informe o título do plano.", "erro")
            return render_template("planos/form.html", p=d, **_opcoes())
        pid = execute(f"INSERT INTO planos({', '.join(d)}) VALUES({','.join('?' * len(d))})", tuple(d.values()))
        audit("criar", "planos", pid, d["titulo"])
        flash("Plano de manutenção criado.", "ok")
        return redirect(url_for("planos.lista"))
    p = {"tipo": "preventiva", "periodicidade_dias": 30, "antecedencia_dias": 7, "proxima_data": today(),
         "prioridade": "media", "ativo": 1, "abrigo_id": request.args.get("abrigo", type=int)}
    return render_template("planos/form.html", p=p, **_opcoes())


@bp.route("/<int:pid>/editar", methods=["GET", "POST"])
@requer("planos.editar")
def editar(pid):
    p = query("SELECT * FROM planos WHERE id=?", (pid,), one=True)
    if p is None:
        abort(404)
    if request.method == "POST":
        d = _ler_form()
        if not d["titulo"]:
            flash("Informe o título do plano.", "erro")
            return render_template("planos/form.html", p={**d, "id": pid}, **_opcoes())
        execute(f"UPDATE planos SET {', '.join(k + '=?' for k in d)} WHERE id=?", (*d.values(), pid))
        audit("editar", "planos", pid, d["titulo"])
        flash("Plano atualizado.", "ok")
        return redirect(url_for("planos.lista"))
    return render_template("planos/form.html", p=p, **_opcoes())


@bp.route("/<int:pid>/excluir", methods=["POST"])
@requer("excluir")
def excluir(pid):
    p = query("SELECT * FROM planos WHERE id=?", (pid,), one=True)
    if p is None:
        abort(404)
    execute("DELETE FROM planos WHERE id=?", (pid,))
    audit("excluir", "planos", pid, p["titulo"])
    flash("Plano excluído. As OS já geradas foram mantidas.", "ok")
    return redirect(url_for("planos.lista"))


@bp.route("/gerar", methods=["POST"])
@requer("planos.editar")
def gerar():
    criadas = servicos.gerar_preventivas(user_id=g.user["id"])
    audit("gerar_preventivas", "planos", None, ", ".join(criadas))
    if criadas:
        flash(f"{len(criadas)} OS gerada(s): {', '.join(criadas)}", "ok")
    else:
        flash("Nenhum plano dentro da janela de antecedência.", "info")
    return redirect(url_for("planos.lista"))
