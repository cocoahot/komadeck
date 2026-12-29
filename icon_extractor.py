from __future__ import annotations

import ctypes
from ctypes import wintypes
import hashlib
import os
from pathlib import Path
from typing import Optional

from PIL import Image, ImageDraw
import win32com.client
import win32con
import win32gui
import win32ui

from debug_log import log_debug, log_exception

user32 = ctypes.windll.user32
shell32 = ctypes.windll.shell32

SHGFI_ICON = 0x000000100
SHGFI_LARGEICON = 0x000000000
SHGFI_USEFILEATTRIBUTES = 0x000000010
FILE_ATTRIBUTE_NORMAL = 0x00000080
FILE_ATTRIBUTE_DIRECTORY = 0x00000010


class SHFILEINFOW(ctypes.Structure):
    _fields_ = [
        ("hIcon", wintypes.HICON),
        ("iIcon", ctypes.c_int),
        ("dwAttributes", wintypes.DWORD),
        ("szDisplayName", wintypes.WCHAR * 260),
        ("szTypeName", wintypes.WCHAR * 80),
    ]


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("biSize", wintypes.DWORD),
        ("biWidth", wintypes.LONG),
        ("biHeight", wintypes.LONG),
        ("biPlanes", wintypes.WORD),
        ("biBitCount", wintypes.WORD),
        ("biCompression", wintypes.DWORD),
        ("biSizeImage", wintypes.DWORD),
        ("biXPelsPerMeter", wintypes.LONG),
        ("biYPelsPerMeter", wintypes.LONG),
        ("biClrUsed", wintypes.DWORD),
        ("biClrImportant", wintypes.DWORD),
    ]


def _resolve_lnk_info(lnk_path: str) -> tuple[str, str, int, str]:
    """Return (target_path, icon_file, icon_index, args) from a .lnk file."""
    target = ""
    icon_file = ""
    icon_index = 0
    args = ""
    try:
        shell = win32com.client.Dispatch("WScript.Shell")
        shortcut = shell.CreateShortCut(lnk_path)
        target = shortcut.TargetPath or ""
        args = shortcut.Arguments or ""
        icon_loc = shortcut.IconLocation or ""
        if icon_loc and icon_loc != ",0":
            parts = icon_loc.rsplit(",", 1)
            candidate = parts[0].strip().strip('"')
            if len(parts) == 2:
                try:
                    icon_index = int(parts[1].strip())
                except ValueError:
                    icon_index = 0
            if candidate:
                icon_file = os.path.expandvars(candidate)
    except Exception:
        pass
    return target, icon_file, icon_index, args


def _hicon_to_pil(hicon: int, size: int = 64) -> Optional[Image.Image]:
    """Convert a Win32 HICON handle to an RGBA Pillow Image."""
    hdc_screen = None
    hdc_mem = None
    hbmp = None
    try:
        hdc_screen = win32gui.GetDC(0)
        hdc_mem = win32ui.CreateDCFromHandle(hdc_screen).CreateCompatibleDC()

        bmi = BITMAPINFOHEADER()
        bmi.biSize = ctypes.sizeof(BITMAPINFOHEADER)
        bmi.biWidth = size
        bmi.biHeight = -size  # top-down DIB
        bmi.biPlanes = 1
        bmi.biBitCount = 32
        bmi.biCompression = 0  # BI_RGB

        gdi32 = ctypes.windll.gdi32
        bits = ctypes.c_void_p()
        hbmp = gdi32.CreateDIBSection(
            hdc_mem.GetSafeHdc(),
            ctypes.byref(bmi),
            0,  # DIB_RGB_COLORS
            ctypes.byref(bits),
            None,
            0,
        )
        if not hbmp or not bits.value:
            return None

        old_bmp = gdi32.SelectObject(hdc_mem.GetSafeHdc(), hbmp)
        buf_size = size * size * 4
        ctypes.memset(bits.value, 0, buf_size)

        # Draw icon into the 32-bit transparent DIB
        user32.DrawIconEx(
            hdc_mem.GetSafeHdc(),
            0,
            0,
            hicon,
            size,
            size,
            0,
            None,
            win32con.DI_NORMAL,
        )

        raw = ctypes.string_at(bits.value, buf_size)
        gdi32.SelectObject(hdc_mem.GetSafeHdc(), old_bmp)
        gdi32.DeleteObject(hbmp)
        hbmp = None

        img = Image.frombuffer("RGBA", (size, size), raw, "raw", "BGRA", 0, 1).copy()

        # Check if alpha channel is completely zero (legacy 24-bit icons)
        alpha = img.getchannel("A")
        if alpha.getextrema() == (0, 0):
            # Re-render with mask fallback
            return _hicon_to_pil_masked(hicon, size)

        return img
    except Exception:
        return None
    finally:
        if hbmp:
            try:
                ctypes.windll.gdi32.DeleteObject(hbmp)
            except Exception:
                pass
        if hdc_mem:
            try:
                hdc_mem.DeleteDC()
            except Exception:
                pass
        if hdc_screen:
            try:
                win32gui.ReleaseDC(0, hdc_screen)
            except Exception:
                pass


