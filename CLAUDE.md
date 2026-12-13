# Working on A Claude Holiday

The active production entry point is `./ch assemble`. Read [the README](README.md) and [the local edit contract](docs/local-edit.md) before changing it. The owner supplies dialogue, permissions, source files and take selection. Keep real inputs and generated packages outside Git.

Run `.venv/bin/python -m unittest discover -s checks -v` for the active path. It builds local synthetic media with FFmpeg. The prior producer CLI and its contributor guide are available at `git show af29cf3:ch` and `git show af29cf3:CLAUDE.md`.
