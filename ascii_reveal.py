"""ascii-reveal — High-speed ASCII art & draw-in animation for any image or video.

Upgrades over standard per-cell blit loops:
  - Batched Pygame `screen.blits()` rendering (5-10x lower Python overhead)
  - Idle-skip once still-image reveal completes (`reveal >= 1.0`)
  - Optional CLAHE local contrast enhancement for crisp facial/object detail
  - Multiple character ramps (classic, detailed, block), themes & RGB color mode
  - Multiple reveal patterns (random scatter, radial center-out, wave, scanline)
  - Export current ASCII frame to `.txt`
"""

import argparse
import os
import sys
import cv2
import numpy as np
import pygame

RAMPS = {
    "classic": " .:-=+*#%@",
    "detailed": " .'`^\",:;Il!i><~+_-?][}{1)(|/tfjrxnuvczXYUJCLQ0OZmwqpdbkhao*#MW&8%B@$",
    "block": " ░▒▓█",
}

THEMES = {
    "warm": ((5, 5, 20), (240, 220, 205)),
    "matrix": ((2, 12, 6), (92, 255, 138)),
    "cyan": ((4, 10, 22), (125, 232, 255)),
    "amber": ((14, 9, 3), (255, 190, 92)),
    "mono": ((10, 10, 12), (242, 242, 245)),
}

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tiff"}


def build_appear_map(rows: int, cols: int, mode: str) -> np.ndarray:
    if mode == "random":
        return np.random.default_rng(7).random((rows, cols))
    yy, xx = np.mgrid[0:rows, 0:cols]
    ny = yy / max(rows - 1, 1)
    nx = xx / max(cols - 1, 1)
    if mode == "scan":
        return ny
    if mode == "wave":
        return (nx * 0.7 + ny * 0.3)
    if mode == "radial":
        dist = np.sqrt((nx - 0.5) ** 2 + (ny - 0.5) ** 2)
        return dist / max(dist.max(), 1e-6)
    return np.random.default_rng(7).random((rows, cols))


def enhance_gray(gray: np.ndarray, use_clahe: bool, invert: bool) -> np.ndarray:
    if use_clahe:
        clahe = cv2.createCLAHE(clipLimit=2.2, tileGridSize=(8, 8))
        gray = clahe.apply(gray)
    if invert:
        gray = 255 - gray
    return gray


def find_video_box(path: str):
    cap = cv2.VideoCapture(path)
    y0 = x0 = 10 ** 9
    y1 = x1 = 0
    n = 0
    while True:
        ok, f = cap.read()
        if not ok:
            break
        if n % 20 == 0:
            g = cv2.cvtColor(f, cv2.COLOR_BGR2GRAY)
            ys, xs = np.where(g > 12)
            if len(ys):
                y0, y1 = min(y0, int(ys.min())), max(y1, int(ys.max()))
                x0, x1 = min(x0, int(xs.min())), max(x1, int(xs.max()))
        n += 1
    cap.release()
    if y1 <= y0 or x1 <= x0:
        raise RuntimeError(f"Could not read non-empty frames from {path}")
    return y0, y1 + 1, x0, x1 + 1


