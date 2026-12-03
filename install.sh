#!/usr/bin/env bash
# ============================================================
# QuiVigi - Instalador maestro para Raspberry Pi nueva
#
# Uso (en la Pi recien grabada, usuario quivigi-rpi):
#   git clone https://github.com/rogeliohernandezq-commits/Quivigi.git
#   cd Quivigi
#   sudo bash install.sh
#
# Pasos:
#   1) Dependencias del sistema (quivigi-deps.sh)
#   2) Copia de archivos a /home/quivigi-rpi/multimarcas
#   3) Dependencias del bot (npm install)
#   4) Asistente de configuracion (quivigi-setup.py -> config.json)
#   5) Vinculacion de WhatsApp (QR)
#   6) Servicios systemd (quivigi-servicios.py)
#
# Se puede volver a correr: no pisa config.json ni la sesion de WhatsApp
# sin preguntar.
# ============================================================
set -e

USUARIO="quivigi-rpi"
BASE="/home/${USUARIO}/multimarcas"
KIT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

linea() { echo "============================================================"; }
paso()  { echo; linea; echo "  PASO $1"; linea; }
ok()    { echo "  [OK] $1"; }
error() { echo "  [ERROR] $1"; exit 1; }
pregunta_si() {   # pregunta_si "texto" -> 0 si responde S/Enter
    local r; read -r -p "  $1 (S/n): " r
    [[ -z "$r" || "$r" =~ ^[sSyY] ]]
}

# ---------- Verificaciones previas ----------
[[ $EUID -eq 0 ]] || error "Ejecutar con sudo:  sudo bash install.sh"
id "$USUARIO" >/dev/null 2>&1 || error "No existe el usuario '$USUARIO'. Grabe la microSD con ese usuario."

linea
echo "  QuiVigi - Instalador"
echo "  Equipo:  $(hostname)"
echo "  Destino: $BASE"
linea

# ---------- 1) Dependencias del sistema ----------
paso "1/6 - Dependencias del sistema (puede tardar varios minutos)"
if [[ -f "$KIT/quivigi-deps.sh" ]]; then
    bash "$KIT/quivigi-deps.sh"
    NODE_MAYOR=$(node -p 'process.versions.node.split(".")[0]' 2>/dev/null || echo 0)
    [[ "$NODE_MAYOR" -ge 20 ]] || error "Node $NODE_MAYOR es muy antiguo (Baileys necesita 20+). Use Raspberry Pi OS actual (Trixie)."
    ok "Dependencias instaladas (Node $NODE_MAYOR)"
else
    error "Falta quivigi-deps.sh en el kit"
fi

# ---------- 2) Copia de archivos ----------
paso "2/6 - Copiando archivos a $BASE"
mkdir -p "$BASE/whatsapp_bot" "$BASE/audios" "$BASE/stream"
for f in alarma_onvif_v2.py monitor_sistema.py health_check.py serve_stream.py \
         quivigi-setup.py quivigi-servicios.py config.example.json; do
    cp "$KIT/$f" "$BASE/"
done
cp "$KIT/whatsapp_bot/bot_baileys.js" "$KIT/whatsapp_bot/package.json" "$BASE/whatsapp_bot/"
cp "$KIT"/audios/*.wav "$BASE/audios/" 2>/dev/null || echo "  (aviso: no hay audios .wav en el kit)"
chown -R "$USUARIO:$USUARIO" "$BASE"
ok "Archivos copiados"

# ---------- 3) Dependencias del bot ----------
paso "3/6 - Dependencias del bot de WhatsApp (npm install)"
sudo -u "$USUARIO" bash -c "cd '$BASE/whatsapp_bot' && npm install --omit=dev --no-audit --no-fund"
ok "Bot listo para arrancar"

# ---------- 4) Configuracion del cliente ----------
paso "4/6 - Configuracion del cliente"
if [[ -f "$BASE/config.json" ]] && ! pregunta_si "Ya existe un config.json. Volver a configurarlo?"; then
    ok "Se mantiene el config.json actual"
else
    sudo -u "$USUARIO" python3 "$BASE/quivigi-setup.py"
fi
[[ -f "$BASE/config.json" ]] || error "No se genero config.json. Corra de nuevo: sudo bash install.sh"
GRUPO=$(python3 -c "import json;print(json.load(open('$BASE/config.json'))['alerta']['grupo_whatsapp'])")
ok "Config del cliente OK (grupo: $GRUPO)"

# ---------- 5) Vinculacion de WhatsApp ----------
paso "5/6 - Vinculacion de WhatsApp"
systemctl stop alarma-bot 2>/dev/null || true
VINCULAR=1
if [[ -d "$BASE/whatsapp_bot/baileys_auth" ]]; then
    if pregunta_si "Ya hay una sesion de WhatsApp. Vincular un numero NUEVO?"; then
        mv "$BASE/whatsapp_bot/baileys_auth" "$BASE/whatsapp_bot/baileys_auth_$(date +%Y%m%d_%H%M%S)"
    else
        VINCULAR=0
        ok "Se mantiene la sesion actual"
    fi
fi
if [[ $VINCULAR -eq 1 ]]; then
    echo
    echo "  ANTES DE ESCANEAR, revise:"
    echo "   - El telefono es el del numero de ESTE cliente"
    echo "   - Ese numero ya es miembro del grupo: \"$GRUPO\""
    echo
    echo "  En el telefono: WhatsApp > Dispositivos vinculados > Vincular un dispositivo"
    echo "  Cuando aparezca 'BOT LISTO Y CONECTADO' y el grupo cargado,"
    echo "  presione Ctrl+C para continuar con la instalacion."
    echo
    read -r -p "  Enter para mostrar el QR... " _
    rm -f "$BASE/whatsapp_bot/grupo_cache.json"
    # Ctrl+C detiene solo al bot, no al instalador
    trap 'echo; echo "  (bot detenido, continuando)"' INT
    sudo -u "$USUARIO" bash -c "cd '$BASE/whatsapp_bot' && node bot_baileys.js" || true
    trap - INT
    [[ -d "$BASE/whatsapp_bot/baileys_auth" ]] || error "No se creo la sesion de WhatsApp. Corra de nuevo: sudo bash install.sh"
    ok "WhatsApp vinculado"
fi

# ---------- 6) Servicios ----------
paso "6/6 - Servicios systemd"
python3 "$BASE/quivigi-servicios.py"

echo
linea
echo "  INSTALACION TERMINADA - $(hostname)"
linea
echo "  Pruebas finales:"
echo "   1) Pasar frente a la camara -> debe llegar la alerta a \"$GRUPO\""
echo "   2) Ver estado:  systemctl list-units 'alarma-*' --all"
echo
echo "  Pendiente aparte (opcional, depende del dominio del cliente):"
echo "   - Stream en vivo + tunel Cloudflare"
echo "   - Tailscale para acceso remoto:  curl -fsSL https://tailscale.com/install.sh | sh && sudo tailscale up"
linea
