# Working on A Claude Holiday

Read the [film introduction](README.md) and [maker guide](docs/local-edit.md). Keep real performances, scripts, permissions and generated packages outside Git. The two original media files in `demo/` serve both the napkin remix and the release check for stand-ins.

Run `make check` from the project root with uv, FFmpeg, ffprobe and the fonts described in the maker guide. The live tests invoke `./ch` and assemble synthetic media in temporary directories.
