"""Монтаж через ffmpeg: обрезка, формат, скорость, фильтры, текст, музыка, склейка."""
import hashlib
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
from pathlib import Path

from . import config
from .config import UserError

try:
    import imageio_ffmpeg
    FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()
except Exception:  # noqa: BLE001
    FFMPEG = shutil.which("ffmpeg") or "ffmpeg"

VIDEO_EXT = {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v", ".flv", ".3gp"}
IMAGE_EXT = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}
AUDIO_EXT = {".mp3", ".m4a", ".aac", ".wav", ".ogg", ".opus", ".flac"}

ASPECTS = {"9:16": (1080, 1920), "1:1": (1080, 1080), "4:5": (1080, 1350), "16:9": (1920, 1080)}
STORY_MAX_SEC = 60
_NO_WINDOW = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
_probe_cache = {}


def kind_of(path):
    ext = Path(path).suffix.lower()
    if ext in VIDEO_EXT:
        return "video"
    if ext in IMAGE_EXT:
        return "image"
    if ext in AUDIO_EXT:
        return "audio"
    return "other"


def _even(x):
    return max(2, int(round(x)) // 2 * 2)


def probe(path):
    """Длительность, размер, есть ли звук. Через `ffmpeg -i` (ffprobe не нужен)."""
    path = Path(path)
    key = (str(path), path.stat().st_mtime)
    if key in _probe_cache:
        return _probe_cache[key]
    out = subprocess.run([FFMPEG, "-hide_banner", "-i", str(path)], capture_output=True,
                         text=True, encoding="utf-8", errors="replace", creationflags=_NO_WINDOW).stderr
    info = {"kind": kind_of(path), "duration": 0.0, "width": 0, "height": 0,
            "has_audio": " Audio:" in out, "has_video": False, "vcodec": ""}
    m = re.search(r"Duration: (\d+):(\d+):(\d+(?:\.\d+)?)", out)
    if m:
        info["duration"] = int(m[1]) * 3600 + int(m[2]) * 60 + float(m[3])
    for line in out.splitlines():
        if " Video:" in line and "attached pic" not in line:
            vpart = line.split("Video:", 1)[1]
            info["vcodec"] = vpart.split()[0].strip(",") if vpart.split() else ""
            m = re.search(r"[ ,](\d{2,5})x(\d{2,5})", vpart)
            if m:
                info["width"], info["height"] = int(m[1]), int(m[2])
                info["has_video"] = True
                break
    m = re.search(r"rotation of (-?\d+(?:\.\d+)?) degrees", out)
    if m and abs(round(float(m[1]))) % 180 == 90:
        info["width"], info["height"] = info["height"], info["width"]
    if info["kind"] == "image":
        info["duration"] = 0.0
    _probe_cache[key] = info
    return info


def thumbnail(path):
    """Маленькая картинка-превью, кешируется в data/thumbs."""
    path = Path(path)
    kind = kind_of(path)
    if kind not in ("video", "image"):
        return None
    h = hashlib.sha1(f"{path}|{path.stat().st_mtime}".encode()).hexdigest()[:16]
    out = config.THUMBS / f"{h}.jpg"
    if not out.exists():
        args = [FFMPEG, "-y", "-hide_banner", "-loglevel", "error"]
        if kind == "video":
            dur = probe(path)["duration"]
            args += ["-ss", f"{min(1.0, dur / 3):.2f}"]
        args += ["-i", str(path), "-frames:v", "1", "-vf", "scale=320:-2", "-q:v", "4", str(out)]
        subprocess.run(args, capture_output=True, creationflags=_NO_WINDOW)
    return out if out.exists() else None


# ---------- запуск ffmpeg с прогрессом ----------

def _run(args, duration, progress, label):
    cmd = [FFMPEG, "-y", "-hide_banner", "-loglevel", "error", "-progress", "pipe:1", "-nostats", *args]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                            encoding="utf-8", errors="replace", creationflags=_NO_WINDOW)
    err = []
    t = threading.Thread(target=lambda: err.extend(proc.stderr.readlines()), daemon=True)
    t.start()
    for line in proc.stdout:
        if line.startswith(("out_time_us=", "out_time_ms=")) and duration > 0:
            try:
                sec = int(line.split("=", 1)[1]) / 1_000_000
                progress(min(99, sec / duration * 100), label)
            except ValueError:
                pass
    proc.wait()
    t.join(2)
    if proc.returncode != 0:
        msg = "".join(err).strip().splitlines()
        raise UserError("ffmpeg не смог обработать файл: " + (msg[-1] if msg else "неизвестная ошибка"))


