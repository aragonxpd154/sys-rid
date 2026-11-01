"""Regras de negócio compartilhadas entre telas, API e tarefas agendadas."""
import json
import logging
import threading
import urllib.parse
import urllib.request
from datetime import datetime, timedelta

from flask import current_app

from .db import execute, get_db, now, query, scalar, today
from .dominio import PRIORIDADES, STATUS_OS, TIPOS_OS

log = logging.getLogger("sysrid")


# ------------------------------------------------------------------ OS

def proximo_numero_os():
    ano = datetime.now().year
    prefixo = f"OS-{ano}-"
    ultimo = scalar(
        "SELECT MAX(CAST(substr(numero, ?) AS INTEGER)) FROM ordens WHERE numero LIKE ?",
        (len(prefixo) + 1, prefixo + "%"),
    )
    return f"{prefixo}{(ultimo or 0) + 1:04d}"


def criar_os(dados, user_id=None, notificar=True):
    numero = proximo_numero_os()
    campos = {
        "numero": numero,
        "tipo": dados.get("tipo") or "corretiva",
        "origem": dados.get("origem") or "programada",
        "status": dados.get("status") or "aberta",
        "prioridade": dados.get("prioridade") or "media",
        "titulo": dados["titulo"],
        "descricao": dados.get("descricao"),
        "abrigo_id": dados.get("abrigo_id"),
        "equipamento_id": dados.get("equipamento_id"),
        "plano_id": dados.get("plano_id"),
        "solicitante": dados.get("solicitante"),
        "solicitante_contato": dados.get("solicitante_contato"),
        "executor_id": dados.get("executor_id"),
        "equipe": dados.get("equipe"),
        "previsto_para": dados.get("previsto_para"),
        "checklist": dados.get("checklist"),
        "created_by": user_id,
    }
    if campos["status"] == "concluida":
        campos["concluido_em"] = dados.get("concluido_em") or now()
        campos["iniciado_em"] = dados.get("iniciado_em") or campos["concluido_em"]
        campos["relatorio"] = dados.get("relatorio")
        campos["horas_trabalhadas"] = dados.get("horas_trabalhadas")
    cols = ", ".join(campos)
    marks = ", ".join("?" for _ in campos)
    oid = execute(f"INSERT INTO ordens({cols}) VALUES({marks})", tuple(campos.values()))
    evento(oid, user_id, "status", f"OS aberta como {TIPOS_OS.get(campos['tipo'], campos['tipo'])} "
                                   f"({STATUS_OS.get(campos['status'])})")
    if notificar and campos["prioridade"] in ("alta", "critica"):
        notificar_os(oid, "Nova OS")
    return oid, numero


def evento(ordem_id, user_id, tipo, texto):
    execute("INSERT INTO os_eventos(ordem_id, user_id, tipo, texto) VALUES(?,?,?,?)",
            (ordem_id, user_id, tipo, texto))


def mudar_status(ordem, novo, user_id, relatorio=None, horas=None):
    if novo == ordem["status"] or novo not in STATUS_OS:
        return
    sets = {"status": novo, "updated_at": now()}
    if novo == "andamento" and not ordem["iniciado_em"]:
        sets["iniciado_em"] = now()
    if novo == "concluida":
        sets["concluido_em"] = now()
        if not ordem["iniciado_em"]:
            sets["iniciado_em"] = ordem["created_at"]
        if relatorio:
            sets["relatorio"] = relatorio
        if horas is not None:
            sets["horas_trabalhadas"] = horas
    if novo in ("aberta", "andamento", "aguardando"):
        sets["concluido_em"] = None
    cols = ", ".join(f"{k}=?" for k in sets)
    execute(f"UPDATE ordens SET {cols} WHERE id=?", (*sets.values(), ordem["id"]))
    evento(ordem["id"], user_id, "status",
           f"Status: {STATUS_OS.get(ordem['status'])} → {STATUS_OS.get(novo)}")
    if novo == "concluida" and ordem["prioridade"] in ("alta", "critica"):
        notificar_os(ordem["id"], "OS concluída")


# ------------------------------------------------------------- estoque

class EstoqueInsuficiente(Exception):
    pass


def movimentar_estoque(item_id, tipo, quantidade, motivo=None, ordem_id=None, user_id=None):
    conn = get_db()
    item = conn.execute("SELECT * FROM estoque_itens WHERE id=?", (item_id,)).fetchone()
    if item is None:
        raise ValueError("Item não encontrado")
    if quantidade is None or quantidade < 0 or (quantidade == 0 and tipo != "ajuste"):
        raise ValueError("Quantidade inválida")
    if tipo == "entrada":
        saldo = item["quantidade"] + quantidade
    elif tipo == "saida":
        if quantidade > item["quantidade"]:
            raise EstoqueInsuficiente(
                f"Saldo insuficiente de {item['nome']}: disponível {item['quantidade']:g} {item['unidade']}.")
        saldo = item["quantidade"] - quantidade
    else:  # ajuste = define o saldo
        saldo = quantidade
        quantidade = saldo - item["quantidade"]
    conn.execute("UPDATE estoque_itens SET quantidade=?, updated_at=? WHERE id=?", (saldo, now(), item_id))
    conn.execute(
        "INSERT INTO estoque_mov(item_id, tipo, quantidade, saldo_apos, motivo, ordem_id, user_id) "
        "VALUES(?,?,?,?,?,?,?)", (item_id, tipo, quantidade, saldo, motivo, ordem_id, user_id))
    conn.commit()
    return saldo


