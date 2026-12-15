#!/usr/bin/env bash
# Rebuild the banner from the green-screen source video: one animated WebP and one still PNG
# per mood or season and GitHub theme (render.py lists them), e.g.
#   assets/teto/banner-teto.webp              + banner-teto-static.png               everyday, dark
#   assets/teto/banner-teto-hungry-light.webp + banner-teto-hungry-light-static.png  hungry, light
# and the 1280x640 social preview cards, assets/teto/social*.png.
# needs: ffmpeg, python3 with numpy pillow opencv-python-headless fonttools brotli
set -euo pipefail
cd "$(dirname "$0")/../.."
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
mkdir -p "$work/frames" "$work/looped" "$work/out"
ffmpeg -v error -i teto/banner/source/teto-idle.mp4 "$work/frames/f%03d.png"
python3 teto/banner/loop.py "$work/frames" "$work/looped" 24
python3 teto/banner/render.py "$work/looped" "$work/out"
cp "$work/out/social/social.png" assets/teto/
for dir in "$work/out"/banner*/; do
  name="$(basename "$dir")"
  q=82
  case "$name" in
    *-light) q=88 ;; # pale gradients show the encoder's frame-to-frame ghosting sooner, so these get more bits
  esac
  ffmpeg -v error -y -framerate 24 -i "$dir/b%03d.png" -c:v libwebp_anim -lossless 0 -q:v "$q" \
    -compression_level 6 -loop 0 -preset picture "assets/teto/$name.webp"
  cp "$dir/b030.png" "assets/teto/$name-static.png"
done
ls -la assets/teto/banner* assets/teto/social*
