# The local edit

The cue sheet is the edit. Use UTF-8 JSON and filenames relative to the sheet. The ordered `episodes` array is the film. The optional `teasers` array uses the same episode format and stays outside the film.

```json
{
  "title": "Sample",
  "episodes": [{
    "id": "opening",
    "title": "The desk",
    "duration": 25,
    "shots": [
      {"at": 0, "asset": "art/desk.jpg"},
      {"at": 8.5, "asset": "art/insert.mp4"},
      {"at": 15, "asset": "art/note.png", "text": "Table for two?"}
    ],
    "lines": [
      {"at": 1.5, "speaker": "Reader", "text": "A table, please.", "asset": "voice/table.mp3"}
    ],
    "sfx": [{"at": 5, "asset": "audio/bell.wav", "gain_db": -14}],
    "music": "audio/piano.m4a"
  }],
  "excerpt": {"episode": "opening", "at": 8, "duration": 10},
  "credits": "Approved credit line",
  "launch_copy": "Approved announcement"
}
```

Use a unique episode ID made of letters, numbers, underscores and hyphens. Express timing in seconds. Each episode ends on a 24 fps frame. The first shot begins at zero. Subsequent shots cut on the nearest frame. Compose PNG, JPEG, WebP, MP4 or MOV for a vertical frame. Other aspect ratios fit inside it with dark margins. Clips begin at their first frame, play without their original sound and hold the last frame if short. Optional shot text is centered lettering for a deliberately blank prop.

Trim each voice take (MP3, WAV or M4A) to a single performance, including its natural breath. Set its start with `at`. A replacement take changes the caption end to match its decoded length. The other starts are authored beats. The edit rejects overlapping voices or speech that crosses the end of the card. Move a start in the sheet when a new performance needs a different pause. The burn-in uses up to three lines of warm off-white text with an outline and leaves the bottom 22% and rightmost 14% clear. Split longer material at a phrase boundary.

Music plays once from zero, with a short entrance and a soft fade over the final 1.1 seconds of the bed. SFX can overlap speech. Each source is peak-normalized before mixing. Dialogue targets −4 dBFS, music −23 dBFS and effects −14 dBFS by default. The optional `gain_db` on an effect sets its target peak. A limiter catches summed peaks. Listen on a phone to check the balance.

### Select and clear sources

Place `permissions.json` beside the script. Keep it private along with approved source files. Each referenced filename needs a matching entry.

```json
{
  "assets": {
    "art/desk.jpg": {
      "sha256": "<64 lowercase hexadecimal characters>",
      "status": "approved",
      "credit": "Creator and permission for this use"
    }
  }
}
```

Obtain the checksum with `shasum -a 256 path/to/file`. Mark a file approved only after the owner has selected the take, checked the performance against the line, and cleared the rights. Mark substitutes and unselected takes scratch. The release command checks the bytes against the decision, rejects missing or inaudible audio, solid scratch plates and the bundled demo. Recognizing an unmarked artistic substitute or a wrong spoken line requires listening and reviewing the image. Preview allows scratch sources and marks the inventory accordingly.

### Optional generation and reuse

Generation is a separate owner-operated step. The edit requires no provider tooling. Use the Personal fal connector for any explicitly budgeted generation. Keep a private cache alongside inputs. Before submitting, record the model, prompt/settings and reference hashes as a fingerprint in a local ledger. Reuse an existing selected file for the same fingerprint. For a new attempt record its authorization, quoted maximum cost, request ID, pending status and attempt number. Reconcile a pending or uncertain request before retrying. Record the actual charge and final status, including rejected attempts.

The production handoff uses these fal model IDs. Record the exact ID in the selection when available.

| Material | Model |
| --- | --- |
| Still and reference edit | `google/nano-banana-3`, `google/nano-banana-3/edit` |
| Moving insert | `alibaba/happy-wan/prime/image-to-video` |
| Speaking portrait | `heygen/avatar-6/image-to-video` |
| Voice take | `fal-ai/elevenlabs/tts/eleven-v3` |
| Score | `elevenlabs/music/v2.5` |
| Sound effect | `fal-ai/elevenlabs/sound-effects/v2` |