# ---------------------------------------------------------- preventivas

def gerar_preventivas(referencia=None, user_id=None):
    """Cria OS para os planos cuja próxima data entrou na janela de antecedência.

    Não duplica: se o plano já tem uma OS em aberto, aguarda a conclusão.
    """
    ref = datetime.strptime(referencia, "%Y-%m-%d") if referencia else datetime.now()
    criadas = []
    planos = query("SELECT * FROM planos WHERE ativo=1")
    for p in planos:
        limite = (ref + timedelta(days=p["antecedencia_dias"])).strftime("%Y-%m-%d")
        if p["proxima_data"] > limite:
            continue
        aberta = scalar(
            "SELECT COUNT(*) FROM ordens WHERE plano_id=? AND status IN ('aberta','andamento','aguardando')",
            (p["id"],))
        if aberta:
            continue
        oid, numero = criar_os({
            "tipo": p["tipo"],
            "origem": "programada",
            "prioridade": p["prioridade"],
            "titulo": p["titulo"],
            "descricao": "Gerada automaticamente pelo plano de manutenção.",
            "abrigo_id": p["abrigo_id"],
            "equipamento_id": p["equipamento_id"],
            "plano_id": p["id"],
            "executor_id": p["responsavel_id"],
            "previsto_para": p["proxima_data"],
            "checklist": p["checklist"],
            "solicitante": "Plano de manutenção",
        }, user_id=user_id, notificar=False)
        prox = datetime.strptime(p["proxima_data"], "%Y-%m-%d") + timedelta(days=p["periodicidade_dias"])
        execute("UPDATE planos SET proxima_data=? WHERE id=?", (prox.strftime("%Y-%m-%d"), p["id"]))
        criadas.append(numero)
    return criadas


# ------------------------------------------------------------ telegram

def _enviar_telegram(token, chat_id, texto):
    try:
        data = urllib.parse.urlencode({
            "chat_id": chat_id, "text": texto, "parse_mode": "HTML",
            "disable_web_page_preview": "true",
        }).encode()
        req = urllib.request.Request(f"https://api.telegram.org/bot{token}/sendMessage", data=data)
        with urllib.request.urlopen(req, timeout=8) as r:
            json.load(r)
    except Exception as exc:  # nunca derrubar a requisição por causa do aviso
        log.warning("Falha ao enviar Telegram: %s", exc)


def telegram(texto, sincrono=False):
    token = current_app.config.get("TELEGRAM_TOKEN")
    chat = current_app.config.get("TELEGRAM_CHAT_ID")
    if not token or not chat:
        return False
    if sincrono:
        _enviar_telegram(token, chat, texto)
    else:
        threading.Thread(target=_enviar_telegram, args=(token, chat, texto), daemon=True).start()
    return True


def _esc(s):
    return (s or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def notificar_os(ordem_id, titulo):
    o = query("""SELECT o.*, a.nome AS abrigo FROM ordens o
                 LEFT JOIN abrigos a ON a.id=o.abrigo_id WHERE o.id=?""", (ordem_id,), one=True)
    if not o:
        return
    url = current_app.config.get("URL_PUBLICA")
    link = f"\n{url.rstrip('/')}/os/{o['id']}" if url else ""
    telegram(
        f"🛠 <b>SYS-RID · {titulo}</b>\n"
        f"<b>{o['numero']}</b> · {TIPOS_OS.get(o['tipo'])} · prioridade {PRIORIDADES.get(o['prioridade'])}\n"
        f"{_esc(o['titulo'])}\n📍 {_esc(o['abrigo'] or 'Sem abrigo')}{link}"
    )


def resumo_diario():
    hoje = today()
    atrasadas = query("""SELECT o.numero, o.titulo, a.nome AS abrigo FROM ordens o
                         LEFT JOIN abrigos a ON a.id=o.abrigo_id
                         WHERE o.status IN ('aberta','andamento','aguardando') AND o.previsto_para < ?
                         ORDER BY o.previsto_para LIMIT 10""", (hoje,))
    baixo = query("SELECT nome, quantidade, minimo, unidade FROM estoque_itens "
                  "WHERE minimo > 0 AND quantidade < minimo ORDER BY nome LIMIT 10")
    abertas = scalar("SELECT COUNT(*) FROM ordens WHERE status IN ('aberta','andamento','aguardando')")
    linhas = ["📋 <b>SYS-RID · Resumo do dia</b>", f"OS em aberto: <b>{abertas}</b>"]
    if atrasadas:
        linhas.append(f"\n⏰ <b>Atrasadas ({len(atrasadas)})</b>")
        linhas += [f"• {o['numero']} {_esc(o['titulo'])} — {_esc(o['abrigo'] or '')}" for o in atrasadas]
    if baixo:
        linhas.append(f"\n📦 <b>Estoque abaixo do mínimo ({len(baixo)})</b>")
        linhas += [f"• {_esc(i['nome'])}: {i['quantidade']:g}/{i['minimo']:g} {i['unidade']}" for i in baixo]
    return "\n".join(linhas)
