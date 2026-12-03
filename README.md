# QuiVigi — Kit de instalación

Sistema de videovigilancia multimarca (Hikvision, Dahua, TP-Link VIGI vía ONVIF) con alertas por WhatsApp. Desarrollado por **Quidata SpA**.

## Instalar en un cliente nuevo

**1. Grabar la microSD** con Raspberry Pi Imager:
- Raspberry Pi OS **Lite (64-bit)**
- Usuario: `quivigi-rpi` · SSH habilitado · Zona horaria `America/Santiago`
- Sin WiFi (solo cable)

**2. En la Pi:**
```bash
sudo apt update && sudo apt install -y git
git clone https://github.com/rogeliohernandezq-commits/Quivigi.git
cd Quivigi
sudo bash install.sh
```

El instalador:
1. Instala las dependencias del sistema
2. Copia los archivos a `/home/quivigi-rpi/multimarcas`
3. Instala el bot de WhatsApp
4. Pregunta los datos del cliente y la cámara, y prueba las conexiones (`config.json`)
5. Muestra el QR para vincular el número de WhatsApp del cliente
6. Crea y arranca los servicios (`alarma-bot`, `alarma-listener`, `alarma-monitor`, `alarma-health.timer`)

**Antes de empezar, tener a mano:** IP y claves de la cámara, el teléfono del cliente ya agregado al grupo de WhatsApp y el nombre exacto del grupo.

## Contenido

| Archivo | Función |
|---|---|
| `install.sh` | Instalador maestro |
| `quivigi-deps.sh` | Dependencias del sistema |
| `quivigi-setup.py` | Asistente que genera `config.json` |
| `quivigi-servicios.py` | Crea los servicios systemd |
| `alarma_onvif_v2.py` | Motor de detección ONVIF universal |
| `monitor_sistema.py` | Vigila energía, internet y cámara |
| `health_check.py` | Watchdog: reinicia lo que se cuelga |
| `serve_stream.py` | Servidor HTTP del stream en vivo |
| `whatsapp_bot/` | Bot de WhatsApp (Baileys) |
| `audios/` | Mensajes de disuasión A1/A2/A3 |
| `config.example.json` | Ejemplo de configuración (sin datos reales) |

## Seguridad

Este repositorio es **público**. Nunca subir:
- `config.json` (claves de cámaras)
- `whatsapp_bot/baileys_auth/` (quien tenga esa carpeta controla el número de WhatsApp)

El `.gitignore` ya los excluye.
