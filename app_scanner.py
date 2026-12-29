from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import time
from typing import Any, Optional
import uuid
import xml.etree.ElementTree as ET

from PIL import Image

from auto_classifier import classify_item
from debug_log import log_debug, log_exception
from icon_extractor import extract_icon_png

SKIP_STARTMENU_KEYWORDS = (
    "uninstall",
    "アンインストール",
    "削除",
    "readme",
    "help",
    "ヘルプ",
    "documentation",
    "ドキュメント",
    "manual",
    "マニュアル",
    "website",
    "web サイト",
    "license",
    "ライセンス",
    "release notes",
    "リリース ノート",
    "change log",
    "changelog",
)

SKIP_STORE_NAME_KEYWORDS = (
    "feedback",
    "フィードバック",
    "get started",
    "はじめに",
    "tips",
    "narrator",
    "magnifier",
    "on-screen",
    "speech",
    "quick assist",
    "クイック アシスト",
    "問い合わせ",
    "get help",
    "クリックで実行",
    "スマートフォン連携",
    "windows セキュリティ",
    "windows バックアップ",
    "windows サブシステム",
    "rapid storage",
    "family",
    "microsoft ニュース",
    "マップ",
    "game bar",
    "sound recorder",
    "サウンド レコーダー",
    "solitaire",
    "realtek audio console",
    "python 3.",
    "idle (python",
    "power automate",
    "teams (personal)",
)

SKIP_STORE_APPID_KEYWORDS = (
    "runtime",
    "framework",
    "extension",
    "redist",
    "vclibs",
    "windowsapp",
    "sechealthui",
    "webexperience",
    "desktopinstaller",
)

SKIP_EXE_DIR_KEYWORDS = (
    "windows defender",
    "windows mail",
    "windows nt",
    "windows photo viewer",
    "internet explorer",
    "windowspowershell",
    "common files",
    "modifiablewindowsapps",
    "microsoft.net",
    "openal",
    "realtek",
    "intel",
    "riot vanguard",
    "easyanticheat",
    "nortoninstaller",
    "softdenchi",
    "microsoft update health tools",
    "dotnet",
    "eclipse adoptium",
    "edgeupdate",
    "edgecore",
    "google\\update",
    "mozilla maintenance service",
    "mcafee",
    "norton security",
    "xboxservice",
    "microsoft gameinput",
    "nvidia corporation",
    "windowsapps",
    "node_modules",
    ".venv",
    "venv",
    "crashpad",
    "installer",
    "uninstaller",
    "locales",
    "resources",
)

SKIP_EXE_NAME_KEYWORDS = (
    "unins",
    "setup",
    "install",
    "update",
    "helper",
    "crash",
    "report",
    "handler",
    "service",
    "daemon",
    "broker",
    "agent",
    "redist",
    "vcredist",
    "dxsetup",
    "elevat",
    "notif",
    "overlay",
    "webview",
    "maint",
    "repair",
    "cleanup",
    "migrate",
    "register",
    "driver",
    "sandbox",
    "renderer",
    "diagnos",
    "telemetry",
    "watchdog",
    "splash",
    "bootstrap",
    "stub",
    "cli",
    "test",
    "bench",
    "debug",
    "dump",
    "python",
    "node.exe",
    "ffmpeg",
    "ffprobe",
    "7z",
    "tar.exe",
    "curl.exe",
    "openssl",
    "sqlite",
    "git-",
    "bash.exe",
    "sh.exe",
    "launchdeck",
    "komadeck",
    "svc.exe",
    "vmmgr",
    "adb.exe",
    "aapt",
    "ctags",
    "flac",
)


def _norm_name(name: str) -> str:
    return re.sub(r"[^a-z0-9ぁ-んァ-ン一-龥]+", "", (name or "").lower())


def _should_skip_startmenu(name: str) -> bool:
    low = name.lower()
    return any(kw in low for kw in SKIP_STARTMENU_KEYWORDS)


def _run_ps_json(script: str, timeout: int = 20) -> list[dict[str, Any]]:
    try:
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", script],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        if proc.returncode != 0 or not proc.stdout.strip():
            log_debug(f"PowerShell scan returned rc={proc.returncode} (stdout_empty={not proc.stdout.strip()})")
            return []
        data = json.loads(proc.stdout)
        if isinstance(data, dict):
            return [data]
        if isinstance(data, list):
            return [x for x in data if isinstance(x, dict)]
    except Exception as exc:
        log_exception("_run_ps_json failed", exc)
    return []


