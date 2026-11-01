"""Painel principal e busca global."""
from datetime import datetime, timedelta

from flask import Blueprint, jsonify, render_template, request

from ..auth import login_required
from ..db import query, scalar, today
from ..dominio import PESO_PRIORIDADE, TIPOS_OS

bp = Blueprint("main", __name__)

ABERTOS = "('aberta','andamento','aguardando')"


def meses_atras(n):
    d = datetime.now().replace(day=1)
    meses = []
    for _ in range(n):
        meses.append(d.strftime("%Y-%m"))
        d = (d - timedelta(days=1)).replace(day=1)
    return list(reversed(meses))


def dados_mapa():
    abrigos = query(f"""
        SELECT a.id, a.nome, a.tipo, a.cidade, a.latitude, a.longitude, a.situacao, a.prioridade,
               (SELECT COUNT(*) FROM ordens o WHERE o.abrigo_id=a.id AND o.status IN {ABERTOS}) AS abertas,
               (SELECT GROUP_CONCAT(o.prioridade) FROM ordens o
                 WHERE o.abrigo_id=a.id AND o.status IN {ABERTOS}) AS prioridades,
               (SELECT COUNT(*) FROM equipamentos e WHERE e.abrigo_id=a.id) AS equipamentos
        FROM abrigos a WHERE a.latitude IS NOT NULL AND a.longitude IS NOT NULL
        ORDER BY a.prioridade, a.nome""")
    out = []
    for a in abrigos:
        pior = 0
        for p in (a["prioridades"] or "").split(","):
            pior = max(pior, PESO_PRIORIDADE.get(p, 0))
        if a["situacao"] == "desativado":
            estado = "off"
        elif pior >= 4:
            estado = "critico"
        elif pior == 3:
            estado = "alerta"
        elif a["abertas"]:
            estado = "atencao"
        else:
            estado = "ok"
        out.append({
            "id": a["id"], "nome": a["nome"], "tipo": a["tipo"], "cidade": a["cidade"],
            "lat": a["latitude"], "lng": a["longitude"], "abertas": a["abertas"],
            "equipamentos": a["equipamentos"], "estado": estado, "situacao": a["situacao"],
        })
    return out


@bp.route("/")
@login_required
def dashboard():
    hoje = today()
    em7 = (datetime.now() + timedelta(days=7)).strftime("%Y-%m-%d")
    d30 = (datetime.now() - timedelta(days=30)).strftime("%Y-%m-%d")
    k = {
        "abertas": scalar(f"SELECT COUNT(*) FROM ordens WHERE status IN {ABERTOS}"),
        "criticas": scalar(f"SELECT COUNT(*) FROM ordens WHERE status IN {ABERTOS} AND prioridade IN ('alta','critica')"),
        "atrasadas": scalar(f"SELECT COUNT(*) FROM ordens WHERE status IN {ABERTOS} AND previsto_para < ?", (hoje,)),
        "concluidas30": scalar("SELECT COUNT(*) FROM ordens WHERE status='concluida' AND concluido_em >= ?", (d30,)),
        "preventivas7": scalar(f"""SELECT COUNT(*) FROM ordens WHERE status IN {ABERTOS}
                                   AND tipo='preventiva' AND previsto_para <= ?""", (em7,)),
        "equipamentos": scalar("SELECT COUNT(*) FROM equipamentos WHERE status!='desativado'"),
        "equip_falha": scalar("SELECT COUNT(*) FROM equipamentos WHERE status IN ('falha','manutencao')"),
        "estoque_baixo": scalar("SELECT COUNT(*) FROM estoque_itens WHERE minimo>0 AND quantidade<minimo"),
        "abrigos": scalar("SELECT COUNT(*) FROM abrigos WHERE situacao!='desativado'"),
    }

    meses = meses_atras(6)
    linhas = query("""SELECT substr(created_at,1,7) AS mes, tipo, COUNT(*) AS n FROM ordens
                      WHERE substr(created_at,1,7) >= ? GROUP BY mes, tipo""", (meses[0],))
    serie = {t: [0] * len(meses) for t in TIPOS_OS}
    for r in linhas:
        if r["mes"] in meses and r["tipo"] in serie:
            serie[r["tipo"]][meses.index(r["mes"])] = r["n"]
    nomes_mes = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]
    grafico_mes = {
        "labels": [f"{nomes_mes[int(m[5:]) - 1]}/{m[2:4]}" for m in meses],
        "series": [{"key": t, "label": TIPOS_OS[t], "data": serie[t]} for t in TIPOS_OS],
    }

    por_abrigo = query(f"""SELECT a.nome, COUNT(o.id) AS n FROM ordens o JOIN abrigos a ON a.id=o.abrigo_id
                           WHERE o.status IN {ABERTOS} GROUP BY a.id ORDER BY n DESC, a.prioridade LIMIT 8""")

    atrasadas = query(f"""SELECT o.*, a.nome AS abrigo FROM ordens o LEFT JOIN abrigos a ON a.id=o.abrigo_id
                          WHERE o.status IN {ABERTOS} AND o.previsto_para < ?
                          ORDER BY o.previsto_para LIMIT 6""", (hoje,))
    proximas = query(f"""SELECT o.*, a.nome AS abrigo, u.nome AS executor FROM ordens o
                         LEFT JOIN abrigos a ON a.id=o.abrigo_id LEFT JOIN users u ON u.id=o.executor_id
                         WHERE o.status IN {ABERTOS} AND (o.previsto_para IS NULL OR o.previsto_para >= ?)
                         ORDER BY CASE o.prioridade WHEN 'critica' THEN 0 WHEN 'alta' THEN 1 ELSE 2 END,
                                  o.previsto_para IS NULL, o.previsto_para LIMIT 7""", (hoje,))
    estoque = query("""SELECT * FROM estoque_itens WHERE minimo>0 AND quantidade<minimo
                       ORDER BY (quantidade/minimo) LIMIT 5""")
    atividade = query("""SELECT e.*, o.numero, o.titulo, u.nome AS usuario FROM os_eventos e
                         JOIN ordens o ON o.id=e.ordem_id LEFT JOIN users u ON u.id=e.user_id
                         ORDER BY e.created_at DESC, e.id DESC LIMIT 8""")
    return render_template("dashboard.html", k=k, grafico_mes=grafico_mes,
                           por_abrigo=[dict(r) for r in por_abrigo], mapa=dados_mapa(),
                           atrasadas=atrasadas, proximas=proximas, estoque=estoque,
                           atividade=atividade, hoje=hoje)


