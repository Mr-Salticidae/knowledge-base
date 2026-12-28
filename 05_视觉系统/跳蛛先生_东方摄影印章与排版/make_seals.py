"""
「跳蛛先生」古法金石做旧印章生成器（V2）
==========================================
工艺：传统古印篆体（HGDGY）+ 多边形刀刻敲边石崩 + 弹性非线性微形变 + 宣纸石花飞白肌理
用法：
    python make_seals.py
默认输出 6 枚透明 PNG 印章及亮/暗底对比总览图到同级 `seals/` 目录。
"""
import os
from pathlib import Path
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

BASE_DIR = Path(__file__).resolve().parent
OUT_DIR = BASE_DIR / "seals"
OUT_DIR.mkdir(parents=True, exist_ok=True)


def find_font(*candidates: str) -> str:
    win_fonts = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"
    local_fonts = Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "Windows" / "Fonts"
    for name in candidates:
        for folder in (local_fonts, win_fonts):
            p = folder / name
            if p.is_file():
                return str(p)
    raise FileNotFoundError(f"Font not found in Windows font dirs: {candidates}")


FONT_SEAL = find_font("HGDGY_CNKI.TTF", "HGWT_CNKI.TTF", "STLITI.TTF")
FONT_LABEL = find_font("SourceHanSansCN-Light.otf", "msyhl.ttc", "msyh.ttc")

# 古法西泠朱砂（低饱和沉稳，杜绝高饱和大红贴纸感）
CINNABAR = (178, 44, 36)


