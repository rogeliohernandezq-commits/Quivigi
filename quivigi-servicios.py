#!/usr/bin/env python3
# ============================================================
# QuiVigi - Generador de servicios systemd (B3.1)
# Crea e instala los servicios systemd del sistema QuiVigi.
# Uso: sudo python3 quivigi-servicios.py
# ============================================================
import os, sys, subprocess, json

BASE = "/home/quivigi-rpi/multimarcas"
USER = "quivigi-rpi"
SYSTEMD = "/etc/systemd/system"
CONFIG_PATH = os.path.join(BASE, "config.json")

# Lee la marca del config para nombrar el listener y las descripciones
def leer_cliente():
    try:
        cfg = json.load(open(CONFIG_PATH))
        return cfg.get("cliente", "QuiVigi"), cfg.get("camara", {}).get("marca", "")
    except Exception:
        return "QuiVigi", ""

CLIENTE, MARCA = leer_cliente()

# Plantilla de un servicio 'simple' con auto-restart
def svc_simple(desc, script, after_bot=True, workdir=BASE):
    after = "network-online.target"
    if after_bot:
        after += " alarma-bot.service"
    return f"""[Unit]
Description={desc}
After={after}
Wants=network-online.target

[Service]
Type=simple
User={USER}
WorkingDirectory={workdir}
ExecStart=/usr/bin/python3 {script}
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
"""

# El bot corre con node y desde su propia carpeta
def svc_bot():
    return f"""[Unit]
Description=Bot WhatsApp QuiVigi ({CLIENTE}) (Baileys)
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User={USER}
WorkingDirectory={BASE}/whatsapp_bot
ExecStart=/usr/bin/node bot_baileys.js
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
"""

# El health corre como oneshot bajo root (necesita systemctl restart)
def svc_health():
    return f"""[Unit]
Description=Health check QuiVigi ({CLIENTE}) (watchdog)
After=network-online.target

[Service]
Type=oneshot
User=root
WorkingDirectory={BASE}
ExecStart=/usr/bin/python3 health_check.py
"""

def timer_health():
    return """[Unit]
Description=Ejecuta el health check cada 5 minutos

[Timer]
OnBootSec=2min
OnUnitActiveSec=5min

[Install]
WantedBy=timers.target
"""

# Definicion de los servicios a crear: nombre -> (contenido, es_timer)
def construir_servicios():
    servicios = {
        "alarma-bot.service": (svc_bot(), False),
        "alarma-listener.service": (
            svc_simple(f"Listener ONVIF QuiVigi ({CLIENTE})", "alarma_onvif_v2.py"), False),
        "alarma-monitor.service": (
            svc_simple(f"Monitor de sistema QuiVigi ({CLIENTE}) (energia/red/camara)", "monitor_sistema.py"), False),
        "alarma-health.service": (svc_health(), False),
        "alarma-health.timer": (timer_health(), True),
    }
    return servicios

def escribir(nombre, contenido):
    ruta = os.path.join(SYSTEMD, nombre)
    with open(ruta, "w") as f:
        f.write(contenido)
    print(f"  [creado] {ruta}")

def main():
    if os.geteuid() != 0:
        print("ERROR: ejecute con sudo (sudo python3 quivigi-servicios.py)")
        sys.exit(1)

    print("=" * 60)
    print(f"  QuiVigi - Generador de servicios systemd")
    print(f"  Cliente: {CLIENTE}  |  Marca: {MARCA or '(no detectada)'}")
    print("=" * 60)

    servicios = construir_servicios()

    # Respaldar servicios existentes antes de sobrescribir
    for nombre in servicios:
        ruta = os.path.join(SYSTEMD, nombre)
        if os.path.exists(ruta):
            subprocess.run(["cp", ruta, ruta + ".bak-servicios"])

    # Escribir todos
    for nombre, (contenido, _) in servicios.items():
        escribir(nombre, contenido)

    print()
    print("  Recargando systemd...")
    subprocess.run(["systemctl", "daemon-reload"])

    # Habilitar y arrancar. El timer se habilita/arranca; el health.service NO se arranca solo (lo dispara el timer)
    print("  Habilitando y arrancando servicios...")
    for nombre, (_, es_timer) in servicios.items():
        if nombre == "alarma-health.service":
            continue  # lo dispara el timer, no se arranca directo
        subprocess.run(["systemctl", "enable", nombre], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        subprocess.run(["systemctl", "restart", nombre])
        print(f"  [activo] {nombre}")

    print()
    print("  Estado final:")
    subprocess.run(["systemctl", "--no-pager", "status",
                    "alarma-bot", "alarma-listener", "alarma-monitor", "alarma-health.timer",
                    "--lines=0"])
    print()
    print("  LISTO. Servicios instalados y corriendo.")
    print("  Nota: el stream (alarma-stream/http/tunnel) se configura aparte,")
    print("        porque depende del dominio Cloudflare de cada cliente.")

if __name__ == "__main__":
    main()
