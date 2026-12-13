# A Claude Holiday

A holiday rom-com told in illustrated cards. The inn has good linen. What would you write on the napkin?

![Blank folded linen on the inn desk](demo/linen.png)

### Make a napkin remix

Open [the four-second cue sheet](demo/napkin.json) and change “Table for two?” to your reply. The included desk bell provides the answer. The picture is also a blank card you can save and letter by hand.

Install Python 3.11+, FFmpeg with ffprobe and libx264, and a Unicode TrueType font (Arial or DejaVu Sans). Set up the lettering dependency once, using Python 3.12 if available.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-edit.txt
```

Build into a fresh directory.

```sh
./ch assemble demo/napkin.json --preview --out ../napkin-remix
```

Open `review.mp4` to watch, `film-clean.mp4` to add your own captions, or `film.srt` for the timed text. The illustration and synthesized bell are original demo assets covered by the [project license](LICENSE).

### Assemble an approved cut

Place the performances, art, cue sheet and permissions file together in a private directory. Choose a fresh destination for each cut.

```sh
./ch assemble /path/to/inputs/script.json --out /path/to/cut-01
```

The [edit guide](docs/local-edit.md) covers timing, approvals, optional generation, the review reel and deliverables. Assembly reads local files and works offline after setup. Owner-supplied film art, performances and music stay in the private source package.

### Earlier editions

The 2025 recipes, scripts and production notes are historical material. Read the former workflow with `git show af29cf3:README.md` and the earlier finale with `git show 02e09dd:episodes/ep11_platform_agnostic/episode.yaml`.
