"""
「跳蛛先生」东方纪实摄影 3:2 横屏排版与印章引擎（长期复用模板）
================================================================
对标风格：《中国国家地理》地理纪实感 + 东方书法留白 + 古法金石印章
设计要点：
- 基于 Alpha 真实墨迹包围盒做像素级对齐（彻底避开字体 ascent 留白偏移）
- 自动采样落字区亮度并叠加反向微柔光晕护字
- 支持 4 种常用版式函数：
  1. render_oriental_vertical_cover() —— 方案 A：暗调水墨竖排书法封面（如《裁暮》）
  2. render_film_horizontal_cover()   —— 方案 B：日系清朗横排书法封面（如《晴昼》）
  3. render_inner_editorial()         —— 内页极简角标 + 真实 EXIF + 竖章/方印
  4. render_colophon_inner()          —— 宋画式右上竖排四字书法题签 + 竖章（如《幽池听鲤》）
  外加可选叠加：add_cinema_subtitle()（双语古诗词字幕）、add_film_date_stamp()（胶片日期码）

依赖：Pillow, numpy；印章自动从同级 `seals/` 加载，字体自动在 Windows 系统/用户字体目录检索。
"""
import os
from pathlib import Path
from typing import Optional
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

BASE_DIR = Path(__file__).resolve().parent
SEAL_DIR = BASE_DIR / "seals"


def find_font(*candidates: str) -> str:
    win_fonts = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"
    local_fonts = Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "Windows" / "Fonts"
    for name in candidates:
        for folder in (local_fonts, win_fonts):
            p = folder / name
            if p.is_file():
                return str(p)
    raise FileNotFoundError(f"Font not found in Windows font dirs: {candidates}")


F_SERIF_LIGHT = find_font("SourceHanSerifSC-Light.otf", "STSONG.TTF", "simsun.ttc")
F_SERIF_REG   = find_font("SourceHanSerifSC-Regular.otf", "STSONG.TTF", "simsun.ttc")
F_SANS_XLIGHT = find_font("SourceHanSansCN-ExtraLight.otf", "msyhl.ttc", "msyh.ttc")
F_SANS_LIGHT  = find_font("SourceHanSansCN-Light.otf", "msyhl.ttc", "msyh.ttc")
F_CALLI_XS    = find_font("HGXS_CNKI.TTF", "STKAITI.TTF", "simkai.ttf")
F_CALLI_XC    = find_font("HGXC_CNKI.TTF", "HGXS_CNKI.TTF", "STXINGKA.TTF")
F_GARA_ITALIC = find_font("GARAIT.TTF", "georgiai.ttf", "timesi.ttf")
F_MONO        = find_font("consola.ttf", "cour.ttf")

BONE_WHITE = (244, 240, 232)
AMBER_GOLD = (212, 174, 118)
DEEP_INK   = (30, 36, 44)
SLATE_BLUE = (32, 48, 62)
CINNABAR   = (178, 44, 36)
FILM_AMBER = (232, 134, 62)


def load_seal(filename: str) -> Image.Image:
    return Image.open(SEAL_DIR / filename).convert("RGBA")


def sample_region_luma(img_rgb: Image.Image, box) -> float:
    W, H = img_rgb.size
    x0, y0 = max(0, min(W - 1, int(box[0]))), max(0, min(H - 1, int(box[1])))
    x1, y1 = max(x0 + 1, min(W, int(box[2]))), max(y0 + 1, min(H, int(box[3])))
    arr = np.asarray(img_rgb.crop((x0, y0, x1, y1)), dtype=np.float32) / 255.0
    lum = 0.2126 * arr[..., 0] + 0.7152 * arr[..., 1] + 0.0722 * arr[..., 2]
    return float(lum.mean())


def make_halo_and_composite(canvas: Image.Image, layer: Image.Image, halo_rgb=(0, 0, 0), halo_alpha=0.52, blur_r=9) -> Image.Image:
    if halo_alpha > 0:
        alpha = layer.split()[3]
        halo = Image.new("RGBA", canvas.size, halo_rgb + (0,))
        halo.putalpha(alpha.point(lambda v: int(min(255, v * halo_alpha))))
        halo = halo.filter(ImageFilter.GaussianBlur(radius=blur_r))
        canvas = Image.alpha_composite(canvas, halo)
    return Image.alpha_composite(canvas, layer)