def _find_best_store_logo(pkg_dir: Path, rel_path: str) -> Optional[Path]:
    if not rel_path:
        return None
    rel = rel_path.replace("/", os.sep).replace("\\", os.sep)
    candidate = pkg_dir / rel
    parent = candidate.parent
    stem = candidate.stem
    ext = candidate.suffix or ".png"
    if not parent.exists():
        return None

    pat = re.compile(r"^" + re.escape(stem) + r"(\..+)?" + re.escape(ext) + r"$", re.IGNORECASE)
    matches: list[tuple[int, Path]] = []
    for f in parent.iterdir():
        if not f.is_file() or not pat.match(f.name):
            continue
        low = f.name.lower()
        if "contrast-" in low or "altform-lightunplated" in low:
            continue
        score = 0
        if "altform-unplated" in low:
            score += 200
        m_ts = re.search(r"targetsize-(\d+)", low)
        if m_ts:
            sz = int(m_ts.group(1))
            score += 500 + (100 - abs(sz - 64)) if sz >= 48 else sz
        m_sc = re.search(r"scale-(\d+)", low)
        if m_sc:
            score += 100 + int(m_sc.group(1))
        if f.name.lower() == (stem + ext).lower():
            score += 50
        try:
            if f.stat().st_size < 200:
                continue
        except OSError:
            continue
        matches.append((score, f))

    if not matches:
        return None
    matches.sort(key=lambda x: -x[0])
    return matches[0][1]


def _extract_store_icon_png(pkg_dir: Path, target_key: str, icons_dir: Path) -> Optional[str]:
    manifest = pkg_dir / "AppxManifest.xml"
    if not manifest.exists():
        log_debug(f"Store icon extraction failed: missing AppxManifest.xml ({pkg_dir})")
        return None
    try:
        root = ET.parse(manifest).getroot()
    except Exception as exc:
        log_exception(f"Store icon extraction failed: manifest parse error ({manifest})", exc)
        return None

    logo_paths: list[str] = []
    for elem in root.iter():
        tag = elem.tag.split("}")[-1]
        if tag == "VisualElements":
            for attr in ("Square44x44Logo", "Square150x150Logo", "Logo"):
                val = elem.attrib.get(attr)
                if val:
                    logo_paths.append(val)
        elif tag == "Properties":
            for ch in elem:
                if ch.tag.split("}")[-1] == "Logo" and ch.text:
                    logo_paths.append(ch.text.strip())

    chosen: Optional[Path] = None
    for lp in logo_paths:
        found = _find_best_store_logo(pkg_dir, lp)
        if found:
            chosen = found
            break

    if not chosen:
        assets = pkg_dir / "Assets"
        if assets.exists():
            cands: list[tuple[int, Path]] = []
            for f in assets.rglob("*.png"):
                low = f.name.lower()
                if any(x in low for x in ("contrast-", "splash", "wide", "banner")):
                    continue
                if any(x in low for x in ("44x44", "applist", "logo", "icon")):
                    try:
                        cands.append((f.stat().st_size, f))
                    except OSError:
                        pass
            if cands:
                cands.sort(key=lambda x: -x[0])
                chosen = cands[0][1]

    if not chosen:
        log_debug(f"Store icon extraction failed: no logo asset found ({pkg_dir}, target={target_key!r})")
        return None

    try:
        icons_dir.mkdir(parents=True, exist_ok=True)
        digest = hashlib.sha1(target_key.lower().encode("utf-8", errors="ignore")).hexdigest()[:16]
        out_path = icons_dir / f"{digest}.png"
        with Image.open(chosen) as im:
            im = im.convert("RGBA")
            im.thumbnail((96, 96), Image.Resampling.LANCZOS)
            im.save(out_path, "PNG")
        return str(out_path)
    except Exception as exc:
        log_exception(f"Store icon extraction failed: save error ({chosen})", exc)
        return None


def scan_start_menu_items(
    existing_items: list[dict[str, Any]],
    icons_dir: Path,
    *,
    extract_icons: bool = True,
    auto_classify: bool = True,
) -> list[dict[str, Any]]:
    roots = []
    for env_key in ("ProgramData", "APPDATA"):
        val = os.environ.get(env_key)
        if val:
            p = Path(val) / "Microsoft" / "Windows" / "Start Menu" / "Programs"
            if p.exists():
                roots.append(p)

    by_id = {it["id"] for it in existing_items}
    by_name = {_norm_name(it.get("name", "")) for it in existing_items}
    added: list[dict[str, Any]] = []

    for root in roots:
        for lnk in root.rglob("*.lnk"):
            stem = lnk.stem.strip()
            if not stem or _should_skip_startmenu(stem):
                continue
            item_id = "sm_" + hashlib.sha1(str(lnk).lower().encode("utf-8", errors="ignore")).hexdigest()[:14]
            norm = _norm_name(stem)
            if item_id in by_id or not norm or norm in by_name:
                continue

            icon_path = extract_icon_png(str(lnk), icons_dir, source_lnk=str(lnk)) if extract_icons else None
            cat = classify_item(stem, str(lnk), "app") if auto_classify else ""
            added.append(
                {
                    "id": item_id,
                    "name": stem,
                    "target": str(lnk),
                    "args": "",
                    "working_dir": "",
                    "kind": "app",
                    "category": cat,
                    "source": "startmenu",
                    "icon_path": icon_path,
                    "launch_count": 0,
                    "last_launched": 0.0,
                    "hidden": False,
                    "created_at": time.time(),
                }
            )
            by_id.add(item_id)
            by_name.add(norm)

    return added