def multi_scale_noise(h: int, w: int, seed: int = 42) -> np.ndarray:
    rng = np.random.default_rng(seed)
    n1 = cv2.resize(rng.random((max(3, h // 48 + 2), max(3, w // 48 + 2)), dtype=np.float32), (w, h), interpolation=cv2.INTER_CUBIC)
    n2 = cv2.resize(rng.random((max(3, h // 18 + 2), max(3, w // 18 + 2)), dtype=np.float32), (w, h), interpolation=cv2.INTER_CUBIC)
    n3 = cv2.resize(rng.random((max(3, h // 7 + 2), max(3, w // 7 + 2)), dtype=np.float32), (w, h), interpolation=cv2.INTER_CUBIC)
    n4 = cv2.resize(rng.random((max(3, h // 3 + 2), max(3, w // 3 + 2)), dtype=np.float32), (w, h), interpolation=cv2.INTER_LINEAR)
    n = 0.36 * n1 + 0.32 * n2 + 0.20 * n3 + 0.12 * n4
    return np.clip((n - n.min()) / (n.max() - n.min() + 1e-6), 0.0, 1.0)


def organic_warp(mask_u8: np.ndarray, strength: float = 4.8, seed: int = 7) -> np.ndarray:
    """非线性平滑微形变，消除电脑矢量直线感。"""
    h, w = mask_u8.shape
    dx = (multi_scale_noise(h, w, seed=seed) - 0.5) * 2.0 * strength
    dy = (multi_scale_noise(h, w, seed=seed + 17) - 0.5) * 2.0 * strength
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    map_x = np.clip(xx + dx, 0, w - 1)
    map_y = np.clip(yy + dy, 0, h - 1)
    return cv2.remap(mask_u8, map_x, map_y, interpolation=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=0)


def chisel_rim_chips(mask_u8: np.ndarray, border_px: int, seed: int = 99, num_chips: int = 15, style: str = "zhuwen") -> np.ndarray:
    """沿外缘模拟手工敲边石崩与古印自然破框断墨。"""
    h, w = mask_u8.shape
    out = mask_u8.copy()
    rng = np.random.default_rng(seed)

    for _ in range(num_chips):
        side = int(rng.integers(0, 4))
        rx = int(rng.integers(max(6, border_px // 2), max(14, int(border_px * 1.45))))
        ry = int(rng.integers(max(5, border_px // 3), max(12, int(border_px * 1.25))))
        angle = float(rng.uniform(0, 180))
        if side == 0:
            cx, cy = int(rng.integers(int(w * 0.06), int(w * 0.94))), int(rng.integers(0, max(4, border_px)))
        elif side == 1:
            cx, cy = int(rng.integers(int(w * 0.06), int(w * 0.94))), h - 1 - int(rng.integers(0, max(4, border_px)))
        elif side == 2:
            cx, cy = int(rng.integers(0, max(4, border_px))), int(rng.integers(int(h * 0.06), int(h * 0.94)))
        else:
            cx, cy = w - 1 - int(rng.integers(0, max(4, border_px))), int(rng.integers(int(h * 0.06), int(h * 0.94)))

        angles = np.linspace(0, 2 * np.pi, 9, endpoint=False)
        radii_j = rng.uniform(0.55, 1.15, 9)
        ca, sa = np.cos(np.deg2rad(angle)), np.sin(np.deg2rad(angle))
        pts = [
            [int(cx + (np.cos(a) * rx * rj) * ca - (np.sin(a) * ry * rj) * sa),
             int(cy + (np.cos(a) * rx * rj) * sa + (np.sin(a) * ry * rj) * ca)]
            for a, rj in zip(angles, radii_j)
        ]
        cv2.fillPoly(out, [np.array(pts, dtype=np.int32)], 0)

    if style == "zhuwen":
        for _ in range(3):
            side = int(rng.integers(0, 4))
            gap_len = int(rng.integers(border_px, int(border_px * 2.4)))
            if side in (0, 1):
                cx = int(rng.integers(int(w * 0.18), int(w * 0.82)))
                cy = border_px // 2 if side == 0 else (h - border_px // 2)
                cv2.ellipse(out, (cx, cy), (gap_len // 2, int(border_px * 0.9)), float(rng.uniform(-12, 12)), 0, 360, 0, -1)
            else:
                cx = border_px // 2 if side == 2 else (w - border_px // 2)
                cy = int(rng.integers(int(h * 0.18), int(h * 0.82)))
                cv2.ellipse(out, (cx, cy), (int(border_px * 0.9), gap_len // 2), float(rng.uniform(-12, 12)), 0, 360, 0, -1)
    return out


def render_char_tight(ch: str, font_path: str, cell_w: int, cell_h: int, fill_ratio: float = 0.91, bold_px: int = 3) -> np.ndarray:
    f = ImageFont.truetype(font_path, 360)
    bb = f.getbbox(ch)
    pad = 40
    im = Image.new("L", (bb[2] - bb[0] + pad * 2, bb[3] - bb[1] + pad * 2), 0)
    ImageDraw.Draw(im).text((pad - bb[0], pad - bb[1]), ch, font=f, fill=255)
    arr = np.asarray(im)
    if bold_px > 0:
        arr = cv2.dilate(arr, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (bold_px * 2 + 1, bold_px * 2 + 1)))
    ys, xs = np.where(arr > 40)
    if len(xs) == 0:
        return np.zeros((cell_h, cell_w), dtype=np.uint8)
    crop = arr[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    ch_h, ch_w = crop.shape
    tw, th = int(round(cell_w * fill_ratio)), int(round(cell_h * fill_ratio))
    s_fit = min(tw / ch_w, th / ch_h)
    nw = min(cell_w, int(round(ch_w * s_fit * 0.52 + tw * 0.48)))
    nh = min(cell_h, int(round(ch_h * s_fit * 0.52 + th * 0.48)))
    res = np.asarray(Image.fromarray(crop).resize((nw, nh), Image.Resampling.LANCZOS))
    out = np.zeros((cell_h, cell_w), dtype=np.uint8)
    out[(cell_h - nh) // 2:(cell_h - nh) // 2 + nh, (cell_w - nw) // 2:(cell_w - nw) // 2 + nw] = res
    return out


def apply_antique_stone_finish(mask_u8: np.ndarray, border_px: int, color_rgb=CINNABAR, seed: int = 42, style: str = "zhuwen") -> Image.Image:
    h, w = mask_u8.shape
    is_tall = h > w * 1.4
    n_chips = (10 if style == "zhuwen" else 13) if is_tall else (15 if style == "zhuwen" else 18)
    chipped = chisel_rim_chips(mask_u8, border_px, seed=seed + 3, num_chips=n_chips, style=style)
    warped = organic_warp(chipped, strength=4.8, seed=seed + 7)
    m = warped.astype(np.float32) / 255.0

    edge_noise = multi_scale_noise(h, w, seed=seed + 19)
    blurred = cv2.GaussianBlur(m, (0, 0), 3.0)
    m_aged = np.clip((blurred - 0.39 + (edge_noise - 0.5) * 0.46) * 4.2, 0.0, 1.0)

    fiber_coarse = multi_scale_noise(h, w, seed=seed + 37)
    fiber_fine = multi_scale_noise(h, w, seed=seed + 61)
    stone_pits = np.where((fiber_coarse < 0.20) & (fiber_fine < 0.34), 0.08, 1.0)
    alpha = np.clip(m_aged * stone_pits * (0.72 + 0.28 * fiber_fine), 0.0, 1.0)

    pigment = multi_scale_noise(h, w, seed=seed + 83)
    rgba = np.zeros((h, w, 4), dtype=np.uint8)
    rgba[..., 0] = np.clip(color_rgb[0] * (0.86 + 0.20 * pigment), 0, 255).astype(np.uint8)
    rgba[..., 1] = np.clip(color_rgb[1] * (0.82 + 0.22 * pigment), 0, 255).astype(np.uint8)
    rgba[..., 2] = np.clip(color_rgb[2] * (0.82 + 0.22 * pigment), 0, 255).astype(np.uint8)
    rgba[..., 3] = np.clip(alpha * 255.0, 0, 255).astype(np.uint8)

    im = Image.fromarray(rgba, mode="RGBA").rotate(-1.5, resample=Image.Resampling.BICUBIC, expand=True)
    bbox = im.getbbox()
    return im.crop(bbox) if bbox else im


def make_square_seal(chars_4: str, style: str = "zhuwen", font_path: str = FONT_SEAL, size: int = 580, seed: int = 311) -> Image.Image:
    """传统四字方印（读序：右上 → 右下 → 左上 → 左下）。"""
    S = size
    border = int(round(S * 0.056))
    gap_inner, mid_gap = int(round(S * 0.036)), int(round(S * 0.026))
    cw = ch = (S - 2 * (border + gap_inner) - mid_gap) // 2
    bold = 3 if style == "zhuwen" else 4
    cs = [render_char_tight(c, font_path, cw, ch, 0.91, bold) for c in chars_4]

    chars_layer = np.zeros((S, S), dtype=np.uint8)
    xl, xr = border + gap_inner, border + gap_inner + cw + mid_gap
    yt, yb = border + gap_inner, border + gap_inner + ch + mid_gap
    chars_layer[yt:yt + ch, xr:xr + cw] = cs[0]
    chars_layer[yb:yb + ch, xr:xr + cw] = cs[1]
    chars_layer[yt:yt + ch, xl:xl + cw] = cs[2]
    chars_layer[yb:yb + ch, xl:xl + cw] = cs[3]

    if style == "zhuwen":
        frame = Image.new("L", (S, S), 0)
        ImageDraw.Draw(frame).rounded_rectangle([border // 2, border // 2, S - border // 2 - 1, S - border // 2 - 1],
                                                radius=int(S * 0.08), outline=255, width=border)
        mask = np.maximum(np.asarray(frame), chars_layer)
    else:
        base = Image.new("L", (S, S), 0)
        p = int(S * 0.022)
        ImageDraw.Draw(base).rounded_rectangle([p, p, S - p - 1, S - p - 1], radius=int(S * 0.07), fill=255)
        mask = np.clip(np.asarray(base, dtype=np.int16) - chars_layer.astype(np.int16), 0, 255).astype(np.uint8)
    return apply_antique_stone_finish(mask, border_px=border, color_rgb=CINNABAR, seed=seed, style=style)


def make_vertical_seal(chars_2: str, style: str = "zhuwen", font_path: str = FONT_SEAL, w: int = 270, h: int = 540, seed: int = 411) -> Image.Image:
    """二字瘦长竖章（读序：上 → 下）。"""
    border = int(round(w * 0.10))
    pad_x, pad_y, mid_gap = int(round(w * 0.075)), int(round(h * 0.055)), int(round(h * 0.03))
    cw = w - 2 * (border + pad_x)
    ch = (h - 2 * (border + pad_y) - mid_gap) // 2
    bold = 2 if style == "zhuwen" else 3
    c0 = render_char_tight(chars_2[0], font_path, cw, ch, 0.92, bold)
    c1 = render_char_tight(chars_2[1], font_path, cw, ch, 0.92, bold)

    chars_layer = np.zeros((h, w), dtype=np.uint8)
    x0, y0 = border + pad_x, border + pad_y
    chars_layer[y0:y0 + ch, x0:x0 + cw] = c0
    chars_layer[y0 + ch + mid_gap:y0 + 2 * ch + mid_gap, x0:x0 + cw] = c1

    if style == "zhuwen":
        frame = Image.new("L", (w, h), 0)
        ImageDraw.Draw(frame).rounded_rectangle([border // 2, border // 2, w - border // 2 - 1, h - border // 2 - 1],
                                                radius=int(w * 0.16), outline=255, width=border)
        mask = np.maximum(np.asarray(frame), chars_layer)
    else:
        base = Image.new("L", (w, h), 0)
        p = int(w * 0.035)
        ImageDraw.Draw(base).rounded_rectangle([p, p, w - p - 1, h - p - 1], radius=int(w * 0.14), fill=255)
        mask = np.clip(np.asarray(base, dtype=np.int16) - chars_layer.astype(np.int16), 0, 255).astype(np.uint8)
    return apply_antique_stone_finish(mask, border_px=border, color_rgb=CINNABAR, seed=seed, style=style)


if __name__ == "__main__":
    seals = {
        "01_跳蛛先生_朱文方印.png": make_square_seal("跳蛛先生", "zhuwen", seed=311),
        "02_跳蛛先生_白文方印.png": make_square_seal("跳蛛先生", "baiwen", seed=312),
        "03_跳蛛之印_朱文方印.png": make_square_seal("跳蛛之印", "zhuwen", seed=313),
        "04_跳蛛之印_白文方印.png": make_square_seal("跳蛛之印", "baiwen", seed=314),
        "05_跳蛛_朱文竖章.png": make_vertical_seal("跳蛛", "zhuwen", seed=411),
        "06_跳蛛_白文竖章.png": make_vertical_seal("跳蛛", "baiwen", seed=412),
    }
    for fn, im in seals.items():
        im.save(OUT_DIR / fn)
        print(f"[SAVED] {fn} {im.size}")

    W, H = 1800, 920
    board = Image.new("RGB", (W, H), (245, 241, 232))
    dr = ImageDraw.Draw(board)
    dr.rectangle([0, H // 2, W, H], fill=(16, 18, 22))
    lf = ImageFont.truetype(FONT_LABEL, 22)
    keys = list(seals.keys())
    for i, fn in enumerate(keys):
        thumb = seals[fn].copy()
        thumb.thumbnail((230, 230), Image.Resampling.LANCZOS)
        cx = int((i + 0.5) * (W / len(keys)))
        board.paste(thumb, (cx - thumb.width // 2, 110), thumb)
        dr.text((cx - 110, 380), fn.replace(".png", ""), font=lf, fill=(50, 50, 50))
        board.paste(thumb, (cx - thumb.width // 2, H // 2 + 110), thumb)
        dr.text((cx - 110, H // 2 + 380), fn.replace(".png", ""), font=lf, fill=(215, 210, 200))
    board.save(OUT_DIR / "00_印章样式总览.png")
    print("[SAVED] 00_印章样式总览.png")