def get_visual_bbox(layer_rgba: Image.Image, thresh: int = 24):
    """获取文字实际可视笔画像素边界 (x0, y0, x1, y1)，用于印章像素级精准对齐。"""
    a = np.asarray(layer_rgba.split()[3])
    ys, xs = np.where(a > thresh)
    return (0, 0, 0, 0) if len(xs) == 0 else (int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max()))


def draw_tracked_h(draw: ImageDraw.ImageDraw, pos, text: str, font: ImageFont.FreeTypeFont, fill, tracking: float = 0.0, anchor: str = "lt"):
    chars = list(text)
    if not chars:
        return (0, 0)
    widths = [font.getlength(c) for c in chars]
    total_w = sum(widths) + tracking * max(0, len(chars) - 1)
    bb = font.getbbox(text)
    x, y = pos
    if anchor == "rt":
        x -= total_w
    elif anchor == "mt":
        x -= total_w / 2.0
    cur_x = x
    for c, w in zip(chars, widths):
        draw.text((cur_x, y), c, font=font, fill=fill)
        cur_x += w + tracking
    return (total_w, bb[3] - bb[1])


def draw_vertical_col(draw: ImageDraw.ImageDraw, x_center: float, y_start: float, text: str, font: ImageFont.FreeTypeFont, fill, line_step: float) -> float:
    y = y_start
    for ch in text:
        bb = font.getbbox(ch)
        cw = bb[2] - bb[0]
        draw.text((x_center - cw / 2.0 - bb[0], y - bb[1]), ch, font=font, fill=fill)
        y += line_step * (0.72 if ch in "·、，。" else 1.0)
    return y


def paste_seal(canvas: Image.Image, seal_rgba: Image.Image, cx: int, cy: int, target_h: int, opacity: float = 0.90):
    sw, sh = seal_rgba.size
    nw = max(1, int(round(sw * target_h / sh)))
    s = seal_rgba.resize((nw, target_h), Image.Resampling.LANCZOS)
    if opacity < 1.0:
        r, g, b, a = s.split()
        s = Image.merge("RGBA", (r, g, b, a.point(lambda v: int(v * opacity))))
    canvas.paste(s, (int(cx - nw / 2), int(cy - target_h / 2)), s)


def add_corner_meta(canvas: Image.Image, base_rgb: Image.Image, corner: str, page_str: str, title_str: str,
                    coord_str: str = "", force_light_text: Optional[bool] = None) -> Image.Image:
    W, H = canvas.size
    mx, my = 86, 72
    boxes = {
        "tr": (W - 620, 40, W - 60, 210),
        "tl": (60, 40, 620, 210),
        "bl": (60, H - 210, 680, H - 40),
        "br": (W - 680, H - 210, W - 60, H - 40),
    }
    lum = sample_region_luma(base_rgb, boxes[corner])
    is_light = (lum < 0.46) if force_light_text is None else force_light_text
    fg = BONE_WHITE if is_light else DEEP_INK
    halo_c, halo_a = ((0, 0, 0), 0.58) if is_light else ((246, 248, 250), 0.45)

    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    dr = ImageDraw.Draw(layer)
    f_title, f_sub = ImageFont.truetype(F_SERIF_REG, 30), ImageFont.truetype(F_SANS_LIGHT, 20)
    anchor = "rt" if corner in ("tr", "br") else "lt"
    x = (W - mx) if anchor == "rt" else mx
    y = my if corner in ("tl", "tr") else (H - my - 66)

    draw_tracked_h(dr, (x, y), f"{page_str}   ·   {title_str}" if page_str else title_str, f_title, fg + (225,), 3.5, anchor)
    if coord_str:
        draw_tracked_h(dr, (x, y + 44), coord_str, f_sub, fg + (165,), 2.2, anchor)
    return make_halo_and_composite(canvas, layer, halo_c, halo_a, blur_r=9)


