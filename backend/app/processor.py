from __future__ import annotations

import math
import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Callable

import yt_dlp

SIZE_PRESETS = {"short": (1080, 1920), "long": (1920, 1080), "square": (1080, 1080)}
STYLE_ORDER = ["pop", "neon", "karaoke", "boxed", "minimal"]
WORDS_PER_LINE = {"pop": 3, "neon": 3, "karaoke": 4, "boxed": 5, "minimal": 5}
_MODEL = None


def _run(command: list[str], cwd: Path | None = None) -> subprocess.CompletedProcess:
    result = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                            cwd=str(cwd) if cwd else None)
    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "Unknown FFmpeg error")[-2500:]
        raise RuntimeError(detail)
    return result


def parse_time(value, default: float = 0.0) -> float:
    """Accepts '90', '1:30', '01:02:03' or '1:30.5' and returns seconds."""
    text = str(value if value is not None else "").strip()
    if not text:
        return default
    parts = text.split(":")
    if len(parts) > 3:
        raise ValueError(f"Invalid time '{text}'. Use seconds, mm:ss or hh:mm:ss.")
    total = 0.0
    for part in parts:
        try:
            number = float(part)
        except ValueError:
            raise ValueError(f"Invalid time '{text}'. Use seconds, mm:ss or hh:mm:ss.") from None
        if number < 0:
            raise ValueError("Time cannot be negative.")
        total = total * 60 + number
    return total


def probe_duration(path: Path) -> float:
    if not shutil.which("ffprobe"):
        raise RuntimeError("FFprobe was not found. Install FFmpeg and ensure ffprobe is on PATH.")
    result = _run([
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", str(path)
    ])
    try:
        return float(result.stdout.strip())
    except ValueError as exc:
        raise RuntimeError("Could not determine video duration.") from exc


def probe_size(path: Path) -> tuple[int, int]:
    result = _run([
        "ffprobe", "-v", "error", "-select_streams", "v:0",
        "-show_entries", "stream=width,height", "-of", "csv=p=0", str(path)
    ])
    try:
        w, h = result.stdout.strip().split(",")[:2]
        return int(w), int(h)
    except ValueError as exc:
        raise RuntimeError("Could not read the video's resolution.") from exc


def download_youtube_video(url: str, output_dir: Path) -> Path:
    if not shutil.which("ffmpeg"):
        raise RuntimeError("FFmpeg was not found. Install FFmpeg and ensure it is on PATH.")
    output_template = str(output_dir / "youtube_source.%(ext)s")
    options = {
        "outtmpl": output_template,
        "format": "bv*[ext=mp4]+ba[ext=m4a]/b[ext=mp4]/bv*+ba/best",
        "merge_output_format": "mp4",
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "overwrites": True,
    }
    try:
        with yt_dlp.YoutubeDL(options) as ydl:
            info = ydl.extract_info(url, download=True)
            path = Path(ydl.prepare_filename(info))
            for candidate in (path, path.with_suffix(".mp4")):
                if candidate.exists():
                    return candidate
            matches = list(output_dir.glob("youtube_source.*"))
            if matches:
                return matches[0]
            raise RuntimeError("The download completed but its output file could not be located.")
    except Exception as exc:
        raise RuntimeError(
            "Could not retrieve this YouTube video. Check the URL and your permission to access it. "
            "Some videos cannot be downloaded because of access restrictions or platform rules. "
            f"Details: {exc}"
        ) from exc


# ---------------------------------------------------------------- subtitles

def transcribe_words(audio_path: Path, language: str, on_progress: Callable[[float], None]) -> list[tuple[float, float, str]]:
    """Local speech-to-text with word timestamps (faster-whisper)."""
    global _MODEL
    try:
        from faster_whisper import WhisperModel
    except ImportError as exc:
        raise RuntimeError("Subtitles need faster-whisper. Run: pip install -r requirements.txt") from exc
    if _MODEL is None:
        _MODEL = WhisperModel(os.getenv("AUTOCLIP_WHISPER_MODEL", "base"), device="cpu", compute_type="int8")
    segments, _info = _MODEL.transcribe(
        str(audio_path), language=None if language == "auto" else language,
        word_timestamps=True, vad_filter=True,
    )
    words: list[tuple[float, float, str]] = []
    for seg in segments:
        for w in seg.words or []:
            text = w.word.strip()
            if text:
                words.append((float(w.start), float(w.end), text))
        on_progress(float(seg.end))
    return words


def _ass_time(seconds: float) -> str:
    cs = max(0, round(seconds * 100))
    return f"{cs // 360000}:{cs % 360000 // 6000:02d}:{cs % 6000 // 100:02d}.{cs % 100:02d}"


def _clean(text: str) -> str:
    return text.replace("\\", "").replace("{", "(").replace("}", ")")


