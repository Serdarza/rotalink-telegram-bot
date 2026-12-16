#!/usr/bin/env bash
# Actions makinesine bağımlılıkları, fontları ve tarayıcıyı kurar.
set -e
pip install -r requirements.txt
python -m playwright install --with-deps chromium
sudo apt-get install -y -qq ffmpeg fonts-noto-color-emoji >/dev/null
mkdir -p ~/.fonts
base=https://raw.githubusercontent.com/google/fonts/main/ofl
curl -sL -o ~/.fonts/Montserrat.ttf "$base/montserrat/Montserrat%5Bwght%5D.ttf"
for w in Regular SemiBold Bold; do
  curl -sL -o ~/.fonts/Poppins-$w.ttf "$base/poppins/Poppins-$w.ttf"
done
fc-cache -f >/dev/null
