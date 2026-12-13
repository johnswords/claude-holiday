"""Real media tests for the normal ch entry point. All production inputs here are synthetic."""

import hashlib
import json
import shutil
import subprocess
import tempfile
import unittest
from fractions import Fraction
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]


def run(*args):
    return subprocess.run(list(map(str, args)), check=True, capture_output=True).stdout


def ff(*args):
    return run("ffmpeg", "-v", "error", "-y", *args)


def hash_file(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def frame_pixels(path, index, region="scale=1:1"):
    return ff(
        "-i",
        path,
        "-vf",
        f"select=eq(n\\,{index}),{region}",
        "-frames:v",
        "1",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "rgb24",
        "-",
    )


class PublicDemo(unittest.TestCase):
    def test_documented_napkin_remix(self):
        with tempfile.TemporaryDirectory() as directory:
            out = Path(directory) / "remix"
            run(ROOT / "ch", "assemble", ROOT / "demo/napkin.json", "--preview", "--out", out)
            self.assertIn("[A bell rings.]", (out / "film.srt").read_text())
            clean = frame_pixels(out / "film-clean.mp4", 60, "crop=834:300:96:1190,scale=180:64")
            caption = frame_pixels(out / "film-captioned.mp4", 60, "crop=834:300:96:1190,scale=180:64")
            self.assertGreater(sum(abs(a - b) > 40 for a, b in zip(clean, caption, strict=True)), 100)


class LocalEdit(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.asset = self.root / "desk.png"
        canvas = Image.new("RGB", (144, 256), "#617c73")
        ImageDraw.Draw(canvas).ellipse((14, 18, 83, 90), fill="#cfab76")
        canvas.save(self.asset)
        ff(
            "-f",
            "lavfi",
            "-i",
            "testsrc2=s=144x256:r=24:d=0.25",
            "-vf",
            "drawbox=x=0:y=128:w=iw:h=ih/2:color=0x315247:t=fill",
            "-colorspace",
            "bt709",
            "-color_primaries",
            "bt709",
            "-color_trc",
            "bt709",
            "-color_range",
            "tv",
            "-an",
            self.root / "detail.mp4",
        )
        self.tone("voice.mp3", 650, 0.4)
        self.tone("bell.wav", 900, 0.2)
        self.tone("music.m4a", 220, 1)
        self.card: dict[str, Any] = {
            "id": "draft",
            "title": "Synthetic draft",
            "duration": 2,
            "shots": [{"at": 0, "asset": "desk.png", "text": "A folded note"}, {"at": 1, "asset": "detail.mp4"}],
            "lines": [{"at": 0.25, "speaker": "Chime", "text": "One ring.", "asset": "voice.mp3"}],
            "music": "music.m4a",
            "sfx": [{"at": 0.9, "asset": "bell.wav", "gain_db": -14}],
        }
        self.script: dict[str, Any] = {"title": "Timing fixture", "episodes": [self.card]}
        self.perms: dict[str, Any] = {
            p.name: {"status": "approved", "sha256": hash_file(p), "credit": "Local test fixture"}
            for p in self.root.iterdir()
        }

    def tone(self, name, frequency, duration):
        ff("-f", "lavfi", "-i", f"sine=f={frequency}:sample_rate=48000:d={duration}", self.root / name)

    def render(self, name, error=None, flags=()):
        sheet = self.root / "script.json"
        sheet.write_text(json.dumps(self.script))
        (self.root / "permissions.json").write_text(json.dumps({"assets": self.perms}))
        output = self.root / name
        result = subprocess.run(
            [str(ROOT / "ch"), "assemble", sheet, "--out", output, *flags], capture_output=True, text=True
        )
        if error:
            self.assertNotEqual(0, result.returncode)
            self.assertIn(error.lower(), result.stderr.lower())
            self.assertNotIn("Traceback", result.stderr)
            self.assertFalse(output.exists())
        else:
            self.assertEqual(0, result.returncode, result.stderr)
        return output

    def test_full_range_jpeg_in_a_mixed_cut(self):
        jpeg = self.root / "levels.jpg"
        chart = Image.new("RGB", (96, 160), "black")
        draw = ImageDraw.Draw(chart)
        draw.rectangle((32, 0, 63, 159), fill=(128, 128, 128))
        draw.rectangle((64, 0, 95, 159), fill="white")
        chart.save(jpeg, quality=100)
        self.perms[jpeg.name] = {"status": "approved", "sha256": hash_file(jpeg), "credit": "Test chart"}
        self.card["shots"] = [{"at": 0, "asset": jpeg.name}, {"at": 1, "asset": "desk.png"}]
        film = self.render("mixed") / "film-clean.mp4"
        stream = json.loads(
            run("ffprobe", "-v", "error", "-select_streams", "v", "-show_streams", "-of", "json", film)
        )["streams"][0]
        self.assertEqual((stream["pix_fmt"], stream["nb_frames"]), ("yuv420p", "48"))
        self.assertNotEqual(stream.get("color_range"), "pc")
        # Read coded luma, before an RGB conversion can compensate for incorrect range flags.
        row = ff("-i", film, "-vf", "extractplanes=y,crop=iw:1:0:960", "-frames:v", "1", "-f", "rawvideo", "-")
        for x, expected in [(180, 16), (540, 126), (900, 235)]:
            self.assertAlmostEqual(row[x], expected, delta=2)

    def test_release_fails_closed(self):
        record = self.perms["voice.mp3"]
        record["status"] = "scratch"
        self.render("unapproved", "unapproved")
        record["status"] = "approved"
        self.tone("voice.mp3", 320, 0.3)
        self.render("changed", "hash")
        ff("-f", "lavfi", "-i", "anullsrc=r=48000:cl=mono", "-t", "0.4", self.root / "voice.mp3")
        record["sha256"] = hash_file(self.root / "voice.mp3")
        self.render("silent", "silent required audio")
        Image.new("RGB", (64, 64), "navy").save(self.asset)
        self.perms["desk.png"]["sha256"] = hash_file(self.asset)
        self.render("solid", "placeholder")
        shutil.copyfile(ROOT / "demo/linen.png", self.asset)
        self.perms["desk.png"]["sha256"] = hash_file(self.asset)
        self.render("renamed-demo", "stand-in")
        self.asset.unlink()
        self.render("missing", "no such file")

    def test_malformed_approval_and_renamed_demo_audio(self):
        self.perms["voice.mp3"] = None
        self.render("malformed", "invalid approval")
        shutil.copyfile(ROOT / "demo/bell.mp3", self.root / "voice.mp3")
        self.perms["voice.mp3"] = {"status": "approved", "sha256": hash_file(self.root / "voice.mp3"), "credit": "test"}
        self.render("renamed-bell", "stand-in")

    def test_adjacent_and_subframe_performances(self):
        self.tone("first.wav", 360, 0.5005)
        self.tone("tap.wav", 720, 0.0125)
        self.card["shots"] = [{"at": 0, "asset": "desk.png"}]
        self.card["lines"] = [
            {"at": 0.5, "speaker": "One", "text": "First.", "asset": "first.wav"},
            {"at": 1.0, "speaker": "Two", "text": "Another\n\nanswer.", "asset": "voice.mp3"},
            {"at": 1.76, "speaker": "One", "text": "Tap.", "asset": "tap.wav"},
        ]
        self.script.update(credits="Studio\n\nMusicians", launch_copy="Today.\n\nTomorrow.")
        out = self.render("edges", flags=["--preview"])
        crop = "crop=834:300:96:1190,scale=180:64"

        def changed(frame):
            a, b = (frame_pixels(out / f"film-{mode}.mp4", frame, crop) for mode in ("clean", "captioned"))
            return sum(abs(x - y) > 40 for x, y in zip(a, b, strict=True))

        for frame in (24, 25, 31, 42):
            with self.subTest(frame=frame):
                self.assertGreater(changed(frame), 100)
        for frame in (11, 34, 43):
            with self.subTest(gap=frame):
                self.assertLess(changed(frame), 20)
        for sub in [out / "film.srt", out / "shorts/draft/captions.srt"]:
            with self.subTest(srt=sub.name):
                self.assertIn("Another answer.", sub.read_text())
        self.assertTrue((out / "credits.txt").read_text().startswith("Studio\n\nMusicians\n"))
        self.assertEqual((out / "launch.txt").read_text(), "Today.\n\nTomorrow.\n")
        self.card["lines"].append({"at": 1.775, "speaker": "Two", "text": "Click.", "asset": "tap.wav"})
        self.render("same-frame", error="visible frame", flags=["--preview"])

    def test_excerpt_frames_and_final_cover(self):
        # The first and last excerpt frames have a visibly different plate from their neighbors.
        Image.new("RGB", (144, 256), "#f0c132").save(self.root / "insert.png")
        self.card["duration"] = 8.083333
        self.card["shots"] = [
            {"at": at, "asset": name}
            for at, name in [(0, "desk.png"), (1 / 24, "insert.png"), (2 / 24, "desk.png"), (193 / 24, "insert.png")]
        ]
        self.script.update(
            excerpt={"episode": "draft", "at": 0.041667, "duration": 8.041667}, cover={"episode": "draft", "at": 8.08}
        )
        out = self.render("selection", flags=["--preview"])
        expected = frame_pixels(self.root / "insert.png", 0)

        def same_plate(pixels):
            self.assertEqual(len(pixels), 3)
            self.assertLess(max(abs(a - b) for a, b in zip(pixels, expected, strict=True)), 18)

        same_plate(frame_pixels(out / "cover.jpg", 0))
        for frame in [0, 192]:
            with self.subTest(frame=frame):
                same_plate(frame_pixels(out / "excerpt.mp4", frame))
        self.assertFalse(frame_pixels(out / "excerpt.mp4", 193))
        self.assertGreater(
            sum(abs(a - b) for a, b in zip(frame_pixels(out / "excerpt.mp4", 1), expected, strict=True)), 90
        )

    def test_clip_tail_and_caption_at_eof(self):
        # Eight black/white stripes encode each source frame number, outside the caption area.
        stripes = [f"drawbox=x={i * 9}:y=0:w=9:h=ih:color=white:t=fill:enable='bitand(n,{1 << i})'" for i in range(8)]
        clip = self.root / "numbered.mp4"
        ff("-f", "lavfi", "-i", "color=black:s=72x128:r=24:d=9", "-vf", ",".join(stripes), "-an", clip)

        def markers(path):
            raw = ff(
                "-i",
                path,
                "-an",
                "-vf",
                "crop=iw:ih/4:0:0,scale=8:1:flags=area",
                "-fps_mode",
                "passthrough",
                "-pix_fmt",
                "gray",
                "-f",
                "rawvideo",
                "-",
            )
            return [sum((value > 128) << i for i, value in enumerate(raw[n : n + 8])) for n in range(0, len(raw), 8)]

        self.assertEqual(markers(clip), list(range(216)))
        self.card.update(duration=9, shots=[{"at": 0, "asset": clip.name}])
        self.script["excerpt"] = {"episode": "draft", "at": 0.041667, "duration": 8.666667}
        for label, length in [("clears", 8.95), ("through-eof", 9)]:
            with self.subTest(label=label):
                self.tone("line.wav", 650, length)
                self.card["lines"] = [{"at": 0, "speaker": "Meter", "text": "Count the frames.", "asset": "line.wav"}]
                out = self.render(label, flags=["--preview"])
                clean, caption = (out / f"film-{mode}.mp4" for mode in ("clean", "captioned"))
                for path, expected in [
                    (clean, range(216)),
                    (caption, range(216)),
                    (out / "excerpt.mp4", range(1, 209)),
                ]:
                    ids = markers(path)
                    self.assertEqual(len(ids), len(expected))
                    self.assertEqual([(a, b) for a, b in zip(ids, expected, strict=True) if a != b], [])
                    stream = json.loads(
                        run("ffprobe", "-v", "error", "-select_streams", "v", "-show_streams", "-of", "json", path)
                    )["streams"][0]
                    self.assertEqual(
                        int(stream["duration_ts"]) * Fraction(stream["time_base"]), Fraction(len(expected), 24)
                    )
                for frame in (0, 214, 215):
                    a, b = (frame_pixels(path, frame, "crop=834:300:96:1190,scale=180:64") for path in (clean, caption))
                    changed = sum(abs(v - w) > 40 for v, w in zip(a, b, strict=True))
                    if frame == 215 and label == "clears":
                        self.assertLess(changed, 20)
                    else:
                        self.assertGreater(changed, 100)

    def test_selected_downloads_become_an_independent_edit(self):
        downloads = self.root / "downloads"
        downloads.mkdir()
        bindings = {}
        for i, (name, approval) in enumerate(self.perms.items()):
            filename = f"selected result {i}{Path(name).suffix}"
            (self.root / name).rename(downloads / filename)
            bindings[name] = {**approval, "file": filename}
        self.card["shots"][0]["asset"] = "art/desk.png"
        bindings["art/desk.png"] = bindings.pop("desk.png")
        bindings["art/desk.png"]["model"] = "fixture-model"
        sheet = self.root / "cues.json"
        sheet.write_text(json.dumps(self.script))
        manifest = self.root / "bindings.json"
        stage = self.root / "edit"

        def import_files():
            manifest.write_text(json.dumps({"assets": bindings}))
            return subprocess.run(
                [str(ROOT / "ch"), "import-takes", sheet, manifest, "--downloads", downloads, "--out", stage],
                capture_output=True,
                text=True,
            )

        art = bindings["art/desk.png"]
        selected_file = art["file"]
        for invalid in ("../outside.png", "/outside.png", "file:outside.png", ".hidden.png"):
            with self.subTest(invalid=invalid):
                art["file"] = invalid
                self.assertNotEqual(import_files().returncode, 0)
                self.assertFalse(stage.exists())
        art["file"] = "outside.png"
        (downloads / "outside.png").symlink_to(sheet)
        self.assertNotEqual(import_files().returncode, 0)
        self.assertFalse(stage.exists())
        art["file"] = selected_file
        art["sha256"] = "0" * 64
        self.assertIn("selection hash", import_files().stderr)
        self.assertFalse(stage.exists())
        art.pop("sha256")
        art.pop("status")
        imported = import_files()
        self.assertEqual(imported.returncode, 0, imported.stderr)
        self.assertNotEqual(import_files().returncode, 0)
        permissions = stage / "permissions.json"
        ledger = json.loads(permissions.read_text())
        self.assertEqual(ledger["assets"]["art/desk.png"]["status"], "scratch")
        self.assertEqual(ledger["assets"]["art/desk.png"]["model"], art["model"])
        for name, original in self.perms.items():
            bound = "art/desk.png" if name == "desk.png" else name
            self.assertEqual(hash_file(stage / bound), original["sha256"])
            self.assertEqual(ledger["assets"][bound]["sha256"], original["sha256"])
        downloads.rename(self.root / "retired-downloads")
        manifest.unlink()
        sheet.unlink()
        cut = self.root / "cut"
        command: list[str | Path] = [ROOT / "ch", "assemble", stage / "script.json", "--out", cut]
        blocked = subprocess.run(command, capture_output=True, text=True)
        self.assertIn("Unapproved", blocked.stderr)
        self.assertFalse(cut.exists())
        ledger["assets"]["art/desk.png"]["status"] = "approved"
        permissions.write_text(json.dumps(ledger))
        run(*command)
        inventory = json.loads((cut / "inventory.json").read_text())
        self.assertEqual("approved", inventory["mode"])
        self.assertEqual(art["model"], inventory["sources"]["art/desk.png"]["model"])
        self.script["episodes"][0]["lines"][0]["at"] = 0.5
        (stage / "script.json").write_text(json.dumps(self.script))
        run(*command[:-1], self.root / "recut")
        self.assertIn("00:00:00,500", (self.root / "recut/film.srt").read_text())

    def test_pilot_excludes_unfinished_middle_cards(self):
        self.script["episodes"] += [
            {**self.card, "id": "unfinished", "shots": [{"at": 0, "asset": "unfinished.png"}]},
            {**self.card, "id": "finale"},
        ]
        self.script["teasers"] = [{**self.card, "id": "teaser"}]
        self.script["cover"] = {"episode": "unfinished", "at": 1.5}
        self.render("partial-release", error="requires --preview", flags=["--pilot"])
        pilot = self.render("pilot", flags=["--preview", "--pilot"])
        self.assertEqual({"draft", "finale"}, {p.name for p in (pilot / "shorts").iterdir()})
        self.assertTrue((pilot / "teasers/teaser/captioned.mp4").is_file())
        self.assertNotIn("unfinished.png", (pilot / "inventory.json").read_text())
        cover = frame_pixels(pilot / "cover.jpg", 0)
        first = frame_pixels(pilot / "shorts/draft/clean.mp4", 0)
        self.assertLess(max(abs(a - b) for a, b in zip(cover, first, strict=True)), 10)

    def test_timed_package_and_replacement(self):
        self.card["duration"] = 5
        self.card["lines"].append({"at": 3.25, "speaker": "Chime", "text": "Another answer.", "asset": "voice.mp3"})
        self.script["episodes"].append({**self.card, "id": "reverse"})
        self.script["teasers"] = [{**self.card, "id": "version-a"}]
        first = self.render("one")
        release = json.loads((first / "inventory.json").read_text())
        self.assertEqual("approved", release["mode"])
        self.assertIn("00:00:05,250 --> 00:00:05,650", (first / "film.srt").read_text())
        for filename, wanted in [("film-clean.mp4", 10), ("film-captioned.mp4", 10), ("review.mp4", 10)]:
            streams = json.loads(run("ffprobe", "-v", "error", "-show_streams", "-of", "json", first / filename))[
                "streams"
            ]
            self.assertEqual(
                ("h264", 1080, 1920, "24/1", str(wanted * 24)),
                tuple(streams[0][k] for k in ("codec_name", "width", "height", "r_frame_rate", "nb_frames")),
            )
            self.assertEqual("aac", streams[1]["codec_name"])
            ff("-i", first / filename, "-f", "null", "-")

        def pixels(version, t):
            return ff(
                "-ss",
                t,
                "-i",
                first / "shorts/draft" / f"{version}.mp4",
                "-frames:v",
                "1",
                "-vf",
                "crop=834:300:96:1190,scale=180:64",
                "-f",
                "rawvideo",
                "-pix_fmt",
                "gray",
                "-",
            )

        # A caption actually appears in the lower safe area only while its line plays.
        def difference(t):
            return sum(abs(a - b) > 40 for a, b in zip(pixels("clean", t), pixels("captioned", t), strict=True))

        self.assertGreater(difference("0.4"), 90)
        self.assertLess(difference("0.8"), 20)
        self.assertGreater(difference("3.5"), 90)
        self.assertLess(difference("4.7"), 20)
        self.assertIn("teasers/version-a/captioned.mp4", release["outputs"])
        self.tone("replacement.wav", 440, 0.65)
        self.perms["replacement.wav"] = {
            "status": "approved",
            "sha256": hash_file(self.root / "replacement.wav"),
            "credit": "Local PCM take",
        }
        self.card["lines"][0].update(at=0.3, text="A different ring.", asset="replacement.wav")
        second = self.render("two")
        updated = json.loads((second / "inventory.json").read_text())
        self.assertEqual(release["sources"]["desk.png"], updated["sources"]["desk.png"])
        self.assertNotEqual(release["outputs"]["film-clean.mp4"], updated["outputs"]["film-clean.mp4"])
        self.assertIn("00:00:00,300 --> 00:00:00,950\nA different ring.", (second / "film.srt").read_text())
        self.assertIn("A different ring.", (second / "read-through.txt").read_text())