def _group(words: list[tuple[float, float, str]], per_line: int) -> list[list[tuple[float, float, str]]]:
    groups: list[list[tuple[float, float, str]]] = []
    cur: list[tuple[float, float, str]] = []
    for w in words:
        if cur and (len(cur) >= per_line or w[0] - cur[-1][1] > 0.8):
            groups.append(cur)
            cur = []
        cur.append(w)
        if re.search(r"[.!?।]$", w[2]):
            groups.append(cur)
            cur = []
    if cur:
        groups.append(cur)
    return groups


def _caption_events(words: list[tuple[float, float, str]], style: str) -> list[tuple[float, float, str]]:
    events: list[tuple[float, float, str]] = []
    for g in _group(words, WORDS_PER_LINE[style]):
        if style in ("pop", "neon"):
            base = r"{\blur3}" if style == "neon" else ""
            reset = r"{\r\blur3}" if style == "neon" else r"{\r}"
            for i, (s, e, _t) in enumerate(g):
                end = g[i + 1][0] if i + 1 < len(g) else e
                end = max(end, s + 0.08)
                parts = []
                for j, (_s, _e, tj) in enumerate(g):
                    txt = _clean(tj).upper()
                    if j == i:
                        if style == "pop":
                            tag = r"{\c&H0000E5FF&\t(0,90,\fscx118\fscy118)}"
                        else:
                            tag = r"{\3c&H00D62BFF&\blur6\t(0,90,\fscx112\fscy112)}"
                        parts.append(tag + txt + reset)
                    else:
                        parts.append(txt)
                events.append((s, end, base + " ".join(parts)))
        elif style == "karaoke":
            parts = []
            for i, (s, e, t) in enumerate(g):
                nxt = g[i + 1][0] if i + 1 < len(g) else e
                parts.append(rf"{{\kf{max(1, round((nxt - s) * 100))}}}{_clean(t)}")
            events.append((g[0][0], g[-1][1], " ".join(parts)))
        else:
            fade = r"{\fad(100,60)}" if style == "boxed" else r"{\fad(60,60)}"
            events.append((g[0][0], g[-1][1], fade + " ".join(_clean(t) for _s, _e, t in g)))
    return events


def build_ass(width: int, height: int, clip_len: float, part_no: int, position: str,
              style: str, words: list[tuple[float, float, str]]) -> str:
    base = min(width, height)
    fs = round(base * 0.075)
    lfs = round(base * 0.05)
    vertical = height > width * 1.2
    sub_mv = round(height * (0.22 if vertical else 0.09))
    if position == "bottom":
        sub_mv += round(base * 0.13)
    label_mv = round(height * (0.07 if vertical else 0.06))
    label_align = {"top": 8, "center": 5, "bottom": 2}[position]
    if position == "bottom":
        label_mv = round(height * 0.04)

    def st(name, size, primary, secondary, outline_c, back, bold, border, outline, shadow, align, mv):
        return (f"Style: {name},Arial,{size},{primary},{secondary},{outline_c},{back},{bold},0,0,0,"
                f"100,100,0,0,{border},{outline},{shadow},{align},40,40,{mv},1")

    sub_styles = {
        "pop": st("Sub", fs, "&H00FFFFFF", "&H00FFFFFF", "&H00000000", "&H80000000", -1, 1, round(fs * .09), 2, 2, sub_mv),
        "neon": st("Sub", fs, "&H00FFFFFF", "&H00FFFFFF", "&H00FFF000", "&H00000000", -1, 1, round(fs * .07), 0, 2, sub_mv),
        "karaoke": st("Sub", fs, "&H0079E7A7", "&H00FFFFFF", "&H00000000", "&H80000000", -1, 1, round(fs * .07), 1, 2, sub_mv),
        "boxed": st("Sub", round(fs * .9), "&H00FFFFFF", "&H00FFFFFF", "&H3C000000", "&H00000000", -1, 3, round(fs * .28), 0, 2, sub_mv),
        "minimal": st("Sub", round(fs * .85), "&H00FFFFFF", "&H00FFFFFF", "&H00000000", "&H80000000", 0, 1, round(fs * .05), 1, 2, sub_mv),
    }
    label_style = st("Label", lfs, "&H00FFFFFF", "&H00FFFFFF", "&H99000000", "&H00000000", -1, 3,
                     round(lfs * .35), 0, label_align, label_mv)

    lines = [
        "[Script Info]", "ScriptType: v4.00+", f"PlayResX: {width}", f"PlayResY: {height}",
        "WrapStyle: 2", "ScaledBorderAndShadow: yes", "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, "
        "Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, "
        "MarginR, MarginV, Encoding",
        sub_styles[style], label_style, "",
        "[Events]", "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
        f"Dialogue: 1,{_ass_time(0)},{_ass_time(clip_len)},Label,,0,0,0,,PART {part_no}",
    ]
    if words:
        for s, e, text in _caption_events(words, style):
            lines.append(f"Dialogue: 0,{_ass_time(s)},{_ass_time(e)},Sub,,0,0,0,,{text}")
    return "\n".join(lines) + "\n"