def _out_path(src, suffix, ext):
    stem = re.sub(r"[^\w\-]+", "_", Path(src).stem)[:40].strip("_") or "file"
    base = f"{stem}_{suffix}_{time.strftime('%Y%m%d_%H%M%S')}"
    out, n = config.FOLDERS["edits"] / f"{base}.{ext}", 1
    while True:
        try:
            out.open("x").close()  # занять имя сразу, чтобы две задачи не писали в один файл
            return out
        except FileExistsError:
            out, n = config.FOLDERS["edits"] / f"{base}_{n}.{ext}", n + 1


def _fit(inp, w, h, fit, out):
    """Вписать кадр в w×h: crop (обрезать), pad (чёрные поля), blur (размытый фон)."""
    if fit == "crop":
        return (f"[{inp}]scale={w}:{h}:force_original_aspect_ratio=increase,"
                f"crop={w}:{h},setsar=1[{out}]")
    if fit == "pad":
        return (f"[{inp}]scale={w}:{h}:force_original_aspect_ratio=decrease:force_divisible_by=2,"
                f"pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:color=black,setsar=1[{out}]")
    sw, sh = _even(w / 4), _even(h / 4)
    return (f"[{inp}]split[{out}a][{out}b];"
            f"[{out}a]scale={sw}:{sh}:force_original_aspect_ratio=increase,crop={sw}:{sh},"
            f"boxblur=12:2,eq=brightness=-0.08,scale={w}:{h}[{out}bg];"
            f"[{out}b]scale={w}:{h}:force_original_aspect_ratio=decrease:force_divisible_by=2[{out}fg];"
            f"[{out}bg][{out}fg]overlay=(W-w)/2:(H-h)/2,setsar=1[{out}]")


def _atempo(speed):
    parts = []
    while speed > 2.0:
        parts.append("atempo=2.0")
        speed /= 2.0
    while speed < 0.5:
        parts.append("atempo=0.5")
        speed /= 0.5
    if abs(speed - 1.0) > 1e-3:
        parts.append(f"atempo={speed:.4f}")
    return parts


# ---------- текст поверх видео ----------

_FONTS = [
    "C:/Windows/Fonts/arialbd.ttf", "C:/Windows/Fonts/segoeuib.ttf", "C:/Windows/Fonts/arial.ttf",
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf", "/Library/Fonts/Arial Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "/usr/share/fonts/TTF/DejaVuSans-Bold.ttf",
]


def _font(size):
    from PIL import ImageFont
    for f in _FONTS:
        if os.path.exists(f):
            return ImageFont.truetype(f, size)
    return ImageFont.load_default(size)


