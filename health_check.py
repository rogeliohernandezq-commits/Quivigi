#!/usr/bin/env python3
# ============================================================
# QuiVigi - Health check (watchdog), lo dispara alarma-health.timer
# Lee el grupo y el cliente desde config.json (sin hardcode).
# El stream solo se vigila si alarma-stream esta instalado y habilitado.
# ============================================================
import time, os, subprocess, json
import requests

BASE        = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(BASE, "config.json")
try:
    with open(CONFIG_PATH) as f:
        CFG = json.load(f)
except Exception:
    CFG = {}

CLIENTE = CFG.get("cliente", "QuiVigi")
GRUPO   = CFG.get("alerta", {}).get("grupo_whatsapp", "")

HB_LISTENER = "/tmp/alarma_onvif_heartbeat"
HB_MONITOR  = "/tmp/monitor_heartbeat"
STREAM_M3U8 = os.path.join(BASE, "stream", "stream.m3u8")
MAX_LISTENER = 180      # 3 min sin latir = colgado
MAX_MONITOR  = 300      # 5 min sin latir = colgado
MAX_STREAM   = 180      # 3 min sin actualizar el m3u8 = stream congelado
STATUS_URL = "http://localhost:3000/status"
BOT_URL    = "http://localhost:3000/enviar-alerta"

def edad_hb(path):
    try:
        with open(path) as f:
            return time.time() - int(f.read().strip())
    except Exception:
        return 999999

def edad_archivo(path):
    try:
        return time.time() - os.path.getmtime(path)
    except Exception:
        return 999999

def servicio_habilitado(svc):
    r = subprocess.run(["systemctl", "is-enabled", svc],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return r.returncode == 0

def bot_ok():
    try: return requests.get(STATUS_URL, timeout=5).json().get("ready", False)
    except: return False

def enviar(msg):
    if not GRUPO:
        return
    try: requests.post(BOT_URL, json={"destino": GRUPO, "mensaje": msg}, timeout=20)
    except: pass

def reiniciar(svc):
    subprocess.run(["systemctl","restart",svc])

def main():
    problemas = []
    if not bot_ok():
        reiniciar("alarma-bot"); problemas.append("bot")
    if edad_hb(HB_LISTENER) > MAX_LISTENER:
        reiniciar("alarma-listener"); problemas.append("listener")
    if edad_hb(HB_MONITOR) > MAX_MONITOR:
        reiniciar("alarma-monitor"); problemas.append("monitor")
    # Stream: solo si esta instalado (en clientes sin tunel no aplica)
    if servicio_habilitado("alarma-stream") and edad_archivo(STREAM_M3U8) > MAX_STREAM:
        reiniciar("alarma-stream"); problemas.append("stream")
    if problemas:
        time.sleep(12)   # dar tiempo a que el bot reconecte
        enviar(f"⚠️ Auto-recuperacion {CLIENTE}: reiniciado(s) -> " + ", ".join(problemas))
        print("Reiniciados:", problemas)
    else:
        print("OK - todo sano")

if __name__ == "__main__":
    main()
