# Maker guide

## How we made it

We played the Christmas romance straight and let the AI satire land in the pauses. Holly has a real invitation to write. Claude is the concierge, Cody keeps the inn, Sonny works the bell desk and Astra is the star. Reference stills kept the faces and rooms consistent. Recording the voices separately let us hold on a reaction after the other person finished speaking.

For this film we used Nano Banana 3, HappyWan Prime and HeyGen Avatar 6 for pictures and movement, and ElevenLabs v3, Eleven Music v2.5 and Sound Effects v2 for sound, via fal. You can make a cut with your own local pictures and recordings without an account.

## Try a two-file edit

From the project root, use uv, FFmpeg (with ffprobe and libx264) and a Unicode font such as Arial or DejaVu Sans. The Debian and Ubuntu media packages are `ffmpeg` and `fonts-dejavu-core`. Set up the editor and create a folder beside the checkout for your work.

```sh
uv sync --locked --no-dev --python 3.12
mkdir -p ../holiday-work
```

The [napkin cue sheet](../demo/napkin.json) already names both inputs. Its single shot displays `linen.png` for four seconds. At 2.1 seconds, its single line plays `bell.mp3` with the caption “[A bell rings.]”. Each scene needs at least one audible performance in `lines`. A sound with a descriptive caption works, as it does here.

The two source files are in `demo/`. Save this as `../holiday-work/bindings.json`. Each key is a filename in the cue sheet, and `file` is the filename under the source directory. Bindings without an approval status import as scratch.

```json
{
  "assets": {
    "linen.png": {"file": "linen.png", "credit": "Original project demo illustration"},
    "bell.mp3": {"file": "bell.mp3", "credit": "Original project demo bell"}
  }
}
```

```sh
./ch import-takes demo/napkin.json ../holiday-work/bindings.json --downloads demo --out ../holiday-work/napkin-edit
./ch assemble ../holiday-work/napkin-edit/script.json --preview --out ../holiday-work/napkin-preview
```

Open `../holiday-work/napkin-preview/review.mp4`. In `napkin-edit/`, import placed a copy of the script, both named files and a generated `permissions.json` with the actual SHA-256 of each file. Change the shot text in that copy of the script and choose a fresh output folder to try another note.

## Make a release with your own takes

Use an image you made or cleared and an audible recording you can use. For the same four-second edit, put your own PNG and MP3 in `../holiday-work/my-takes/`. The MP3 must fit between 2.1 and 4 seconds. Copy the napkin cue sheet to `../holiday-work/my-script.json` and change the shot text, speaker and caption for your performance. Copy the bindings to `../holiday-work/my-bindings.json`. Keep the two cue keys, set each `file` to its actual source filename, and replace each demo credit with the appropriate creator and permission.

```sh
./ch import-takes ../holiday-work/my-script.json ../holiday-work/my-bindings.json --downloads ../holiday-work/my-takes --out ../holiday-work/my-edit
./ch assemble ../holiday-work/my-edit/script.json --preview --out ../holiday-work/my-preview
```

Watch the preview and listen to each take. Once you have selected and cleared both, change their `status` values from `scratch` to `approved` in `../holiday-work/my-edit/permissions.json`, keeping the generated hashes. Then run the release check.

```sh
./ch assemble ../holiday-work/my-edit/script.json --out ../holiday-work/my-cut
```

Release assembly verifies the approved bytes and rejects the bundled demo image and bell, even if renamed. For a replacement take, import to a new folder and review it there. Keep your input package, permissions and outputs private until you are ready to share.

## Plan a longer edit

Use a unique episode ID made of letters, numbers, underscores and hyphens. Express timing in seconds. Each episode ends on a 24 fps frame. The first shot begins at zero. Subsequent shots cut on the nearest frame. Compose PNG, JPEG, WebP, MP4 or MOV for a vertical frame. Other aspect ratios fit inside it with dark margins. Clips begin at their first frame, play without their original sound and hold the last frame if short. Optional shot text is centered lettering for a deliberately blank prop.

Trim each voice take (MP3, WAV or M4A) to a single performance, including its natural breath. Set its start with `at`. A replacement take changes the caption end to match its decoded length. The other starts are authored beats. The edit rejects overlapping voices or speech that crosses the end of the card. Move a start in the sheet when a new performance needs a different pause. The burn-in uses up to three lines of warm off-white text with an outline and leaves the bottom 22% and rightmost 14% clear. Split longer material at a phrase boundary.

An optional `music` filename supplies the bed. Put timed effects in `sfx` with `at` and `asset`. Music plays once from zero, with a short entrance and a soft fade over the final 1.1 seconds of the bed. SFX can overlap speech. Each source is peak-normalized before mixing. Dialogue targets −4 dBFS, music −23 dBFS and effects −14 dBFS by default. The optional `gain_db` on an effect sets its target peak. A limiter catches summed peaks. Listen on a phone to check the balance.

The `episodes` array gives the main scenes in playback order. An optional `teasers` array uses the same scene format and stays outside the film. Each dialogue cue needs a visible frame. Give consecutive short replies distinct frames. For an excerpt, set `"excerpt": {"episode": "opening", "at": 8, "duration": 10}` using a main scene ID and a range that fits the scene. Choose a start and duration on the 24 fps grid.

For a pilot, add `--preview --pilot` to the assembly command on a sheet with at least two main scenes. It builds the opening, finale and all teasers. An authored excerpt must fit a retained main scene. A cover from an omitted scene falls back to the opening frame.

## Watch the edit

Open `review.mp4` for the opening, optional 8–12 second excerpt, then teaser variants in order. Watch once with sound and once muted to check the reaction cuts and captions.

| Output | Contents |
| --- | --- |
| `shorts/<id>/`, `teasers/<id>/` | Clean MP4, burned-in MP4 and local SRT |
| `film-clean.mp4`, `film-captioned.mp4`, `film.srt` | Main episodes in order with continuous captions |
| `review.mp4`, optional `excerpt.mp4` | Comparison reel and selected captioned excerpt |
| `cover.jpg` | Opening clean frame, or the authored selection in top-level `"cover": {"episode":"opening","at":3}` |
| `read-through.txt`, `credits.txt`, optional `launch.txt` | Performance text, source acknowledgements and supplied launch copy |
| `inventory.json` | Preview/approved mode, input checksums, permissions credits and output checksums |

Every MP4 uses 1080 × 1920, 24 fps, H.264 and stereo AAC. A new destination becomes visible after a successful edit. Keep builds outside the checkout. Assembly stays local.

## If the edit stops

- **Missing tool or font.** Check that `ffmpeg -version` and `ffprobe -version` work in your shell. Install a Unicode TrueType font if lettering fails.
- **Unapproved asset or changed hash.** Listen to or view the exact replacement, check permission and record its SHA-256. Use `--preview` while auditioning.
- **Speech or captions overrun a scene.** Shorten the take or move its start, then check the cut with sound and again muted.
- **Destination exists.** Keep the earlier edit and choose a new folder. The editor publishes a complete folder only after its checks pass.
