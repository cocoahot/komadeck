from __future__ import annotations

import ctypes
from ctypes import wintypes
import os
from pathlib import Path
import platform
import socket
import sys
import threading
import time
import traceback
from typing import Any, Optional
import winreg

import pystray
import webview
from webview.dom import DOMEventHandler
import win32com.client
import win32con
import win32gui

from debug_log import init_debug_log, is_debug_enabled, log_debug, log_exception
from icon_extractor import ensure_app_ico, make_app_icon_image
from launcher_core import LauncherStore

if getattr(sys, "frozen", False):
    BASE_DIR = Path(sys.executable).resolve().parent
    RESOURCE_DIR = Path(getattr(sys, "_MEIPASS", BASE_DIR))
else:
    BASE_DIR = Path(__file__).resolve().parent
    RESOURCE_DIR = BASE_DIR

UI_INDEX = RESOURCE_DIR / "ui" / "index.html"
ICO_PATH = BASE_DIR / "data" / "komadeck.ico"
if not ICO_PATH.exists() and (RESOURCE_DIR / "komadeck.ico").exists():
    ICO_PATH = RESOURCE_DIR / "komadeck.ico"

IPC_HOST = "127.0.0.1"
IPC_PORT = 47831

MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_WIN = 0x0008
MOD_NOREPEAT = 0x4000
WM_HOTKEY = 0x0312
HOTKEY_ID = 0x5A01

DWMWA_USE_IMMERSIVE_DARK_MODE = 20
DWMWA_WINDOW_CORNER_PREFERENCE = 33
DWMWCP_ROUND = 2

APP_USER_MODEL_ID = "KomaDeck.App"
APP_VERSION = "1.0.2"
DOTNET_48_MIN_RELEASE = 528040
IMAGE_ICON = 1
LR_LOADFROMFILE = 0x0010
LR_DEFAULTSIZE = 0x0040
WM_SETICON = 0x0080
ICON_SMALL = 0
ICON_BIG = 1


def _show_error_dialog(title: str, message: str) -> None:
    """Display a native Windows error dialog (falls back to stderr)."""
    try:
        ctypes.windll.user32.MessageBoxW(None, message, title, 0x00000010)
    except Exception:
        print(f"[{title}]\n{message}", file=sys.stderr)


def _get_dotnet_48_release() -> Optional[int]:
    """Read HKLM\\SOFTWARE\\Microsoft\\NET Framework Setup\\NDP\\v4\\Full\\Release."""
    subkey = r"SOFTWARE\Microsoft\NET Framework Setup\NDP\v4\Full"
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, subkey) as key:
            value, _ = winreg.QueryValueEx(key, "Release")
            return int(value)
    except Exception:
        return None


def _check_dotnet_48() -> bool:
    """Return True if .NET Framework 4.8 or later is installed."""
    release = _get_dotnet_48_release()
    if release is not None and release >= DOTNET_48_MIN_RELEASE:
        log_debug(f".NET Framework check: OK (Release={release}, min={DOTNET_48_MIN_RELEASE})")
        return True
    detected = str(release) if release is not None else "未インストール"
    log_debug(f".NET Framework check: FAILED (Release={detected}, min={DOTNET_48_MIN_RELEASE})")
    _show_error_dialog(
        f"KomaDeck v{APP_VERSION} - .NET Framework 4.8 が必要です",
        ".NET Framework 4.8 以上が検出されませんでした。\n\n"
        "KomaDeck の動作には .NET Framework 4.8 以上が必要です。\n"
        "Microsoft 公式サイトからインストールしてから再起動してください:\n"
        "https://dotnet.microsoft.com/download/dotnet-framework/net48\n\n"
        f"（検出された Release 値: {detected} / 必要値: {DOTNET_48_MIN_RELEASE} 以上）",
    )
    return False


def _is_pythonnet_error(exc: BaseException) -> bool:
    """Detect pythonnet / clr_loader DLL resolution failures."""
    text = f"{exc}\n{traceback.format_exc()}".lower()
    keywords = ("python.runtime", "pythonnet", "clr_loader", "clr.py", "winforms")
    return any(k in text for k in keywords)