# ------------------------------------------------------------------- video

def _filter_args(src: tuple[int, int], out: tuple[int, int], fit: str, original: bool, ass: str) -> list[str]:
    w, h = out
    if original:
        return ["-vf", f"scale={w}:{h},setsar=1,ass={ass}"]
    if fit == "fit":
        return ["-vf", f"scale={w}:{h}:force_original_aspect_ratio=decrease,"
                       f"pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:black,setsar=1,ass={ass}"]
    if fit == "blur":
        graph = (f"[0:v]split=2[a][b];"
                 f"[a]scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},boxblur=25:3[bg];"
                 f"[b]scale={w}:{h}:force_original_aspect_ratio=decrease[fg];"
                 f"[bg][fg]overlay=(W-w)/2:(H-h)/2,setsar=1,ass={ass}[v]")
        return ["-filter_complex", graph, "-map", "[v]", "-map", "0:a?"]
    return ["-vf", f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},setsar=1,ass={ass}"]


def process_video(
    input_path: Path,
    output_dir: Path,
    clip_seconds: int,
    position: str,
    start: float = 0.0,
    end: float = 0.0,
    first_part: int = 1,
    size: str = "original",
    width: int = 1080,
    height: int = 1920,
    fit: str = "blur",
    subtitles: bool = False,
    sub_style: str = "pop",
    sub_lang: str = "auto",
    progress_callback: Callable[[int, str], None] | None = None,
) -> list[Path]:
    if not shutil.which("ffmpeg"):
        raise RuntimeError("FFmpeg was not found. Install FFmpeg and ensure it is on PATH.")
    output_dir = output_dir.resolve()
    input_path = input_path.resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    work = output_dir.parent / "work"
    work.mkdir(parents=True, exist_ok=True)

    total = probe_duration(input_path)
    end = min(end, total) if end > 0 else total
    if start >= end:
        raise RuntimeError("Start time must be before the end of the selected range.")
    range_len = end - start
    count = math.ceil(range_len / clip_seconds)
    if first_part + count - 1 > 9999:
        raise RuntimeError("Too many parts: part numbers cannot go above 9999.")

    src = probe_size(input_path)
    original = size == "original"
    if original:
        out = (src[0] - src[0] % 2, src[1] - src[1] % 2)
    elif size == "custom":
        out = (width - width % 2, height - height % 2)
    else:
        out = SIZE_PRESETS[size]

    def report(pct: int, msg: str) -> None:
        if progress_callback:
            progress_callback(pct, msg)

    words: list[tuple[float, float, str]] = []
    clip_start_pct = 5
    if subtitles:
        report(5, "Listening to the audio for subtitles...")
        wav = work / "audio.wav"
        _run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-ss", str(start), "-t", f"{range_len:.3f}",
              "-i", str(input_path), "-vn", "-ac", "1", "-ar", "16000", str(wav)])
        words = transcribe_words(
            wav, sub_lang,
            lambda t: report(5 + int(min(t / range_len, 1) * 30), "Transcribing speech..."))
        wav.unlink(missing_ok=True)
        clip_start_pct = 36

    outputs: list[Path] = []
    try:
        for index in range(count):
            offset = index * clip_seconds
            seg_len = min(clip_seconds, range_len - offset)
            if seg_len < 1 and index > 0:
                break  # ignore a sub-second tail
            part_no = first_part + index
            style = STYLE_ORDER[index % len(STYLE_ORDER)] if sub_style == "mix" else sub_style
            clip_words = [
                (max(0.0, s - offset), min(seg_len, e - offset), t)
                for s, e, t in words if s < offset + seg_len and e > offset
            ]
            ass_name = f"sub_{part_no:03d}.ass"
            (work / ass_name).write_text(
                build_ass(out[0], out[1], seg_len, part_no, position, style, clip_words), encoding="utf-8")
            output_path = output_dir / f"part_{part_no:03d}.mp4"
            command = [
                "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
                "-ss", f"{start + offset:.3f}", "-i", str(input_path), "-t", f"{seg_len:.3f}",
                *_filter_args(src, out, fit, original, ass_name),
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart",
                "-avoid_negative_ts", "make_zero", str(output_path),
            ]
            _run(command, cwd=work)
            outputs.append(output_path)
            pct = clip_start_pct + int(((index + 1) / count) * (97 - clip_start_pct))
            report(pct, f"Created {index + 1} of {count} clips...")
    finally:
        shutil.rmtree(work, ignore_errors=True)
    return outputs
