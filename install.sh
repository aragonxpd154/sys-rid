#!/usr/bin/env bash
# =====================================================================
#  SYS-RID 2.0 — instalador para servidor Linux (Debian 11/12, Ubuntu 22.04+)
#
#  Uso:
#    sudo git clone https://github.com/aragonxpd154/sys-rid.git /opt/sys-rid
#    cd /opt/sys-rid && sudo ./install.sh
#
#  Opções:
#    --https-porta N   porta HTTPS do nginx (padrão 8443)
#    --http-porta N    porta HTTP que redireciona p/ HTTPS (padrão 8081)
#    --bind IP:PORTA   onde o gunicorn escuta (padrão 127.0.0.1:8091)
#    --sem-nginx       não configura nginx/HTTPS (acesso direto ao gunicorn)
#    --sem-abrigos     não cadastra a lista inicial de abrigos da Rede Gazeta
# =====================================================================
set -euo pipefail

APP_DIR=/opt/sys-rid
ETC_DIR=/etc/sys-rid
DATA_DIR=/var/lib/sys-rid
SVC_USER=sysrid
HTTPS_PORT=8443
HTTP_PORT=8081
BIND=127.0.0.1:8091
USE_NGINX=1
SEED_ABRIGOS=1

while [[ $# -gt 0 ]]; do
  case "$1" in
    --https-porta) HTTPS_PORT="$2"; shift 2 ;;
    --http-porta)  HTTP_PORT="$2"; shift 2 ;;
    --bind)        BIND="$2"; shift 2 ;;
    --sem-nginx)   USE_NGINX=0; shift ;;
    --sem-abrigos) SEED_ABRIGOS=0; shift ;;
    -h|--help)     sed -n '2,17p' "$0"; exit 0 ;;
    *) echo "Opção desconhecida: $1"; exit 1 ;;
  esac
done

azul()  { printf "\033[1;34m==>\033[0m %s\n" "$*"; }
ok()    { printf "\033[1;32m ✓\033[0m %s\n" "$*"; }
aviso() { printf "\033[1;33m !\033[0m %s\n" "$*"; }

[[ $EUID -eq 0 ]] || { echo "Execute como root (sudo ./install.sh)"; exit 1; }
SRC_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

azul "Instalando dependências do sistema"
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
PKGS="python3 python3-venv python3-pip sqlite3 openssl rsync"
[[ $USE_NGINX -eq 1 ]] && PKGS="$PKGS nginx"
apt-get install -y -qq $PKGS >/dev/null
ok "Pacotes: $PKGS"

azul "Usuário de serviço '$SVC_USER'"
if ! id "$SVC_USER" &>/dev/null; then
  useradd --system --home "$DATA_DIR" --shell /usr/sbin/nologin "$SVC_USER"
  ok "Criado"
else
  ok "Já existe"
fi

azul "Copiando aplicação para $APP_DIR"
if [[ "$SRC_DIR" != "$APP_DIR" ]]; then
  mkdir -p "$APP_DIR"
  rsync -a --delete --exclude venv --exclude data --exclude '.pytest_cache' "$SRC_DIR"/ "$APP_DIR"/
fi
chown -R root:root "$APP_DIR"
chmod +x "$APP_DIR/bin/sysrid" "$APP_DIR/update.sh" 2>/dev/null || true
ok "Código em $APP_DIR"

azul "Ambiente Python (venv)"
python3 -m venv "$APP_DIR/venv"
"$APP_DIR/venv/bin/pip" install -q --upgrade pip
"$APP_DIR/venv/bin/pip" install -q -r "$APP_DIR/requirements.txt"
ok "Dependências instaladas"

azul "Configuração em $ETC_DIR"
mkdir -p "$ETC_DIR" "$DATA_DIR"
if [[ ! -f "$ETC_DIR/sysrid.env" ]]; then
  SECRET=$(python3 -c "import secrets; print(secrets.token_hex(32))")
  sed -e "s|^SYSRID_SECRET_KEY=.*|SYSRID_SECRET_KEY=$SECRET|" \
      -e "s|^SYSRID_DATA_DIR=.*|SYSRID_DATA_DIR=$DATA_DIR|" \
      -e "s|^SYSRID_BIND=.*|SYSRID_BIND=$BIND|" \
      "$APP_DIR/.env.example" > "$ETC_DIR/sysrid.env"
  if [[ $USE_NGINX -eq 0 ]]; then
    sed -i "s|^SYSRID_COOKIE_SECURE=.*|SYSRID_COOKIE_SECURE=0|" "$ETC_DIR/sysrid.env"
  fi
  IP=$(hostname -I 2>/dev/null | awk '{print $1}')
  if [[ $USE_NGINX -eq 1 && -n "$IP" ]]; then
    sed -i "s|^SYSRID_URL_PUBLICA=.*|SYSRID_URL_PUBLICA=https://$IP:$HTTPS_PORT|" "$ETC_DIR/sysrid.env"
  fi
  ok "Criado $ETC_DIR/sysrid.env (edite para Telegram, mapa etc.)"