def _show_pythonnet_error_dialog(exc: BaseException) -> None:
    """Show user-friendly guidance when pythonnet / .NET interop fails."""
    _show_error_dialog(
        f"KomaDeck v{APP_VERSION} - 起動エラー",
        "描画コンポーネント（pythonnet / .NET 連携）の読み込みに失敗しました。\n\n"
        "次の手順を確認してください:\n"
        "1. ポータブル版（ZIP）の場合、展開する前に ZIP ファイルを右クリックし、\n"
        "   「プロパティ」→ 下部の「許可する（ブロック解除）」にチェック →「OK」\n"
        "   を押してから再展開してください。\n"
        "2. .NET Framework 4.8 以上がインストールされているか確認してください。\n"
        "   https://dotnet.microsoft.com/download/dotnet-framework/net48\n"
        f"3. 解決しない場合はインストーラー版（KomaDeck-Setup-{APP_VERSION}.exe）をお試しください。\n\n"
        f"詳細: {type(exc).__name__}: {exc}",
    )


def send_toggle_to_existing_instance() -> bool:
    """Return True if an existing instance accepted the toggle signal."""
    try:
        with socket.create_connection((IPC_HOST, IPC_PORT), timeout=0.35) as sock:
            sock.sendall(b"SHOW\n")
        return True
    except OSError:
        return False


def create_startmenu_shortcut_file() -> dict[str, Any]:
    """Create a real Start Menu shortcut via PowerShell (bypasses MSIX Python AppData virtualization)."""
    try:
        import subprocess

        ensure_app_ico(ICO_PATH)
        appdata = os.environ.get("APPDATA")
        if not appdata:
            return {"ok": False, "error": "APPDATA が見つかりません。"}
        shortcut_path = (
            Path(appdata)
            / "Microsoft"
            / "Windows"
            / "Start Menu"
            / "Programs"
            / "KomaDeck.lnk"
        )
        if getattr(sys, "frozen", False):
            target_path = str(Path(sys.executable).resolve())
            arguments = ""
        else:
            pythonw = BASE_DIR / ".venv" / "Scripts" / "pythonw.exe"
            if not pythonw.exists():
                pythonw = Path(sys.executable)
            target_path = str(pythonw)
            arguments = f'"{BASE_DIR / "app.py"}"'

        ps_script = f"""
$ws = New-Object -ComObject WScript.Shell
$sc = $ws.CreateShortcut('{str(shortcut_path).replace("'", "''")}')
$sc.TargetPath = '{target_path.replace("'", "''")}'
$sc.Arguments = '{arguments.replace("'", "''")}'
$sc.WorkingDirectory = '{str(BASE_DIR).replace("'", "''")}'
$sc.IconLocation = '{str(ICO_PATH).replace("'", "''")},0'
$sc.Description = 'KomaDeck - Simple Dark App Launcher'
$sc.Save()
"""
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps_script],
            capture_output=True,
            text=True,
            timeout=15,
        )
        if proc.returncode != 0:
            return {"ok": False, "error": (proc.stderr or proc.stdout).strip() or "PowerShell error"}
        return {"ok": True, "path": str(shortcut_path)}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def parse_hotkey(spec: str) -> tuple[int, int]:
    """Parse strings like 'alt+space' or 'ctrl+shift+k' into (modifiers, vk)."""
    mods = MOD_NOREPEAT
    vk = 0x20  # VK_SPACE
    key_map = {
        "space": 0x20,
        "enter": 0x0D,
        "tab": 0x09,
        "esc": 0x1B,
        "escape": 0x1B,
    }
    for part in (spec or "alt+space").lower().replace(" ", "").split("+"):
        if part in ("alt", "option"):
            mods |= MOD_ALT
        elif part in ("ctrl", "control"):
            mods |= MOD_CONTROL
        elif part == "shift":
            mods |= MOD_SHIFT
        elif part in ("win", "meta", "super"):
            mods |= MOD_WIN
        elif part in key_map:
            vk = key_map[part]
        elif len(part) == 1 and part.isalnum():
            vk = ord(part.upper())
        elif part.startswith("f") and part[1:].isdigit():
            n = int(part[1:])
            if 1 <= n <= 12:
                vk = 0x6F + n
    return mods, vk


