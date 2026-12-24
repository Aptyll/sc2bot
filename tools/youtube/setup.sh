#!/usr/bin/env bash
# What film.py needs on a fresh Ubuntu 24.04: libraries, a font, ffmpeg and StarCraft II 4.10 for Linux (4 GB).
set -euo pipefail
export SC2PATH="${SC2PATH:-$HOME/StarCraftII}"
sudo apt-get update -qq
sudo apt-get install -y -qq libegl1 libgles2 libgl1 libgl1-mesa-dri fonts-inter ffmpeg unzip >/dev/null
# The game looks for these libraries by their plain names.
for lib in libEGL.so libGL.so libGLESv2.so; do
  sudo ln -sf "$(ls /usr/lib/x86_64-linux-gnu/$lib.? | head -1)" "/usr/lib/x86_64-linux-gnu/$lib"
done
if [ ! -d "$SC2PATH/Versions" ]; then
  # The password is Blizzard's: using it accepts the AI and Machine Learning License, https://blzdistsc2-a.akamaihd.net/AI_AND_MACHINE_LEARNING_LICENSE.html
  curl -sSfo /tmp/sc2.zip https://blzdistsc2-a.akamaihd.net/Linux/SC2.4.10.zip
  unzip -q -P iagreetotheeula /tmp/sc2.zip -d "$(dirname "$SC2PATH")"
  rm /tmp/sc2.zip
fi
mkdir -p "$SC2PATH/Maps"
[ -e "$SC2PATH/maps" ] || ln -s Maps "$SC2PATH/maps"  # replays ask for the folder in lower case
pip install -q -r requirements.txt pillow numpy requests
