#!/usr/bin/env bash
# Installation en une commande (macOS / Linux) : ./install.sh
# Crée un environnement Python propre au projet (.venv) et y installe tout ce qu'il faut.
set -e
cd "$(dirname "$0")"

if ! command -v python3 >/dev/null 2>&1; then
  echo "Python 3 est introuvable. Installez-le depuis https://www.python.org/downloads/ puis relancez ./install.sh"
  exit 1
fi

echo "→ Création de l'environnement .venv"
python3 -m venv .venv
source .venv/bin/activate

echo "→ Installation des bibliothèques (1 à 2 minutes)"
python -m pip install --upgrade pip -q
python -m pip install -r requirements.txt -q

echo "→ Installation du navigateur qui fabrique le PDF"
python -m playwright install chromium

if ! command -v java >/dev/null 2>&1; then
  echo
  echo "ℹ Java n'est pas installé : le correcteur (--verifier / --corriger) ne marchera qu'avec --api-publique."
  echo "  Pour l'utiliser en local, installez Java 17 ou plus (par ex. https://adoptium.net)."
fi

echo
echo "✔ Installation terminée. À chaque nouveau terminal :"
echo "    source .venv/bin/activate"
echo "  puis :"
echo "    python3 polarsteps_album.py <dossier_du_voyage> album.pdf"
