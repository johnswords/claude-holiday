"""Offline edit of locally supplied art, performances and timing."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import tempfile
from collections.abc import Iterator
from functools import cache
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont

from .utils.fonts import find_system_font

SIZE = (1080, 1920)
FPS = 24
VIDEO = [
    "-c:v",
    "libx264",
    "-threads",
    "4",
    "-preset",
    "veryfast",
    "-crf",
    "18",
    "-maxrate",
    "12M",
    "-bufsize",
    "24M",
    "-pix_fmt",
    "yuv420p",
]
AUDIO = ["-c:a", "aac", "-ar", "48000", "-ac", "2", "-b:a", "192k"]
IMAGE = {".png": "png_pipe", ".jpg": "jpeg_pipe", ".jpeg": "jpeg_pipe", ".webp": "webp_pipe"}
CLIP = {".mov": "mov", ".mp4": "mov"}
SOUND = {".wav": "wav", ".mp3": "mp3", ".m4a": "mov"}
Cue = tuple[float, float, str, str]


def require(condition: object, message: str) -> None:
    if not condition:
        raise ValueError(message)


def run(args: list[str], cwd: Path | None = None) -> bytes:
    result = subprocess.run(args, cwd=cwd, capture_output=True)
    if result.returncode:
        raise ValueError(result.stderr.decode(errors="replace").strip() or f"{args[0]} failed")
    return result.stdout


def ff(*args: str, cwd: Path | None = None) -> bytes:
    return run(["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-xerror", "-y", *args], cwd)


def read_json(path: Path) -> dict[str, Any]:
    with path.open(encoding="utf-8") as source:
        data = json.load(source)
    require(isinstance(data, dict), f"Expected an object in {path.name}")
    return data


def digest(path: Path) -> str:
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def words(value: Any) -> str:
    require(isinstance(value, str) and value.strip(), "Expected nonempty text")
    return value.strip()


def number(value: Any) -> float:
    require(type(value) in (int, float) and math.isfinite(value), "Expected finite seconds or level")
    return float(value)


def media_input(path: Path) -> list[str]:
    fmt = (IMAGE | CLIP | SOUND)[path.suffix.lower()]
    return ["-protocol_whitelist", "file", "-f", fmt, "-i", str(path)]


def media_info(path: Path) -> dict[str, Any]:
    return json.loads(
        run(["ffprobe", "-v", "error", "-show_format", "-show_streams", "-of", "json", *media_input(path)])
    )


def checked_asset(root: Path, name: str, types: dict[str, str], ledger: dict | None, sources: dict) -> Path:
    relative = Path(words(name))
    require(not relative.is_absolute() and ".." not in relative.parts, "Assets must be relative to the cue sheet")
    path = (root / relative).resolve(strict=True)
    require(path.is_relative_to(root) and path.is_file() and path.suffix.lower() in types, f"Invalid asset: {name}")
    if name in sources:
        return path
    fingerprint = digest(path)
    record = (ledger or {}).get(name, {})
    if ledger is not None:
        require(isinstance(record, dict), f"Invalid approval record: {name}")
        require(record.get("status") == "approved", f"Unapproved or placeholder asset: {name}")
        require(record.get("sha256") == fingerprint, f"Changed approval hash: {name}")
        words(record.get("credit"))
        require(fingerprint not in demo_hashes(), f"Demo stand-in cannot be released: {name}")
    info = media_info(path)
    kind = "audio" if path.suffix.lower() in SOUND else "video"
    require(any(s["codec_type"] == kind for s in info["streams"]), f"Missing {kind} stream: {name}")
    if kind == "video" and ledger is not None:
        # Reject empty/solid scratch plates. Only the owner can identify a convincing substitute.
        frames = ff(
            *media_input(path),
            "-vf",
            "select='not(mod(n,12))',scale=24:24",
            "-an",
            "-f",
            "rawvideo",
            "-pix_fmt",
            "rgb24",
            "pipe:1",
        )
        tiles = (frames[i : i + 1728] for i in range(0, len(frames), 1728))
        require(
            any(any(max(tile[c::3]) - min(tile[c::3]) > 5 for c in range(3)) for tile in tiles),
            f"Blank placeholder visual: {name}",
        )
    sources[name] = {"sha256": fingerprint, "credit": record.get("credit", "Preview source")}
    if "model" in record:
        sources[name]["model"] = words(record["model"])
    return path


def card_assets(card: dict) -> Iterator[tuple[str, dict[str, str]]]:
    for kind, types in [("shots", IMAGE | CLIP), ("lines", SOUND), ("sfx", SOUND)]:
        for event in card.get(kind, []):
            yield event["asset"], types
    if "music" in card:
        yield card["music"], SOUND


def binding_path(value: str) -> Path:
    name = words(value)
    path = Path(name)
    require(
        path.as_posix() == name
        and not path.is_absolute()
        and path.parts
        and all(not part.startswith(".") for part in path.parts)
        and not any(c in name for c in "\\:\r\n\0"),
        "Expected a relative local media filename",
    )
    return path


def import_takes(script: Path, bindings: Path, downloads: Path, out: Path) -> None:
    selected = read_json(bindings)["assets"]
    require(isinstance(selected, dict), "Expected bindings.assets to map cue names to selections")
    downloads = downloads.resolve(strict=True)
    require(downloads.is_dir(), "Expected a local download directory")
    require(not out.exists() and not out.is_symlink(), "Choose a new input directory")
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent, prefix=".take-import-") as temp:
        package = Path(temp) / "inputs"
        package.mkdir()
        shutil.copyfile(script, package / "script.json")
        sheet = read_json(package / "script.json")
        assets: dict[str, dict] = {}
        for card in [*sheet["episodes"], *sheet.get("teasers", [])]:
            for name, formats in card_assets(card):
                target = package / binding_path(name)
                fmt = formats.get(target.suffix.lower())
                require(fmt, f"Unsupported cue asset: {name}")
                if name in assets:
                    continue
                require(name in selected, f"Missing binding: {name}")
                entry = selected[name]
                require(isinstance(entry, dict), f"Invalid binding: {name}")
                source = downloads / binding_path(entry["file"])
                require(source.resolve(strict=True) == source and source.is_file(), f"Expected local media: {name}")
                require(formats.get(source.suffix.lower()) == fmt, f"Download format differs from cue: {name}")
                status = entry.get("status", "scratch")
                require(status in ("approved", "scratch"), f"Unknown take status: {name}")
                target.parent.mkdir(parents=True, exist_ok=True)
                with source.open("rb") as reader, target.open("xb") as writer:
                    shutil.copyfileobj(reader, writer)
                checksum = digest(target)
                if status == "approved" or "sha256" in entry:
                    require(entry.get("sha256") == checksum, f"Missing or changed selection hash: {name}")
                record = {"status": status, "sha256": checksum, "credit": words(entry["credit"])}
                if "model" in entry:
                    record["model"] = words(entry["model"])
                assets[name] = record
        require(assets and set(assets) == set(selected), "Bindings must match the referenced cue assets")
        (package / "permissions.json").write_text(json.dumps({"assets": assets}, indent=2) + "\n", encoding="utf-8")
        package.rename(out)


@cache
def demo_hashes() -> set[str]:
    directory = Path(__file__).resolve().parents[1] / "demo"
    return {digest(directory / name) for name in ("linen.png", "bell.mp3")}


@cache
def audio_stats(path: Path) -> tuple[float, float]:
    # Measure decoded samples, including sub-400ms lines that loudness gating discards.
    args = [
        "ffmpeg",
        "-nostdin",
        "-hide_banner",
        "-nostats",
        "-xerror",
        *media_input(path),
        "-map",
        "0:a:0",
        "-af",
        "aresample=48000,aformat=channel_layouts=stereo:sample_fmts=s16,volumedetect",
        "-f",
        "null",
        "-",
    ]
    info = subprocess.run(args, check=True, capture_output=True, text=True)
    peak = re.search(r"max_volume:\s*(-?[\d.]+) dB", info.stderr)
    samples = sum(map(int, re.findall(r"n_samples:\s*(\d+)", info.stderr)))
    if not peak or not samples or float(peak[1]) <= -55:
        raise ValueError(f"Silent required audio: {path.name}")
    return samples / (2 * 48000), float(peak[1])


@cache
def font(size: int, caption: bool) -> ImageFont.FreeTypeFont:
    if caption:
        for file, index in [
            ("/System/Library/Fonts/Avenir Next.ttc", 2),  # Demi Bold
            ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 0),
            ("C:/Windows/Fonts/arialbd.ttf", 0),
        ]:
            if Path(file).is_file():
                return ImageFont.truetype(file, size, index=index)
    name = find_system_font()
    if name is None:
        raise ValueError("Install a Unicode TrueType font (e.g. DejaVu Sans)")
    return ImageFont.truetype(name, size)


def balance_caption(rows: list[str], face: ImageFont.FreeTypeFont) -> None:
    # Greedy wrapping can strand a single word. Move words across each break
    # while the two lines get closer in width, staying within the original width.
    for i in range(len(rows) - 1, 0, -1):
        while " " in rows[i - 1]:
            upper, word = rows[i - 1].rsplit(" ", 1)
            lower = f"{word} {rows[i]}"
            upper_width = face.getlength(rows[i - 1])
            lower_width = face.getlength(lower)
            old_gap = upper_width - face.getlength(rows[i])
            if lower_width > upper_width or abs(face.getlength(upper) - lower_width) >= old_gap:
                break
            rows[i - 1], rows[i] = upper, lower


def lettering(path: Path, text: str, *, sign: bool) -> None:
    width, height = (850, 300) if sign else (834, 300)
    image = Image.new("RGBA", (width, height))
    draw = ImageDraw.Draw(image)
    for size in range(48 if sign else 56, 35, -2):
        face = font(size, caption=not sign)
        rows: list[str] = []
        for word in text.split():
            if rows and draw.textlength(rows[-1] + " " + word, font=face) < width - 20:
                rows[-1] += " " + word
            else:
                rows.append(word)
        if len(rows) <= 3 and all(draw.textlength(row, font=face) < width - 20 for row in rows):
            break
    else:
        raise ValueError("Text exceeds safe area; split the authored cue")
    if not sign:
        balance_caption(rows, face)
    block = "\n".join(rows)
    anchor = (width // 2, height // 2 if sign else height - 10)
    position = "mm" if sign else "md"
    draw.multiline_text(
        anchor,
        block,
        font=face,
        anchor=position,
        align="center",
        spacing=7,
        fill="#fff5df",
        stroke_width=2 if sign else 4,
        stroke_fill="#211d1a",
    )
    image.save(path)


def stamp(t: float) -> str:
    seconds, ms = divmod(round(t * 1000), 1000)
    return f"{seconds // 3600:02}:{seconds // 60 % 60:02}:{seconds % 60:02},{ms:03}"


def write_srt(path: Path, cues: list[Cue]) -> None:
    path.write_text(
        "".join(f"{i}\n{stamp(a)} --> {stamp(b)}\n{text}\n\n" for i, (a, b, _, text) in enumerate(cues, 1)),
        encoding="utf-8",
    )


def join_video(parts: list[Path], target: Path, work: Path, durations: list[float] | None = None) -> None:
    # Use controlled relative names for ffconcat, even if the surrounding directory contains quotes.
    listing = work / "cuts.ffconcat"
    for i, part in enumerate(parts):
        link = work / f"cut-{i}.mp4"
        link.unlink(missing_ok=True)
        os.link(part, link)
    entries = [
        f"file cut-{i}.mp4\n" + (f"duration {durations[i]:.9f}\n" if durations else "") for i in range(len(parts))
    ]
    listing.write_text("".join(entries))
    # A one- or two-frame part can have a shorter H.264 decoding delay than
    # its neighbor. Re-encode that join to give its packets a single timeline.
    codec = VIDEO if durations and any(round(d * FPS) < 3 for d in durations) else ["-c:v", "copy"]
    ff("-f", "concat", "-safe", "1", "-i", str(listing), "-map", "0:v:0", *codec, str(target))
    for i in range(len(parts)):
        (work / f"cut-{i}.mp4").unlink()


def stitch(parts: list[tuple[Path, float]], target: Path, work: Path) -> None:
    # AAC encoders add priming samples. Concatenate decoded, duration-trimmed tracks once for the master.
    picture = work / "joined.mp4"
    join_video([p for p, _ in parts], picture, work, [d for _, d in parts])
    extra: list[str] = []
    tracks = []
    for i, (part, duration) in enumerate(parts, 1):
        extra.extend(["-i", str(part)])
        tracks.append(f"[{i}:a]apad,atrim=duration={duration},asetpts=PTS-STARTPTS[a{i}]")
    labels = "".join(f"[a{i}]" for i in range(1, len(parts) + 1))
    tracks.append(f"{labels}concat=n={len(parts)}:v=0:a=1[mix]")
    ff(
        "-i",
        str(picture),
        *extra,
        "-filter_complex",
        ";".join(tracks),
        "-map",
        "0:v",
        "-map",
        "[mix]",
        "-c:v",
        "copy",
        *AUDIO,
        "-movflags",
        "+faststart",
        str(target),
    )


def check_times(events: list, duration: float, label: str) -> list[float]:
    times = [number(event["at"]) for event in events]
    require(all(0 <= t < duration for t in times) and times == sorted(times), f"Invalid {label} timing")
    return times


def make_picture(episode: dict, paths: dict[str, Path], work: Path) -> Path:
    shots = episode["shots"]
    starts = check_times(shots, episode["duration"], "shot")
    require(starts and starts[0] == 0, "The first shot must start at zero")
    boundaries = [round(t * FPS) for t in [*starts, episode["duration"]]]
    parts = []
    for i, shot in enumerate(shots):
        frames = boundaries[i + 1] - boundaries[i]
        require(frames > 0, "Shots must occupy distinct frames")
        path = paths[shot["asset"]]
        image = path.suffix.lower() in IMAGE
        inputs = media_input(path)
        # Convert full-range JPEG samples to video levels before joining the shots.
        output_range = ":out_range=tv" if path.suffix.lower() in {".jpg", ".jpeg"} else ""
        # Sample the source timestamps before scaling. On FFmpeg 7.1, doing this
        # after scaling can drop the last source frame before the hold is applied.
        scale = (
            f"fps={FPS},scale=1080:1920:force_original_aspect_ratio=decrease:force_divisible_by=2{output_range},"
            "pad=1080:1920:(ow-iw)/2:(oh-ih)/2:color=0x181a19,setsar=1,"
            f"tpad=stop_mode=clone:stop_duration={episode['duration']},format=yuv420p"
        )
        if image:
            inputs = ["-loop", "1", "-framerate", str(FPS), *inputs]
        graph = f"[0:v]{scale}"
        if "text" in shot:
            tile = work / "sign.png"
            lettering(tile, words(shot["text"]), sign=True)
            inputs.extend(["-i", str(tile)])
            graph += "[pic];[pic][1:v]overlay=(W-w)/2:(H-h)/2"
        part = work / f"shot{i}.mp4"
        ff(*inputs, "-filter_complex", graph + "[v]", "-map", "[v]", "-frames:v", str(frames), *VIDEO, str(part))
        parts.append(part)
    target = work / "picture.mp4"
    join_video(parts, target, work, [(b - a) / FPS for a, b in zip(boundaries[:-1], boundaries[1:], strict=True)])
    return target


def make_audio(episode: dict, paths: dict[str, Path], picture: Path, target: Path) -> list[Cue]:
    duration = episode["duration"]
    inputs = ["-i", str(picture)]
    filters = []
    cues: list[Cue] = []
    lines = episode["lines"]
    require(lines, "Every episode needs an audible performance")
    check_times(lines, duration, "line")
    events = [(line, "voice") for line in lines] + [(s, "sfx") for s in episode.get("sfx", [])]
    if "music" in episode:
        events.append(({"at": 0, "asset": episode["music"]}, "music"))
    for i, (event, kind) in enumerate(events, 1):
        at = number(event["at"])
        require(0 <= at < duration, "An audio event starts outside the episode")
        path = paths[event["asset"]]
        inputs.extend(media_input(path))
        length, peak = audio_stats(path)
        if kind == "voice":
            end = at + length
            require(end <= duration + 0.001, f"Voice extends past episode: {path.name}")
            require(not cues or at >= cues[-1][1] - 0.001, f"Voice overlaps preceding line: {path.name}")
            text = " ".join(words(event["text"]).split())
            cues.append((at, min(end, duration), words(event["speaker"]), text))
        # Peak-normalize each source first; LUFS gating alone fails on sub-400ms one-word performances.
        level = -4 if kind == "voice" else number(event.get("gain_db", -14 if kind == "sfx" else -23))
        require(-90 <= level <= 0, "Audio target peak must be between -90 and 0 dBFS")
        gain = level - peak
        fade = ""
        if kind == "music":
            music_end = min(duration, length)
            fade_out = min(1.1, music_end / 3)
            fade = (
                f"afade=t=in:d={min(0.18, music_end / 3):.6f},"
                f"afade=t=out:st={music_end - fade_out:.6f}:d={fade_out:.6f},"
            )
        filters.append(
            f"[{i}:a]aresample=48000,aformat=channel_layouts=stereo,volume={gain:.4f}dB,"
            f"{fade}adelay={round(at * 48000)}S:all=1,apad=whole_dur={duration},atrim=duration={duration}[a{i}]"
        )
    labels = "".join(f"[a{i}]" for i in range(1, len(events) + 1))
    filters.append(f"{labels}amix=inputs={len(events)}:normalize=0,alimiter=limit=0.88:level=0:latency=1[mix]")
    ff(
        *inputs,
        "-filter_complex",
        ";".join(filters),
        "-map",
        "0:v",
        "-map",
        "[mix]",
        "-t",
        str(duration),
        "-c:v",
        "copy",
        *AUDIO,
        "-movflags",
        "+faststart",
        str(target),
    )
    return cues


def burn_captions(clean: Path, target: Path, cues: list[Cue], work: Path, frame_count: int) -> None:
    # Every transition, including a return to transparency, has an explicit frame.
    Image.new("RGBA", (834, 300)).save(work / "clear.png")
    changes = {0: "clear.png"}
    # A clear tile at EOF would extend the overlay by one frame.
    next_start = frame_count
    for i in reversed(range(len(cues))):
        start, end, _, text = cues[i]
        end_frame = math.ceil(end * FPS - 1e-8)
        # A sub-frame cue occupies its containing frame. A later cue owns
        # its start frame even if the preceding take extends into that frame.
        start_frame = min(math.ceil(start * FPS - 1e-8), end_frame - 1)
        require(0 <= start_frame < next_start, "Separate voice starts so each caption has a visible frame")
        tile = work / f"caption{i}.png"
        lettering(tile, text, sign=False)
        changes[start_frame] = tile.name
        if end_frame < next_start:
            changes[end_frame] = "clear.png"
        next_start = start_frame
    frames = sorted(changes)
    entries = []
    for i, frame in enumerate(frames):
        entries.append(f"file {changes[frame]}\noption framerate {FPS}\n")
        if i + 1 < len(frames):
            entries.append(f"duration {(frames[i + 1] - frame) / FPS:.9f}\n")
    track = work / "captions.ffconcat"
    track.write_text("".join(entries))
    ff(
        # Output geometry/pixel format are fixed. A source color-tag change at a cut
        # must not reinitialize framesync and discard the current caption.
        "-reinit_filter",
        "0",
        "-i",
        str(clean),
        "-f",
        "concat",
        "-safe",
        "0",
        "-protocol_whitelist",
        "file",
        "-i",
        str(track),
        "-filter_complex_threads",
        "2",
        "-filter_complex",
        "[0:v][1:v]overlay=96:1190[v]",
        "-map",
        "[v]",
        "-map",
        "0:a",
        *VIDEO,
        "-c:a",
        "copy",
        "-movflags",
        "+faststart",
        str(target),
    )


def check_export(path: Path, duration: float) -> None:
    info = media_info(path)
    tracks = {s["codec_type"]: s for s in info["streams"]}
    video, audio = tracks.get("video", {}), tracks.get("audio", {})
    require(
        video.get("codec_name") == "h264"
        and (video.get("width"), video.get("height")) == SIZE
        and video.get("r_frame_rate") == "24/1"
        and video.get("pix_fmt") == "yuv420p"
        and int(video.get("nb_frames", 0)) == round(duration * FPS)
        and abs(float(video.get("duration", 0)) - duration) <= 0.001,
        f"Video format or length mismatch: {path.name}",
    )
    require(
        audio.get("codec_name") == "aac"
        and audio.get("channels") == 2
        and abs(float(audio.get("duration", 0)) - duration) < 0.025,
        f"Audio format or length mismatch: {path.name}",
    )


def assemble(script: Path, out: Path, preview: bool, pilot: bool) -> None:
    root = script.parent.resolve()
    data = read_json(script)
    title = words(data["title"])
    episodes = data["episodes"]
    require(isinstance(episodes, list) and episodes, "The film has no episodes")
    if pilot:
        require(preview, "--pilot requires --preview")
        require(len(episodes) >= 2, "A pilot needs an opening and a finale")
        episodes = [episodes[0], episodes[-1]]
    teasers = data.get("teasers", [])
    all_cards = [*episodes, *teasers]
    ids = [card["id"] for card in all_cards]
    require(
        all(re.fullmatch(r"[A-Za-z0-9_-]+", key) for key in ids) and len({key.lower() for key in ids}) == len(ids),
        "Episode IDs must be unique safe names",
    )
    ledger = None if preview else read_json(root / "permissions.json")["assets"]
    if not preview:
        require(isinstance(ledger, dict), "Expected permissions.assets object")
    sources: dict[str, dict] = {}
    paths: dict[str, Path] = {}
    for card in all_cards:
        words(card["title"])
        duration = number(card["duration"])
        require(
            duration > 0 and abs(duration * FPS - round(duration * FPS)) < 0.00001, "Duration must use whole frames"
        )
        for name, types in card_assets(card):
            paths[name] = checked_asset(root, name, types, ledger, sources)
    excerpt = data.get("excerpt")
    if excerpt is not None:
        selected = next((c for c in episodes if c["id"] == excerpt["episode"]), None)
        start, length = number(excerpt["at"]), number(excerpt["duration"])
        require(
            selected
            and start >= 0
            and 8 <= length <= 12
            and round(start * FPS) + round(length * FPS) <= round(selected["duration"] * FPS),
            "Excerpt must fit within a main episode and last 8–12 seconds",
        )
        require(
            all(abs(value * FPS - round(value * FPS)) < 0.00001 for value in (start, length)),
            "Excerpt start and duration must use whole frames",
        )
    cover = data.get("cover", {"episode": ids[0], "at": 0})
    if pilot and cover["episode"] not in {c["id"] for c in episodes}:
        cover = {"episode": ids[0], "at": 0}
    cover_episode = next((c for c in episodes if c["id"] == cover["episode"]), None)
    if cover_episode is None or not 0 <= number(cover["at"]) < cover_episode["duration"]:
        raise ValueError("Cover must be in a main episode")
    last_frame = round(cover_episode["duration"] * FPS) - 1
    cover_frame = min(math.floor(cover["at"] * FPS), last_frame)
    require(not out.exists(), "Choose a new output directory")
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent, prefix=".holiday-") as staging:
        work = Path(staging)
        package = work / "package"
        package.mkdir()
        film_cues: list[Cue] = []
        offset = 0.0
        readthrough = [title]
        for i, card in enumerate(all_cards):
            folder = package / ("shorts" if i < len(episodes) else "teasers") / card["id"]
            folder.mkdir(parents=True)
            with tempfile.TemporaryDirectory(dir=work) as scratch:
                tmp = Path(scratch)
                picture = make_picture(card, paths, tmp)
                cues = make_audio(card, paths, picture, folder / "clean.mp4")
                burn_captions(folder / "clean.mp4", folder / "captioned.mp4", cues, tmp, round(card["duration"] * FPS))
                write_srt(folder / "captions.srt", cues)
                for name in ("clean.mp4", "captioned.mp4"):
                    check_export(folder / name, card["duration"])
            readthrough.extend(["", card["title"], *(f"{stamp(a)}  {speaker}  {text}" for a, _, speaker, text in cues)])
            if i < len(episodes):
                film_cues.extend((a + offset, b + offset, speaker, text) for a, b, speaker, text in cues)
                offset += card["duration"]
        for version in ("clean", "captioned"):
            parts = [(package / "shorts" / c["id"] / f"{version}.mp4", c["duration"]) for c in episodes]
            stitch(parts, package / f"film-{version}.mp4", work)
            check_export(package / f"film-{version}.mp4", offset)
        write_srt(package / "film.srt", film_cues)
        first = package / "shorts" / ids[0]
        review = [(first / "captioned.mp4", episodes[0]["duration"])]
        if excerpt:
            source = package / "shorts" / excerpt["episode"] / "captioned.mp4"
            excerpt_path = package / "excerpt.mp4"
            ff(
                "-ss",
                str(excerpt["at"]),
                "-i",
                str(source),
                "-t",
                str(excerpt["duration"]),
                *VIDEO,
                *AUDIO,
                "-movflags",
                "+faststart",
                str(excerpt_path),
            )
            review.append((excerpt_path, excerpt["duration"]))
            check_export(excerpt_path, excerpt["duration"])
        review.extend((package / "teasers" / c["id"] / "captioned.mp4", c["duration"]) for c in teasers)
        stitch(review, package / "review.mp4", work)
        check_export(package / "review.mp4", sum(length for _, length in review))
        # Seek to the beginning of the frame that contains the requested instant.
        cover_us = cover_frame * 1_000_000 // FPS
        cover_file = package / "cover.jpg"
        ff(
            "-ss",
            f"{cover_us}us",
            "-i",
            str(package / "shorts" / cover["episode"] / "clean.mp4"),
            "-frames:v",
            "1",
            "-q:v",
            "2",
            str(cover_file),
        )
        require(cover_file.is_file() and cover_file.stat().st_size > 0, "Cover frame was not exported")
        (package / "read-through.txt").write_text("\n".join(readthrough) + "\n", encoding="utf-8")
        credits = [data.get("credits", title), "", *(f"{name} — {entry['credit']}" for name, entry in sources.items())]
        (package / "credits.txt").write_text("\n".join(credits) + "\n", encoding="utf-8")
        if "launch_copy" in data:
            (package / "launch.txt").write_text(words(data["launch_copy"]) + "\n", encoding="utf-8")
        require(
            all(digest(paths[name]) == entry["sha256"] for name, entry in sources.items()),
            "An input changed during assembly",
        )
        inventory = {
            "mode": "preview" if preview else "approved",
            "title": title,
            "sources": sources,
            "outputs": {
                p.relative_to(package).as_posix(): digest(p) for p in sorted(package.rglob("*")) if p.is_file()
            },
        }
        (package / "inventory.json").write_text(
            json.dumps(inventory, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
        package.rename(out)


def main() -> None:
    parser = argparse.ArgumentParser(prog="ch", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    takes = sub.add_parser("import-takes", help="Bind local downloads to cue filenames and permissions")
    takes.add_argument("script", type=Path)
    takes.add_argument("bindings", type=Path)
    takes.add_argument("--downloads", required=True, type=Path)
    takes.add_argument("--out", required=True, type=Path)
    edit = sub.add_parser("assemble", help="Build an offline clean and captioned edit")
    edit.add_argument("script", type=Path)
    edit.add_argument("--out", required=True, type=Path)
    edit.add_argument("--preview", action="store_true", help="Allow scratch inputs and label the inventory preview")
    edit.add_argument("--pilot", action="store_true", help="Preview just the opening, finale and teasers")
    args = parser.parse_args()
    try:
        if args.command == "import-takes":
            import_takes(args.script, args.bindings, args.downloads, args.out.absolute())
        else:
            assemble(args.script.resolve(), args.out.absolute(), args.preview, args.pilot)
    except (ValueError, OSError, KeyError, TypeError, subprocess.SubprocessError) as exc:
        parser.exit(1, f"Edit failed: {exc}\n")
    print(f"Built {args.out}")


if __name__ == "__main__":
    main()