def add_exif_watermark(canvas: Image.Image, base_rgb: Image.Image, corner: str, exif_str: str,
                       author_str: str = "摄影 / 跳蛛先生", with_seal: str = "vert",
                       force_light_text: Optional[bool] = None) -> Image.Image:
    W, H = canvas.size
    mx, my = 86, 68
    box = (W - 960, H - 150, W - 50, H - 30) if corner == "br" else (50, H - 150, 960, H - 30)
    lum = sample_region_luma(base_rgb, box)
    is_light = (lum < 0.46) if force_light_text is None else force_light_text
    fg = BONE_WHITE if is_light else DEEP_INK
    halo_c, halo_a = ((0, 0, 0), 0.62) if is_light else ((246, 248, 250), 0.45)

    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    dr = ImageDraw.Draw(layer)
    f_exif, f_auth = ImageFont.truetype(F_SANS_LIGHT, 20), ImageFont.truetype(F_SERIF_REG, 22)
    seal_gap = 64 if with_seal == "vert" else (84 if with_seal == "sq" else 0)
    seal_sq = load_seal("01_跳蛛先生_朱文方印.png")
    seal_vt = load_seal("05_跳蛛_朱文竖章.png")

    if corner == "br":
        tx = W - mx - seal_gap
        draw_tracked_h(dr, (tx, H - my - 56), author_str, f_auth, fg + (215,), 2.5, "rt")
        draw_tracked_h(dr, (tx, H - my - 22), exif_str, f_exif, fg + (165,), 1.6, "rt")
        canvas = make_halo_and_composite(canvas, layer, halo_c, halo_a, blur_r=8)
        if with_seal == "vert":
            paste_seal(canvas, seal_vt, W - mx - 20, H - my - 30, target_h=68, opacity=0.88)
        elif with_seal == "sq":
            paste_seal(canvas, seal_sq, W - mx - 32, H - my - 30, target_h=64, opacity=0.88)
    else:
        tx = mx + seal_gap
        draw_tracked_h(dr, (tx, H - my - 56), author_str, f_auth, fg + (215,), 2.5, "lt")
        draw_tracked_h(dr, (tx, H - my - 22), exif_str, f_exif, fg + (165,), 1.6, "lt")
        canvas = make_halo_and_composite(canvas, layer, halo_c, halo_a, blur_r=8)
        if with_seal == "vert":
            paste_seal(canvas, seal_vt, mx + 20, H - my - 30, target_h=68, opacity=0.88)
        elif with_seal == "sq":
            paste_seal(canvas, seal_sq, mx + 32, H - my - 30, target_h=64, opacity=0.88)
    return canvas


def add_cinema_subtitle(canvas: Image.Image, cn_line: str, en_line: str, y_bottom_margin: int = 108) -> Image.Image:
    """底部居中双语古诗词字幕（带极淡防干扰微暗渐变）。"""
    W, H = canvas.size
    arr = np.asarray(canvas, dtype=np.float32)
    yy = np.linspace(0.0, 1.0, H, dtype=np.float32)[:, None]
    scrim = np.clip((yy - 0.80) / 0.20, 0.0, 1.0) ** 1.8 * 0.26
    arr[..., :3] *= (1.0 - scrim[..., None])
    canvas = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), mode="RGBA")

    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    dr = ImageDraw.Draw(layer)
    f_cn, f_en = ImageFont.truetype(F_SERIF_LIGHT, 33), ImageFont.truetype(F_GARA_ITALIC, 24)
    draw_tracked_h(dr, (W / 2.0, H - y_bottom_margin - 48), cn_line, f_cn, BONE_WHITE + (235,), 4.5, "mt")
    draw_tracked_h(dr, (W / 2.0, H - y_bottom_margin + 2), en_line, f_en, BONE_WHITE + (170,), 1.2, "mt")
    return make_halo_and_composite(canvas, layer, (0, 0, 0), 0.72, blur_r=10)


