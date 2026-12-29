from __future__ import annotations

import base64
import hashlib
import json
import os
from pathlib import Path
import subprocess
import threading
import time
from typing import Any, Optional
import uuid
import webbrowser

from app_scanner import (
    scan_standalone_exe_items,
    scan_start_menu_items,
    scan_store_app_items,
)
from auto_classifier import classify_item
from debug_log import log_debug, log_exception
from icon_extractor import extract_icon_png

SKIP_NAME_KEYWORDS = (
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

DEFAULT_CONFIG: dict[str, Any] = {
    "hotkey": "alt+space",
    "window_width": 540,
    "window_height": 620,
    "close_on_blur": True,
    "close_on_launch": True,
    "icon_size": 52,
    "startmenu_scanned": False,
}


def _make_startmenu_id(lnk_path: str) -> str:
    return "sm_" + hashlib.sha1(lnk_path.lower().encode("utf-8", errors="ignore")).hexdigest()[:14]


def _should_skip_shortcut(name: str) -> bool:
    low = name.lower()
    return any(kw in low for kw in SKIP_NAME_KEYWORDS)


class LauncherStore:
    def __init__(self, base_dir: Path) -> None:
        self.base_dir = base_dir
        self.data_dir = base_dir / "data"
        self.icons_dir = self.data_dir / "icons"
        self.items_file = self.data_dir / "items.json"
        self.config_file = self.data_dir / "config.json"

        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.icons_dir.mkdir(parents=True, exist_ok=True)

        self._lock = threading.RLock()
        self._icon_b64_cache: dict[str, str] = {}

        self.config: dict[str, Any] = self._load_config()
        self.items: list[dict[str, Any]] = self._load_items()

        if not self.config.get("startmenu_scanned"):
            self.scan_all_apps(extract_icons=True, auto_classify=True)
            self.config["startmenu_scanned"] = True
            self._save_config()

    # ---------- Persistence ----------

    def _load_config(self) -> dict[str, Any]:
        cfg = dict(DEFAULT_CONFIG)
        if self.config_file.exists():
            try:
                loaded = json.loads(self.config_file.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    cfg.update(loaded)
            except Exception:
                pass
        return cfg

    def _save_config(self) -> None:
        with self._lock:
            self.config_file.write_text(
                json.dumps(self.config, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )

    def _load_items(self) -> list[dict[str, Any]]:
        if not self.items_file.exists():
            return []
        try:
            data = json.loads(self.items_file.read_text(encoding="utf-8"))
            if isinstance(data, list):
                return data
        except Exception:
            pass
        return []

    def _save_items(self) -> None:
        with self._lock:
            self.items_file.write_text(
                json.dumps(self.items, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )

    # ---------- Icons ----------

    def _icon_to_data_url(self, icon_path: Optional[str]) -> Optional[str]:
        if not icon_path:
            return None
        cached = self._icon_b64_cache.get(icon_path)
        if cached:
            return cached
        p = Path(icon_path)
        if not p.exists():
            return None
        try:
            raw = p.read_bytes()
            url = "data:image/png;base64," + base64.b64encode(raw).decode("ascii")
            self._icon_b64_cache[icon_path] = url
            return url
        except Exception:
            return None

    # ---------- Start Menu Scan ----------

    def scan_start_menu(self, extract_icons: bool = True) -> dict[str, Any]:
        log_debug(f"App scan (startmenu) started (extract_icons={extract_icons})")
        with self._lock:
            new_items = scan_start_menu_items(
                self.items,
                self.icons_dir,
                extract_icons=extract_icons,
                auto_classify=True,
            )
            self.items.extend(new_items)
            if new_items:
                self._save_items()
            result = {"ok": True, "added": len(new_items), "total": len(self.items)}
            log_debug(f"App scan (startmenu) completed: added={result['added']}, total={result['total']}")
            return result

    def scan_all_apps(
        self,
        *,
        extract_icons: bool = True,
        auto_classify: bool = True,
    ) -> dict[str, Any]:
        """Scan Start Menu shortcuts, Microsoft Store apps, and useful standalone EXEs."""
        log_debug(f"App scan (all) started (extract_icons={extract_icons}, auto_classify={auto_classify})")
        with self._lock:
            snapshot = list(self.items)

        sm_new = scan_start_menu_items(
            snapshot,
            self.icons_dir,
            extract_icons=extract_icons,
            auto_classify=auto_classify,
        )
        snapshot.extend(sm_new)

        store_new = scan_store_app_items(
            snapshot,
            self.icons_dir,
            extract_icons=extract_icons,
            auto_classify=auto_classify,
        )
        snapshot.extend(store_new)

        exe_new = scan_standalone_exe_items(
            snapshot,
            self.icons_dir,
            extract_icons=extract_icons,
            auto_classify=auto_classify,
        )
        added_all = sm_new + store_new + exe_new

        with self._lock:
            existing_ids = {it["id"] for it in self.items}
            really_added = [it for it in added_all if it["id"] not in existing_ids]
            self.items.extend(really_added)
            if really_added:
                self._save_items()
            result = {
                "ok": True,
                "added": len(really_added),
                "startmenu": len(sm_new),
                "store": len(store_new),
                "exe": len(exe_new),
                "total": len(self.items),
            }
            log_debug(
                f"App scan (all) completed: added={result['added']} "
                f"(startmenu={result['startmenu']}, store={result['store']}, exe={result['exe']}), "
                f"total={result['total']}"
            )
            return result

    def auto_classify_uncategorized(self) -> dict[str, Any]:
        """Assign genres only to items that currently have no category."""
        updated = 0
        with self._lock:
            for item in self.items:
                if (item.get("category") or "").strip():
                    continue
                item["category"] = classify_item(
                    item.get("name", ""),
                    item.get("target", ""),
                    item.get("kind", ""),
                )
                updated += 1
            if updated:
                self._save_items()
        return {"ok": True, "updated": updated}

    def ensure_missing_icons(self) -> None:
        changed = False
        with self._lock:
            for item in self.items:
                if item.get("kind") in ("url", "command"):
                    continue
                ip = item.get("icon_path")
                if ip and Path(ip).exists():
                    continue
                target = item.get("target", "")
                if not target:
                    continue
                extracted = extract_icon_png(
                    target,
                    self.icons_dir,
                    source_lnk=target if target.lower().endswith(".lnk") else None,
                )
                if extracted:
                    item["icon_path"] = extracted
                    changed = True
            if changed:
                self._save_items()

    # ---------- Queries ----------

    def get_items(self, include_hidden: bool = False) -> list[dict[str, Any]]:
        with self._lock:
            rows = []
            for it in self.items:
                if not include_hidden and it.get("hidden"):
                    continue
                row = dict(it)
                row["icon_data"] = self._icon_to_data_url(it.get("icon_path"))
                rows.append(row)

            rows.sort(
                key=lambda x: (
                    -int(x.get("launch_count", 0)),
                    -float(x.get("last_launched", 0.0)),
                    x.get("name", "").lower(),
                )
            )
            return rows

    def get_config(self) -> dict[str, Any]:
        with self._lock:
            return dict(self.config)

    def update_config(self, patch: dict[str, Any]) -> dict[str, Any]:
        allowed = {"hotkey", "window_width", "window_height", "close_on_blur", "close_on_launch", "icon_size"}
        with self._lock:
            for k, v in patch.items():
                if k in allowed:
                    self.config[k] = v
            self._save_config()
            return dict(self.config)

    # ---------- CRUD ----------

    def _detect_kind(self, target: str) -> str:
        t = target.strip()
        if t.startswith(("http://", "https://", "mailto:")):
            return "url"
        expanded = os.path.expandvars(t)
        if os.path.isdir(expanded):
            return "folder"
        if os.path.isfile(expanded):
            ext = Path(expanded).suffix.lower()
            if ext in {".exe", ".lnk", ".appref-ms"}:
                return "app"
            return "file"
        return "command"

    def add_item(self, payload: dict[str, Any]) -> dict[str, Any]:
        name = (payload.get("name") or "").strip()
        target = (payload.get("target") or "").strip()
        if not target:
            return {"ok": False, "error": "起動先（パス / URL / コマンド）を入力してください。"}

        kind = (payload.get("kind") or "").strip() or self._detect_kind(target)
        if not name:
            if kind == "url":
                name = target.replace("https://", "").replace("http://", "").split("/")[0]
            else:
                name = Path(target.strip('"')).stem or target

        args = (payload.get("args") or "").strip()
        working_dir = (payload.get("working_dir") or "").strip()
        category = (payload.get("category") or "").strip()

        icon_path = None
        if kind in ("app", "file", "folder"):
            clean_target = os.path.expandvars(target.strip('"'))
            icon_path = extract_icon_png(
                clean_target,
                self.icons_dir,
                source_lnk=clean_target if clean_target.lower().endswith(".lnk") else None,
            )

        item = {
            "id": "u_" + uuid.uuid4().hex[:12],
            "name": name,
            "target": target,
            "args": args,
            "working_dir": working_dir,
            "kind": kind,
            "category": category,
            "source": "manual",
            "icon_path": icon_path,
            "launch_count": 0,
            "last_launched": 0.0,
            "hidden": False,
            "created_at": time.time(),
        }
        with self._lock:
            self.items.append(item)
            self._save_items()

        row = dict(item)
        row["icon_data"] = self._icon_to_data_url(icon_path)
        return {"ok": True, "item": row}

    def update_item(self, item_id: str, patch: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            for item in self.items:
                if item["id"] != item_id:
                    continue
                old_target = item.get("target", "")
                for key in ("name", "target", "args", "working_dir", "kind", "category"):
                    if key in patch and patch[key] is not None:
                        item[key] = str(patch[key]).strip()
                if "hidden" in patch:
                    item["hidden"] = bool(patch["hidden"])
                if item.get("target") != old_target:
                    if item.get("kind") in ("app", "file", "folder"):
                        clean = os.path.expandvars(item["target"].strip('"'))
                        item["icon_path"] = extract_icon_png(
                            clean,
                            self.icons_dir,
                            source_lnk=clean if clean.lower().endswith(".lnk") else None,
                        )
                    else:
                        item["icon_path"] = None
                self._save_items()
                row = dict(item)
                row["icon_data"] = self._icon_to_data_url(item.get("icon_path"))
                return {"ok": True, "item": row}
        return {"ok": False, "error": "アイテムが見つかりません。"}

    def set_hidden(self, item_id: str, hidden: bool) -> dict[str, Any]:
        return self.update_item(item_id, {"hidden": hidden})

    def reset_count(self, item_id: str) -> dict[str, Any]:
        with self._lock:
            for item in self.items:
                if item["id"] == item_id:
                    item["launch_count"] = 0
                    item["last_launched"] = 0.0
                    self._save_items()
                    return {"ok": True}
        return {"ok": False, "error": "アイテムが見つかりません。"}

    def delete_item(self, item_id: str) -> dict[str, Any]:
        with self._lock:
            for i, item in enumerate(self.items):
                if item["id"] == item_id:
                    if item.get("source") == "startmenu":
                        item["hidden"] = True
                    else:
                        self.items.pop(i)
                    self._save_items()
                    return {"ok": True}
        return {"ok": False, "error": "アイテムが見つかりません。"}

    def add_paths_from_drop(self, paths: list[str]) -> dict[str, Any]:
        added = []
        for raw in paths:
            p = raw.strip()
            if not p:
                continue
            res = self.add_item({"target": p})
            if res.get("ok"):
                added.append(res["item"])
        return {"ok": True, "added": added, "count": len(added)}

    # ---------- Launch ----------

    def launch_item(self, item_id: str) -> dict[str, Any]:
        with self._lock:
            item = next((x for x in self.items if x["id"] == item_id), None)
            if not item:
                return {"ok": False, "error": "アイテムが見つかりません。"}
            target = (item.get("target") or "").strip()
            args = (item.get("args") or "").strip()
            working_dir = (item.get("working_dir") or "").strip()
            kind = item.get("kind") or self._detect_kind(target)

        try:
            cwd = os.path.expandvars(working_dir) if working_dir else None
            if cwd and not os.path.isdir(cwd):
                cwd = None

            if kind == "url":
                webbrowser.open(target)
            elif kind == "command":
                subprocess.Popen(
                    target + (f" {args}" if args else ""),
                    shell=True,
                    cwd=cwd,
                    creationflags=subprocess.CREATE_NEW_PROCESS_GROUP,
                )
            else:
                expanded = os.path.expandvars(target.strip('"'))
                if args:
                    subprocess.Popen(
                        f'"{expanded}" {args}',
                        shell=True,
                        cwd=cwd or (os.path.dirname(expanded) if os.path.isfile(expanded) else None),
                    )
                else:
                    os.startfile(expanded)
        except Exception as exc:
            log_exception(f"launch_item failed (id={item_id}, target={target!r})", exc)
            return {"ok": False, "error": str(exc)}

        with self._lock:
            for it in self.items:
                if it["id"] == item_id:
                    it["launch_count"] = int(it.get("launch_count", 0)) + 1
                    it["last_launched"] = time.time()
                    break
            self._save_items()

        return {"ok": True}

    def open_item_location(self, item_id: str) -> dict[str, Any]:
        with self._lock:
            item = next((x for x in self.items if x["id"] == item_id), None)
        if not item:
            return {"ok": False, "error": "アイテムが見つかりません。"}
        target = os.path.expandvars((item.get("target") or "").strip('"'))
        try:
            if os.path.isfile(target):
                subprocess.Popen(["explorer", "/select,", target])
            elif os.path.isdir(target):
                os.startfile(target)
            else:
                return {"ok": False, "error": "ローカルパスではありません。"}
            return {"ok": True}
        except Exception as exc:
            log_exception(f"open_item_location failed (id={item_id}, target={target!r})", exc)
            return {"ok": False, "error": str(exc)}