@bp.route("/busca")
@login_required
def busca():
    q = request.args.get("q", "").strip()
    res = {"os": [], "equipamentos": [], "abrigos": [], "estoque": [], "documentos": []}
    if len(q) >= 2:
        like = f"%{q}%"
        res["os"] = query("""SELECT o.id, o.numero, o.titulo, o.status, a.nome AS abrigo FROM ordens o
                             LEFT JOIN abrigos a ON a.id=o.abrigo_id
                             WHERE o.numero LIKE ? OR o.titulo LIKE ? OR o.descricao LIKE ?
                             ORDER BY o.id DESC LIMIT 15""", (like, like, like))
        res["equipamentos"] = query("""SELECT e.id, e.nome, e.modelo, e.numero_serie, e.patrimonio, a.nome AS abrigo
                             FROM equipamentos e LEFT JOIN abrigos a ON a.id=e.abrigo_id
                             WHERE e.nome LIKE ? OR e.modelo LIKE ? OR e.fabricante LIKE ? OR e.numero_serie LIKE ?
                                OR e.patrimonio LIKE ? OR e.ip LIKE ? LIMIT 15""", (like,) * 6)
        res["abrigos"] = query("SELECT id, nome, cidade, tipo FROM abrigos WHERE nome LIKE ? OR cidade LIKE ? OR codigo LIKE ? LIMIT 10",
                               (like, like, like))
        res["estoque"] = query("SELECT id, nome, codigo, quantidade, unidade FROM estoque_itens WHERE nome LIKE ? OR codigo LIKE ? LIMIT 10",
                               (like, like))
        res["documentos"] = query("SELECT id, titulo, categoria, nome_original FROM documentos WHERE titulo LIKE ? OR nome_original LIKE ? OR descricao LIKE ? LIMIT 10",
                                  (like, like, like))
    total = sum(len(v) for v in res.values())
    return render_template("busca.html", q=q, res=res, total=total)


@bp.route("/api/interno/mapa")
@login_required
def mapa_json():
    return jsonify(dados_mapa())


@bp.route("/saude")
def saude():
    """Endpoint simples para monitoramento (Painel Tx / Zabbix)."""
    try:
        scalar("SELECT 1")
        return jsonify(status="ok")
    except Exception as exc:  # pragma: no cover
        return jsonify(status="erro", detalhe=str(exc)), 500
