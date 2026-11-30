# Weeablo

A PS1 *Diablo* mod with English text, Japanese voices, and quality-of-life improvements.

## What's in it

- **Japanese voices, English text** (all from the Japanese disc)
- **Blood Knights back on level 16** alongside Advocates and Diablo
- **Perks** — 1 point every even level through 24 (12 total) for class/shared perks and a level-24 ability
- **19 extra unique rings & amulets** adapted for PS1 *Diablo*
- **Griswold's Shared Storage** (10 × 4 stash shared on the same memory card) and **8,000** gold stacks. Storage checks the card when you open it after restoring an emulator state.
- **Keep quest uniques** when importing a character into a new game

## Install

Use your original **Japanese PS1 disc (`SLPS-01416`)** as a single raw MODE2/2352 `.bin`, or your verified **Weeablo 0.1.3** BIN for a direct upgrade. The installer requires Python 3.11+, `xdelta3`, and ~1 GB free space.

```sh
# macOS: brew install xdelta | Debian/Ubuntu: sudo apt install xdelta3
# Windows: put xdelta3.exe on PATH and use `py -3`
python3 patcher.py "Diablo (Japan).bin"
```

Load **`Weeablo/Weeablo.cue`** in your emulator (on Onion OS, copy the `Weeablo` folder to `Roms/PS/` and refresh ROMs). Your original `.bin` stays untouched. Use `--output "Folder"` to pick a different output folder.

- Input SHA-256: `ce91d48da5b561b7c148fb08245401ded1948408b9e748e6d8495ee5d304c630`

## Saves

Back up your memory card first. Existing Japanese PS1 saves should carry over (point your emulator at a copy of your old `.srm` if it names cards by disc). Don't take characters holding new jewelry back into an unmodded build.

When updating, save your character or game to its memory card before changing discs. Load that native save in the new version and create a fresh emulator state. If Griswold shows **Card unavailable**, check that the same card is mounted and press Circle to retry.

## Thanks

Built on the [PSX Diablo Decompilation Project](https://github.com/diabpsx/psx_decomp). Thanks to [Diablo 1 HD Mod](https://mod.diablo.noktis.pl/unique-items/unique-jewelry/) for the jewelry inspiration and [Onion OS](https://github.com/OnionUI/Onion) for the Miyoo setup.

[Changelog](CHANGELOG.md)
