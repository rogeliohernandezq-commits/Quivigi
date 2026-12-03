from onvif import ONVIFCamera
import time, subprocess, threading, os, requests, json, sys
from lxml import etree

# ===== CARGA DE CONFIG =====
CONFIG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json")
with open(CONFIG_PATH) as f:
    CFG = json.load(f)

CAM  = CFG["camara"]
DET  = CFG["deteccion"]
ALE  = CFG["alerta"]
PAR  = CFG["parametros"]

CAM_IP      = CAM["ip"]
ONVIF_PORT  = CAM["onvif_port"]
ONVIF_USER  = CAM["onvif_user"]
ONVIF_PASS  = CAM["onvif_pass"]
ADJUST_TIME = CAM.get("adjust_time", False)
RTSP = CAM["rtsp_url"].format(
    rtsp_user=CAM["rtsp_user"], rtsp_pass=CAM["rtsp_pass"], ip=CAM["ip"]
)

COOLDOWN   = PAR["cooldown"]
CLIP_SEG   = PAR["clip_segundos"]
SIN_AUDIO  = PAR.get("descartar_audio", True)
CLIP_DIR   = "/tmp"
HEARTBEAT_FILE = "/tmp/alarma_onvif_heartbeat"
BOT_URL  = "http://localhost:3000/enviar-alerta"
GRUPO    = ALE["grupo_whatsapp"]
ESTADO_FILE = "/home/quivigi-rpi/multimarcas/whatsapp_bot/estado_alarma.txt"

def latido():
    try:
        with open(HEARTBEAT_FILE, "w") as f: f.write(str(int(time.time())))
    except Exception: pass

def estado_alarma():
    try:
        with open(ESTADO_FILE) as f: return (f.read().strip().upper() or "ARMADA")
    except Exception: return "ARMADA"

def construir_mensaje():
    return (
        "\U0001F6A8 *NOTIFICACI\u00d3N DE ALERTA* \U0001F6A8\n\n"
        f"\U0001F6AA *Zona:* {ALE['zona']}\n\n"
        f"\U0001F4CD *Geolocalizaci\u00f3n:* {ALE['geo']}\n\n"
        f"\U0001F4DE *N\u00famero:* {ALE['numero']}\n\n"
        f"\U0001F3E0 *Ubicaci\u00f3n:* {ALE['ubicacion']}\n"
        f"\U0001F550 {time.strftime('%d/%m/%Y %H:%M:%S')}\n"
        f"\U0001F4F9 *Detecci\u00f3n:* {DET['descripcion']}\n\U0001F3A5 *C\u00e1mara en vivo:* {ALE['stream_url']}/?t={int(time.time())}"
    )

def grabar_y_procesar():
    ts = time.strftime("%Y%m%d_%H%M%S")
    clip = f"{CLIP_DIR}/{CAM['marca']}_{ts}.mp4"
    print(f"   grabando clip -> {clip}")
    cmd = ["ffmpeg","-rtsp_transport","tcp","-i",RTSP,"-t",str(CLIP_SEG),
           "-c:v","libx264","-preset","veryfast","-pix_fmt","yuv420p"]
    if SIN_AUDIO:
        cmd += ["-an"]
    cmd += ["-movflags","+faststart","-y",clip]
    try:
        subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=40)
    except Exception as e:
        print("   error grabando:", e); return
    size = os.path.getsize(clip) if os.path.exists(clip) else 0
    print(f"   clip listo: {clip} ({size//1024} KB)")
    if estado_alarma() == "DESARMADA":
        print("   alarma DESARMADA -> no se envia"); return
    try:
        r = requests.post(BOT_URL, json={"destino": GRUPO, "mensaje": construir_mensaje(), "videoPath": clip}, timeout=90)
        print("   enviado al bot:", r.status_code, r.text[:100])
    except Exception as e:
        print("   error enviando al bot:", str(e)[:80])

def conectar():
    cam = ONVIFCamera(CAM_IP, ONVIF_PORT, ONVIF_USER, ONVIF_PASS, adjust_time=ADJUST_TIME)
    print(">>> Conectado:", cam.devicemgmt.GetDeviceInformation().Model)
    pullpoint = cam.create_pullpoint_service()
    return cam, pullpoint

def main():
    print(f">>> Listener ONVIF v2 [{CFG['cliente']}] iniciado")
    ultima = 0
    cam, pullpoint = None, None
    while True:
        try:
            if pullpoint is None:
                cam, pullpoint = conectar()
            latido()
            resp = pullpoint.PullMessages({'Timeout': 'PT5S', 'MessageLimit': 20})
            for msg in (getattr(resp, 'NotificationMessage', []) or []):
                det = etree.tostring(msg.Message._value_1).decode()
                if DET["match_regla"] in det and DET["match_estado"] in det:
                    ahora = time.time()
                    if ahora - ultima >= COOLDOWN:
                        ultima = ahora
                        print(f"\U0001F6A8 EVENTO [{DET['tipo_evento']}] - {time.strftime('%Y-%m-%d %H:%M:%S')}")
                        threading.Thread(target=grabar_y_procesar, daemon=True).start()
        except KeyboardInterrupt:
            break
        except Exception as e:
            print("Conexion perdida, reconectando en 5s:", str(e)[:50])
            pullpoint = None
            time.sleep(5)

if __name__ == "__main__":
    main()