def _apply_window_icon(hwnd: int, ico_path: Path) -> None:
    """Replace the window/taskbar icon with KomaDeck's custom .ico."""
    if not hwnd or not ico_path.exists():
        return
    try:
        user32 = ctypes.windll.user32
        path_str = str(ico_path)
        cx_big = user32.GetSystemMetrics(11) or 32  # SM_CXICON
        cy_big = user32.GetSystemMetrics(12) or 32  # SM_CYICON
        cx_small = user32.GetSystemMetrics(49) or 16  # SM_CXSMICON
        cy_small = user32.GetSystemMetrics(50) or 16  # SM_CYSMICON

        hicon_big = user32.LoadImageW(
            None, path_str, IMAGE_ICON, cx_big, cy_big, LR_LOADFROMFILE
        )
        hicon_small = user32.LoadImageW(
            None, path_str, IMAGE_ICON, cx_small, cy_small, LR_LOADFROMFILE
        )
        if hicon_big:
            user32.SendMessageW(hwnd, WM_SETICON, ICON_BIG, hicon_big)
        if hicon_small:
            user32.SendMessageW(hwnd, WM_SETICON, ICON_SMALL, hicon_small)
    except Exception:
        pass


def _apply_dwm_style(hwnd: int) -> None:
    try:
        dwmapi = ctypes.windll.dwmapi
        val_dark = ctypes.c_int(1)
        dwmapi.DwmSetWindowAttribute(
            hwnd, DWMWA_USE_IMMERSIVE_DARK_MODE, ctypes.byref(val_dark), ctypes.sizeof(val_dark)
        )
        val_round = ctypes.c_int(DWMWCP_ROUND)
        dwmapi.DwmSetWindowAttribute(
            hwnd, DWMWA_WINDOW_CORNER_PREFERENCE, ctypes.byref(val_round), ctypes.sizeof(val_round)
        )
    except Exception:
        pass
    _apply_window_icon(hwnd, ICO_PATH)


def _get_window_hwnd(title: str) -> int:
    try:
        return int(win32gui.FindWindow(None, title) or 0)
    except Exception:
        return 0


