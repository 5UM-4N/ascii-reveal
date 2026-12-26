# ascii-reveal

High-speed ASCII art and draw-in animation engine for **any image or video** — available as a zero-dependency Web Canvas app and an accelerated Python/Pygame CLI.

- **Live Demo:** https://5um-4n.github.io/ascii-reveal/

## Upgrades Over Naive Per-Cell Loops

| Area | What Changed | Impact |
| :--- | :--- | :--- |
| **Web Canvas Speed** | Pre-renders each ramp character into an offscreen glyph sprite and blits with `drawImage()` instead of calling `fillText()` thousands of times per frame; stops the render loop automatically once a still image settles | **5–10× faster frame rendering** and **0% idle CPU** after reveal |
| **Python / Pygame Speed** | Batches character draws with `screen.blits()` + precomputed NumPy coordinate grids and samples up to 60 video frames for percentile contrast | Cuts Python loop overhead dramatically on high-density grids |
| **Any Image or Video** | Drag & drop or pass any `.jpg`, `.png`, `.webp`, `.mp4`, `.mov`, or `.webm` | Works for portraits, logos, anime, landscapes, or videos |
| **Visual Quality** | Optional **CLAHE** local contrast enhancement (`--clahe`), gamma curve, brightness inversion, **Original RGB Color** mode, plus **Classic / Detailed / Block** ramps | Crisp detail even on low-contrast or dark-on-light images |
| **Reveal & Export** | **Random Scatter**, **Radial Center**, **Diagonal Wave**, and **Top-to-Bottom Scan** reveals; export to `.txt` or `.png` | Instant shareable ASCII output |

## Quick Start (Web)

Open `index.html` directly in any browser (zero build step, zero server required) or use the live app at https://5um-4n.github.io/ascii-reveal/.

## Quick Start (Python CLI)

```bash
pip install -r requirements.txt
python3 ascii_reveal.py examples/eyes.jpg
```

### Useful CLI Options

```bash
# Detailed character ramp + radial reveal + local contrast boost
python3 ascii_reveal.py path/to/photo.png --cols 140 --ramp detailed --reveal radial --clahe

# Preserve original RGB colors on a video
python3 ascii_reveal.py path/to/clip.mp4 --color --theme mono

# Export ASCII text directly without opening a window
python3 ascii_reveal.py path/to/logo.png --invert --export out.txt
```

Press **`R`** anytime to replay the draw-in animation, **`Space`** to pause/resume, **`S`** to save the current frame as `ascii-reveal-snapshot.txt`, or **`Esc`** to quit.

## Attribution

Inspired by [`Biswajit-sahoo-code/Py-animation` (`ASCII eyes`)](https://github.com/Biswajit-sahoo-code/Py-animation/tree/main/ASCII%20eyes).

## License

MIT — see [`LICENSE`](LICENSE).
