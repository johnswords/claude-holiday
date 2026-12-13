"""Real media tests for the normal ch entry point. All production inputs here are synthetic."""

import hashlib
import json
import shutil
import subprocess
import tempfile
import unittest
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
        self.perms = {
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
            self.assertFalse(output.exists())
        else:
            self.assertEqual(0, result.returncode, result.stderr)
        return output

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

    def test_pilot_excludes_unfinished_middle_cards(self):
        self.script["episodes"] += [
            {**self.card, "id": "unfinished", "shots": [{"at": 0, "asset": "unfinished.png"}]},
            {**self.card, "id": "finale"},
        ]
        self.script["teasers"] = [{**self.card, "id": "teaser"}]
        self.render("partial-release", error="requires --preview", flags=["--pilot"])
        pilot = self.render("pilot", flags=["--preview", "--pilot"])
        self.assertEqual({"draft", "finale"}, {p.name for p in (pilot / "shorts").iterdir()})
        self.assertTrue((pilot / "teasers/teaser/captioned.mp4").is_file())
        self.assertNotIn("unfinished.png", (pilot / "inventory.json").read_text())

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
