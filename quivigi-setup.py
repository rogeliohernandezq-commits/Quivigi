#!/usr/bin/env python3
# ============================================================
# QuiVigi Setup - Asistente de configuracion de clientes
# Genera el config.json para una camara nueva y valida conexiones.
# Uso: python3 quivigi-setup.py
# ============================================================
import json, os, sys, subprocess

RUTA_CONFIG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json")

# ---- Plantillas por marca (lo que NO cambia por cliente) ----
PLANTILLAS = {
    "hikvision": {
        "rtsp_url": "rtsp://{rtsp_user}:{rtsp_pass}@{ip}:554/Streaming/Channels/102",
        "adjust_time": False,
        "tipo_evento": "movimiento",
        "match_regla": 'Name="IsMotion"',
        "match_estado": 'Value="true"',
        "descripcion": "Movimiento detectado (Hikvision)",
        "nota": "RTSP usa usuario WEB (admin). ONVIF puede requerir usuario propio.",
        "rtsp_igual_onvif": False,
    },
    "dahua": {
        "rtsp_url": "rtsp://{rtsp_user}:{rtsp_pass}@{ip}:554/cam/realmonitor?channel=1&subtype=1",
        "adjust_time": True,
        "tipo_evento": "tripwire",
        "match_regla": 'Value="Regla',
        "match_estado": 'Name="State" Value="true"',
        "descripcion": "Cruce de linea (Dahua)",
        "nota": "ONVIF y RTSP suelen usar usuarios distintos. Requiere hora sincronizada.",
        "rtsp_igual_onvif": False,
    },
    "tplink": {
        "rtsp_url": "rtsp://{rtsp_user}:{rtsp_pass}@{ip}:554/stream2",
        "adjust_time": False,
        "tipo_evento": "persona",
        "match_regla": 'Name="IsPeople"',
        "match_estado": 'Value="true"',
        "descripcion": "Persona detectada (TP-Link)",
        "nota": "ONVIF y RTSP usan el mismo usuario. Desactivar verificacion de tiempo ONVIF.",
        "rtsp_igual_onvif": True,
    },
}

def preguntar(texto, defecto=None):
    if defecto:
        r = input(f"  {texto} [{defecto}]: ").strip()
        return r if r else defecto
    while True:
        r = input(f"  {texto}: ").strip()
        if r:
            return r
        print("    (este dato es obligatorio)")

def preguntar_si_no(texto, defecto=True):
    d = "S" if defecto else "n"
    r = input(f"  {texto} (S/n) [{d}]: ").strip().lower()
    if not r:
        return defecto
    return r in ("s", "si", "y", "yes")

def preguntar_num(texto, defecto):
    while True:
        r = input(f"  {texto} [{defecto}]: ").strip()
        if not r:
            return int(defecto)
        try:
            return int(r)
        except ValueError:
            print("    (ingrese un numero)")

def linea():
    print("=" * 60)

# ===== TESTS DE CONEXION (B2) =====
def test_onvif(cfg):
    cam = cfg["camara"]
    try:
        from onvif import ONVIFCamera
    except ImportError:
        return (None, "onvif-zeep no instalado (omito test ONVIF)")
    try:
        c = ONVIFCamera(cam["ip"], cam["onvif_port"], cam["onvif_user"],
                        cam["onvif_pass"], adjust_time=cam.get("adjust_time", False))
        modelo = c.devicemgmt.GetDeviceInformation().Model
        return (True, f"ONVIF OK: {modelo}")
    except Exception as e:
        return (False, f"ONVIF fallo: {str(e)[:70]}")

def test_rtsp(cfg):
    cam = cfg["camara"]
    rtsp = cam["rtsp_url"].format(rtsp_user=cam["rtsp_user"],
                                  rtsp_pass=cam["rtsp_pass"], ip=cam["ip"])
    cmd = ["ffmpeg", "-rtsp_transport", "tcp", "-i", rtsp, "-t", "2",
           "-f", "null", "-"]
    try:
        r = subprocess.run(cmd, stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, timeout=25)
        if r.returncode == 0:
            return (True, "RTSP OK (video legible)")
        return (False, f"RTSP fallo (codigo {r.returncode})")
    except subprocess.TimeoutExpired:
        return (False, "RTSP fallo (timeout)")
    except FileNotFoundError:
        return (None, "ffmpeg no instalado (omito test RTSP)")
    except Exception as e:
        return (False, f"RTSP fallo: {str(e)[:60]}")

