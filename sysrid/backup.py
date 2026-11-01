"""Backup do banco SQLite (API online do sqlite3, seguro com o sistema rodando)."""
import os
import sqlite3
import time
from datetime import datetime

from flask import current_app


def fazer_backup():
    cfg = current_app.config
    os.makedirs(cfg["BACKUP_DIR"], exist_ok=True)
    nome = f"sysrid-{datetime.now().strftime('%Y%m%d-%H%M%S')}.db"
    destino = os.path.join(cfg["BACKUP_DIR"], nome)
    src = sqlite3.connect(cfg["DATABASE"])
    dst = sqlite3.connect(destino)
    with dst:
        src.backup(dst)
    dst.close()
    src.close()
    os.chmod(destino, 0o600)
    limpar_antigos()
    return destino


def limpar_antigos():
    cfg = current_app.config
    limite = time.time() - cfg["BACKUP_RETENCAO_DIAS"] * 86400
    for b in listar_backups():
        if b["mtime"] < limite:
            try:
                os.remove(os.path.join(cfg["BACKUP_DIR"], b["nome"]))
            except OSError:
                pass


def listar_backups():
    pasta = current_app.config["BACKUP_DIR"]
    if not os.path.isdir(pasta):
        return []
    out = []
    for nome in os.listdir(pasta):
        if nome.startswith("sysrid-") and nome.endswith(".db"):
            st = os.stat(os.path.join(pasta, nome))
            out.append({"nome": nome, "tamanho": st.st_size, "mtime": st.st_mtime,
                        "data": datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M:%S")})
    return sorted(out, key=lambda b: b["mtime"], reverse=True)
