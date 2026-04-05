#!/usr/bin/env python3
"""
GPG Secret Key Paper Backup PDF Generator (8-page booklet)

Usage:
    python gpg-paper-backup.py secret-key-backup.asc -o backup.pdf
    python gpg-paper-backup.py --restore base32.txt -o restored.asc

Requirements:
    pip install reportlab qrcode pillow
"""

import argparse
import base64
import hashlib
import io
import os
import re
import sys
import textwrap
from datetime import datetime

import qrcode
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

# ---------------------------------------------------------------------------
# Font setup: Menlo on macOS, fallback to Courier
# ---------------------------------------------------------------------------
FONT = "Courier"
FONT_BOLD = "Courier-Bold"

_FONTS_REGISTERED = False


def _register_fonts() -> None:
    global FONT, FONT_BOLD, _FONTS_REGISTERED
    if _FONTS_REGISTERED:
        return
    _FONTS_REGISTERED = True

    from pathlib import Path

    try:
        from reportlab.pdfbase import pdfmetrics
        from reportlab.pdfbase.ttfonts import TTFont
    except ImportError:
        return

    menlo_path = Path("/System/Library/Fonts/Menlo.ttc")
    if menlo_path.exists():
        try:
            pdfmetrics.registerFont(TTFont("Menlo", str(menlo_path), subfontIndex=0))
            pdfmetrics.registerFont(TTFont("Menlo-Bold", str(menlo_path), subfontIndex=1))
            FONT = "Menlo"
            FONT_BOLD = "Menlo-Bold"
            print("[font] Menlo registered")
        except Exception as e:
            print(f"[font] Menlo failed, using Courier: {e}")
    else:
        print("[font] Menlo not found, using Courier fallback")

# ---------------------------------------------------------------------------
# Crockford's Base32
# ---------------------------------------------------------------------------
CROCKFORD_ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"