def add_film_date_stamp(canvas: Image.Image, date_str: str, x: int, y: int) -> Image.Image:
    layer = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    draw_tracked_h(ImageDraw.Draw(layer), (x, y), date_str, ImageFont.truetype(F_MONO, 24), FILM_AMBER + (185,), 3.5, "lt")
    canvas = Image.alpha_composite(canvas, layer.filter(ImageFilter.GaussianBlur(radius=4.5)))
    return Image.alpha_composite(canvas, layer)


def render_oriental_vertical_cover(
    src_path: str, out_path: str,
    title: str, sub_vertical: str, geo_line: str, archive_tag: str, exif_str: str,
    poem_cn: str = "", poem_en: str = "",
    seal_file: str = "01_跳蛛先生_朱文方印.png",
    col_x: int = 325, col_y: int = 355,
):
    """方案 A：暗调东方水墨竖排书法封面（参考《裁暮》）。"""
    base = Image.open(src_path).convert("RGB")
    canvas = base.convert("RGBA")
    W, H = canvas.size

    meta_layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    dr_m = ImageDraw.Draw(meta_layer)
    draw_tracked_h(dr_m, (92, 74), geo_line, ImageFont.truetype(F_SANS_LIGHT, 21), BONE_WHITE + (205,), 2.6)
    dr_m.line([(92, 112), (242, 112)], fill=AMBER_GOLD + (195,), width=2)
    draw_tracked_h(dr_m, (92, 126), archive_tag, ImageFont.truetype(F_SANS_XLIGHT, 18), BONE_WHITE + (165,), 3.0)

    title_layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw_vertical_col(ImageDraw.Draw(title_layer), col_x, col_y, title, ImageFont.truetype(F_CALLI_XC, 166), BONE_WHITE + (244,), 205)
    tx0, ty0, tx1, ty1 = get_visual_bbox(title_layer)
    vis_cx = (tx0 + tx1) // 2

    seal_h = 98
    seal_cy = ty1 + 38 + seal_h // 2
    rule_x = tx1 + 36
    dr_m.line([(rule_x, ty0 + 8), (rule_x, seal_cy + seal_h // 2 - 4)], fill=AMBER_GOLD + (165,), width=2)
    draw_vertical_col(dr_m, rule_x + 34, ty0 + 12, sub_vertical, ImageFont.truetype(F_SERIF_LIGHT, 26), BONE_WHITE + (185,), 44)

    canvas = make_halo_and_composite(canvas, meta_layer, (0, 0, 0), 0.55, blur_r=9)
    canvas = make_halo_and_composite(canvas, title_layer, (0, 0, 0), 0.55, blur_r=9)
    paste_seal(canvas, load_seal(seal_file), vis_cx, seal_cy, target_h=seal_h, opacity=0.92)

    if poem_cn:
        canvas = add_cinema_subtitle(canvas, poem_cn, poem_en, y_bottom_margin=108)
    canvas = add_exif_watermark(canvas, base, "br", exif_str, with_seal="none", force_light_text=True)

    Path(out_path).parent.mkdir(parents=True, exist_ok=True)
    canvas.convert("RGB").save(out_path, quality=94, subsampling=0, optimize=True)


def render_film_horizontal_cover(
    src_path: str, out_path: str,
    title: str, sub_en: str, geo_line: str, exif_str: str,
    seal_file: str = "01_跳蛛先生_朱文方印.png",
    exif_corner: str = "br", x0: int = 104, y0: int = 178,
):
    """方案 B：清朗日系横排书法封面（参考《晴昼》，像素级居中对齐印章）。"""
    base = Image.open(src_path).convert("RGB")
    canvas = base.convert("RGBA")
    W, H = canvas.size

    title_layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw_tracked_h(ImageDraw.Draw(title_layer), (x0, y0), title, ImageFont.truetype(F_CALLI_XS, 152), DEEP_INK + (242,), 42.0)
    tx0, ty0, tx1, ty1 = get_visual_bbox(title_layer)
    vis_h, vis_cy = ty1 - ty0, (ty0 + ty1) // 2

    meta_layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    dr_m = ImageDraw.Draw(meta_layer)
    draw_tracked_h(dr_m, (tx0, ty0 - 78), geo_line, ImageFont.truetype(F_SANS_LIGHT, 21), SLATE_BLUE + (195,), 2.6)
    dr_m.line([(tx0, ty0 - 38), (tx0 + 148, ty0 - 38)], fill=CINNABAR + (185,), width=2)
    draw_tracked_h(dr_m, (tx0 + 2, ty1 + 32), sub_en, ImageFont.truetype(F_SANS_XLIGHT, 21), SLATE_BLUE + (185,), 3.2)

    canvas = make_halo_and_composite(canvas, meta_layer, (248, 252, 255), 0.52, blur_r=10)
    canvas = make_halo_and_composite(canvas, title_layer, (248, 252, 255), 0.52, blur_r=10)

    seal_h = int(round(vis_h * 0.82))
    paste_seal(canvas, load_seal(seal_file), tx1 + 40 + seal_h // 2, vis_cy, target_h=seal_h, opacity=0.90)
    canvas = add_exif_watermark(canvas, base, exif_corner, exif_str, with_seal="none")

    Path(out_path).parent.mkdir(parents=True, exist_ok=True)
    canvas.convert("RGB").save(out_path, quality=94, subsampling=0, optimize=True)


def render_inner_editorial(
    src_path: str, out_path: str,
    page: str, title: str, coord: str, exif: str,
    meta_corner: str = "tr", exif_corner: str = "br", seal_kind: str = "vert",
    poem_cn: str = "", poem_en: str = "", film_date: str = "",
    force_meta_light: Optional[bool] = None, force_exif_light: Optional[bool] = None,
):
    """内页极简角标 + 真实 EXIF + 竖章/方印（可选双语古诗字幕与胶片日期码）。"""
    base = Image.open(src_path).convert("RGB")
    canvas = base.convert("RGBA")
    W, H = canvas.size
    canvas = add_corner_meta(canvas, base, meta_corner, page, title, coord, force_meta_light)
    if poem_cn:
        canvas = add_cinema_subtitle(canvas, poem_cn, poem_en, y_bottom_margin=104)
    canvas = add_exif_watermark(canvas, base, exif_corner, exif, with_seal=seal_kind, force_light_text=force_exif_light)
    if film_date:
        canvas = add_film_date_stamp(canvas, film_date, x=W - 245, y=H - 102)

    Path(out_path).parent.mkdir(parents=True, exist_ok=True)
    canvas.convert("RGB").save(out_path, quality=94, subsampling=0, optimize=True)


def render_colophon_inner(src_path: str, out_path: str, page: str, vertical_title: str, exif_with_coord: str):
    """宋画式右上竖排书法题签 + 做旧竖章（参考《幽池听鲤》）。"""
    base = Image.open(src_path).convert("RGB")
    canvas = base.convert("RGBA")
    W, H = canvas.size

    title_layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw_vertical_col(ImageDraw.Draw(title_layer), W - 150, 128, vertical_title, ImageFont.truetype(F_CALLI_XS, 62), BONE_WHITE + (238,), 72)
    tx0, ty0, tx1, ty1 = get_visual_bbox(title_layer)
    vis_cx = (tx0 + tx1) // 2

    num_layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw_tracked_h(ImageDraw.Draw(num_layer), (vis_cx, ty0 - 40), page, ImageFont.truetype(F_SANS_XLIGHT, 18), BONE_WHITE + (165,), 2.0, "mt")

    canvas = make_halo_and_composite(canvas, num_layer, (0, 0, 0), 0.58, blur_r=9)
    canvas = make_halo_and_composite(canvas, title_layer, (0, 0, 0), 0.60, blur_r=9)
    paste_seal(canvas, load_seal("05_跳蛛_朱文竖章.png"), vis_cx, ty1 + 26 + 40, target_h=80, opacity=0.90)
    canvas = add_exif_watermark(canvas, base, "bl", exif_with_coord, with_seal="none", force_light_text=True)

    Path(out_path).parent.mkdir(parents=True, exist_ok=True)
    canvas.convert("RGB").save(out_path, quality=94, subsampling=0, optimize=True)