def _hicon_to_pil_masked(hicon: int, size: int = 64) -> Optional[Image.Image]:
    """Fallback converter for icons without an embedded alpha channel."""
    try:
        hdc = win32ui.CreateDCFromHandle(win32gui.GetDC(0))
        hbmp_color = win32ui.CreateBitmap()
        hbmp_color.CreateCompatibleBitmap(hdc, size, size)
        hdc_mem = hdc.CreateCompatibleDC()
        hdc_mem.SelectObject(hbmp_color)
        hdc_mem.FillSolidRect((0, 0, size, size), 0x000000)
        win32gui.DrawIconEx(
            hdc_mem.GetSafeHdc(), 0, 0, hicon, size, size, 0, None, win32con.DI_IMAGE
        )
        color_info = hbmp_color.GetInfo()
        color_bits = hbmp_color.GetBitmapBits(True)
        color_img = Image.frombuffer(
            "RGB",
            (color_info["bmWidth"], color_info["bmHeight"]),
            color_bits,
            "raw",
            "BGRX",
            0,
            1,
        ).copy()

        hbmp_mask = win32ui.CreateBitmap()
        hbmp_mask.CreateCompatibleBitmap(hdc, size, size)
        hdc_mem.SelectObject(hbmp_mask)
        hdc_mem.FillSolidRect((0, 0, size, size), 0xFFFFFF)
        win32gui.DrawIconEx(
            hdc_mem.GetSafeHdc(), 0, 0, hicon, size, size, 0, None, win32con.DI_MASK
        )
        mask_info = hbmp_mask.GetInfo()
        mask_bits = hbmp_mask.GetBitmapBits(True)
        mask_img = Image.frombuffer(
            "L",
            (mask_info["bmWidth"], mask_info["bmHeight"]),
            mask_bits,
            "raw",
            "BGRX",
            0,
            1,
        ).copy()
        alpha = mask_img.point(lambda p: 0 if p > 128 else 255)
        color_img.putalpha(alpha)

        win32gui.DeleteObject(hbmp_color.GetHandle())
        win32gui.DeleteObject(hbmp_mask.GetHandle())
        hdc_mem.DeleteDC()
        return color_img
    except Exception:
        return None


def _extract_private_icon(path: str, index: int = 0, size: int = 64) -> Optional[Image.Image]:
    if not path or not os.path.exists(path):
        return None
    hicons = (wintypes.HICON * 1)()
    icon_ids = (wintypes.UINT * 1)()
    try:
        extracted = user32.PrivateExtractIconsW(
            path, index, size, size, hicons, icon_ids, 1, 0
        )
        if extracted > 0 and hicons[0]:
            try:
                return _hicon_to_pil(hicons[0], size)
            finally:
                user32.DestroyIcon(hicons[0])
    except Exception:
        pass
    return None


def _extract_shell_icon(path: str, is_dir: bool = False, size: int = 64) -> Optional[Image.Image]:
    shfi = SHFILEINFOW()
    flags = SHGFI_ICON | SHGFI_LARGEICON
    attrs = FILE_ATTRIBUTE_DIRECTORY if is_dir else FILE_ATTRIBUTE_NORMAL
    if not os.path.exists(path):
        flags |= SHGFI_USEFILEATTRIBUTES
    try:
        res = shell32.SHGetFileInfoW(path, attrs, ctypes.byref(shfi), ctypes.sizeof(shfi), flags)
        if res and shfi.hIcon:
            try:
                return _hicon_to_pil(shfi.hIcon, size)
            finally:
                user32.DestroyIcon(shfi.hIcon)
    except Exception:
        pass
    return None


