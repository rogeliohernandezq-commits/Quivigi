#!/bin/bash
# ============================================================
# QuiVigi - Instalador de dependencias del sistema (B3.2)
# Deja la Raspberry Pi lista para correr QuiVigi.
# Uso: sudo bash quivigi-deps.sh
# ============================================================
set -e

if [ "$EUID" -ne 0 ]; then
  echo "ERROR: ejecute con sudo (sudo bash quivigi-deps.sh)"
  exit 1
fi

echo "============================================================"
echo "  QuiVigi - Instalador de dependencias"
echo "============================================================"

# ---- 1) Paquetes del sistema (apt) ----
echo ""
echo ">>> [1/4] Actualizando indice de paquetes..."
apt-get update -y

echo ">>> Instalando paquetes del sistema..."
apt-get install -y \
  python3 python3-pip \
  ffmpeg \
  nodejs npm \
  alsa-utils \
  curl \
  git

# ---- 2) Librerias Python (pip) ----
echo ""
echo ">>> [2/4] Instalando librerias Python..."
# --break-system-packages es necesario en Raspberry Pi OS reciente
pip3 install --break-system-packages onvif-zeep requests

# ---- 3) Arreglo de los WSDL de onvif-zeep ----
# Bug conocido: onvif-zeep no copia los WSDL a la ruta que espera.
# Sin esto, falla con "No such file: .../wsdl/devicemgmt.wsdl"
echo ""
echo ">>> [3/4] Verificando archivos WSDL de ONVIF..."
PYVER=$(python3 -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")')
WSDL_DEST="/usr/local/lib/python${PYVER}/dist-packages/wsdl"

if [ -f "${WSDL_DEST}/devicemgmt.wsdl" ]; then
  echo "    WSDL ya presentes en ${WSDL_DEST}"
else
  echo "    WSDL faltantes, buscando copia en el sistema..."
  WSDL_SRC=$(find / -path "*/site-packages/wsdl/devicemgmt.wsdl" 2>/dev/null | head -1)
  if [ -z "$WSDL_SRC" ]; then
    WSDL_SRC=$(find / -name "devicemgmt.wsdl" 2>/dev/null | head -1)
  fi
  if [ -n "$WSDL_SRC" ]; then
    WSDL_SRC_DIR=$(dirname "$WSDL_SRC")
    mkdir -p "$(dirname "$WSDL_DEST")"
    cp -r "$WSDL_SRC_DIR" "$WSDL_DEST"
    echo "    WSDL copiados de ${WSDL_SRC_DIR} -> ${WSDL_DEST}"
  else
    echo "    AVISO: no se encontraron los WSDL. Si ONVIF falla, revisar manualmente."
  fi
fi

# ---- 4) Verificacion final ----
echo ""
echo ">>> [4/4] Verificando instalacion..."
echo -n "    python3: "; python3 --version
echo -n "    ffmpeg:  "; ffmpeg -version 2>/dev/null | head -1
echo -n "    node:    "; node --version
echo -n "    aplay:   "; aplay --version 2>/dev/null | head -1
echo -n "    curl:    "; curl --version | head -1
echo -n "    onvif:   "; python3 -c "import onvif; print('onvif-zeep OK')" 2>&1
echo -n "    requests:"; python3 -c "import requests; print(' requests OK')" 2>&1

echo ""
echo "============================================================"
echo "  LISTO. Dependencias del sistema instaladas."
echo "  Siguiente: copiar los archivos del proyecto, correr"
echo "  quivigi-setup.py y luego quivigi-servicios.py."
echo "============================================================"