class LaunchDeckApp:
    def __init__(self, start_hidden: bool = False) -> None:
        self.store = LauncherStore(BASE_DIR)
        ensure_app_ico(ICO_PATH)

        self.window: Optional[webview.Window] = None
        self.tray: Optional[pystray.Icon] = None
        self.visible = not start_hidden
        self.suppress_blur = False
        self.quitting = False
        self._last_shown_ts = 0.0
        self._hotkey_thread_id = 0
        self._ipc_socket: Optional[socket.socket] = None
        self._hwnd = 0

        self.api = LauncherAPI(self)

    def _center_window(self) -> tuple[int, int, int, int]:
        w = int(self.store.config.get("window_width", 540))
        h = int(self.store.config.get("window_height", 620))
        try:
            screen_w = ctypes.windll.user32.GetSystemMetrics(0)
            screen_h = ctypes.windll.user32.GetSystemMetrics(1)
        except Exception:
            screen_w, screen_h = 1920, 1080
        x = max(0, (screen_w - w) // 2)
        y = max(0, int((screen_h - h) * 0.42))
        return x, y, w, h

    def show_window(self) -> None:
        if not self.window or self.quitting:
            return
        self._last_shown_ts = time.time()
        self.visible = True
        try:
            self.window.show()
            self.window.restore()
        except Exception:
            pass

        hwnd = self._hwnd or _get_window_hwnd("KomaDeck")
        if hwnd:
            self._hwnd = hwnd
            _apply_dwm_style(hwnd)
            try:
                win32gui.ShowWindow(hwnd, win32con.SW_SHOW)
                win32gui.SetWindowPos(
                    hwnd,
                    win32con.HWND_TOPMOST,
                    0,
                    0,
                    0,
                    0,
                    win32con.SWP_NOMOVE | win32con.SWP_NOSIZE,
                )
                ctypes.windll.user32.AllowSetForegroundWindow(-1)
                win32gui.SetForegroundWindow(hwnd)
            except Exception:
                pass

        try:
            self.window.evaluate_js("window.__launchDeckShown && window.__launchDeckShown();")
        except Exception:
            pass

    def hide_window(self) -> None:
        if not self.window or self.quitting:
            return
        self.visible = False
        try:
            self.window.hide()
        except Exception:
            pass

    def toggle_window(self) -> None:
        if self.visible:
            self.hide_window()
        else:
            self.show_window()

    def quit_app(self) -> None:
        if self.quitting:
            return
        self.quitting = True
        if self._ipc_socket:
            try:
                self._ipc_socket.close()
            except Exception:
                pass
        if self._hotkey_thread_id:
            try:
                ctypes.windll.user32.PostThreadMessageW(
                    self._hotkey_thread_id, win32con.WM_QUIT, 0, 0
                )
            except Exception:
                pass
        if self.tray:
            try:
                self.tray.stop()
            except Exception:
                pass
        if self.window:
            try:
                self.window.destroy()
            except Exception:
                pass

    # ---------- Background services ----------

    def _start_ipc_server(self) -> None:
        def server_loop() -> None:
            try:
                srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                srv.bind((IPC_HOST, IPC_PORT))
                srv.listen(4)
                self._ipc_socket = srv
                log_debug(f"IPC server listening on {IPC_HOST}:{IPC_PORT}")
                while not self.quitting:
                    try:
                        conn, _ = srv.accept()
                    except OSError:
                        break
                    try:
                        data = conn.recv(64).decode("utf-8", errors="ignore").strip().upper()
                        if data == "SHOW":
                            self.toggle_window()
                        elif data == "OPEN":
                            self.show_window()
                    finally:
                        conn.close()
            except OSError as exc:
                log_exception(f"IPC server failed on {IPC_HOST}:{IPC_PORT}", exc)

        threading.Thread(target=server_loop, daemon=True).start()

    def _start_hotkey_listener(self) -> None:
        def hotkey_loop() -> None:
            user32 = ctypes.windll.user32
            self._hotkey_thread_id = ctypes.windll.kernel32.GetCurrentThreadId()
            hotkey_spec = str(self.store.config.get("hotkey", "alt+space"))
            mods, vk = parse_hotkey(hotkey_spec)
            if not user32.RegisterHotKey(None, HOTKEY_ID, mods, vk):
                err = ctypes.GetLastError()
                log_debug(f"Hotkey registration: FAILED (spec={hotkey_spec!r}, mods={mods:#x}, vk={vk:#x}, last_error={err})")
                return
            log_debug(f"Hotkey registration: OK (spec={hotkey_spec!r}, mods={mods:#x}, vk={vk:#x})")
            msg = wintypes.MSG()
            try:
                while not self.quitting:
                    ret = user32.GetMessageW(ctypes.byref(msg), None, 0, 0)
                    if ret <= 0:
                        break
                    if msg.message == WM_HOTKEY and msg.wParam == HOTKEY_ID:
                        self.toggle_window()
            finally:
                user32.UnregisterHotKey(None, HOTKEY_ID)

        threading.Thread(target=hotkey_loop, daemon=True).start()

    def _start_tray(self) -> None:
        def on_toggle(_icon: Any, _item: Any) -> None:
            self.toggle_window()

        def on_rescan(_icon: Any, _item: Any) -> None:
            self.store.scan_start_menu(extract_icons=True)
            if self.window:
                try:
                    self.window.evaluate_js(
                        "window.__launchDeckItemsChanged && window.__launchDeckItemsChanged();"
                    )
                except Exception:
                    pass

        def on_quit(_icon: Any, _item: Any) -> None:
            self.quit_app()

        menu = pystray.Menu(
            pystray.MenuItem("開く / 閉じる", on_toggle, default=True),
            pystray.MenuItem("スタートメニューを再スキャン", on_rescan),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("終了", on_quit),
        )
        icon_img = make_app_icon_image(64)
        self.tray = pystray.Icon("komadeck", icon_img, "KomaDeck", menu)
        threading.Thread(target=self.tray.run, daemon=True).start()

    def _start_blur_watcher(self) -> None:
        def watch() -> None:
            user32 = ctypes.windll.user32
            while not self.quitting:
                time.sleep(0.12)
                if not self.visible or self.suppress_blur:
                    continue
                if not self.store.config.get("close_on_blur", True):
                    continue
                if time.time() - self._last_shown_ts < 0.35:
                    continue
                hwnd = self._hwnd or _get_window_hwnd("KomaDeck")
                if not hwnd:
                    continue
                self._hwnd = hwnd
                fg = user32.GetForegroundWindow()
                if fg and fg != hwnd:
                    # Also allow child windows (e.g. WebView2 internals) of our process
                    fg_pid = wintypes.DWORD()
                    my_pid = os.getpid()
                    user32.GetWindowThreadProcessId(fg, ctypes.byref(fg_pid))
                    if fg_pid.value != my_pid:
                        self.hide_window()

        threading.Thread(target=watch, daemon=True).start()

    def _bind_drop_events(self, window: webview.Window) -> None:
        def on_drop(e: dict[str, Any]) -> None:
            try:
                files = e.get("dataTransfer", {}).get("files", []) or []
                paths = [f.get("pywebviewFullPath", "") for f in files if f.get("pywebviewFullPath")]
                if paths:
                    self.store.add_paths_from_drop(paths)
                    window.evaluate_js(
                        "window.__launchDeckItemsChanged && window.__launchDeckItemsChanged();"
                    )
            except Exception:
                pass

        try:
            doc = window.dom.document
            doc.events.drop += DOMEventHandler(on_drop, True, True)
        except Exception:
            pass

    def run(self) -> None:
        x, y, w, h = self._center_window()
        self.window = webview.create_window(
            title="KomaDeck",
            url=str(UI_INDEX),
            js_api=self.api,
            width=w,
            height=h,
            x=x,
            y=y,
            frameless=True,
            easy_drag=False,
            on_top=True,
            resizable=True,
            min_size=(380, 420),
            background_color="#111216",
            hidden=not self.visible,
        )

        def on_loaded() -> None:
            hwnd = _get_window_hwnd("KomaDeck")
            if hwnd:
                self._hwnd = hwnd
                _apply_dwm_style(hwnd)
            self._bind_drop_events(self.window)  # type: ignore[arg-type]
            if self.visible:
                self.show_window()
            # Backfill missing icons lazily in background
            threading.Thread(target=self.store.ensure_missing_icons, daemon=True).start()

        def on_closing() -> bool:
            if self.quitting:
                return True
            self.hide_window()
            return False

        self.window.events.loaded += on_loaded
        self.window.events.closing += on_closing

        self._start_ipc_server()
        self._start_hotkey_listener()
        self._start_tray()
        self._start_blur_watcher()

        try:
            webview.start(gui="edgechromium", debug=False, icon=str(ICO_PATH))
        except Exception as exc:
            log_exception("webview.start failed", exc)
            if _is_pythonnet_error(exc):
                _show_pythonnet_error_dialog(exc)
            else:
                _show_error_dialog(
                    f"KomaDeck v{APP_VERSION} - 起動エラー",
                    f"KomaDeck の起動中にエラーが発生しました。\n\n詳細: {type(exc).__name__}: {exc}",
                )
            raise SystemExit(1)


class LauncherAPI:
    def __init__(self, app: LaunchDeckApp) -> None:
        self._app = app

    def get_items(self) -> list[dict[str, Any]]:
        return self._app.store.get_items(include_hidden=False)

    def get_all_items(self) -> list[dict[str, Any]]:
        return self._app.store.get_items(include_hidden=True)

    def get_hidden_items(self) -> list[dict[str, Any]]:
        return [x for x in self._app.store.get_items(include_hidden=True) if x.get("hidden")]

    def get_config(self) -> dict[str, Any]:
        return self._app.store.get_config()

    def update_config(self, patch: dict[str, Any]) -> dict[str, Any]:
        return self._app.store.update_config(patch)

    def add_item(self, payload: dict[str, Any]) -> dict[str, Any]:
        return self._app.store.add_item(payload)

    def update_item(self, item_id: str, patch: dict[str, Any]) -> dict[str, Any]:
        return self._app.store.update_item(item_id, patch)

    def set_hidden(self, item_id: str, hidden: bool) -> dict[str, Any]:
        return self._app.store.set_hidden(item_id, hidden)

    def reset_count(self, item_id: str) -> dict[str, Any]:
        return self._app.store.reset_count(item_id)

    def delete_item(self, item_id: str) -> dict[str, Any]:
        return self._app.store.delete_item(item_id)

    def scan_start_menu(self) -> dict[str, Any]:
        return self._app.store.scan_start_menu(extract_icons=True)

    def scan_all_apps(self) -> dict[str, Any]:
        return self._app.store.scan_all_apps(extract_icons=True, auto_classify=True)

    def auto_classify_uncategorized(self) -> dict[str, Any]:
        return self._app.store.auto_classify_uncategorized()

    def launch_item(self, item_id: str) -> dict[str, Any]:
        res = self._app.store.launch_item(item_id)
        if res.get("ok") and self._app.store.config.get("close_on_launch", True):
            self._app.hide_window()
        return res

    def open_item_location(self, item_id: str) -> dict[str, Any]:
        return self._app.store.open_item_location(item_id)

    def pick_path(self, kind: str) -> str:
        if not self._app.window:
            return ""
        self._app.suppress_blur = True
        try:
            if kind == "folder":
                dialog_type = webview.FOLDER_DIALOG
                file_types: tuple[str, ...] = ()
            else:
                dialog_type = webview.OPEN_DIALOG
                if kind == "app":
                    file_types = ("アプリ (*.exe;*.lnk)", "すべてのファイル (*.*)")
                else:
                    file_types = ("すべてのファイル (*.*)",)
            res = self._app.window.create_file_dialog(
                dialog_type, allow_multiple=False, file_types=file_types
            )
            if res and len(res) > 0:
                return str(res[0])
            return ""
        except Exception:
            return ""
        finally:
            time.sleep(0.15)
            self._app.suppress_blur = False

    def create_startmenu_shortcut(self) -> dict[str, Any]:
        return create_startmenu_shortcut_file()

    def hide_window(self) -> None:
        self._app.hide_window()

    def quit_app(self) -> None:
        self._app.quit_app()


def _install_debug_excepthooks() -> None:
    if not is_debug_enabled():
        return
    orig_sys_hook = sys.excepthook

    def _sys_hook(exc_type: Any, exc_value: BaseException, exc_tb: Any) -> None:
        log_exception("Unhandled exception", exc_value)
        orig_sys_hook(exc_type, exc_value, exc_tb)

    sys.excepthook = _sys_hook

    orig_thread_hook = threading.excepthook

    def _thread_hook(args: threading.ExceptHookArgs) -> None:
        if args.exc_value is not None:
            log_exception(f"Unhandled thread exception ({args.thread.name if args.thread else 'unknown'})", args.exc_value)
        orig_thread_hook(args)

    threading.excepthook = _thread_hook


def main() -> None:
    init_debug_log(BASE_DIR / "data")
    _install_debug_excepthooks()
    log_debug(
        f"KomaDeck v{APP_VERSION} starting "
        f"(frozen={getattr(sys, 'frozen', False)}, "
        f"python={sys.version.splitlines()[0]}, "
        f"os={platform.platform()}, "
        f"argv={sys.argv})"
    )
    if not _check_dotnet_48():
        raise SystemExit(1)
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_USER_MODEL_ID)
    except Exception:
        pass
    existing = send_toggle_to_existing_instance()
    log_debug(f"Single-instance check: existing_instance={existing} ({IPC_HOST}:{IPC_PORT})")
    if existing:
        log_debug("Sent SHOW signal to existing instance; exiting.")
        return
    start_hidden = "--tray" in sys.argv or "--hidden" in sys.argv
    app = LaunchDeckApp(start_hidden=start_hidden)
    app.run()


if __name__ == "__main__":
    main()
