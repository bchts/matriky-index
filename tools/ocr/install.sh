#!/usr/bin/env bash
# Instalace čtení knih doladěnými modely na macOS a Linuxu: prostředí Pythonu s krakenem a TužkouOCR, startovní
# model a kontrola. Spouštět z kořene klonu matriky-index:  bash tools/ocr/install.sh
# Pracovní kořen je ~/matriky-ocr (jinak proměnná OCR_PRACE); prostředí je v <kořen>/venv.
set -euo pipefail

KOREN="${OCR_PRACE:-$HOME/matriky-ocr}"
# torch a torchvision musí být ze stejného indexu a k sobě (jinak „operator torchvision::nms does not exist“)
TORCH_VERZE="2.14.*"
TORCHVISION_VERZE="0.29.*"
MODEL_URL="https://zenodo.org/records/21788405/files/small.safetensors?download=1"
SKRIPTY="$(cd "$(dirname "$0")" && pwd)"

PY=""
for p in python3.12 python3; do
  if command -v "$p" >/dev/null && "$p" -c 'import sys; sys.exit(0 if sys.version_info[:2] == (3, 12) else 1)'; then
    PY="$p"; break
  fi
done
if [ -z "$PY" ]; then
  echo "Chybí Python 3.12."
  echo "  macOS: instalátor z https://www.python.org/downloads/ nebo: brew install python@3.12"
  echo "  Linux (Debian, Ubuntu): sudo apt install python3.12 python3.12-venv"
  exit 1
fi

mkdir -p "$KOREN/modely"
if [ ! -x "$KOREN/venv/bin/python" ]; then
  "$PY" -m venv "$KOREN/venv"
fi
VPY="$KOREN/venv/bin/python"
"$VPY" -m pip install --upgrade pip
if [ "$(uname -s)" = "Linux" ]; then
  # Výchozí torch pro Linux je verze pro grafické karty NVIDIA (několik GB); stačí verze pro procesor.
  "$VPY" -m pip install "torch==$TORCH_VERZE" "torchvision==$TORCHVISION_VERZE" \
    --index-url https://download.pytorch.org/whl/cpu
fi
"$VPY" -m pip install -r "$SKRIPTY/requirements.txt"

if [ ! -s "$KOREN/modely/start.safetensors" ]; then
  curl -L --fail -o "$KOREN/modely/start.safetensors" "$MODEL_URL"
fi

if ! command -v cc >/dev/null && ! command -v gcc >/dev/null && ! command -v clang >/dev/null; then
  echo "Chybí překladač C++ (potřeba jen pro trénink, čtení půjde i bez něj)."
  echo "  macOS: xcode-select --install"
  echo "  Linux (Debian, Ubuntu): sudo apt install build-essential"
fi

OCR_PRACE="$KOREN" "$VPY" "$SKRIPTY/ocr.py" over
echo
echo "Hotovo. Příkazy spouštějte takto:  $VPY tools/ocr/ocr.py --help"