def _text_png(text, w, h, pos, size, color, bg):
    from PIL import Image, ImageDraw
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    font = _font(max(10, int(size * w / 1080)))
    maxw = w * 0.86
    lines = []
    for para in text.splitlines() or [""]:
        cur = ""
        for word in para.split():
            test = (cur + " " + word).strip()
            if d.textlength(test, font=font) <= maxw or not cur:
                cur = test
            else:
                lines.append(cur)
                cur = word
        lines.append(cur)
    line_h = int(font.size * 1.25)
    block_h = line_h * len(lines)
    y0 = {"top": int(h * 0.12), "center": (h - block_h) // 2}.get(pos, int(h * 0.80) - block_h)
    stroke = max(2, font.size // 14)
    for i, line in enumerate(lines):
        tw = d.textlength(line, font=font)
        x, y = (w - tw) / 2, y0 + i * line_h
        if bg:
            pad = font.size * 0.3
            d.rounded_rectangle([x - pad, y - pad * 0.4, x + tw + pad, y + line_h - pad * 0.2],
                                radius=int(pad), fill=(0, 0, 0, 150))
            d.text((x, y), line, font=font, fill=color)
        else:
            d.text((x, y), line, font=font, fill=color, stroke_width=stroke, stroke_fill=(0, 0, 0, 220))
    fd, name = tempfile.mkstemp(suffix=".png", dir=config.DATA)
    os.close(fd)  # на Windows открытый файл нельзя ни перезаписать, ни удалить
    tmp = Path(name)
    img.save(tmp)
    return tmp


# ---------- основной монтаж ----------

def _num(ops, key, default, lo, hi):
    try:
        v = float(ops.get(key, default))
    except (TypeError, ValueError):
        v = default
    return max(lo, min(hi, v))


def render(progress, src_rel, ops):
    src = config.safe_path(src_rel)
    if not src.exists():
        raise UserError("Файл не найден")
    info = probe(src)
    kind = info["kind"]
    if kind not in ("video", "image"):
        raise UserError("Монтировать можно только видео или картинку")

    fmt = ops.get("format") or ("jpg" if kind == "image" else "mp4")
    if fmt not in ("mp4", "gif", "mp3", "jpg"):
        raise UserError("Неизвестный формат")
    story = bool(ops.get("story_ready"))
    speed = _num(ops, "speed", 1, 0.25, 4)
    if kind == "image" and fmt in ("mp4", "gif"):
        speed = 1

    # длительность
    if kind == "image":
        src_dur = _num(ops, "image_duration", 5, 1, 60)
    else:
        src_dur = info["duration"] or 3600.0  # длительность неизвестна: не обрезаем
    start = _num(ops, "start", 0, 0, max(0.0, src_dur - 0.1)) if kind == "video" else 0.0
    end = ops.get("end")
    end = _num(ops, "end", src_dur, start + 0.1, src_dur) if end not in (None, "") and kind == "video" else src_dur
    seg = max(0.1, end - start)
    out_dur = seg / speed
    if story and fmt == "mp4":
        out_dur = min(out_dur, STORY_MAX_SEC)

    # размер кадра
    w, h = info["width"] or 1080, info["height"] or 1920
    rot = int(ops.get("rotate") or 0) % 360
    if rot in (90, 270):
        w, h = h, w
    aspect = ops.get("aspect") or "original"
    fit = ops.get("fit") or "blur"
    if story:
        W, H = (720, 1280) if fmt == "mp4" else (1080, 1920)
        if aspect == "original":
            aspect = "9:16"
    elif aspect in ASPECTS:
        W, H = ASPECTS[aspect]
    else:
        scale = min(1.0, 1920 / max(w, h))  # не больше 1920 по длинной стороне
        W, H = _even(w * scale), _even(h * scale)
    if fmt == "gif":
        k = min(1.0, 480 / W)
        W, H = _even(W * k), _even(H * k)

    # входы
    args, n_in = [], 0
    if kind == "video":
        if start > 0:
            args += ["-ss", f"{start:.3f}"]
        if end < src_dur:
            args += ["-t", f"{seg:.3f}"]
        args += ["-i", str(src)]
    elif fmt == "jpg":
        args += ["-i", str(src)]
    else:
        args += ["-loop", "1", "-framerate", "30", "-t", f"{seg:.3f}", "-i", str(src)]
    n_in = 1

    graph = []
    tmp_pngs = []
    want_video = fmt != "mp3"

    if want_video:
        chain = []
        if abs(speed - 1) > 1e-3:
            chain.append(f"setpts=PTS/{speed:.4f}")
        chain += {90: ["transpose=1"], 180: ["hflip", "vflip"], 270: ["transpose=2"]}.get(rot, [])
        if ops.get("hflip"):
            chain.append("hflip")
        if ops.get("vflip"):
            chain.append("vflip")
        b = _num(ops, "brightness", 0, -1, 1)
        c = _num(ops, "contrast", 1, 0, 3)
        s = _num(ops, "saturation", 1, 0, 3)
        if (b, c, s) != (0, 1, 1):
            chain.append(f"eq=brightness={b:.3f}:contrast={c:.3f}:saturation={s:.3f}")
        graph.append(f"[0:v]{','.join(chain) or 'null'}[v0]")
        if aspect == "original" and not story:
            graph.append(f"[v0]scale={W}:{H},setsar=1[v1]")
        else:
            graph.append(_fit("v0", W, H, fit, "v1"))
        last = "v1"

        text = (ops.get("text") or "").strip()
        if text:
            tmp_pngs.append(_text_png(text, W, H, ops.get("text_pos", "bottom"),
                                      _num(ops, "text_size", 64, 10, 300), ops.get("text_color") or "#ffffff",
                                      bool(ops.get("text_bg"))))
        mark = (ops.get("watermark") or "").strip()
        if mark:
            tmp_pngs.append(_watermark_png(mark, W, H))
        for png in tmp_pngs:
            args += ["-i", str(png)]
            graph.append(f"[{last}][{n_in}:v]overlay=0:0[ov{n_in}]")
            last = f"ov{n_in}"
            n_in += 1

        tail = []
        fi = _num(ops, "fade_in", 0, 0, 10)
        fo = _num(ops, "fade_out", 0, 0, 10)
        if fmt in ("mp4", "gif"):
            if fi > 0:
                tail.append(f"fade=t=in:st=0:d={fi:.2f}")
            if fo > 0:
                tail.append(f"fade=t=out:st={max(0, out_dur - fo):.2f}:d={fo:.2f}")
        if fmt == "gif":
            tail.append("fps=12,split[g1][g2];[g1]palettegen=stats_mode=diff[pal];[g2][pal]paletteuse")
        elif fmt == "mp4":
            tail.append("fps=30" if story or kind == "image" else "null")
            tail.append("format=yuv420p")
        graph.append(f"[{last}]{','.join(tail) or 'null'}[vout]")

    # звук
    has_audio = False
    if fmt in ("mp4", "mp3"):
        music = ops.get("music") or ""
        mute = bool(ops.get("mute"))
        use_orig = kind == "video" and info["has_audio"] and not mute and (not music or ops.get("keep_original"))
        parts = []
        if use_orig:
            vol = _num(ops, "volume", 1, 0, 4)
            graph.append(f"[0:a]{','.join(_atempo(speed) + [f'volume={vol:.2f}'])}[ao]")
            parts.append("[ao]")
        if music:
            mpath = config.safe_path(music)
            if not mpath.exists():
                raise UserError("Файл музыки не найден")
            args += ["-stream_loop", "-1", "-i", str(mpath)]
            mv = _num(ops, "music_volume", 1, 0, 4)
            graph.append(f"[{n_in}:a]volume={mv:.2f},atrim=0:{out_dur:.3f},asetpts=PTS-STARTPTS[am]")
            n_in += 1
            parts.append("[am]")
        if parts:
            has_audio = True
            mix = parts[0] if len(parts) == 1 else None
            if mix is None:
                graph.append("[ao][am]amix=inputs=2:duration=first:dropout_transition=0:normalize=0[amx]")
                mix = "[amx]"
            fades = []
            fi = _num(ops, "fade_in", 0, 0, 10)
            fo = _num(ops, "fade_out", 0, 0, 10)
            if fi > 0:
                fades.append(f"afade=t=in:st=0:d={fi:.2f}")
            if fo > 0:
                fades.append(f"afade=t=out:st={max(0, out_dur - fo):.2f}:d={fo:.2f}")
            graph.append(f"{mix}{','.join(fades) or 'anull'}[aout]")
        elif fmt == "mp3":
            raise UserError("В этом файле нет звука")

    out = _out_path(src, "story" if story else "edit", fmt)
    args += ["-filter_complex", ";".join(graph)]
    if fmt == "mp4":
        crf = {"high": "18", "medium": "23", "small": "28"}.get(ops.get("quality"), "21")
        args += ["-map", "[vout]", "-c:v", "libx264", "-preset", "veryfast", "-crf", crf,
                 "-pix_fmt", "yuv420p", "-movflags", "+faststart"]
        if story:
            args += ["-profile:v", "main", "-maxrate", "5M", "-bufsize", "10M"]
        if has_audio:
            args += ["-map", "[aout]", "-c:a", "aac", "-b:a", "128k", "-ar", "44100"]
        args += ["-t", f"{out_dur:.3f}"]
    elif fmt == "gif":
        args += ["-map", "[vout]", "-loop", "0", "-t", f"{out_dur:.3f}"]
    elif fmt == "mp3":
        args += ["-map", "[aout]", "-c:a", "libmp3lame", "-q:a", "2", "-t", f"{out_dur:.3f}"]
    else:
        args += ["-map", "[vout]", "-frames:v", "1", "-q:v", "2"]
    args.append(str(out))

    try:
        _run(args, out_dur if fmt != "jpg" else 0, progress, "Монтирую...")
    except Exception:
        out.unlink(missing_ok=True)
        raise
    finally:
        for png in tmp_pngs:
            try:
                png.unlink(missing_ok=True)
            except OSError:
                pass  # временный файл, не страшно
    return {"path": config.rel_path(out), "name": out.name}


def concat(progress, files, aspect="9:16", fit="blur", story_ready=False):
    """Склеить несколько видео/картинок в одно видео."""
    if len(files) < 2:
        raise UserError("Выбери хотя бы 2 файла")
    if story_ready:
        W, H = 720, 1280
    else:
        W, H = ASPECTS.get(aspect, ASPECTS["9:16"])
    args, graph, total = [], [], 0.0
    for i, rel in enumerate(files):
        p = config.safe_path(rel)
        if not p.exists():
            raise UserError(f"Файл не найден: {rel}")
        info = probe(p)
        if info["kind"] == "video":
            dur = info["duration"]
            args += ["-i", str(p)]
        elif info["kind"] == "image":
            dur = 3.0
            args += ["-loop", "1", "-framerate", "30", "-t", "3", "-i", str(p)]
        else:
            raise UserError(f"Не видео и не картинка: {p.name}")
        total += dur
        graph.append(_fit(f"{i}:v", W, H, fit, f"f{i}"))
        graph.append(f"[f{i}]fps=30,format=yuv420p[v{i}]")
        fmt_a = "aformat=sample_fmts=fltp:sample_rates=44100:channel_layouts=stereo"
        if info["kind"] == "video" and info["has_audio"]:
            graph.append(f"[{i}:a]aresample=44100,{fmt_a}[a{i}]")
        else:
            graph.append(f"anullsrc=r=44100:cl=stereo,atrim=duration={dur:.3f},{fmt_a}[a{i}]")
    n = len(files)
    graph.append("".join(f"[v{i}][a{i}]" for i in range(n)) + f"concat=n={n}:v=1:a=1[vout][aout]")
    out_dur = min(total, STORY_MAX_SEC) if story_ready else total
    out = _out_path(files[0], "merge", "mp4")
    args += ["-filter_complex", ";".join(graph), "-map", "[vout]", "-map", "[aout]",
             "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-pix_fmt", "yuv420p",
             "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", "-t", f"{out_dur:.3f}", str(out)]
    try:
        _run(args, out_dur, progress, "Склеиваю...")
    except Exception:
        out.unlink(missing_ok=True)
        raise
    return {"path": config.rel_path(out), "name": out.name}


def _watermark_png(text, w, h):
    """Небольшая полупрозрачная подпись (например @канал) в правом нижнем углу."""
    from PIL import Image, ImageDraw
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    font = _font(max(12, int(w * 0.034)))
    tw = d.textlength(text, font=font)
    x, y = w - tw - w * 0.045, h - font.size * 1.6 - h * 0.035
    d.text((x, y), text, font=font, fill=(255, 255, 255, 200),
           stroke_width=max(1, font.size // 12), stroke_fill=(0, 0, 0, 140))
    fd, name = tempfile.mkstemp(suffix=".png", dir=config.DATA)
    os.close(fd)
    img.save(name)
    return Path(name)


def to_h264(progress, path):
    """Если видео не H.264 (например H.265 из TikTok), перекодировать в обычный MP4.
    Такой файл покажет любой браузер, плеер и Telegram. Возвращает путь к файлу."""
    path = Path(path)
    info = probe(path)
    if info["kind"] != "video" or (info["vcodec"] == "h264" and path.suffix.lower() == ".mp4"):
        return path
    tmp = path.with_name(path.stem + "_conv.mp4")
    try:
        _run(["-i", str(path), "-map", "0:v:0", "-map", "0:a:0?", "-c:v", "libx264", "-preset", "veryfast",
              "-crf", "20", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart",
              str(tmp)], info["duration"], progress, "Делаю обычный MP4…")
    except Exception:
        tmp.unlink(missing_ok=True)
        raise
    final = path.with_suffix(".mp4")
    os.replace(tmp, final)
    if final != path:
        path.unlink(missing_ok=True)
    return final


def extract_audio(progress, src_rel):
    src = config.safe_path(src_rel)
    info = probe(src)
    if not info["has_audio"]:
        raise UserError("В этом файле нет звука")
    out = src.with_suffix(".mp3")
    _run(["-i", str(src), "-vn", "-c:a", "libmp3lame", "-q:a", "2", str(out)],
         info["duration"], progress, "Достаю звук...")
    return {"path": config.rel_path(out), "name": out.name}
