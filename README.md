# A Claude Holiday

Holly asks the AI concierge at the Evergreen Inn for help with a Christmas invitation. Claude has a way with words. He’s terrible at taking a hint.

John Swords’ 2026 Christmas rom-com runs 100 seconds, in four 25-second scenes. The cut is private. There’s no public screening link yet.

## Leave a note at the desk

What would you write on the napkin? Save the [blank linen](demo/linen.png) and write your reply with the markup tool on your phone.

For the four-second movie version, change “Table for two?” in the [cue sheet](demo/napkin.json). The desk bell gets the last word. From the project folder, with uv, FFmpeg (including ffprobe and libx264) and a Unicode font installed, run these commands. Choose a fresh output folder each time.

```sh
uv sync --locked --no-dev --python 3.12
./ch assemble demo/napkin.json --preview --out ../napkin-remix
```

Open `../napkin-remix/review.mp4` to see your note. The [maker guide](docs/local-edit.md) explains how to cut your own footage and add captions.

The editor and original demo art and bell are available under the [MIT license](LICENSE). The film’s performances, music and production art stay private. For the first version of the project, visit the [2025 archive](docs/2025.md).
