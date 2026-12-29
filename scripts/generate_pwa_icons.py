"""Generate crisp, high-contrast PWA icons for BetaG (बेटा जी).

Outputs raster PNG icons required by Android Chrome, Samsung Internet, Edge, and iOS Safari:
- static/icons/icon-192.png (192x192, purpose: any)
- static/icons/icon-512.png (512x512, purpose: any)
- static/icons/icon-maskable-512.png (512x512, purpose: maskable with 80% safe zone)
- static/icons/apple-touch-icon.png (180x180, iOS Home Screen)
- static/icons/favicon-32.png (32x32, browser tab icon)
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ICONS_DIR = Path(__file__).resolve().parent.parent / "static" / "icons"


def _load_devanagari_font(size: int) -> tuple[ImageFont.FreeTypeFont | ImageFont.ImageFont, str]:
    ttc_candidates = [
        ("C:/Windows/Fonts/Nirmala.ttc", 1),
        ("C:/Windows/Fonts/Nirmala.ttc", 0),
    ]
    for path, idx in ttc_candidates:
        if Path(path).exists():
            try:
                return ImageFont.truetype(path, size=size, index=idx), "ब"
            except Exception:
                continue

    ttf_candidates = [
        "C:/Windows/Fonts/NirmalaB.ttf",
        "C:/Windows/Fonts/Nirmala.ttf",
        "C:/Windows/Fonts/mangalb.ttf",
        "C:/Windows/Fonts/mangal.ttf",
        "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Bold.ttf",
        "/usr/share/fonts/truetype/freefont/FreeSansBold.ttf",
    ]
    for path in ttf_candidates:
        if Path(path).exists():
            return ImageFont.truetype(path, size=size), "ब"

    return _load_latin_font(size), "B"


def _load_latin_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = [
        "C:/Windows/Fonts/segoeuib.ttf",
        "C:/Windows/Fonts/arialbd.ttf",
    ]
    for path in candidates:
        if Path(path).exists():
            return ImageFont.truetype(path, size=size)
    return ImageFont.load_default()


def _render_icon(size: int, *, maskable: bool = False, rounded: bool = True) -> Image.Image:
    """Render at 2x supersampling for crisp anti-aliased edges and typography."""
    scale = 2
    canvas_px = size * scale
    img = Image.new("RGBA", (canvas_px, canvas_px), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # Royal Google Blue background (#1A73E8) with soft inner glow circle (#D3E3FD)
    bg_color = (26, 115, 232, 255)
    badge_bg = (255, 255, 255, 255)
    glyph_color = (21, 87, 176, 255)
    accent_green = (30, 142, 62, 255)

    if maskable or not rounded:
        draw.rectangle((0, 0, canvas_px, canvas_px), fill=bg_color)
    else:
        radius = int(canvas_px * 0.22)
        draw.rounded_rectangle((0, 0, canvas_px - 1, canvas_px - 1), radius=radius, fill=bg_color)

    # Safe zone scale: maskable icons keep critical content inside central 72% circle
    inner_ratio = 0.62 if maskable else 0.72
    circle_diam = int(canvas_px * inner_ratio)
    c0 = (canvas_px - circle_diam) // 2
    c1 = c0 + circle_diam
    draw.ellipse((c0, c0, c1, c1), fill=badge_bg)

    # Draw bold Devanagari "ब" (or clean "B" fallback) centered in the white circle
    font_px = int(circle_diam * 0.58)
    font, glyph = _load_devanagari_font(font_px)
    bbox = draw.textbbox((0, 0), glyph, font=font)
    gw = bbox[2] - bbox[0]
    gh = bbox[3] - bbox[1]
    gx = (canvas_px - gw) // 2 - bbox[0]
    gy = (canvas_px - gh) // 2 - bbox[1] - int(circle_diam * 0.02)
    draw.text((gx, gy), glyph, font=font, fill=glyph_color)

    # Small reassuring verification dot in bottom-right of inner badge (for >= 180px icons)
    if size >= 180:
        dot_r = int(circle_diam * 0.13)
        dx = c1 - int(circle_diam * 0.16)
        dy = c1 - int(circle_diam * 0.16)
        border_w = max(4, int(canvas_px * 0.02))
        draw.ellipse(
            (dx - dot_r - border_w, dy - dot_r - border_w, dx + dot_r + border_w, dy + dot_r + border_w),
            fill=bg_color,
        )
        draw.ellipse((dx - dot_r, dy - dot_r, dx + dot_r, dy + dot_r), fill=accent_green)
        # Crisp white checkmark inside the green dot
        p1 = (dx - int(dot_r * 0.42), dy + int(dot_r * 0.02))
        p2 = (dx - int(dot_r * 0.10), dy + int(dot_r * 0.36))
        p3 = (dx + int(dot_r * 0.46), dy - int(dot_r * 0.30))
        draw.line([p1, p2, p3], fill=(255, 255, 255, 255), width=max(3, int(dot_r * 0.26)), joint="curve")

    # Optional subtle "BetaG" caption near bottom for non-maskable large icon if space permits
    if size >= 192 and not maskable:
        lbl_font = _load_latin_font(int(canvas_px * 0.075))
        lbl = "BetaG"
        lb = draw.textbbox((0, 0), lbl, font=lbl_font)
        lw = lb[2] - lb[0]
        lx = (canvas_px - lw) // 2 - lb[0]
        ly = c1 + int((canvas_px - c1) * 0.18) - lb[1]
        if ly + (lb[3] - lb[1]) < canvas_px - int(canvas_px * 0.03):
            draw.text((lx, ly), lbl, font=lbl_font, fill=(255, 255, 255, 240))

    return img.resize((size, size), Image.Resampling.LANCZOS)


def main() -> None:
    ICONS_DIR.mkdir(parents=True, exist_ok=True)
    _render_icon(192, maskable=False, rounded=True).save(ICONS_DIR / "icon-192.png", format="PNG")
    _render_icon(512, maskable=False, rounded=True).save(ICONS_DIR / "icon-512.png", format="PNG")
    _render_icon(512, maskable=True, rounded=False).save(ICONS_DIR / "icon-maskable-512.png", format="PNG")
    # iOS applies its own squircle mask and dislikes transparent corners -> opaque background
    _render_icon(180, maskable=True, rounded=False).save(ICONS_DIR / "apple-touch-icon.png", format="PNG")
    _render_icon(32, maskable=False, rounded=True).save(ICONS_DIR / "favicon-32.png", format="PNG")
    print(f"Generated 5 PWA icons in {ICONS_DIR}")


if __name__ == "__main__":
    main()