Download the selected files into one private folder through the connector or an isolated downloader. Keep their original filenames. In a private `bindings.json`, map each cue filename to the downloaded file and its permission credit. A file may appear in several shots without a second binding. For example, a sheet that uses one still and one voice needs these two bindings.

```json
{
  "assets": {
    "art/desk.png": {
      "file": "batch-07/result-3.png",
      "model": "google/nano-banana-3",
      "credit": "AI-generated still, owner-cleared for this cut",
      "status": "approved",
      "sha256": "<approved take checksum>"
    },
    "voice/table.wav": {
      "file": "batch-09/result-1.wav",
      "model": "fal-ai/elevenlabs/tts/eleven-v3",
      "credit": "Voice audition awaiting owner approval"
    }
  }
}
```

```sh
./ch import-takes script.json bindings.json --downloads /private/downloads --out /private/edit-01
./ch assemble /private/edit-01/script.json --preview --out /private/preview-01
```

Import copies the sheet and selected bytes into a fresh input folder, assigns the cue filenames and writes the actual SHA-256 hashes to `permissions.json`. Bindings must match the sheet. Use ordinary relative paths under the download directory and the same media format as the cue. Inputs stay local and the source downloads remain untouched.

For a first audition, omit `status` and `sha256` to import as scratch. Review the staged bytes, then set each cleared entry's status to `approved` in the private permissions file and record its credit. To repeat an approved import, carry its status, credit and checksum into that binding. A mismatched checksum stops the import before it publishes a folder. Keep the completed input folder for re-cuts. Update timings or captions in its script and rerun `./ch assemble` to a fresh destination. Assembly needs neither the original downloads nor the connector. For a new source take, update its binding and import a fresh folder. Keep private receipts, signed links and credentials outside Git.

### Watch and check

Each dialogue cue needs a visible frame. A take shorter than a frame can use the frame containing it. Give consecutive short replies distinct frames. Line breaks in dialogue become spaces in captions and the read-through. Credits and launch copy retain their authored paragraphs.

Choose excerpt starts and durations on the 24 fps grid. A cover can be selected at any time within a card and uses the frame visible at that instant.

For a pilot, use the same cue sheet with `--preview --pilot`. This selects the first and last main episodes and all teasers. The middle episodes can reference unfinished media. Select the finale for the excerpt. A cover from an omitted card falls back to the opening frame.

```sh
./ch assemble /path/to/inputs/script.json --preview --pilot --out /path/to/pilot-01
```

Open `review.mp4` for the opening, optional 8–12 second excerpt, then the teaser variants in cue-sheet order. Put variants in `teasers` with distinct IDs. Compare the ordered takes against their named files. Check the pause, face and wardrobe continuity, clean last frame, lettering at phone size, then repeat muted. The read-through and all captions use the same authored lines.

| Output | Contents |
| --- | --- |
| `shorts/<id>/`, `teasers/<id>/` | Clean MP4, burned-in MP4 and local SRT |
| `film-clean.mp4`, `film-captioned.mp4`, `film.srt` | Main episodes in order with continuous captions |
| `review.mp4`, optional `excerpt.mp4` | Comparison reel and selected captioned excerpt |
| `cover.jpg` | Opening clean frame, or the authored selection in top-level `"cover": {"episode":"opening","at":3}` |
| `read-through.txt`, `credits.txt`, optional `launch.txt` | Performance text, source acknowledgements and supplied launch copy |
| `inventory.json` | Preview/approved mode, input checksums, permissions credits and output checksums |

Every MP4 uses 1080 × 1920, 24 fps, H.264 and stereo AAC. A new destination becomes visible after a successful edit. Keep builds outside the checkout. There is no upload or publication step.