def test_altavoz(cfg):
    alt = cfg.get("audio", {}).get("altavoz_ip", {})
    if not alt.get("ip"):
        return (None, "sin altavoz IP configurado")
    url = f"http://{alt['ip']}/ISAPI/System/deviceInfo"
    cmd = ["curl", "-s", "--digest", "-u", f"{alt['user']}:{alt['pass']}",
           url, "--max-time", "10"]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=15)
        if "DeviceInfo" in r.stdout or "deviceName" in r.stdout:
            return (True, "Altavoz IP OK")
        return (False, "Altavoz IP fallo (respuesta inesperada)")
    except Exception as e:
        return (False, f"Altavoz IP fallo: {str(e)[:60]}")

def correr_tests(cfg):
    linea()
    print("  PROBANDO CONEXIONES (esto puede tardar unos segundos)")
    linea()
    resultados = []
    for nombre, fn in [("ONVIF", test_onvif), ("RTSP", test_rtsp), ("ALTAVOZ", test_altavoz)]:
        ok, msg = fn(cfg)
        if ok is True:
            print(f"  [OK]    {msg}")
        elif ok is False:
            print(f"  [FALLO] {msg}")
            resultados.append(False)
        else:
            print(f"  [--]    {msg}")
    linea()
    return all(resultados) if resultados else True  # True si nada fallo