def load_frames(path: str, cols: int, ramp: str, clahe: bool, invert: bool, gamma: float, hide_blackouts: bool):
    ext = os.path.splitext(path)[1].lower()
    if ext in IMAGE_EXTS:
        img = cv2.imread(path)
        if img is None:
            raise FileNotFoundError(f"Could not load image: {path}")
        h, w = img.shape[:2]
        rows = max(1, int(cols * (h / w) * 0.5))
        gray = enhance_gray(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), clahe, invert)
        small = cv2.resize(gray, (cols, rows), interpolation=cv2.INTER_AREA).astype(np.float32)
        rgb = cv2.cvtColor(cv2.resize(img, (cols, rows), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2RGB)
        lo, hi = np.percentile(small, 2), np.percentile(small, 98)
        norm = np.clip((small - lo) / max(hi - lo, 1.0), 0.0, 1.0) ** gamma
        idx = np.rint(norm * (len(ramp) - 1)).astype(np.int32)
        return [idx], [rgb], 30.0, rows, True

    y0, y1, x0, x1 = find_video_box(path)
    rows = max(1, int(cols * (y1 - y0) / (x1 - x0) * 0.5))
    cap = cv2.VideoCapture(path)
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    raw_gray, raw_rgb, bright = [], [], []
    while True:
        ok, f = cap.read()
        if not ok:
            break
        crop = f[y0:y1, x0:x1]
        gray = enhance_gray(cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY), clahe, invert)
        bright.append(float(gray.mean()))
        small = cv2.resize(gray, (cols, rows), interpolation=cv2.INTER_AREA).astype(np.float32)
        rgb = cv2.cvtColor(cv2.resize(crop, (cols, rows), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2RGB)
        raw_gray.append(small)
        raw_rgb.append(rgb)
    cap.release()

    med = np.median(bright) if bright else 0.0
    dark = np.array(bright) < med * 0.4
    sample = [r for r, d in zip(raw_gray, dark) if not d] or raw_gray
    # Sample up to 60 frames for fast percentile estimation
    step = max(1, len(sample) // 60)
    stacked = np.stack(sample[::step])
    lo, hi = np.percentile(stacked, 2), np.percentile(stacked, 98)

    frames, rgbs, last_idx, last_rgb = [], [], None, None
    for g, rgb, is_dark in zip(raw_gray, raw_rgb, dark):
        if hide_blackouts and is_dark and last_idx is not None:
            frames.append(last_idx)
            rgbs.append(last_rgb)
            continue
        norm = np.clip((g - lo) / max(hi - lo, 1.0), 0.0, 1.0) ** gamma
        last_idx = np.rint(norm * (len(ramp) - 1)).astype(np.int32)
        last_rgb = rgb
        frames.append(last_idx)
        rgbs.append(last_rgb)
    return frames, rgbs, fps, rows, False


def export_ascii_txt(idx: np.ndarray, ramp: str, out_path: str):
    lines = ["".join(ramp[k] for k in row) for row in idx]
    with open(out_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print(f"Exported ASCII art to {out_path}")


def main():
    p = argparse.ArgumentParser(description="High-speed ASCII art & draw-in animation for any image or video.")
    default_src = os.path.join(os.path.dirname(os.path.abspath(__file__)), "examples", "eyes.jpg")
    p.add_argument("source", nargs="?", default=default_src, help="Path to any image or video file")
    p.add_argument("--cols", type=int, default=110, help="ASCII characters per row (default: 110)")
    p.add_argument("--font-size", type=int, default=11, help="Font size in px (default: 11)")
    p.add_argument("--intro", type=float, default=4.0, help="Draw-in reveal duration in seconds (default: 4.0)")
    p.add_argument("--ramp", choices=list(RAMPS.keys()), default="classic", help="Character ramp preset")
    p.add_argument("--theme", choices=list(THEMES.keys()), default="warm", help="Color theme")
    p.add_argument("--reveal", choices=["random", "radial", "wave", "scan"], default="random", help="Reveal pattern")
    p.add_argument("--color", action="store_true", help="Use original source RGB colors per character")
    p.add_argument("--clahe", action="store_true", help="Apply adaptive local contrast (CLAHE)")
    p.add_argument("--invert", action="store_true", help="Invert brightness mapping")
    p.add_argument("--gamma", type=float, default=1.0, help="Gamma curve (<1 brightens, >1 deepens shadows)")
    p.add_argument("--export", metavar="FILE.txt", help="Export first frame to a .txt file and exit")
    args = p.parse_args()

    ramp = RAMPS[args.ramp]
    frames, rgbs, fps, rows, is_static = load_frames(
        args.source, args.cols, ramp, args.clahe, args.invert, args.gamma, True
    )

    if args.export:
        export_ascii_txt(frames[0], ramp, args.export)
        return

    bg, ink = THEMES[args.theme]
    pygame.init()
    font = pygame.font.SysFont("consolas,menlo,dejavusansmono", args.font_size)
    cw, ch = font.size("M")[0], font.get_linesize()
    screen = pygame.display.set_mode((args.cols * cw, rows * ch))
    pygame.display.set_caption(f"ASCII Reveal — {os.path.basename(args.source)}")

    glyphs = [font.render(c, True, ink).convert_alpha() for c in ramp]
    pos_x = np.arange(args.cols) * cw
    pos_y = np.arange(rows) * ch
    grid_x, grid_y = np.meshgrid(pos_x, pos_y)
    appear = build_appear_map(rows, args.cols, args.reveal)

    clock = pygame.time.Clock()
    start = pygame.time.get_ticks()
    paused = False
    paused_at = 0
    f_idx = 0
    settled = False
    running = True

    while running:
        for e in pygame.event.get():
            if e.type == pygame.QUIT:
                running = False
            elif e.type == pygame.KEYDOWN:
                if e.key == pygame.K_ESCAPE:
                    running = False
                elif e.key == pygame.K_r:
                    start = pygame.time.get_ticks()
                    paused = False
                    settled = False
                elif e.key == pygame.K_SPACE:
                    if not paused:
                        paused = True
                        paused_at = pygame.time.get_ticks()
                    else:
                        start += pygame.time.get_ticks() - paused_at
                        paused = False
                elif e.key == pygame.K_s:
                    export_ascii_txt(frames[f_idx], ramp, "ascii-reveal-snapshot.txt")

        if paused or (is_static and settled):
            clock.tick(30)
            continue

        t = (pygame.time.get_ticks() - start) / 1000.0
        reveal = 1.0 if args.intro <= 0 else min(1.0, t / args.intro)
        f_idx = 0 if is_static else int(t * fps) % len(frames)
        idx = frames[f_idx]
        mask = (idx > 0) & (appear <= reveal)
        rs, cs = np.where(mask)

        screen.fill(bg)
        if args.color:
            rgb = rgbs[f_idx]
            blit_list = [
                (font.render(ramp[int(idx[r, c])], True, tuple(int(v) for v in rgb[r, c])), (int(grid_x[r, c]), int(grid_y[r, c])))
                for r, c in zip(rs, cs)
            ]
        else:
            blit_list = [
                (glyphs[int(idx[r, c])], (int(grid_x[r, c]), int(grid_y[r, c])))
                for r, c in zip(rs, cs)
            ]

        if blit_list:
            screen.blits(blit_list, doreturn=False)
        pygame.display.flip()

        if is_static and reveal >= 1.0:
            settled = True
        clock.tick(fps)

    pygame.quit()


if __name__ == "__main__":
    main()
