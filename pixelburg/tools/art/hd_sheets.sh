#!/bin/sh
# Upscales the Gemini day sheets x4 with Real-ESRGAN (anime model) and keeps them at 2x (2048 px) in art_src/hd/.
# Needs realesrgan-ncnn-vulkan in /opt/realesrgan (github.com/xinntao/Real-ESRGAN releases) and a Vulkan driver
# (here the software one: VK_ICD_FILENAMES=/opt/lavapipe/lvp_icd.json). Already done sheets are skipped.
export VK_ICD_FILENAMES=${VK_ICD_FILENAMES:-/opt/lavapipe/lvp_icd.json}
mkdir -p art_src/hd
for f in "$@"; do
  n=$(basename "$f" .jpg)
  [ -f "art_src/hd/$n.png" ] && continue
  /opt/realesrgan/realesrgan-ncnn-vulkan -i "$f" -o "/tmp/hd_$n.png" -n realesrgan-x4plus-anime -s 4 >/dev/null 2>&1 &&
  python3 -c "from PIL import Image; im=Image.open('/tmp/hd_$n.png'); im.resize((im.width//2, im.height//2), Image.LANCZOS).save('art_src/hd/$n.png')" &&
  rm -f "/tmp/hd_$n.png" && echo "done $n"
done