else
  ok "Mantido $ETC_DIR/sysrid.env existente"
fi
chown root:"$SVC_USER" "$ETC_DIR/sysrid.env"; chmod 640 "$ETC_DIR/sysrid.env"
chown -R "$SVC_USER":"$SVC_USER" "$DATA_DIR"; chmod 750 "$DATA_DIR"

SYSRID="$APP_DIR/bin/sysrid"

azul "Banco de dados"
"$SYSRID" init-db
if [[ $SEED_ABRIGOS -eq 1 ]]; then "$SYSRID" seed-abrigos; fi

ADMINS=$(sudo -u "$SVC_USER" sqlite3 "$DATA_DIR/sysrid.db" "SELECT COUNT(*) FROM users WHERE role='admin' AND ativo=1;")
if [[ "$ADMINS" == "0" ]]; then
  azul "Criando o primeiro administrador"
  read -rp "  Usuário [admin]: " ADM_USER; ADM_USER=${ADM_USER:-admin}
  read -rp "  Nome completo [Administrador]: " ADM_NOME; ADM_NOME=${ADM_NOME:-Administrador}
  "$SYSRID" criar-admin --usuario "$ADM_USER" --nome "$ADM_NOME"
fi

if [[ $USE_NGINX -eq 1 ]]; then
  azul "Certificado HTTPS autoassinado"
  mkdir -p "$ETC_DIR/tls"
  if [[ ! -f "$ETC_DIR/tls/sysrid.crt" ]]; then
    SAN="DNS:$(hostname),DNS:localhost,IP:127.0.0.1"
    for ip in $(hostname -I 2>/dev/null); do SAN="$SAN,IP:$ip"; done
    openssl req -x509 -nodes -newkey rsa:2048 -days 3650 \
      -keyout "$ETC_DIR/tls/sysrid.key" -out "$ETC_DIR/tls/sysrid.crt" \
      -subj "/O=Rede Gazeta/OU=Transmissao/CN=$(hostname)" -addext "subjectAltName=$SAN" 2>/dev/null
    chmod 600 "$ETC_DIR/tls/sysrid.key"
    ok "Certificado válido por 10 anos ($SAN)"
  else
    ok "Certificado existente mantido"
  fi

  azul "nginx (HTTPS na porta $HTTPS_PORT)"
  sed -e "s|__HTTPS_PORT__|$HTTPS_PORT|g" -e "s|__HTTP_PORT__|$HTTP_PORT|g" -e "s|__BIND__|$BIND|g" \
      "$APP_DIR/deploy/nginx-sysrid.conf" > /etc/nginx/sites-available/sys-rid
  ln -sf /etc/nginx/sites-available/sys-rid /etc/nginx/sites-enabled/sys-rid
  nginx -t -q
  systemctl enable --now nginx >/dev/null 2>&1
  systemctl reload nginx
  ok "nginx configurado"
fi

azul "Serviços systemd"
cp "$APP_DIR/deploy/sysrid.service" /etc/systemd/system/sysrid.service
cp "$APP_DIR/deploy/sysrid-tarefas.service" /etc/systemd/system/sysrid-tarefas.service
cp "$APP_DIR/deploy/sysrid-tarefas.timer" /etc/systemd/system/sysrid-tarefas.timer
systemctl daemon-reload
systemctl enable --now sysrid.service >/dev/null 2>&1
systemctl restart sysrid.service
systemctl enable --now sysrid-tarefas.timer >/dev/null 2>&1
sleep 2
if systemctl is-active --quiet sysrid.service; then ok "sysrid.service ativo"; else aviso "sysrid.service não subiu — veja: journalctl -u sysrid -n 50"; fi
ok "Rotina diária (preventivas + backup + resumo) agendada para 06:40"

if command -v ufw >/dev/null && ufw status | grep -q "Status: active"; then
  [[ $USE_NGINX -eq 1 ]] && ufw allow "$HTTPS_PORT"/tcp >/dev/null && ufw allow "$HTTP_PORT"/tcp >/dev/null && ok "Portas liberadas no ufw"
fi

IP=$(hostname -I 2>/dev/null | awk '{print $1}')
echo
echo "────────────────────────────────────────────────────────────"
if [[ $USE_NGINX -eq 1 ]]; then
  echo "  SYS-RID 2.0 instalado:  https://${IP:-SEU_IP}:$HTTPS_PORT"
  echo "  (certificado autoassinado: aceite o aviso do navegador na 1ª vez)"
else
  echo "  SYS-RID 2.0 instalado:  http://$BIND"
fi
echo "  Configuração:  $ETC_DIR/sysrid.env"
echo "  Dados/backup:  $DATA_DIR"
echo "  Comandos:      $APP_DIR/bin/sysrid --help"
echo "  Logs:          journalctl -u sysrid -f"
echo "────────────────────────────────────────────────────────────"