def extract_icon_png(
    target_path: str,
    icons_dir: Path,
    *,
    source_lnk: Optional[str] = None,
    size: int = 64,
) -> Optional[str]:
    """Extract an icon to a cached PNG file and return its path string."""
    icons_dir.mkdir(parents=True, exist_ok=True)
    key = (source_lnk or target_path).lower()
    digest = hashlib.sha1(key.encode("utf-8", errors="ignore")).hexdigest()[:16]
    out_path = icons_dir / f"{digest}.png"
    if out_path.exists() and out_path.stat().st_size > 0:
        return str(out_path)

    img: Optional[Image.Image] = None

    # 1. If it's a .lnk shortcut, try its explicit IconLocation first
    lnk = source_lnk if (source_lnk and source_lnk.lower().endswith(".lnk")) else None
    if not lnk and target_path.lower().endswith(".lnk"):
        lnk = target_path

    if lnk and os.path.exists(lnk):
        lnk_target, icon_file, icon_index, _ = _resolve_lnk_info(lnk)
        if icon_file:
            if icon_file.lower().endswith(".ico") and os.path.exists(icon_file):
                try:
                    with Image.open(icon_file) as ico:
                        img = ico.convert("RGBA").resize((size, size), Image.Resampling.LANCZOS)
                except Exception:
                    img = None
            if img is None:
                img = _extract_private_icon(icon_file, icon_index, size)
        if img is None and lnk_target:
            img = _extract_private_icon(lnk_target, 0, size)
        if img is None:
            img = _extract_shell_icon(lnk, is_dir=False, size=size)

    # 2. Direct target (.exe, .ico, file, folder)
    if img is None and target_path:
        expanded = os.path.expandvars(target_path)
        if expanded.lower().endswith(".ico") and os.path.exists(expanded):
            try:
                with Image.open(expanded) as ico:
                    img = ico.convert("RGBA").resize((size, size), Image.Resampling.LANCZOS)
            except Exception:
                img = None
        if img is None and os.path.isfile(expanded):
            ext = Path(expanded).suffix.lower()
            if ext in {".exe", ".dll", ".cpl", ".msc"}:
                img = _extract_private_icon(expanded, 0, size)
        if img is None:
            img = _extract_shell_icon(expanded, is_dir=os.path.isdir(expanded), size=size)

    if img is None:
        log_debug(f"Icon extraction failed: no image extracted (target={target_path!r}, source_lnk={source_lnk!r})")
        return None

    try:
        # Trim empty canvas if completely blank
        if img.getchannel("A").getextrema() == (0, 0):
            log_debug(f"Icon extraction failed: blank alpha image (target={target_path!r}, source_lnk={source_lnk!r})")
            return None
        img.save(out_path, "PNG")
        return str(out_path)
    except Exception as exc:
        log_exception(f"Icon extraction failed: save error (target={target_path!r}, out={out_path})", exc)
        return None


def make_app_icon_image(size: int = 256) -> Image.Image:
    """Create the minimalist Launch Deck icon (4 rounded squares in a dark squircle)."""
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    pad = int(size * 0.06)
    radius = int(size * 0.24)
    draw.rounded_rectangle(
        [pad, pad, size - pad, size - pad],
        radius=radius,
        fill=(22, 24, 29, 255),
        outline=(62, 66, 78, 255),
        width=max(2, size // 64),
    )

    inner_pad = int(size * 0.24)
    gap = int(size * 0.08)
    cell = (size - inner_pad * 2 - gap) // 2
    r_cell = max(3, int(cell * 0.28))

    colors = [
        (244, 245, 248, 255),
        (140, 162, 255, 255),
        (140, 162, 255, 200),
        (244, 245, 248, 175),
    ]
    idx = 0
    for row in range(2):
        for col in range(2):
            x0 = inner_pad + col * (cell + gap)
            y0 = inner_pad + row * (cell + gap)
            draw.rounded_rectangle(
                [x0, y0, x0 + cell, y0 + cell],
                radius=r_cell,
                fill=colors[idx],
            )
            idx += 1

    return img


def ensure_app_ico(out_path: Path) -> Path:
    """Generate launch_deck.ico if missing."""
    if not out_path.exists():
        out_path.parent.mkdir(parents=True, exist_ok=True)
        img = make_app_icon_image(256)
        img.save(
            out_path,
            format="ICO",
            sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
        )
    return out_path
