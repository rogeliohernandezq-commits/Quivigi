#!/usr/bin/env python3
# ============================================================
# QuiVigi - Monitor de sistema (energia / red / camara)
# Lee todos los datos del cliente desde config.json (sin hardcode).
# ============================================================
import time, subprocess, os, json
import requests

BASE        = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(BASE, "config.json")
with open(CONFIG_PATH) as f:
    CFG = json.load(f)

CLIENTE     = CFG.get("cliente", "QuiVigi")
CAM_IP      = CFG["camara"]["ip"]
MARCA       = CFG["camara"].get("marca", "").capitalize()
GRUPO       = CFG["alerta"]["grupo_whatsapp"]

INTERNET_IP = "8.8.8.8"
BOT_URL     = "http://localhost:3000/enviar-alerta"
STATUS_URL  = "http://localhost:3000/status"
HEARTBEAT_FILE = "/tmp/monitor_heartbeat"
INTERVALO   = 60
FALLOS_ALERTA = 2

def ping(ip):
    return subprocess.run(["ping","-c","1","-W","2",ip],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0

def bot_listo():
    try: return requests.get(STATUS_URL, timeout=5).json().get("ready", False)
    except: return False

def enviar(msg):
    try: requests.post(BOT_URL, json={"destino": GRUPO, "mensaje": msg}, timeout=30)
    except Exception as e: print("err enviar", e)

def latido():
    try:
        with open(HEARTBEAT_FILE,"w") as f: f.write(str(int(time.time())))
    except: pass

def uptime_seg():
    try:
        with open("/proc/uptime") as f: return float(f.read().split()[0])
    except: return 9999

def main():
    print(f">>> Monitor de sistema iniciado [{CLIENTE}]")
    if uptime_seg() < 300:          # el equipo acaba de reiniciarse (corte de luz)
        for _ in range(30):
            if bot_listo(): break
            time.sleep(2)
        enviar(f"⚡ Energia restaurada - equipo {CLIENTE} reiniciado y operativo")
    estados = {CAM_IP: True, INTERNET_IP: True}
    fallos  = {CAM_IP: 0, INTERNET_IP: 0}
    nombres = {CAM_IP: f"Camara {MARCA}".strip(), INTERNET_IP: "Internet"}
    while True:
        latido()
        for ip in (CAM_IP, INTERNET_IP):
            if ping(ip):
                if not estados[ip]:
                    estados[ip] = True
                    enviar(f"✅ {nombres[ip]} reconectada ({ip})")
                fallos[ip] = 0
            else:
                fallos[ip] += 1
                if fallos[ip] == FALLOS_ALERTA and estados[ip]:
                    estados[ip] = False
                    enviar(f"⚠️ {nombres[ip]} SIN CONEXION ({ip})")
        time.sleep(INTERVALO)

if __name__ == "__main__":
    main()
