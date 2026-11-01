#!/usr/bin/env bash
# Atualiza o SYS-RID em produção para a versão mais recente do GitHub.
#   cd /opt/sys-rid && sudo ./update.sh
set -euo pipefail
APP_DIR=/opt/sys-rid
[[ $EUID -eq 0 ]] || { echo "Execute como root (sudo ./update.sh)"; exit 1; }
cd "$APP_DIR"
echo "==> Backup antes de atualizar"
"$APP_DIR/bin/sysrid" backup
if [[ -d .git ]]; then
  echo "==> Baixando atualização"
  git pull --ff-only
fi
echo "==> Dependências"
"$APP_DIR/venv/bin/pip" install -q -r requirements.txt
echo "==> Banco de dados"
"$APP_DIR/bin/sysrid" init-db
echo "==> Reiniciando serviço"
cp deploy/sysrid.service deploy/sysrid-tarefas.service deploy/sysrid-tarefas.timer /etc/systemd/system/
systemctl daemon-reload
systemctl restart sysrid.service
sleep 2
systemctl is-active --quiet sysrid.service && echo " ✓ SYS-RID atualizado: $(grep -m1 __version__ sysrid/__init__.py | cut -d'"' -f2)" \
  || { echo " ! Serviço não subiu — journalctl -u sysrid -n 50"; exit 1; }