def scan_store_app_items(
    existing_items: list[dict[str, Any]],
    icons_dir: Path,
    *,
    extract_icons: bool = True,
    auto_classify: bool = True,
) -> list[dict[str, Any]]:
    apps = _run_ps_json("Get-StartApps | Select-Object Name, AppID | ConvertTo-Json -Depth 2")
    if not apps:
        return []

    pkgs = _run_ps_json(
        "Get-AppxPackage | Select-Object PackageFamilyName, InstallLocation | ConvertTo-Json -Depth 2"
    )
    by_pfn: dict[str, Path] = {}
    for p in pkgs:
        pfn = str(p.get("PackageFamilyName") or "").lower()
        loc = str(p.get("InstallLocation") or "")
        if pfn and loc and os.path.isdir(loc):
            by_pfn[pfn] = Path(loc)

    existing_names = {_norm_name(it.get("name", "")) for it in existing_items}
    existing_targets = {os.path.normcase((it.get("target") or "").strip()) for it in existing_items}
    added: list[dict[str, Any]] = []

    for app in apps:
        name = str(app.get("Name") or "").strip()
        app_id = str(app.get("AppID") or "").strip()
        if not name or not app_id or "!" not in app_id:
            continue
        name_low = name.lower()
        aid_low = app_id.lower()
        if any(k in name_low for k in SKIP_STORE_NAME_KEYWORDS):
            continue
        if any(k in aid_low for k in SKIP_STORE_APPID_KEYWORDS):
            continue

        norm = _norm_name(name)
        target = f"explorer.exe shell:AppsFolder\\{app_id}"
        if not norm or norm in existing_names or os.path.normcase(target) in existing_targets:
            continue

        icon_path = None
        if extract_icons:
            pfn = app_id.split("!", 1)[0].lower()
            pkg_dir = by_pfn.get(pfn)
            if pkg_dir:
                icon_path = _extract_store_icon_png(pkg_dir, target, icons_dir)

        cat = classify_item(name, target, "app") if auto_classify else ""
        added.append(
            {
                "id": "st_" + hashlib.sha1(app_id.lower().encode("utf-8", errors="ignore")).hexdigest()[:14],
                "name": name,
                "target": target,
                "args": "",
                "working_dir": "",
                "kind": "command",
                "category": cat,
                "source": "store",
                "icon_path": icon_path,
                "launch_count": 0,
                "last_launched": 0.0,
                "hidden": False,
                "created_at": time.time(),
            }
        )
        existing_names.add(norm)
        existing_targets.add(os.path.normcase(target))

    return added


def scan_standalone_exe_items(
    existing_items: list[dict[str, Any]],
    icons_dir: Path,
    *,
    extract_icons: bool = True,
    auto_classify: bool = True,
) -> list[dict[str, Any]]:
    """Conservative scan for useful desktop .exe files not already in the launcher."""
    existing_names = {_norm_name(it.get("name", "")) for it in existing_items}
    existing_targets = {os.path.normcase((it.get("target") or "").strip()) for it in existing_items}

    roots = [
        (os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs"), 2),
        (os.environ.get("ProgramFiles", ""), 2),
        (os.environ.get("ProgramFiles(x86)", ""), 2),
    ]
    added: list[dict[str, Any]] = []

    for root_str, max_depth in roots:
        if not root_str:
            continue
        root = Path(root_str)
        if not root.exists():
            continue
        root_depth = len(root.parts)
        for dirpath, dirnames, filenames in os.walk(root):
            dp = Path(dirpath)
            if len(dp.parts) - root_depth > max_depth:
                dirnames[:] = []
                continue
            dp_low = str(dp).lower()
            if any(k in dp_low for k in SKIP_EXE_DIR_KEYWORDS):
                dirnames[:] = []
                continue
            for fn in filenames:
                if not fn.lower().endswith(".exe"):
                    continue
                low = fn.lower()
                if any(k in low for k in SKIP_EXE_NAME_KEYWORDS):
                    continue
                full = dp / fn
                try:
                    if full.stat().st_size < 350_000:
                        continue
                except OSError:
                    continue

                stem = full.stem.strip()
                norm = _norm_name(stem)
                norm_target = os.path.normcase(str(full))
                if not norm or norm in existing_names or norm_target in existing_targets:
                    continue

                # Prefer executables whose name resembles their folder name (reduces helper clutter)
                folder_norm = _norm_name(dp.name)
                if not (
                    norm in folder_norm
                    or folder_norm in norm
                    or "launcher" in low
                ):
                    continue

                icon_path = extract_icon_png(str(full), icons_dir) if extract_icons else None
                cat = classify_item(stem, str(full), "app") if auto_classify else ""
                added.append(
                    {
                        "id": "ex_" + uuid.uuid4().hex[:12],
                        "name": stem,
                        "target": str(full),
                        "args": "",
                        "working_dir": "",
                        "kind": "app",
                        "category": cat,
                        "source": "exe_scan",
                        "icon_path": icon_path,
                        "launch_count": 0,
                        "last_launched": 0.0,
                        "hidden": False,
                        "created_at": time.time(),
                    }
                )
                existing_names.add(norm)
                existing_targets.add(norm_target)

    return added
