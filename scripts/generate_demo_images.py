"""Generate 3 clean, fictional Indian pension SMS screenshots for BetaG demos."""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

OUT_DIR = Path(__file__).resolve().parent.parent / "static" / "demo_samples"


def _load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = (
        [
            "C:/Windows/Fonts/segoeuib.ttf",
            "C:/Windows/Fonts/arialbd.ttf",
            "C:/Windows/Fonts/DejaVuSans-Bold.ttf",
        ]
        if bold
        else [
            "C:/Windows/Fonts/segoeui.ttf",
            "C:/Windows/Fonts/arial.ttf",
            "C:/Windows/Fonts/DejaVuSans.ttf",
        ]
    )
    for path in candidates:
        if Path(path).exists():
            return ImageFont.truetype(path, size=size)
    return ImageFont.load_default()


def _wrap_text(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont, max_width: int) -> list[str]:
    lines: list[str] = []
    for para in text.split("\n"):
        words = para.split(" ")
        current = ""
        for word in words:
            trial = f"{current} {word}".strip()
            bbox = draw.textbbox((0, 0), trial, font=font)
            if bbox[2] - bbox[0] <= max_width:
                current = trial
            else:
                if current:
                    lines.append(current)
                current = word
        if current:
            lines.append(current)
    return lines


def _render_sms_screenshot(
    filename: str,
    header_title: str,
    bubbles: list[tuple[str, str, bool]],
    footer_note: str = "FICTIONAL DEMO SCREENSHOT · NOT REAL DATA",
) -> None:
    """Render a phone-style SMS screenshot.

    bubbles: list of (date_label, message_text, is_warning_tint)
    """
    width = 760
    padding = 40
    bubble_width = width - padding * 2 - 20

    font_header = _load_font(28, bold=True)
    font_sub = _load_font(20, bold=False)
    font_date = _load_font(19, bold=True)
    font_body = _load_font(25, bold=False)
    font_foot = _load_font(18, bold=True)

    # First pass to compute height
    tmp = Image.new("RGB", (width, 100), "#F4F6F5")
    tmp_draw = ImageDraw.Draw(tmp)
    y = 140
    layouts: list[tuple[str, list[str], int, bool]] = []
    for date_label, body, warn in bubbles:
        wrapped = _wrap_text(tmp_draw, body, font_body, bubble_width - 48)
        h = 36 + len(wrapped) * 34 + 28
        layouts.append((date_label, wrapped, h, warn))
        y += 34 + h + 28

    height = max(620, y + 72)
    img = Image.new("RGB", (width, height), "#EEF2F0")
    draw = ImageDraw.Draw(img)

    # Top bar
    draw.rectangle((0, 0, width, 104), fill="#0F4C45")
    draw.text((padding, 22), header_title, font=font_header, fill="#FFFFFF")
    draw.text((padding, 62), "SMS Messages  ·  Fictional sample", font=font_sub, fill="#CFE6E2")

    # Bubbles
    cur_y = 134
    for date_label, wrapped, h, warn in layouts:
        date_bbox = draw.textbbox((0, 0), date_label, font=font_date)
        dw = date_bbox[2] - date_bbox[0]
        draw.text(((width - dw) // 2, cur_y), date_label, font=font_date, fill="#52605D")
        cur_y += 34

        bg = "#FDECEC" if warn else "#FFFFFF"
        border = "#D94343" if warn else "#D5DFDC"
        draw.rounded_rectangle(
            (padding, cur_y, padding + bubble_width, cur_y + h),
            radius=22,
            fill=bg,
            outline=border,
            width=2,
        )
        ty = cur_y + 24
        for line in wrapped:
            draw.text((padding + 24, ty), line, font=font_body, fill="#1B2A28")
            ty += 34
        cur_y += h + 28

    # Footer watermark
    foot_bbox = draw.textbbox((0, 0), footer_note, font=font_foot)
    fw = foot_bbox[2] - foot_bbox[0]
    draw.text(((width - fw) // 2, height - 42), footer_note, font=font_foot, fill="#6A7875")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    img.save(OUT_DIR / filename)


def main() -> None:
    _render_sms_screenshot(
        "meera_mixed_history.png",
        "JM-JVNPRM / CBIPEN",
        [
            (
                "12 Nov 2024 · 11:18 AM",
                "Dear Pensioner, your Jeevan Pramaan Digital Life Certificate (ID: JP2024-8812) has been ACCEPTED by Central Bank CPPC.",
                False,
            ),
            (
                "08 Nov 2025 · 03:42 PM",
                "Your Jeevan Pramaan ID JP2025-4491 has been generated successfully. Please check final status on https://jeevanpramaan.gov.in.",
                False,
            ),
        ],
    )

    _render_sms_screenshot(
        "sparsh_rejection.png",
        "JM-JVNPRM / PDA",
        [
            (
                "10 Nov 2025 · 09:55 AM",
                "Dear Pensioner, DLC Pramaan ID JP2025-7720 has been REJECTED by PDA. Reason: Disbursing agency mismatch (select SPARSH - PCDA Pensions). Please submit a fresh certificate.",
                False,
            ),
        ],
    )

    _render_sms_screenshot(
        "pension_scam_warning.png",
        "+91-98765-43210",
        [
            (
                "12 Nov 2025 · 04:10 PM",
                "URGENT: Your Jeevan Pramaan DLC is REJECTED and your pension will STOP in 2 hours! Install UpdateDLC.apk from http://bit.ly/dlc-fix-now and share OTP immediately.",
                True,
            ),
        ],
    )

    print(f"Generated 3 fictional demo screenshots in {OUT_DIR}")


if __name__ == "__main__":
    main()