def crockford_encode(data: bytes) -> str:
    if not data:
        return ""
    n = int.from_bytes(data, "big")
    if n == 0:
        return "0" * ((len(data) * 8 + 4) // 5)
    chars = []
    while n > 0:
        chars.append(CROCKFORD_ALPHABET[n % 32])
        n //= 32
    zero_bytes = len(data) - len(data.lstrip(b"\x00"))
    return "0" * ((zero_bytes * 8 + 4) // 5) + "".join(reversed(chars))


def crockford_decode(s: str) -> bytes:
    s = s.upper().strip()
    s = s.replace("O", "0").replace("I", "1").replace("L", "1")
    s = re.sub(r"[^0-9A-HJKMNP-TV-Z]", "", s)
    if not s:
        return b""
    n = 0
    for ch in s:
        n = n * 32 + CROCKFORD_ALPHABET.index(ch)
    byte_len = (len(s) * 5) // 8
    return n.to_bytes(byte_len, "big")


# ---------------------------------------------------------------------------
# ASCII Armor helpers
# ---------------------------------------------------------------------------
def extract_binary_from_asc(key_text: str) -> tuple[str, bytes, str]:
    lines = key_text.strip().splitlines()
    header_line = lines[0]
    body_start = 1
    for i, line in enumerate(lines[1:], 1):
        if line.strip() == "":
            body_start = i + 1
            break
        if not line.startswith(" ") and ":" not in line:
            body_start = i
            break
    body_lines = []
    crc_line = ""
    for line in lines[body_start:-1]:
        stripped = line.strip()
        if stripped.startswith("=") and len(stripped) <= 5:
            crc_line = stripped
        else:
            body_lines.append(stripped)
    raw_bytes = base64.b64decode("".join(body_lines))
    return header_line, raw_bytes, crc_line


# ---------------------------------------------------------------------------
# QR codes
# ---------------------------------------------------------------------------
def generate_qr_codes(data: str, max_bytes: int = 2000) -> list:
    chunks = [data[i : i + max_bytes] for i in range(0, len(data), max_bytes)]
    images = []
    for i, chunk in enumerate(chunks):
        qr = qrcode.QRCode(
            version=None,
            error_correction=qrcode.constants.ERROR_CORRECT_H,
            box_size=4,
            border=2,
        )
        qr.add_data(chunk)
        qr.make(fit=True)
        img = qr.make_image(fill_color="black", back_color="white")
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        buf.seek(0)
        images.append((buf, f"Part {i + 1}/{len(chunks)}"))
    return images


# ---------------------------------------------------------------------------
# PDF helpers
# ---------------------------------------------------------------------------
MARGIN = 20 * mm
FOOTER_Y = MARGIN - 5 * mm
FOOTER_TEXT = "CONFIDENTIAL - Store securely"


def _footer(c, w):
    c.setFont(FONT, 7)
    c.drawCentredString(w / 2, FOOTER_Y, FOOTER_TEXT)


def _page_number(c, w, page_num):
    c.setFont(FONT, 7)
    c.drawCentredString(w / 2, FOOTER_Y - 4 * mm, f"- {page_num} -")


# ---------------------------------------------------------------------------
# PDF creation - 8-page booklet
# ---------------------------------------------------------------------------
def create_pdf(asc_path: str, output_path: str) -> None:
    _register_fonts()

    with open(asc_path, "r") as f:
        key_text = f.read().strip()

    sha256 = hashlib.sha256(key_text.encode()).hexdigest()
    header_line, raw_bytes, crc_line = extract_binary_from_asc(key_text)
    b32_text = crockford_encode(raw_bytes)
    b32_sha256 = hashlib.sha256(raw_bytes).hexdigest()
    generated = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    c = canvas.Canvas(output_path, pagesize=A4)
    w, h = A4
    page_count = 0

    # ===================================================================
    # Page 1: Cover
    # ===================================================================
    page_count += 1
    y = h / 2 + 40 * mm

    c.setStrokeColorRGB(0.2, 0.2, 0.2)
    c.setLineWidth(2)
    c.line(MARGIN, y + 15 * mm, w - MARGIN, y + 15 * mm)
    c.setLineWidth(0.5)
    c.line(MARGIN, y + 13 * mm, w - MARGIN, y + 13 * mm)

    c.setFont(FONT_BOLD, 24)
    c.drawCentredString(w / 2, y, "GPG SECRET KEY")
    y -= 12 * mm
    c.setFont(FONT, 18)
    c.drawCentredString(w / 2, y, "Paper Backup")
    y -= 20 * mm

    c.setLineWidth(0.5)
    c.line(MARGIN + 40 * mm, y, w - MARGIN - 40 * mm, y)
    y -= 15 * mm

    meta_items = [
        f"Generated:  {generated}",
        f"Source:     {asc_path}",
        f"Format:     {header_line}",
        f"Raw size:   {len(raw_bytes)} bytes",
        "",
        "SHA-256 (armor text):",
        f"  {sha256}",
        "",
        "SHA-256 (binary):",
        f"  {b32_sha256}",
    ]
    c.setFont(FONT, 9)
    for item in meta_items:
        c.drawCentredString(w / 2, y, item)
        y -= 5 * mm

    bottom_y = MARGIN + 20 * mm
    c.setLineWidth(0.5)
    c.line(MARGIN + 40 * mm, bottom_y, w - MARGIN - 40 * mm, bottom_y)
    c.setLineWidth(2)
    c.line(MARGIN, bottom_y - 2 * mm, w - MARGIN, bottom_y - 2 * mm)

    _footer(c, w)
    _page_number(c, w, page_count)

    # ===================================================================
    # Page 2: ASCII Armor (original Base64)
    # ===================================================================
    c.showPage()
    page_count += 1
    y = h - MARGIN

    c.setFont(FONT_BOLD, 14)
    c.drawString(MARGIN, y, "ASCII Armor (Original Base64)")
    y -= 6 * mm
    c.setFont(FONT, 8)
    c.drawString(MARGIN, y, "Direct import:  gpg --import <this file>")
    y -= 8 * mm

    c.setStrokeColorRGB(0.3, 0.3, 0.3)
    c.setLineWidth(0.5)
    c.line(MARGIN, y, w - MARGIN, y)
    y -= 5 * mm

    font_size = 7.5
    line_height = font_size * 1.35
    c.setFont(FONT, font_size)

    chars_per_line = 100
    lines = []
    for raw_line in key_text.splitlines():
        if len(raw_line) <= chars_per_line:
            lines.append(raw_line)
        else:
            lines.extend(textwrap.wrap(raw_line, chars_per_line))

    for line in lines:
        if y < MARGIN + 10 * mm:
            _footer(c, w)
            _page_number(c, w, page_count)
            c.showPage()
            page_count += 1
            y = h - MARGIN
            c.setFont(FONT, font_size)
        c.drawString(MARGIN, y, line)
        y -= line_height

    _footer(c, w)
    _page_number(c, w, page_count)

    # ===================================================================
    # Page 3: Crockford's Base32 (OCR-friendly)
    # ===================================================================
    c.showPage()
    page_count += 1
    y = h - MARGIN

    c.setFont(FONT_BOLD, 14)
    c.drawString(MARGIN, y, "Crockford's Base32 (OCR-Friendly)")
    y -= 6 * mm
    c.setFont(FONT, 8)
    c.drawString(MARGIN, y, "Alphabet: 0-9 A-H J-K M N P-T V-Z   (excludes I, L, O, U)")
    y -= 5 * mm
    c.drawString(
        MARGIN, y,
        f"Encoded: {len(b32_text)} chars  |  Raw: {len(raw_bytes)} bytes  |  Armor: {header_line}",
    )
    if crc_line:
        y -= 5 * mm
        c.drawString(MARGIN, y, f"Armor CRC: {crc_line}")
    y -= 5 * mm
    c.drawString(MARGIN, y, f"Binary SHA-256: {b32_sha256}")
    y -= 8 * mm

    c.setStrokeColorRGB(0.3, 0.3, 0.3)
    c.setLineWidth(0.5)
    c.line(MARGIN, y, w - MARGIN, y)
    y -= 5 * mm

    grouped = " ".join(b32_text[i : i + 5] for i in range(0, len(b32_text), 5))
    b32_lines = textwrap.wrap(grouped, 96)

    fs_b32 = 8
    lh_b32 = fs_b32 * 1.4
    c.setFont(FONT_BOLD, fs_b32)

    for line in b32_lines:
        if y < MARGIN + 10 * mm:
            _footer(c, w)
            _page_number(c, w, page_count)
            c.showPage()
            page_count += 1
            y = h - MARGIN
            c.setFont(FONT_BOLD, fs_b32)
        c.drawString(MARGIN, y, line)
        y -= lh_b32

    _footer(c, w)
    _page_number(c, w, page_count)

    # ===================================================================
    # Page 4: QR Code
    # ===================================================================
    qr_images = generate_qr_codes(key_text)

    c.showPage()
    page_count += 1
    y = h - MARGIN

    c.setFont(FONT_BOLD, 14)
    c.drawString(MARGIN, y, "QR Code Backup")
    y -= 6 * mm
    c.setFont(FONT, 8)
    c.drawString(MARGIN, y, f"Error correction: HIGH (H)  |  Parts: {len(qr_images)}")
    y -= 5 * mm
    c.drawString(MARGIN, y, f"SHA-256 (armor text): {sha256}")
    y -= 8 * mm

    c.setStrokeColorRGB(0.3, 0.3, 0.3)
    c.setLineWidth(0.5)
    c.line(MARGIN, y, w - MARGIN, y)
    y -= 8 * mm

    qr_size = 70 * mm

    for buf, label in qr_images:
        if y - qr_size < MARGIN + 10 * mm:
            _footer(c, w)
            _page_number(c, w, page_count)
            c.showPage()
            page_count += 1
            y = h - MARGIN
        img_reader = ImageReader(buf)
        qr_x = (w - qr_size) / 2
        c.drawImage(img_reader, qr_x, y - qr_size, qr_size, qr_size)
        c.setFont(FONT, 10)
        c.drawCentredString(w / 2, y - qr_size - 5 * mm, label)
        y -= qr_size + 15 * mm

    _footer(c, w)
    _page_number(c, w, page_count)

    # ===================================================================
    # Page 5: Recovery Instructions
    # ===================================================================
    c.showPage()
    page_count += 1
    y = h - MARGIN

    c.setFont(FONT_BOLD, 14)
    c.drawString(MARGIN, y, "Recovery Instructions")
    y -= 10 * mm

    c.setStrokeColorRGB(0.3, 0.3, 0.3)
    c.setLineWidth(0.5)
    c.line(MARGIN, y, w - MARGIN, y)
    y -= 8 * mm

    sections = [
        ("Method 1: QR Code (recommended)", [
            "1. Scan the QR code(s) on page 4 with any QR reader app.",
            "2. Save the decoded text as 'restored.asc'.",
            "3. Import:  gpg --import restored.asc",
        ]),
        ("Method 2: Crockford's Base32 + this script", [
            "1. OCR or manually type the Base32 text from page 3.",
            "   Save as a plain text file (whitespace is ignored).",
            "2. Run:",
            "     python gpg-paper-backup.py --restore base32.txt -o restored.asc",
            "3. Import:  gpg --import restored.asc",
            "",
            "   OCR error auto-correction: O->0, I->1, L->1",
        ]),
        ("Method 3: ASCII Armor (direct)", [
            "1. OCR or manually type the ASCII armor text from page 2.",
            "   Preserve the header/footer lines exactly.",
            "2. Save as 'restored.asc'.",
            "3. Import:  gpg --import restored.asc",
        ]),
        ("Verification", [
            "After restoring, verify the SHA-256 checksums:",
            "",
            f"  Armor text SHA-256:",
            f"    {sha256}",
            "",
            f"  Binary SHA-256:",
            f"    {b32_sha256}",
        ]),
        ("Dependencies", [
            "  pip install reportlab qrcode pillow",
        ]),
    ]

    for title, steps in sections:
        c.setFont(FONT_BOLD, 10)
        c.drawString(MARGIN, y, title)
        y -= 6 * mm
        c.setFont(FONT, 8)
        for step in steps:
            if y < MARGIN + 10 * mm:
                _footer(c, w)
                _page_number(c, w, page_count)
                c.showPage()
                page_count += 1
                y = h - MARGIN
            c.drawString(MARGIN + 5 * mm, y, step)
            y -= 4 * mm
        y -= 4 * mm

    _footer(c, w)

    # ===================================================================
    # Source Code: gpg-paper-backup.py
    # ===================================================================

    # Read own source code
    try:
        script_path = os.path.abspath(sys.argv[0])
        with open(script_path, "r") as sf:
            source_lines = sf.read().splitlines()
    except Exception:
        source_lines = ["# Source code could not be read."]

    source_sha256 = hashlib.sha256("\n".join(source_lines).encode()).hexdigest()

    c.showPage()
    page_count += 1
    y = h - MARGIN

    c.setFont(FONT_BOLD, 14)
    c.drawString(MARGIN, y, "Source Code: gpg-paper-backup.py")
    y -= 6 * mm
    c.setFont(FONT, 7.5)
    c.drawString(MARGIN, y, f"SHA-256: {source_sha256}  |  {len(source_lines)} lines")
    y -= 5 * mm
    c.drawString(MARGIN, y, "OCR or manually type this script to restore the --restore functionality.")
    y -= 7 * mm

    c.setStrokeColorRGB(0.3, 0.3, 0.3)
    c.setLineWidth(0.5)
    c.line(MARGIN, y, w - MARGIN, y)
    y -= 4 * mm

    src_font_size = 5.5
    src_line_height = src_font_size * 1.3
    c.setFont(FONT, src_font_size)

    for i, src_line in enumerate(source_lines, 1):
        if y < MARGIN + 10 * mm:
            _footer(c, w)
            c.showPage()
            page_count += 1
            y = h - MARGIN
            c.setFont(FONT, src_font_size)

        # Line number + content (truncate if too long)
        numbered = f"{i:4d}  {src_line}"
        if len(numbered) > 135:
            numbered = numbered[:132] + "..."
        c.drawString(MARGIN, y, numbered)
        y -= src_line_height

    _footer(c, w)

    # ===================================================================
    # Blank pages: pad to next multiple of 4 (booklet-friendly)
    # ===================================================================
    # +1 for back cover
    target_pages = page_count + 1
    remainder = target_pages % 4
    if remainder != 0:
        target_pages += 4 - remainder

    while page_count < target_pages - 1:
        c.showPage()
        page_count += 1
        c.setFont(FONT, 9)
        c.drawCentredString(w / 2, h / 2, "This page is intentionally left blank.")
        _footer(c, w)
        _page_number(c, w, page_count)

    # ===================================================================
    # Page 8: Back Cover
    # ===================================================================
    c.showPage()
    page_count += 1
    y = h / 2 + 30 * mm

    c.setStrokeColorRGB(0.2, 0.2, 0.2)
    c.setLineWidth(2)
    c.line(MARGIN, y + 15 * mm, w - MARGIN, y + 15 * mm)
    c.setLineWidth(0.5)
    c.line(MARGIN, y + 13 * mm, w - MARGIN, y + 13 * mm)

    c.setFont(FONT_BOLD, 16)
    c.drawCentredString(w / 2, y, "Storage Guidelines")
    y -= 15 * mm

    guidelines = [
        "Store in a fireproof and waterproof safe or bank deposit box.",
        "Keep away from direct sunlight to prevent fading.",
        "Consider lamination to protect against moisture.",
        "The recovery script source code is included in this document.",
        "Periodically verify the QR code is still scannable.",
        "Do NOT store this document digitally or in the cloud.",
        "Consider splitting across multiple secure locations.",
        "",
        f"Generated: {generated}",
    ]
    c.setFont(FONT, 10)
    for line in guidelines:
        c.drawCentredString(w / 2, y, line)
        y -= 6 * mm

    bottom_y = MARGIN + 20 * mm
    c.setLineWidth(0.5)
    c.line(MARGIN + 40 * mm, bottom_y, w - MARGIN - 40 * mm, bottom_y)
    c.setLineWidth(2)
    c.line(MARGIN, bottom_y - 2 * mm, w - MARGIN, bottom_y - 2 * mm)

    _footer(c, w)
    _page_number(c, w, page_count)

    c.save()
    print(f"PDF saved:    {output_path}")
    print(f"Total pages:  {page_count}")
    print(f"SHA-256:      {sha256}")
    print(f"QR parts:     {len(qr_images)}")


# ---------------------------------------------------------------------------
# Restore from Crockford's Base32
# ---------------------------------------------------------------------------
def restore_asc(b32_path: str, output_path: str, header: str) -> None:
    with open(b32_path, "r") as f:
        b32_text = f.read()

    b32_clean = re.sub(r"\s+", "", b32_text)
    raw_bytes = crockford_decode(b32_clean)

    b64 = base64.b64encode(raw_bytes).decode()
    b64_lines = textwrap.wrap(b64, 76)

    # CRC24 for PGP armor
    crc = 0xB704CE
    for byte in raw_bytes:
        crc ^= byte << 16
        for _ in range(8):
            crc <<= 1
            if crc & 0x1000000:
                crc ^= 0x1864CFB
    crc &= 0xFFFFFF
    crc_b64 = base64.b64encode(crc.to_bytes(3, "big")).decode()

    footer = header.replace("BEGIN", "END")

    with open(output_path, "w") as f:
        f.write(header + "\n\n")
        for line in b64_lines:
            f.write(line + "\n")
        f.write(f"={crc_b64}\n")
        f.write(footer + "\n")

    sha256 = hashlib.sha256(raw_bytes).hexdigest()
    print(f"Restored:       {output_path}")
    print(f"Binary SHA-256: {sha256}")


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="GPG key paper backup PDF generator")
    parser.add_argument("input", help="Path to .asc file (or Base32 text with --restore)")
    parser.add_argument("-o", "--output", default="gpg-paper-backup.pdf", help="Output path")
    parser.add_argument("--restore", action="store_true", help="Restore .asc from Base32 text")
    parser.add_argument(
        "--header",
        default="-----BEGIN PGP PRIVATE KEY BLOCK-----",
        help="PGP armor header (for --restore)",
    )
    args = parser.parse_args()

    if args.restore:
        restore_asc(args.input, args.output, args.header)
    else:
        create_pdf(args.input, args.output)