def main():
    linea()
    print("  QuiVigi Setup - Configuracion de camara nueva")
    linea()
    print()

    # 1) Marca
    print("Marcas disponibles: hikvision, dahua, tplink")
    while True:
        marca = preguntar("Marca de la camara").lower()
        if marca in PLANTILLAS:
            break
        print(f"    '{marca}' no valida. Opciones: {', '.join(PLANTILLAS.keys())}")
    plant = PLANTILLAS[marca]
    print(f"    -> {plant['nota']}")
    print()

    # 2) Datos de la camara
    print("--- Datos de la camara ---")
    ip = preguntar("IP de la camara")
    onvif_port = preguntar("Puerto ONVIF", "80")
    onvif_user = preguntar("Usuario ONVIF")
    onvif_pass = preguntar("Clave ONVIF")

    usar_mismo = preguntar_si_no("RTSP usa el mismo usuario que ONVIF?", plant["rtsp_igual_onvif"])
    if usar_mismo:
        rtsp_user = onvif_user
        rtsp_pass = onvif_pass
    else:
        rtsp_user = preguntar("Usuario RTSP (web)")
        rtsp_pass = preguntar("Clave RTSP (web)")
    print()

    # 3) Datos del cliente / alerta
    print("--- Datos del cliente ---")
    cliente = preguntar("Nombre del cliente (identificador)")
    zona = preguntar("Zona a vigilar", "Acceso")
    ubicacion = preguntar("Ubicacion (texto en alerta)", cliente)
    numero = preguntar("Numero de contacto", "+56")
    grupo = preguntar("Nombre EXACTO del grupo de WhatsApp")
    stream = preguntar("URL del stream en vivo (https://...)", "https://")
    print()

    # 4) Parametros
    print("--- Parametros (Enter para valores por defecto) ---")
    cooldown = preguntar_num("Cooldown entre alertas (seg)", 30)
    clip = preguntar_num("Duracion del clip (seg)", 10)
    print()

    # 5) Audio de disuasion
    print("--- Audio de disuasion ---")
    print("  Salidas disponibles:")
    print("    1) jack       -> amplificador + bocinas por el jack (economico)")
    print("    2) altavoz_ip -> altavoz IP Hikvision por red (premium)")
    while True:
        op = preguntar("Opcion de salida (1 o 2)", "1")
        if op in ("1", "2"):
            break
        print("    (elija 1 o 2)")

    audios_jack = {"A1": "disuasion1.wav", "A2": "disuasion2.wav", "A3": "disuasion3.wav"}
    altavoz_ip = {"ip": "", "user": "", "pass": "", "audios": {}}

    if op == "1":
        salida = "jack"
        print("    -> Modo JACK: A1/A2/A3 por bocinas. P/PS no aplican.")
    else:
        salida = "altavoz_ip"
        print("    -> Modo ALTAVOZ IP: configure el altavoz.")
        alt_ip   = preguntar("IP del altavoz IP")
        alt_user = preguntar("Usuario del altavoz", "admin")
        alt_pass = preguntar("Clave del altavoz")
        print("  IDs de audio en el altavoz (ver biblioteca del altavoz):")
        id_p  = preguntar_num("  ID para P (disuasion principal)", 1)
        id_ps = preguntar_num("  ID para PS (sirena)", 10000)
        id_a1 = preguntar_num("  ID para A1 (mensaje 1)", 3)
        id_a2 = preguntar_num("  ID para A2 (mensaje 2)", 2)
        id_a3 = preguntar_num("  ID para A3 (mensaje 3)", 4)
        altavoz_ip = {
            "ip": alt_ip, "user": alt_user, "pass": alt_pass,
            "audios": {"P": id_p, "PS": id_ps, "A1": id_a1, "A2": id_a2, "A3": id_a3},
        }
    print()

    # 6) Armar config
    config = {
        "cliente": cliente,
        "camara": {
            "marca": marca,
            "ip": ip,
            "onvif_port": int(onvif_port),
            "onvif_user": onvif_user,
            "onvif_pass": onvif_pass,
            "rtsp_user": rtsp_user,
            "rtsp_pass": rtsp_pass,
            "rtsp_url": plant["rtsp_url"],
            "adjust_time": plant["adjust_time"],
        },
        "deteccion": {
            "tipo_evento": plant["tipo_evento"],
            "match_regla": plant["match_regla"],
            "match_estado": plant["match_estado"],
            "descripcion": plant["descripcion"],
        },
        "alerta": {
            "zona": zona,
            "ubicacion": ubicacion,
            "numero": numero,
            "geo": "https://maps.google.com",
            "grupo_whatsapp": grupo,
            "stream_url": stream,
        },
        "parametros": {
            "cooldown": cooldown,
            "clip_segundos": clip,
            "descartar_audio": True,
        },
        "audio": {
            "salida": salida,
            "audios_jack": audios_jack,
            "altavoz_ip": altavoz_ip,
        },
    }

    # 7) Resumen
    linea()
    print("  RESUMEN")
    linea()
    print(json.dumps(config, indent=2, ensure_ascii=False))
    linea()
    print()

    # 8) Validacion de conexiones (B2)
    if preguntar_si_no("Probar las conexiones antes de guardar?", True):
        todo_ok = correr_tests(config)
        print()
        if not todo_ok:
            print("  Algunas conexiones fallaron. Revise IP/credenciales.")
            if not preguntar_si_no("Guardar de todas formas?", False):
                print("  Cancelado. No se guardo nada.")
                sys.exit(0)
        else:
            print("  Todas las conexiones OK.")
        print()

    # 9) Guardar
    if os.path.exists(RUTA_CONFIG):
        print(f"  OJO: ya existe {RUTA_CONFIG}")
        if not preguntar_si_no("Sobrescribir el config actual?", False):
            print("  Cancelado. No se guardo nada.")
            sys.exit(0)

    if preguntar_si_no("Guardar este config?", True):
        with open(RUTA_CONFIG, "w") as f:
            json.dump(config, f, indent=2, ensure_ascii=False)
        print()
        print(f"  Config guardado en: {RUTA_CONFIG}")
        print()
        print("  Siguientes pasos:")
        print("    1) Probar el motor:  /usr/bin/python3 alarma_onvif_v2.py")
        print("    2) Reiniciar el listener y el bot")
        if salida == "altavoz_ip":
            print("    3) Recuerde subir los audios al altavoz y verificar los IDs")
        print()
    else:
        print("  Cancelado. No se guardo nada.")

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n\n  Cancelado por el usuario. No se guardo nada.")
        sys.exit(1)
