"""
hyprwin.py - a temporary Hyprland-like desktop for Windows 10/11.

Run:   python hyprwin.py
Stop:  Alt+Shift+E, Ctrl+C, or just close the console.
Apps:  Alt+Shift+Space

Settings live in hyprwin.json next to this script (created on first run) and
reload as soon as you save. That is the only file written. No registry edits,
no Windows settings changed. A "guard" process restores your windows when the
main script ends.
"""
import ctypes
import json
import os
import queue
import subprocess
import sys
import threading
import time
from ctypes import wintypes as W

if sys.platform != "win32":
    sys.exit("This script only runs on Windows.")

# ---------------- configuration ----------------
CONFIG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "hyprwin.json")

THEMES = {
    "catppuccin": {"bg": "#1e1e2e", "fg": "#cdd6f4", "accent": "#89b4fa", "dim": "#45475a"},
    "gruvbox":    {"bg": "#282828", "fg": "#ebdbb2", "accent": "#fabd2f", "dim": "#504945"},
    "nord":       {"bg": "#2e3440", "fg": "#eceff4", "accent": "#88c0d0", "dim": "#4c566a"},
    "dracula":    {"bg": "#282a36", "fg": "#f8f8f2", "accent": "#bd93f9", "dim": "#44475a"},
    "tokyonight": {"bg": "#1a1b26", "fg": "#c0caf5", "accent": "#7aa2f7", "dim": "#414868"},
    "rosepine":   {"bg": "#191724", "fg": "#e0def4", "accent": "#eb6f92", "dim": "#403d52"},
    "solarized":  {"bg": "#002b36", "fg": "#93a1a1", "accent": "#b58900", "dim": "#073642"},
    "onedark":    {"bg": "#282c34", "fg": "#abb2bf", "accent": "#61afef", "dim": "#3e4451"},
    "everforest": {"bg": "#2d353b", "fg": "#d3c6aa", "accent": "#a7c080", "dim": "#475258"},
    "mono":       {"bg": "#111111", "fg": "#dddddd", "accent": "#ffffff", "dim": "#444444"},
    "light":      {"bg": "#eff1f5", "fg": "#4c4f69", "accent": "#1e66f5", "dim": "#ccd0da"},
}

DEFAULTS = {
    "theme": "catppuccin",
    "custom_themes": {},
    "layout": "dwindle",              # dwindle, master, columns, monocle
    "split_ratio": 0.5,
    "gap_outer": 16,
    "gap_inner": 6,
    "workspaces": 5,
    "hide_taskbar": True,
    "animations": {
        "enabled": True, "duration": 240, "curve": "ease_out", "fps": 60,
        "workspace": "slide",         # slide, none
        "window_open": "fade",        # fade, none
        "border": True,               # blend border colour on focus change
        "resize": True,               # false = animate position only
    },
    "hide_titlebars": True,           # no title bars, like Linux tilers (rule "titlebar": true keeps one)
    "tint_titlebars": True,           # when shown: dark title bars in theme colours (Windows 11)
    "smart_gaps": False,              # no gaps when only one window is tiled
    "gap_sides": {"top": 0, "bottom": 0, "left": 0, "right": 0},  # extra outer gap
    "new_window": "last",             # "last" or "first" in the tiling order
    "focus_follows_mouse": False,
    "autostart": [],                  # commands run at startup (they keep running after stop)
    "colors": {},                     # override theme colours: bg fg accent dim bar_bg bar_fg accent_fg
    "workspace_settings": {},         # e.g. {"2": {"layout": "master", "gap_inner": 0}}
    "active_opacity": 255,            # 50..255
    "inactive_opacity": 230,
    "borders": True,                  # Windows 11 only
    "corners": "round",               # round, small, square
    "bar": {
        "enabled": True, "position": "top", "height": 30, "margin": 6, "islands": True,
        "opacity": 0.95, "font": "Cascadia Mono", "font_size": 10,
        "left": ["workspaces", "layout"],
        "center": ["title"],
        "right": ["cpu", "ram", "battery", "clock"],
        "clock_format": "%a %d %b  %H:%M",
        "workspace_names": [],        # e.g. ["web", "code", "chat"]
        "workspace_style": "number",  # number, name, both, dot
        "bold": True, "padding": 8,
        "formats": {"cpu": "CPU {}%", "ram": "RAM {}%", "battery": "BAT {}",
                    "layout": "[{}]"},
        "module_colors": {},          # e.g. {"cpu": {"fg": "#f38ba8", "bg": "#1e1e2e"}}
        "clicks": {"layout": "layout"},   # command run when a module is clicked
        # your own modules: add the name to left/center/right
        # "custom": {"ip": {"exec": "curl -s ifconfig.me", "interval": 600, "click": "exec calc"}}
        "custom": {},
        # any other name in left/center/right is shown as plain text, e.g. "|"
    },
    "launcher": {
        "width": 520, "rows": 12, "font_size": 12, "font": "",
        "position": "third",          # top, third, center
        "show_windows": True,
        "calc": True,                 # type "=2*(3+4)" and press Enter to copy the result
        # type ">command" to run a shell command
        "entries": [],                # e.g. [{"name": "Lock", "exec": "rundll32 user32.dll,LockWorkStation"}]
    },
    "terminal": "wt.exe",
    # match on "exe", "class" and/or "title" (title = contains).
    # effects: float, ignore, workspace (1..N), opacity, min_size [w, h]
    "rules": [
        {"exe": "spotify.exe", "opacity": 255},
        {"exe": "taskmgr.exe", "float": True},
    ],
    "keys": {
        "alt+enter": "terminal", "alt+shift+space": "launcher",
        "alt+q": "close", "alt+v": "float", "alt+f": "fullscreen",
        "alt+h": "focus_prev", "alt+k": "focus_prev",
        "alt+j": "focus_next", "alt+l": "focus_next",
        "alt+shift+h": "swap_prev", "alt+shift+k": "swap_prev",
        "alt+shift+j": "swap_next", "alt+shift+l": "swap_next",
        "alt+left": "shrink", "alt+right": "grow",
        "alt+t": "layout", "alt+shift+t": "theme",
        "alt+shift+c": "edit_config", "alt+shift+r": "reload",
        "alt+shift+e": "quit", "alt+shift+b": "toggle_bar", "alt+shift+g": "toggle_gaps",
        "alt+shift+s": "settings", "alt+shift+a": "toggle_animations",
        "alt+shift+enter": "promote", "alt+ctrl+left": "workspace_prev",
        "alt+ctrl+right": "workspace_next", "alt+ctrl+shift+left": "send_prev",
        "alt+ctrl+shift+right": "send_next",
        **{f"alt+{n}": f"workspace {n}" for n in range(1, 10)},
        **{f"alt+shift+{n}": f"send {n}" for n in range(1, 10)},
    },
}
LAYOUTS = ["dwindle", "master", "columns", "monocle"]
CURVES = ["ease_out", "ease_out_quint", "ease_in_out", "overshoot", "linear"]
LINUX_PRESET = {
    "gap_outer": 16, "gap_inner": 6, "active_opacity": 255, "inactive_opacity": 235,
    "borders": True, "corners": "round", "hide_titlebars": True, "tint_titlebars": True,
    "hide_taskbar": True,
    "animations": {"enabled": True, "duration": 240, "curve": "ease_out", "fps": 60,
                   "workspace": "slide", "window_open": "fade", "border": True,
                   "resize": True},
    "bar": {"enabled": True, "position": "top", "height": 30, "margin": 6,
            "islands": True, "font": "Cascadia Mono", "font_size": 10, "bold": True,
            "opacity": 0.95},
}
IGNORE_CLASSES = {"Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd",
                  "Windows.UI.Core.CoreWindow", "#32770"}


def merge(base, user):
    """Defaults overlaid with the user's values, rejecting wrong types."""
    out = dict(base)
    for k, v in user.items():
        d = base.get(k)
        if isinstance(d, (int, float)) and not isinstance(d, bool):
            if not isinstance(v, (int, float)):
                raise ValueError(f"'{k}' must be a number")
        elif d is not None and not isinstance(v, type(d)):
            raise ValueError(f"'{k}' must be of type {type(d).__name__}")
        out[k] = (merge(d, v) if isinstance(d, dict) and k in (
            "bar", "launcher", "formats", "gap_sides", "clicks", "animations") else v)
    return out


def ease(name, t):
    t = max(0.0, min(1.0, t))
    if name == "linear":
        return t
    if name == "ease_in_out":
        return t * t * (3 - 2 * t)
    if name == "ease_out_quint":
        return 1 - (1 - t) ** 5
    if name == "overshoot":
        c1 = 1.70158
        return 1 + (c1 + 1) * (t - 1) ** 3 + c1 * (t - 1) ** 2
    return 1 - (1 - t) ** 3


def lerp(a, b, k):
    return a + (b - a) * k


def lerp_color(c1, c2, k):
    """Blend two COLORREF (0x00BBGGRR) values."""
    out = 0
    for shift in (0, 8, 16):
        a, b = (c1 >> shift) & 255, (c2 >> shift) & 255
        out |= int(round(lerp(a, b, k))) << shift
    return out


def calc(expr):
    """Safe arithmetic for the launcher."""
    import ast
    import math
    import operator
    ops = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
           ast.Div: operator.truediv, ast.FloorDiv: operator.floordiv,
           ast.Mod: operator.mod, ast.Pow: operator.pow}
    funcs = {n: getattr(math, n) for n in ("sqrt", "sin", "cos", "tan", "log", "log10")}
    funcs.update(abs=abs, round=round)
    names = {"pi": math.pi, "e": math.e}

    def ev(n):
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)):
            return n.value
        if isinstance(n, ast.Name) and n.id in names:
            return names[n.id]
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, (ast.USub, ast.UAdd)):
            return -ev(n.operand) if isinstance(n.op, ast.USub) else ev(n.operand)
        if isinstance(n, ast.BinOp) and type(n.op) in ops:
            a, b = ev(n.left), ev(n.right)
            if isinstance(n.op, ast.Pow) and abs(b) > 1000:
                raise ValueError("exponent too large")
            return ops[type(n.op)](a, b)
        if (isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
                and n.func.id in funcs and not n.keywords):
            return funcs[n.func.id](*[ev(a) for a in n.args])
        raise ValueError("unsupported")

    try:
        v = ev(ast.parse(expr.strip(), mode="eval").body)
        return str(int(v)) if float(v).is_integer() and abs(v) < 1e15 else f"{v:.10g}"
    except Exception:
        return "?"


def load_config():
    if not os.path.exists(CONFIG_PATH):
        try:
            with open(CONFIG_PATH, "w", encoding="utf-8") as f:
                json.dump(DEFAULTS, f, indent=2)
        except OSError as e:
            print("Could not create config:", e)
            return merge(DEFAULTS, {})
    with open(CONFIG_PATH, encoding="utf-8-sig") as f:
        c = merge(DEFAULTS, json.load(f))
    c["workspaces"] = max(1, min(9, int(c["workspaces"])))
    c["split_ratio"] = max(0.2, min(0.8, c["split_ratio"]))
    return c


# ---------------- layouts (pure maths) ----------------
def distribute(total, mins, gap):
    """Split a length into equal parts that respect minimums, or None."""
    avail = total - gap * (len(mins) - 1)
    if sum(mins) > avail:
        return None
    sizes, free = [0] * len(mins), list(range(len(mins)))
    while free:
        share = avail // len(free)
        big = [i for i in free if mins[i] > share]
        if not big:
            for i in free:
                sizes[i] = share
            sizes[free[-1]] += avail - share * len(free)
            break
        for i in big:
            sizes[i] = mins[i]
            avail -= mins[i]
            free.remove(i)
    return sizes


def dwindle(area, mins, gap, ratio):
    x, y, w, h = area
    mw, mh = mins[0]
    if len(mins) == 1:
        return [area] if mw <= w and mh <= h else None
    rest = mins[1:]
    for side_by_side in ((True, False) if w >= h else (False, True)):
        total = w if side_by_side else h
        need = mw if side_by_side else mh
        rest_need = min(m[0 if side_by_side else 1] for m in rest)
        low, high = need, total - gap - rest_need
        if low > high or (mh > h if side_by_side else mw > w):
            continue
        want = max(low, min(high, int((total - gap) * ratio)))
        # try the preferred size, then give the others as much as possible
        for first in (want, low):
            if side_by_side:
                head = (x, y, first, h)
                tail = (x + first + gap, y, w - first - gap, h)
            else:
                head = (x, y, w, first)
                tail = (x, y + first + gap, w, h - first - gap)
            out = dwindle(tail, rest, gap, ratio)
            if out:
                return [head] + out
    return None


def arrange(layout, area, mins, gap, ratio):
    """Rects (x, y, w, h) for each window, or None if the minimums don't fit."""
    x, y, w, h = area
    n = len(mins)
    if not n:
        return []
    if layout == "monocle" or n == 1:
        return [area] * n if all(a <= w and b <= h for a, b in mins) else None
    if layout == "columns":
        sizes = distribute(w, [m[0] for m in mins], gap)
        if sizes is None or any(m[1] > h for m in mins):
            return None
        return [(x + sum(sizes[:i]) + gap * i, y, s, h) for i, s in enumerate(sizes)]
    if layout == "master":
        low, high = mins[0][0], w - gap - max(m[0] for m in mins[1:])
        sizes = distribute(h, [m[1] for m in mins[1:]], gap)
        if low > high or sizes is None or mins[0][1] > h:
            return None
        mw = max(low, min(high, int((w - gap) * ratio)))
        return [(x, y, mw, h)] + [
            (x + mw + gap, y + sum(sizes[:i]) + gap * i, w - mw - gap, s)
            for i, s in enumerate(sizes)]
    return dwindle(area, mins, gap, ratio)


def plan(layout, area, mins, gap, ratio):
    """Like arrange, but floats the hungriest windows until the rest fit."""
    idx, overflow = list(range(len(mins))), []
    while True:
        rects = arrange(layout, area, [mins[i] for i in idx], gap, ratio)
        if rects is not None:
            return dict(zip(idx, rects)), overflow
        worst = max(idx, key=lambda i: (mins[i][0] * mins[i][1], i))
        idx.remove(worst)
        overflow.append(worst)


# ---------------- Win32 ----------------
user32 = ctypes.WinDLL("user32", use_last_error=True)
dwmapi = ctypes.WinDLL("dwmapi")
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)


class WINDOWPLACEMENT(ctypes.Structure):
    _fields_ = [("length", W.UINT), ("flags", W.UINT), ("showCmd", W.UINT),
                ("ptMin", W.POINT), ("ptMax", W.POINT), ("rcNormal", W.RECT)]


class MONITORINFO(ctypes.Structure):
    _fields_ = [("cbSize", W.DWORD), ("rcMonitor", W.RECT),
                ("rcWork", W.RECT), ("dwFlags", W.DWORD)]


EnumProc = ctypes.WINFUNCTYPE(W.BOOL, W.HWND, W.LPARAM)


def proto(name, res, *args):
    fn = getattr(user32, name)
    fn.restype, fn.argtypes = res, args


proto("EnumWindows", W.BOOL, EnumProc, W.LPARAM)
for _n in ("IsWindow", "IsWindowVisible", "IsIconic", "IsZoomed", "SetForegroundWindow"):
    proto(_n, W.BOOL, W.HWND)
proto("GetForegroundWindow", W.HWND)
proto("GetWindow", W.HWND, W.HWND, W.UINT)
proto("GetWindowLongW", W.LONG, W.HWND, ctypes.c_int)
proto("SetWindowLongW", W.LONG, W.HWND, ctypes.c_int, W.LONG)
proto("GetClassNameW", ctypes.c_int, W.HWND, W.LPWSTR, ctypes.c_int)
proto("GetWindowTextW", ctypes.c_int, W.HWND, W.LPWSTR, ctypes.c_int)
proto("GetWindowThreadProcessId", W.DWORD, W.HWND, ctypes.POINTER(W.DWORD))
proto("GetWindowRect", W.BOOL, W.HWND, ctypes.POINTER(W.RECT))
proto("GetWindowPlacement", W.BOOL, W.HWND, ctypes.POINTER(WINDOWPLACEMENT))
proto("SetWindowPlacement", W.BOOL, W.HWND, ctypes.POINTER(WINDOWPLACEMENT))
proto("SetWindowPos", W.BOOL, W.HWND, W.HWND, ctypes.c_int, ctypes.c_int,
      ctypes.c_int, ctypes.c_int, W.UINT)
proto("ShowWindowAsync", W.BOOL, W.HWND, ctypes.c_int)
proto("SetLayeredWindowAttributes", W.BOOL, W.HWND, W.COLORREF, W.BYTE, W.DWORD)
proto("PostMessageW", W.BOOL, W.HWND, W.UINT, W.WPARAM, W.LPARAM)
proto("FindWindowExW", W.HWND, W.HWND, W.HWND, W.LPCWSTR, W.LPCWSTR)
proto("MonitorFromWindow", W.HANDLE, W.HWND, W.DWORD)
proto("MonitorFromPoint", W.HANDLE, W.POINT, W.DWORD)
proto("GetMonitorInfoW", W.BOOL, W.HANDLE, ctypes.POINTER(MONITORINFO))
proto("GetCursorPos", W.BOOL, ctypes.POINTER(W.POINT))
proto("GetAsyncKeyState", ctypes.c_short, ctypes.c_int)
proto("GetAncestor", W.HWND, W.HWND, W.UINT)
proto("SendMessageTimeoutW", ctypes.c_ssize_t, W.HWND, W.UINT, W.WPARAM, ctypes.c_void_p,
      W.UINT, W.UINT, ctypes.POINTER(ctypes.c_size_t))
proto("PostThreadMessageW", W.BOOL, W.DWORD, W.UINT, W.WPARAM, W.LPARAM)
kernel32.OpenProcess.restype = W.HANDLE
kernel32.OpenProcess.argtypes = (W.DWORD, W.BOOL, W.DWORD)
kernel32.CloseHandle.argtypes = (W.HANDLE,)
kernel32.QueryFullProcessImageNameW.argtypes = (W.HANDLE, W.DWORD, W.LPWSTR,
                                                ctypes.POINTER(W.DWORD))
for _n in ("DwmGetWindowAttribute", "DwmSetWindowAttribute"):
    getattr(dwmapi, _n).argtypes = (W.HWND, W.DWORD, ctypes.c_void_p, W.DWORD)

GWL_STYLE, GWL_EXSTYLE = -16, -20
WS_THICKFRAME, WS_EX_TOOLWINDOW, WS_EX_LAYERED = 0x00040000, 0x80, 0x80000
SW_HIDE, SW_SHOWNA, SW_RESTORE = 0, 8, 9
SWP_FLAGS = 0x0004 | 0x0010 | 0x4000   # no z-order, no activate, async
DWM_CORNER, DWM_BORDER = 33, 34        # Windows 11 only, ignored on 10


def set_dpi_aware():
    try:
        user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    except AttributeError:
        user32.SetProcessDPIAware()


def pid_of(hwnd):
    pid = W.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return pid.value


def text_of(fn, hwnd):
    buf = ctypes.create_unicode_buffer(256)
    fn(hwnd, buf, 256)
    return buf.value


def dwm_set(hwnd, attr, value):
    v = W.DWORD(value)
    dwmapi.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(v), 4)


def rect_of(hwnd):
    r = W.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(r))
    return (r.left, r.top, r.right, r.bottom)


def borders_of(hwnd):
    """Invisible resize borders: (left, top, right, bottom)."""
    vis = W.RECT()
    if dwmapi.DwmGetWindowAttribute(hwnd, 9, ctypes.byref(vis), ctypes.sizeof(vis)):
        return (0, 0, 0, 0)
    l, t, r, b = rect_of(hwnd)
    out = (vis.left - l, vis.top - t, r - vis.right, b - vis.bottom)
    return out if all(0 <= v <= 32 for v in out) else (0, 0, 0, 0)


def exe_of(hwnd):
    handle = kernel32.OpenProcess(0x1000, False, pid_of(hwnd))
    if not handle:
        return ""
    buf, size = ctypes.create_unicode_buffer(520), W.DWORD(520)
    kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size))
    kernel32.CloseHandle(handle)
    return buf.value.rsplit("\\", 1)[-1].lower()


def min_size_of(hwnd):
    """The smallest size the app says it accepts (visible area)."""
    info = (W.POINT * 5)()
    info[3] = W.POINT(1, 1)
    result = ctypes.c_size_t()
    if not user32.SendMessageTimeoutW(hwnd, 0x24, 0, ctypes.byref(info), 0x2, 100,
                                      ctypes.byref(result)):
        return (1, 1)
    l, t, r, b = borders_of(hwnd)
    return (max(1, info[3].x - l - r), max(1, info[3].y - t - b))


class MEMORYSTATUSEX(ctypes.Structure):
    _fields_ = [("dwLength", W.DWORD), ("dwMemoryLoad", W.DWORD)] + [
        (n, ctypes.c_ulonglong) for n in "abcdefg"]


class POWER(ctypes.Structure):
    _fields_ = [("ac", ctypes.c_ubyte), ("flag", ctypes.c_ubyte),
                ("percent", ctypes.c_ubyte), ("saver", ctypes.c_ubyte),
                ("life", W.DWORD), ("full", W.DWORD)]


class Stats:
    last = (0, 0)

    def cpu(self):
        t = [ctypes.c_ulonglong() for _ in range(3)]
        kernel32.GetSystemTimes(*map(ctypes.byref, t))
        idle, total = t[0].value, t[1].value + t[2].value
        di, dt = idle - self.last[0], total - self.last[1]
        self.last = (idle, total)
        return str(100 * (dt - di) // dt if dt else 0)

    def ram(self):
        m = MEMORYSTATUSEX(dwLength=ctypes.sizeof(MEMORYSTATUSEX))
        kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
        return str(m.dwMemoryLoad)

    def battery(self):
        p = POWER()
        kernel32.GetSystemPowerStatus(ctypes.byref(p))
        if p.percent > 100 or p.flag & 128:
            return ""
        return f"{p.percent}%{'+' if p.ac == 1 else ''}"


def list_apps():
    """(name, launch target) for everything in the Start menu, Store apps too."""
    apps = {}
    try:
        cmd = ("[Console]::OutputEncoding=[Text.Encoding]::UTF8;"
               "Get-StartApps | ConvertTo-Json -Compress")
        out = subprocess.run(["powershell", "-NoProfile", "-Command", cmd],
                             capture_output=True, timeout=30,
                             creationflags=0x08000000).stdout.decode("utf-8", "replace")
        data = json.loads(out)
        for a in data if isinstance(data, list) else [data]:
            apps[a["Name"]] = "shell:AppsFolder\\" + a["AppID"]
    except Exception as e:
        print("Get-StartApps failed, using Start menu shortcuts:", e)
    if not apps:
        for base in ("PROGRAMDATA", "APPDATA"):
            top = os.path.join(os.environ.get(base, ""),
                               "Microsoft", "Windows", "Start Menu", "Programs")
            for folder, _, files in os.walk(top):
                for f in files:
                    if f.lower().endswith(".lnk"):
                        apps[f[:-4]] = os.path.join(folder, f)
    return sorted(apps.items(), key=lambda a: a[0].lower())


def search(entries, query):
    q = query.lower().strip()

    def score(name):
        n = name.lower()
        if n.startswith(q):
            return 0
        if q in n:
            return 1
        it = iter(n)
        return 2 if all(c in it for c in q) else None

    ranked = [(score(e[0]), i, e) for i, e in enumerate(entries)]
    return [e for s, i, e in sorted(r for r in ranked if r[0] is not None)]


def parse_key(combo):
    mods = {"alt": 1, "ctrl": 2, "shift": 4, "win": 8}
    names = {"enter": 0x0D, "space": 0x20, "tab": 0x09, "escape": 0x1B,
             "left": 0x25, "up": 0x26, "right": 0x27, "down": 0x28,
             "comma": 0xBC, "period": 0xBE, "minus": 0xBD, "plus": 0xBB,
             **{f"f{i}": 0x6F + i for i in range(1, 13)}}
    *m, key = combo.lower().replace(" ", "").split("+")
    mod = 0
    for part in m:
        mod |= mods[part]
    if len(key) == 1 and key.isascii() and key.isalnum():
        return mod, ord(key.upper())
    return mod, names[key]


def colorref(hex_color):
    r, g, b = (int(hex_color[i:i + 2], 16) for i in (1, 3, 5))
    return r | (g << 8) | (b << 16)


def dwm_get(hwnd, attr):
    v = W.DWORD()
    return v.value if dwmapi.DwmGetWindowAttribute(hwnd, attr, ctypes.byref(v), 4) == 0 else None


def snapshot(hwnd):
    """Everything needed to put a window back."""
    wp = WINDOWPLACEMENT(length=ctypes.sizeof(WINDOWPLACEMENT))
    user32.GetWindowPlacement(hwnd, ctypes.byref(wp))
    r = W.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(r))
    return {"hwnd": hwnd, "pid": pid_of(hwnd),
            "placement": bytes(wp).hex(),
            "rect": [r.left, r.top, r.right, r.bottom],
            "layered": bool(user32.GetWindowLongW(hwnd, GWL_EXSTYLE) & WS_EX_LAYERED),
            "style": user32.GetWindowLongW(hwnd, GWL_STYLE),
            "dark": dwm_get(hwnd, 20)}


def restore(s):
    h = s["hwnd"]
    if not user32.IsWindow(h) or pid_of(h) != s["pid"]:
        return
    if not s["layered"]:
        ex = user32.GetWindowLongW(h, GWL_EXSTYLE)
        if ex & WS_EX_LAYERED:
            user32.SetLayeredWindowAttributes(h, 0, 255, 2)
            user32.SetWindowLongW(h, GWL_EXSTYLE, ex & ~WS_EX_LAYERED)
    dwm_set(h, DWM_BORDER, 0xFFFFFFFF)   # default colour
    dwm_set(h, DWM_CORNER, 0)            # default corners
    dwm_set(h, 35, 0xFFFFFFFF)           # default title bar colours
    dwm_set(h, 36, 0xFFFFFFFF)
    if s.get("dark") is not None:
        dwm_set(h, 20, s["dark"])
    if "style" in s and user32.GetWindowLongW(h, GWL_STYLE) != s["style"]:
        user32.SetWindowLongW(h, GWL_STYLE, s["style"])      # give the title bar back
        user32.SetWindowPos(h, None, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0004 | 0x0010 | 0x0020)
    if not user32.IsWindowVisible(h) and not s.get("hidden"):
        return                           # the app hid it itself (e.g. to tray)
    wp = WINDOWPLACEMENT.from_buffer_copy(bytes.fromhex(s["placement"]))
    user32.ShowWindowAsync(h, SW_SHOWNA)
    user32.SetWindowPlacement(h, ctypes.byref(wp))
    if wp.showCmd == 1:                  # normal (also covers snapped windows)
        l, t, r, b = s["rect"]
        user32.SetWindowPos(h, None, l, t, r - l, b - t, SWP_FLAGS)


# ---------------- guard process ----------------
def guard():
    """Collect original states; restore them when the main process goes away."""
    set_dpi_aware()
    windows, taskbars = {}, set()
    try:
        for line in sys.stdin:
            msg = json.loads(line)
            if "hide" in msg:
                for s in windows.values():
                    if s["hwnd"] == msg["hide"]:
                        s["hidden"] = msg["value"]
            elif "taskbar" in msg:
                taskbars.add(msg["taskbar"])
            else:
                windows.setdefault((msg["hwnd"], msg["pid"]), msg)
    finally:
        time.sleep(0.3)                  # let pending async moves finish
        for s in windows.values():
            try:
                restore(s)
            except Exception:
                pass
        for h in taskbars:
            user32.ShowWindowAsync(h, SW_SHOWNA)


def start_guard():
    args = [sys.executable, os.path.abspath(__file__), "--guard"]
    flags = 0x08000000 | 0x00000200      # no window, own process group
    try:                                 # also escape IDE/terminal job objects
        return subprocess.Popen(args, stdin=subprocess.PIPE, text=True,
                                creationflags=flags | 0x01000000)
    except OSError:
        return subprocess.Popen(args, stdin=subprocess.PIPE, text=True,
                                creationflags=flags)


# ---------------- settings window ----------------
SETTINGS = [
    ("General", [
        (("layout",), "Default layout", "choice", LAYOUTS),
        (("split_ratio",), "Split ratio", "float", (0.2, 0.8, 0.05)),
        (("workspaces",), "Number of workspaces", "int", (1, 9)),
        (("hide_taskbar",), "Hide the Windows taskbar", "bool", None),
        (("new_window",), "New windows go", "choice", ["last", "first"]),
        (("focus_follows_mouse",), "Focus follows mouse", "bool", None),
        (("terminal",), "Terminal program", "text", None),
        (("autostart",), "Autostart commands (one per line)", "lines", None),
    ]),
    ("Look", [
        (("theme",), "Theme", "choice", "themes"),
        (("gap_outer",), "Outer gap", "int", (0, 200)),
        (("gap_inner",), "Inner gap", "int", (0, 200)),
        (("smart_gaps",), "No gaps with a single window", "bool", None),
        (("gap_sides", "top"), "Extra outer gap: top", "int", (0, 500)),
        (("gap_sides", "bottom"), "Extra outer gap: bottom", "int", (0, 500)),
        (("gap_sides", "left"), "Extra outer gap: left", "int", (0, 500)),
        (("gap_sides", "right"), "Extra outer gap: right", "int", (0, 500)),
        (("active_opacity",), "Active window opacity (50-255)", "int", (50, 255)),
        (("inactive_opacity",), "Inactive window opacity (50-255)", "int", (50, 255)),
        (("borders",), "Coloured borders (Windows 11)", "bool", None),
        (("corners",), "Window corners", "choice", ["round", "small", "square"]),
        (("hide_titlebars",), "Hide title bars (Linux look)", "bool", None),
        (("tint_titlebars",), "Dark/tinted title bars when shown", "bool", None),
    ] + [(("colors", k), f"Colour override: {k} (empty = theme)", "color", None)
         for k in ("bg", "fg", "accent", "dim", "bar_bg", "bar_fg", "accent_fg")]),
    ("Bar", [
        (("bar", "enabled"), "Show the bar", "bool", None),
        (("bar", "islands"), "Floating pills (transparent bar)", "bool", None),
        (("bar", "position"), "Position", "choice", ["top", "bottom"]),
        (("bar", "height"), "Height", "int", (16, 100)),
        (("bar", "margin"), "Margin", "int", (0, 100)),
        (("bar", "opacity"), "Opacity", "float", (0.2, 1.0, 0.05)),
        (("bar", "font"), "Font", "text", None),
        (("bar", "font_size"), "Font size", "int", (6, 40)),
        (("bar", "bold"), "Bold text", "bool", None),
        (("bar", "padding"), "Module padding", "int", (0, 40)),
        (("bar", "workspace_style"), "Workspace style", "choice",
         ["number", "name", "both", "dot"]),
        (("bar", "workspace_names"), "Workspace names (comma separated)", "list", None),
        (("bar", "left"), "Left modules (comma separated)", "list", None),
        (("bar", "center"), "Centre modules", "list", None),
        (("bar", "right"), "Right modules", "list", None),
        (("bar", "clock_format"), "Clock format (strftime)", "text", None),
        (("bar", "formats", "cpu"), "CPU text", "text", None),
        (("bar", "formats", "ram"), "RAM text", "text", None),
        (("bar", "formats", "battery"), "Battery text", "text", None),
        (("bar", "formats", "layout"), "Layout text", "text", None),
    ]),
    ("Animations", [
        (("animations", "enabled"), "Enable animations", "bool", None),
        (("animations", "duration"), "Duration (ms)", "int", (50, 1000)),
        (("animations", "curve"), "Curve", "choice", CURVES),
        (("animations", "fps"), "Frames per second", "int", (15, 144)),
        (("animations", "workspace"), "Workspace switch", "choice", ["slide", "none"]),
        (("animations", "window_open"), "New windows", "choice", ["fade", "none"]),
        (("animations", "border"), "Blend border colour on focus", "bool", None),
        (("animations", "resize"), "Animate resizing (off = move only)", "bool", None),
    ]),
    ("Launcher", [
        (("launcher", "width"), "Width", "int", (200, 2000)),
        (("launcher", "rows"), "Visible rows", "int", (3, 30)),
        (("launcher", "font"), "Font (empty = bar font)", "text", None),
        (("launcher", "font_size"), "Font size", "int", (6, 40)),
        (("launcher", "position"), "Position", "choice", ["top", "third", "center"]),
        (("launcher", "show_windows"), "List open windows", "bool", None),
        (("launcher", "calc"), "Calculator (=2+2)", "bool", None),
    ]),
]
RULE_FIELDS = [
    ("exe", "App exe (e.g. spotify.exe)", "text", None),
    ("class", "Window class", "text", None),
    ("title", "Title contains", "text", None),
    ("float", "Float", "bool", None),
    ("ignore", "Ignore (never manage)", "bool", None),
    ("workspace", "Send to workspace", "int", (1, 9)),
    ("opacity", "Opacity (50-255)", "int", (50, 255)),
    ("inactive_opacity", "Inactive opacity (50-255)", "int", (50, 255)),
    ("min_size", "Minimum size  w,h", "pair", None),
    ("size", "Floating size  w,h", "pair", None),
    ("position", "Floating position  x,y", "pair", None),
    ("center", "Centre floating window", "bool", None),
    ("border", "Active border colour", "color", None),
    ("corners", "Corners", "choice", ["", "round", "small", "square"]),
]
ACTIONS = ["terminal", "launcher", "close", "float", "fullscreen", "focus_next",
           "focus_prev", "swap_next", "swap_prev", "promote", "grow", "shrink",
           "layout", "layout dwindle", "layout master", "layout columns",
           "layout monocle", "theme", "theme nord", "workspace 1", "send 1",
           "workspace_next", "workspace_prev", "send_next", "send_prev",
           "toggle_bar", "toggle_gaps", "settings", "edit_config", "reload",
           "quit", "exec ", "shell "]
ADVANCED = {
    "workspace_settings": ("workspace_settings",),
    "custom_themes": ("custom_themes",),
    "bar.custom": ("bar", "custom"),
    "bar.module_colors": ("bar", "module_colors"),
    "bar.clicks": ("bar", "clicks"),
    "launcher.entries": ("launcher", "entries"),
}


def get_path(d, path):
    for k in path:
        try:
            d = d[k]
        except (KeyError, TypeError):
            return None
    return d


def set_path(d, path, value, optional=False):
    if value is None or (optional and (value is False or value == "")):
        if optional:
            parent = get_path(d, path[:-1])
            if isinstance(parent, dict):
                parent.pop(path[-1], None)
        return
    for k in path[:-1]:
        d = d.setdefault(k, {})
    d[path[-1]] = value


class SettingsGUI:
    def __init__(self, app):
        import copy
        import tkinter as tk
        from tkinter import colorchooser, messagebox, ttk
        self.copy, self.tk, self.ttk = copy, tk, ttk
        self.mb, self.cc, self.app = messagebox, colorchooser, app
        try:
            with open(CONFIG_PATH, encoding="utf-8-sig") as f:
                self.data = copy.deepcopy(merge(DEFAULTS, json.load(f)))
        except Exception:
            self.data = copy.deepcopy(app.cfg)
        self.rules = [dict(r) for r in self.data["rules"] if isinstance(r, dict)]
        self.keys = dict(self.data["keys"])
        self.getters = []
        win = self.win = tk.Toplevel(app.root)
        win.title("Hyprwin settings")
        win.geometry("760x720")
        self.style()
        self.status = tk.StringVar(master=win)
        nb = ttk.Notebook(win)
        nb.pack(fill="both", expand=True, padx=8, pady=(8, 0))
        themes = list({**THEMES, **self.data["custom_themes"]})
        for name, fields in SETTINGS:
            outer, inner = self.scroll_frame(nb)
            nb.add(outer, text=name)
            for r, (path, label, kind, opt) in enumerate(fields):
                opt = themes if opt == "themes" else opt
                get = self.build_row(inner, r, label, kind, opt, get_path(self.data, path))
                self.getters.append((path, get, path[0] == "colors"))
        self.rules_tab(nb)
        self.keys_tab(nb)
        self.advanced_tab(nb)
        bottom = ttk.Frame(win, padding=8)
        bottom.pack(fill="x")
        for text, cmd in (("Apply", self.apply), ("Save and close", self.save_close),
                          ("Close", win.destroy), ("Linux preset", self.preset),
                          ("Reset everything", self.reset)):
            ttk.Button(bottom, text=text, command=cmd).pack(side="left", padx=3)
        ttk.Label(bottom, textvariable=self.status).pack(side="left", padx=10)
        win.update_idletasks()
        sc = app.screen
        win.geometry(f"+{max(0, (sc.left + sc.right - win.winfo_width()) // 2)}"
                     f"+{max(0, (sc.top + sc.bottom - win.winfo_height()) // 3)}")
        win.update()
        user32.SetForegroundWindow(user32.GetAncestor(win.winfo_id(), 2))

    # ---- look ----
    def style(self):
        t, s = self.app.theme(), self.ttk.Style(self.win)
        try:
            s.theme_use("clam")
        except Exception:
            pass
        s.configure(".", background=t["bg"], foreground=t["fg"], fieldbackground=t["dim"],
                    bordercolor=t["dim"], lightcolor=t["dim"], darkcolor=t["dim"],
                    troughcolor=t["bg"], insertcolor=t["fg"])
        s.configure("TNotebook.Tab", padding=(12, 5))
        s.map("TNotebook.Tab", background=[("selected", t["accent"])],
              foreground=[("selected", t["accent_fg"])])
        s.configure("TButton", padding=6)
        s.map("TButton", background=[("active", t["accent"])],
              foreground=[("active", t["accent_fg"])])
        s.map("TCombobox", fieldbackground=[("readonly", t["dim"])],
              foreground=[("readonly", t["fg"])])
        s.configure("Treeview", background=t["bg"], fieldbackground=t["bg"],
                    foreground=t["fg"], rowheight=24)
        s.map("Treeview", background=[("selected", t["accent"])],
              foreground=[("selected", t["accent_fg"])])
        self.win.configure(bg=t["bg"])
        self.win.option_add("*TCombobox*Listbox.background", t["dim"])
        self.win.option_add("*TCombobox*Listbox.foreground", t["fg"])
        self.colors = t

    def scroll_frame(self, parent):
        tk, ttk = self.tk, self.ttk
        outer = ttk.Frame(parent)
        canvas = tk.Canvas(outer, highlightthickness=0, bg=self.colors["bg"])
        bar = ttk.Scrollbar(outer, orient="vertical", command=canvas.yview)
        inner = ttk.Frame(canvas)
        inner.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0, 0), window=inner, anchor="nw")
        canvas.configure(yscrollcommand=bar.set)
        canvas.pack(side="left", fill="both", expand=True)
        bar.pack(side="right", fill="y")
        canvas.bind("<Enter>", lambda e: canvas.bind_all(
            "<MouseWheel>", lambda ev: canvas.yview_scroll(-1 * (ev.delta // 120), "units")))
        canvas.bind("<Leave>", lambda e: canvas.unbind_all("<MouseWheel>"))
        return outer, inner

    # ---- one labelled input; returns a function giving its value ----
    def build_row(self, parent, r, label, kind, opt, value):
        tk, ttk, t = self.tk, self.ttk, self.colors
        ttk.Label(parent, text=label).grid(row=r, column=0, sticky="w", padx=8, pady=4)
        if kind == "bool":
            var = tk.BooleanVar(master=parent, value=bool(value))
            ttk.Checkbutton(parent, variable=var).grid(row=r, column=1, sticky="w")
            return var.get
        if kind == "lines":
            box = tk.Text(parent, height=3, width=40, relief="flat", bg=t["dim"],
                          fg=t["fg"], insertbackground=t["fg"])
            box.insert("1.0", "\n".join(map(str, value or [])))
            box.grid(row=r, column=1, sticky="w", pady=4)
            return lambda: [x.strip() for x in box.get("1.0", "end").splitlines() if x.strip()]
        var = tk.StringVar(master=parent)
        if kind == "list":
            var.set(", ".join(map(str, value or [])))
        elif kind == "pair":
            var.set(",".join(map(str, value)) if value else "")
        else:
            var.set("" if value is None else str(value))
        if kind in ("int", "float"):
            lo, hi, *step = opt
            ttk.Spinbox(parent, from_=lo, to=hi, increment=step[0] if step else 1,
                        textvariable=var, width=10).grid(row=r, column=1, sticky="w")
        elif kind in ("choice", "combo"):
            ttk.Combobox(parent, values=opt, textvariable=var, width=32,
                         state="readonly" if kind == "choice" else "normal"
                         ).grid(row=r, column=1, sticky="w")
        elif kind == "color":
            row = ttk.Frame(parent)
            row.grid(row=r, column=1, sticky="w")
            ttk.Entry(row, textvariable=var, width=10).pack(side="left")
            swatch = tk.Label(row, width=3, relief="solid", bd=1)
            swatch.pack(side="left", padx=4)

            def paint(*_):
                try:
                    swatch.config(bg=var.get().strip() or t["bg"])
                except tk.TclError:
                    pass

            def pick():
                chosen = self.cc.askcolor(color=var.get().strip() or None, parent=self.win)
                if chosen and chosen[1]:
                    var.set(chosen[1])

            ttk.Button(row, text="Pick", width=5, command=pick).pack(side="left")
            ttk.Button(row, text="Clear", width=5,
                       command=lambda: var.set("")).pack(side="left", padx=3)
            var.trace_add("write", paint)
            paint()
        else:
            ttk.Entry(parent, textvariable=var, width=42).grid(row=r, column=1, sticky="w")

        def get():
            text = var.get().strip()
            if kind in ("int", "float"):
                if not text:
                    return None
                try:
                    v = float(text) if kind == "float" else int(float(text))
                except ValueError:
                    raise ValueError(f"{label}: '{text}' is not a number")
                return max(opt[0], min(opt[1], v))
            if kind == "list":
                return [x.strip() for x in text.split(",") if x.strip()]
            if kind == "pair":
                if not text:
                    return None
                try:
                    a, b = (int(float(x)) for x in text.replace("x", ",").split(","))
                except ValueError:
                    raise ValueError(f"{label}: use two numbers like 800,600")
                return [a, b]
            if kind == "color" and text:
                if len(text) != 7 or not text.startswith("#"):
                    raise ValueError(f"{label}: use a colour like #89b4fa")
                try:
                    int(text[1:], 16)
                except ValueError:
                    raise ValueError(f"{label}: use a colour like #89b4fa")
            return text
        return get

    def dialog(self, title, fields, initial):
        tk, ttk = self.tk, self.ttk
        dlg = tk.Toplevel(self.win)
        dlg.title(title)
        dlg.configure(bg=self.colors["bg"])
        dlg.transient(self.win)
        frame = ttk.Frame(dlg, padding=12)
        frame.pack(fill="both", expand=True)
        gets = [(key, self.build_row(frame, r, label, kind, opt, initial.get(key)))
                for r, (key, label, kind, opt) in enumerate(fields)]
        result = {}

        def ok():
            try:
                result["v"] = {k: g() for k, g in gets}
            except ValueError as e:
                self.mb.showerror("Invalid value", str(e), parent=dlg)
                return
            dlg.destroy()

        row = ttk.Frame(frame)
        row.grid(row=len(fields), column=0, columnspan=2, pady=(10, 0))
        ttk.Button(row, text="OK", command=ok).pack(side="left", padx=4)
        ttk.Button(row, text="Cancel", command=dlg.destroy).pack(side="left", padx=4)
        dlg.update_idletasks()
        dlg.geometry(f"+{self.win.winfo_x() + 60}+{self.win.winfo_y() + 60}")
        dlg.grab_set()
        dlg.wait_window()
        return result.get("v")

    # ---- rules ----
    def rules_tab(self, nb):
        ttk = self.ttk
        f = ttk.Frame(nb, padding=8)
        nb.add(f, text="Rules")
        ttk.Label(f, wraplength=680, text="Rules apply from top to bottom; later ones win. "
                  "Match on exe, class or title, then choose what happens.").pack(anchor="w")
        self.rule_tree = tree = ttk.Treeview(f, columns=("rule",), show="headings", height=14)
        tree.heading("rule", text="Rule")
        tree.column("rule", width=680)
        tree.pack(fill="both", expand=True, pady=6)
        tree.bind("<Double-1>", lambda e: self.rule_edit())
        row = ttk.Frame(f)
        row.pack(fill="x")
        for text, cmd in (("Add", self.rule_add), ("Edit", self.rule_edit),
                          ("Delete", self.rule_del), ("Up", lambda: self.rule_move(-1)),
                          ("Down", lambda: self.rule_move(1))):
            ttk.Button(row, text=text, command=cmd).pack(side="left", padx=3)
        self.fill_rules()

    def fill_rules(self, select=None):
        tree = self.rule_tree
        tree.delete(*tree.get_children())
        for i, rule in enumerate(self.rules):
            tree.insert("", "end", iid=str(i), values=(
                "   ".join(f"{k}={v}" for k, v in rule.items()),))
        if select is not None and 0 <= select < len(self.rules):
            tree.selection_set(str(select))

    def selected(self, tree):
        sel = tree.selection()
        return int(sel[0]) if sel else None

    @staticmethod
    def merged(old, values):
        new = dict(old)
        for k, v in values.items():
            if v is None or v is False or v == "":
                new.pop(k, None)
            else:
                new[k] = v
        return new

    def rule_add(self):
        v = self.dialog("New rule", RULE_FIELDS, {})
        rule = self.merged({}, v) if v else None
        if rule:
            self.rules.append(rule)
            self.fill_rules(len(self.rules) - 1)

    def rule_edit(self):
        i = self.selected(self.rule_tree)
        if i is None:
            return
        v = self.dialog("Edit rule", RULE_FIELDS, self.rules[i])
        if v is not None:
            self.rules[i] = self.merged(self.rules[i], v)
            self.fill_rules(i)

    def rule_del(self):
        i = self.selected(self.rule_tree)
        if i is not None:
            del self.rules[i]
            self.fill_rules(min(i, len(self.rules) - 1))

    def rule_move(self, d):
        i = self.selected(self.rule_tree)
        if i is not None and 0 <= i + d < len(self.rules):
            self.rules[i], self.rules[i + d] = self.rules[i + d], self.rules[i]
            self.fill_rules(i + d)

    # ---- keys ----
    def keys_tab(self, nb):
        ttk = self.ttk
        f = ttk.Frame(nb, padding=8)
        nb.add(f, text="Keys")
        ttk.Label(f, wraplength=680, text="Shortcuts look like alt+shift+f (modifiers: alt, "
                  "ctrl, shift, win). Actions with a number or name take it after a space, "
                  "e.g. 'workspace 3', 'layout master', 'exec notepad.exe'.").pack(anchor="w")
        self.key_tree = tree = ttk.Treeview(f, columns=("key", "action"), show="headings",
                                            height=14)
        tree.heading("key", text="Shortcut")
        tree.heading("action", text="Action")
        tree.column("key", width=220)
        tree.column("action", width=460)
        tree.pack(fill="both", expand=True, pady=6)
        tree.bind("<Double-1>", lambda e: self.key_edit())
        row = ttk.Frame(f)
        row.pack(fill="x")
        for text, cmd in (("Add", self.key_add), ("Edit", self.key_edit),
                          ("Delete", self.key_del), ("Reset keys", self.key_reset)):
            ttk.Button(row, text=text, command=cmd).pack(side="left", padx=3)
        self.fill_keys()

    def fill_keys(self):
        tree = self.key_tree
        tree.delete(*tree.get_children())
        for combo, action in self.keys.items():
            tree.insert("", "end", iid=combo, values=(combo, action))

    def key_dialog(self, combo, action):
        fields = [("combo", "Shortcut", "text", None), ("action", "Action", "combo", ACTIONS)]
        v = self.dialog("Shortcut", fields, {"combo": combo, "action": action})
        if not v or not v["combo"] or not v["action"]:
            return None
        try:
            parse_key(v["combo"])
        except (KeyError, ValueError):
            self.mb.showerror("Invalid shortcut", f"Unknown key in '{v['combo']}'",
                              parent=self.win)
            return None
        return v["combo"].lower().replace(" ", ""), v["action"].strip()

    def key_add(self):
        v = self.key_dialog("", "")
        if v:
            self.keys[v[0]] = v[1]
            self.fill_keys()

    def key_edit(self):
        sel = self.key_tree.selection()
        if sel:
            v = self.key_dialog(sel[0], self.keys[sel[0]])
            if v:
                self.keys.pop(sel[0], None)
                self.keys[v[0]] = v[1]
                self.fill_keys()

    def key_del(self):
        for combo in self.key_tree.selection():
            self.keys.pop(combo, None)
        self.fill_keys()

    def key_reset(self):
        if self.mb.askyesno("Reset keys", "Restore all default shortcuts?", parent=self.win):
            self.keys = dict(DEFAULTS["keys"])
            self.fill_keys()

    # ---- advanced ----
    def advanced_tab(self, nb):
        tk, ttk, t = self.tk, self.ttk, self.colors
        f = ttk.Frame(nb, padding=8)
        nb.add(f, text="Advanced")
        ttk.Label(f, wraplength=680, text="Settings with free-form structure, as JSON: "
                  "per-workspace overrides, custom themes, custom bar modules, module colours, "
                  "bar click actions and launcher entries.").pack(anchor="w")
        self.adv = tk.Text(f, relief="flat", bg=t["dim"], fg=t["fg"], insertbackground=t["fg"],
                           font=("Consolas", 10), undo=True)
        self.adv.pack(fill="both", expand=True, pady=6)
        self.adv.insert("1.0", json.dumps(
            {name: get_path(self.data, path) for name, path in ADVANCED.items()}, indent=2))

    # ---- saving ----
    def collect(self):
        data = self.copy.deepcopy(self.data)
        for path, get, optional in self.getters:
            set_path(data, path, get(), optional)
        try:
            extra = json.loads(self.adv.get("1.0", "end").strip() or "{}")
        except json.JSONDecodeError as e:
            raise ValueError(f"Advanced tab: {e}")
        if not isinstance(extra, dict):
            raise ValueError("Advanced tab: expected a JSON object")
        for name, value in extra.items():
            if name in ADVANCED:
                set_path(data, ADVANCED[name], value)
        data["rules"], data["keys"] = self.rules, self.keys
        merge(DEFAULTS, data)            # type check
        return data

    def write(self, data):
        tmp = CONFIG_PATH + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
        os.replace(tmp, CONFIG_PATH)

    def apply(self):
        try:
            data = self.collect()
            self.write(data)
        except (ValueError, OSError) as e:
            self.mb.showerror("Cannot apply", str(e), parent=self.win)
            return False
        self.data = data
        self.status.set("Applied.")
        return True

    def save_close(self):
        if self.apply():
            self.win.destroy()

    def preset(self):
        if not self.mb.askyesno("Linux preset", "Apply the Linux look (gaps, animations, "
                                "no title bars, floating bar)? Your other settings stay.",
                                parent=self.win):
            return

        def deep(dst, src):
            for k, v in src.items():
                if isinstance(v, dict) and isinstance(dst.get(k), dict):
                    deep(dst[k], v)
                else:
                    dst[k] = v

        data = self.copy.deepcopy(self.data)
        deep(data, LINUX_PRESET)
        try:
            self.write(data)
        except OSError as e:
            self.mb.showerror("Cannot apply", str(e), parent=self.win)
            return
        self.win.destroy()

    def reset(self):
        if self.mb.askyesno("Reset everything", "Restore every setting to its default?",
                            parent=self.win):
            try:
                self.write(self.copy.deepcopy(DEFAULTS))
            except OSError as e:
                self.mb.showerror("Cannot reset", str(e), parent=self.win)
                return
            self.win.destroy()


# ---------------- window manager ----------------
class HyprWin:
    def __init__(self):
        import tkinter as tk
        self.tk = tk
        try:
            self.cfg = load_config()
            self.error = ""
        except (OSError, ValueError) as e:
            self.cfg, self.error = merge(DEFAULTS, {}), f"config error: {e}"
            print(self.error)
        self.mtime = self.config_mtime()
        self.guard = start_guard()
        self.spaces = [[] for _ in range(self.cfg["workspaces"])]
        self.focused = {}                # workspace -> last focused window
        self.current = 0
        self.saved, self.info, self.seen = {}, {}, {}
        self.ignored, self.floating, self.hidden_bars = set(), set(), set()
        self.moves, self.looks, self.targets = {}, {}, {}
        self.fullscreen = None
        self.layouts = {}
        self.ratio = self.cfg["split_ratio"]
        self.last_switch = 0.0
        self.mouse_was_down = False
        self.events = queue.Queue()
        self.running = True
        self.hotkey_tid = 0
        self.stats, self.stat_text, self.stat_time = Stats(), {}, 0.0
        self.apps = []
        self.launcher = None
        self.paused = False
        self.bar_on, self.gaps_on = True, True
        self.settings_win = None
        self.anims, self.anim_done, self.fades, self.home = {}, {}, {}, {}
        self.border_now, self.border_anims = {}, {}
        self.t_start = time.time()
        self.custom_state, self.hover_last = {}, None

        self.monitor = user32.MonitorFromPoint(W.POINT(0, 0), 1)  # primary
        self.update_monitor()
        self.root = tk.Tk()
        self.root.withdraw()
        self.bar = None
        self.build_bar()
        threading.Thread(target=self.load_apps, daemon=True).start()

    @property
    def layout(self):
        return self.layouts.get(self.current) or self.ws_cfg("layout", self.cfg["layout"])

    @layout.setter
    def layout(self, value):
        self.layouts[self.current] = value

    def ws_cfg(self, key, default):
        mine = self.cfg["workspace_settings"].get(str(self.current + 1), {})
        return mine.get(key, default) if isinstance(mine, dict) else default

    def inner_gap(self):
        return 0 if not self.gaps_on else int(self.ws_cfg("gap_inner", self.cfg["gap_inner"]))

    def load_apps(self):
        self.apps = list_apps()

    def tell_guard(self, msg):
        self.guard.stdin.write(json.dumps(msg) + "\n")
        self.guard.stdin.flush()

    def set_hidden(self, h, hidden):
        """Hide/show a window, telling the guard so it knows who hid it."""
        self.tell_guard({"hide": h, "value": hidden})
        user32.ShowWindowAsync(h, SW_HIDE if hidden else SW_SHOWNA)

    def theme(self):
        themes = {**THEMES, **self.cfg["custom_themes"]}
        chosen = themes.get(self.cfg["theme"], {})
        t = {**THEMES["catppuccin"], **(chosen if isinstance(chosen, dict) else {})}
        t.update(self.cfg["colors"])
        t.setdefault("bar_bg", t["bg"])
        t.setdefault("bar_fg", t["fg"])
        t.setdefault("accent_fg", t["bg"])
        return t

    def update_monitor(self):
        mi = MONITORINFO(cbSize=ctypes.sizeof(MONITORINFO))
        user32.GetMonitorInfoW(self.monitor, ctypes.byref(mi))
        self.screen = mi.rcMonitor
        self.area = mi.rcMonitor if self.cfg["hide_taskbar"] else mi.rcWork

    # ---- config ----
    def config_mtime(self):
        try:
            return os.path.getmtime(CONFIG_PATH)
        except OSError:
            return 0

    def reload(self):
        self.mtime = self.config_mtime()
        try:
            cfg = load_config()
            old, self.cfg = self.cfg, cfg
            self.build_bar()
        except Exception as e:           # keep running with the old settings
            self.cfg = locals().get("old", self.cfg)
            self.error = f"config error: {e}"
            print(self.error)
            self.build_bar()
            return
        self.error = ""
        self.layouts.clear()
        self.ratio = cfg["split_ratio"]
        n = cfg["workspaces"]
        while len(self.spaces) < n:
            self.spaces.append([])
        if len(self.spaces) > n:
            if self.current >= n:
                self.switch(n - 1)
            for extra in self.spaces[n:]:
                for h in extra:
                    self.set_hidden(h, n - 1 != self.current)
                self.spaces[n - 1] += extra
            del self.spaces[n:]
        if old["hide_taskbar"] and not cfg["hide_taskbar"]:
            for h in self.hidden_bars:
                user32.ShowWindowAsync(h, SW_SHOWNA)
            self.hidden_bars.clear()
        for h, info in self.info.items():
            info["rule"] = self.rule_for(info)
        for h in list(self.info):
            self.set_titlebar(h, cfg["hide_titlebars"])
        self.moves.clear()
        self.looks.clear()
        if self.hotkey_tid:
            user32.PostThreadMessageW(self.hotkey_tid, 0x8001, 0, 0)
        print("Config reloaded.")

    def rule_for(self, info):
        out = {}
        for rule in self.cfg["rules"]:
            keys = [k for k in ("exe", "class", "title") if k in rule]
            if keys and all(
                    str(rule[k]).lower() in info[k] if k == "title"
                    else str(rule[k]).lower() == info[k] for k in keys):
                out.update(rule)
        return out

    # ---- bar ----
    def build_bar(self):
        tk, b = self.tk, self.cfg["bar"]
        if self.bar:
            self.bar.destroy()
            self.bar = None
        self.widgets = {}
        self.update_monitor()
        if not b["enabled"]:
            return
        t = self.theme()
        bar = tk.Toplevel(self.root)
        bar.overrideredirect(True)
        bar.attributes("-topmost", True)
        bar.attributes("-alpha", max(0.2, min(1.0, b["opacity"])))
        islands, key = b["islands"], "#010203"
        bar.configure(bg=key if islands else t["bar_bg"])
        if islands:                      # floating pills: the bar itself is see-through
            bar.attributes("-transparentcolor", key)
        m, height = int(b["margin"]), int(b["height"])
        width = self.area.right - self.area.left - 2 * m
        y = (self.area.bottom - height - m if b["position"] == "bottom"
             else self.area.top + m)
        bar.geometry(f"{width}x{height}+{self.area.left + m}+{y}")
        font = (b["font"], int(b["font_size"]), "bold" if b["bold"] else "normal")
        pad = int(b["padding"])
        colors = b["module_colors"]
        clicks = dict(b["clicks"])
        for name, spec in b["custom"].items():
            if isinstance(spec, dict) and spec.get("click"):
                clicks[name] = spec["click"]
        known = {"title", "layout", "clock", "cpu", "ram", "battery"} | set(b["custom"])
        for side in ("left", "center", "right"):
            frame = tk.Frame(bar, bg=t["bar_bg"])
            if side == "center":
                frame.place(relx=0.5, rely=0.5, anchor="center")
            else:
                frame.pack(side=side, fill="y", padx=8 if islands else 6,
                           pady=3 if islands else 0)
            for name in b[side]:
                if name == "workspaces":
                    labels = []
                    for i in range(self.cfg["workspaces"]):
                        lb = tk.Label(frame, text="", font=font)
                        lb.pack(side="left", padx=2, pady=3, fill="y")
                        lb.bind("<Button-1>", lambda e, n=i + 1:
                                self.events.put(f"workspace {n}"))
                        labels.append(lb)
                    self.widgets[name] = labels
                    continue
                col = colors.get(name, {}) if isinstance(colors.get(name), dict) else {}
                lb = tk.Label(frame, font=font, bg=col.get("bg", t["bar_bg"]),
                              fg=col.get("fg", t["bar_fg"]),
                              text="" if name in known else name)
                lb.pack(side="left", padx=pad)
                if clicks.get(name):
                    lb.bind("<Button-1>", lambda e, c=clicks[name]: self.events.put(c))
                if name in known:
                    self.widgets[name] = lb
        self.bar = bar
        if not self.bar_on:
            bar.withdraw()

    def ws_text(self, i, active, used):
        b = self.cfg["bar"]
        names, style = b["workspace_names"], b["workspace_style"]
        name = str(names[i]) if i < len(names) else str(i + 1)
        if style == "dot":
            return " \u25c9 " if active else (" \u25cf " if used else " \u25cb ")
        if style == "name":
            return f" {name} "
        if style == "both":
            return f" {i + 1} {name} " if i < len(names) else f" {i + 1} "
        return f" {i + 1} "

    def run_custom(self, name, spec):
        st = self.custom_state.setdefault(name, {"t": 0.0, "busy": False, "out": ""})
        if st["busy"] or time.time() - st["t"] < float(spec.get("interval", 10)):
            return
        st["busy"], st["t"] = True, time.time()

        def job():
            try:
                r = subprocess.run(spec["exec"], shell=True, capture_output=True,
                                   timeout=5, creationflags=0x08000000)
                lines = r.stdout.decode("utf-8", "replace").strip().splitlines()
                st["out"] = lines[0] if lines else ""
            except Exception:
                st["out"] = "?"
            finally:
                st["busy"] = False

        threading.Thread(target=job, daemon=True).start()

    def draw_bar(self):
        if not self.bar:
            return
        b, t = self.cfg["bar"], self.theme()
        for i, lb in enumerate(self.widgets.get("workspaces", [])):
            used = i < len(self.spaces) and bool(self.spaces[i])
            active = i == self.current
            bg, fg = ((t["accent"], t["accent_fg"]) if active
                      else (t["dim"] if used else t["bar_bg"], t["bar_fg"]))
            text = self.ws_text(i, active, used)
            if lb.cget("text") != text:
                lb.config(text=text)
            lb.config(bg=bg, fg=fg)
        if time.time() - self.stat_time > 2:
            self.stat_time = time.time()
            self.stat_text = {n: getattr(self.stats, n)()
                              for n in ("cpu", "ram", "battery") if n in self.widgets}
        active = user32.GetForegroundWindow()
        title = ""
        if active in self.spaces[self.current]:
            title = text_of(user32.GetWindowTextW, active)[:60]
        fmt = b["formats"]
        values = {"title": self.error[:90] or title,
                  "layout": fmt["layout"].format(self.layout),
                  "clock": time.strftime(b["clock_format"])}
        for n, raw in self.stat_text.items():
            values[n] = fmt[n].format(raw) if raw else ""
        for n, spec in b["custom"].items():
            if n in self.widgets and isinstance(spec, dict) and "exec" in spec:
                self.run_custom(n, spec)
                values[n] = spec.get("prefix", "") + self.custom_state[n]["out"]
        for name, text in values.items():
            if name in self.widgets and self.widgets[name].cget("text") != text:
                self.widgets[name].config(text=text)

    # ---- launcher ----
    def toggle_launcher(self):
        if self.launcher:
            self.close_launcher()
            return
        tk, t, c = self.tk, self.theme(), self.cfg["launcher"]
        entries = [(str(e.get("name", e.get("exec", "?"))), "cmd", e["exec"])
                   for e in c["entries"] if isinstance(e, dict) and "exec" in e]
        entries.append(("Hyprwin settings", "action", "settings"))
        entries += [(name, "app", target) for name, target in self.apps]
        for i, ws in enumerate(self.spaces if c["show_windows"] else []):
            for h in ws:
                title = text_of(user32.GetWindowTextW, h)[:50]
                entries.append((f"{title}  (open, workspace {i + 1})", "window", h))
        win = self.launcher = tk.Toplevel(self.root)
        win.overrideredirect(True)
        win.attributes("-topmost", True)
        win.configure(bg=t["accent"])
        inner = tk.Frame(win, bg=t["bg"])
        inner.pack(padx=2, pady=2, fill="both", expand=True)
        font = (c["font"] or self.cfg["bar"]["font"], int(c["font_size"]))
        query = tk.StringVar(master=win)
        entry = tk.Entry(inner, textvariable=query, font=font, relief="flat",
                         bg=t["dim"], fg=t["fg"], insertbackground=t["fg"])
        entry.pack(fill="x", padx=10, pady=10, ipady=6)
        box = tk.Listbox(inner, font=font, height=int(c["rows"]), relief="flat",
                         bg=t["bg"], fg=t["fg"], selectbackground=t["accent"],
                         selectforeground=t["bg"], highlightthickness=0,
                         activestyle="none", exportselection=False)
        box.pack(fill="both", expand=True, padx=10, pady=(0, 10))
        shown = []

        def refresh(*_):
            q = query.get()
            if q.startswith(">"):
                shown[:] = ([(f"Run: {q[1:].strip()}", "cmd", q[1:].strip())]
                            if q[1:].strip() else [])
            elif q.startswith("=") and c["calc"]:
                shown[:] = [(f"= {calc(q[1:])}   (Enter to copy)", "copy", calc(q[1:]))]
            else:
                shown[:] = search(entries, q)
            box.delete(0, "end")
            for name, _kind, _target in shown:
                box.insert("end", "  " + name)
            if not entries:
                box.insert("end", "  Loading apps, reopen in a moment...")
            if shown:
                box.selection_set(0)

        def step(delta):
            if shown:
                cur = box.curselection()
                i = ((cur[0] if cur else 0) + delta) % len(shown)
                box.selection_clear(0, "end")
                box.selection_set(i)
                box.see(i)
            return "break"

        def go(*_):
            cur = box.curselection()
            if not shown or not cur:
                return
            _name, kind, target = shown[cur[0]]
            self.close_launcher()
            if kind == "window":
                for i, ws in enumerate(self.spaces):
                    if target in ws:
                        self.switch(i)
                        user32.SetForegroundWindow(target)
            elif kind == "action":
                self.events.put(target)
            elif kind == "copy":
                self.root.clipboard_clear()
                self.root.clipboard_append(target)
                self.root.update()
            elif kind == "cmd":
                try:
                    subprocess.Popen(target, shell=True, creationflags=0x10)
                except OSError as e:
                    print("Could not run", target, e)
            else:
                self.start(target)

        query.trace_add("write", refresh)
        entry.bind("<Down>", lambda e: step(1))
        entry.bind("<Up>", lambda e: step(-1))
        entry.bind("<Return>", go)
        box.bind("<ButtonRelease-1>", go)
        win.bind("<Escape>", lambda e: self.close_launcher())
        refresh()
        win.update_idletasks()
        w, h = int(c["width"]), win.winfo_reqheight()
        x = (self.screen.left + self.screen.right - w) // 2
        room = self.screen.bottom - self.screen.top - h
        y = self.screen.top + {"top": 40, "center": room // 2}.get(c["position"], room // 3)
        win.geometry(f"{w}x{h}+{x}+{y}")
        win.update()
        user32.SetForegroundWindow(user32.GetAncestor(win.winfo_id(), 2))
        entry.focus_force()

        def lost_focus():
            if self.launcher is win and not win.focus_displayof():
                self.close_launcher()

        win.bind("<FocusOut>", lambda e: win.after(150, lambda:
                 win.winfo_exists() and lost_focus()))

    def open_settings(self):
        try:
            if self.settings_win and self.settings_win.winfo_exists():
                self.settings_win.lift()
                user32.SetForegroundWindow(
                    user32.GetAncestor(self.settings_win.winfo_id(), 2))
                return
            self.settings_win = SettingsGUI(self).win
        except Exception as e:
            import traceback
            traceback.print_exc()
            self.error = f"settings window failed: {e}"

    def close_launcher(self):
        if self.launcher:
            self.launcher.destroy()
            self.launcher = None

    def start(self, target):
        try:
            if target.startswith("shell:"):
                subprocess.Popen(["explorer.exe", target])
            else:
                os.startfile(target)
        except OSError as e:
            print("Could not start", target, e)

    # ---- discovery ----
    def covers_screen(self, h):
        s = self.screen
        l, t, r, b = rect_of(h)
        return (not user32.IsZoomed(h) and l <= s.left and t <= s.top
                and r >= s.right and b >= s.bottom)

    def usable(self, h):
        if h in self.ignored or not user32.IsWindowVisible(h) or user32.IsIconic(h):
            return False
        if pid_of(h) == os.getpid() or user32.GetWindow(h, 4):   # ours / owned
            return False
        if not user32.GetWindowLongW(h, GWL_STYLE) & WS_THICKFRAME:
            # keep known windows that went fullscreen (F11, videos)
            if not (h in self.saved and self.covers_screen(h)):
                return False
        if user32.GetWindowLongW(h, GWL_EXSTYLE) & WS_EX_TOOLWINDOW:
            return False
        cloaked = W.DWORD()
        dwmapi.DwmGetWindowAttribute(h, 14, ctypes.byref(cloaked), 4)
        if cloaked.value:
            return False
        if text_of(user32.GetClassNameW, h) in IGNORE_CLASSES:
            return False
        return bool(text_of(user32.GetWindowTextW, h))

    def adopt(self, h):
        """First sight of a window: save its state BEFORE touching it."""
        self.saved[h] = snapshot(h)
        self.tell_guard(self.saved[h])
        info = {"exe": exe_of(h), "class": text_of(user32.GetClassNameW, h).lower(),
                "title": text_of(user32.GetWindowTextW, h).lower(),
                "min": min_size_of(h)}
        info["rule"] = self.rule_for(info)
        self.info[h] = info
        if not info["rule"].get("ignore"):
            self.set_titlebar(h, self.cfg["hide_titlebars"])

    def forget_closed(self):
        for h in [h for h in self.saved
                  if not user32.IsWindow(h) or pid_of(h) != self.saved[h]["pid"]]:
            for d in (self.saved, self.info, self.moves, self.looks, self.seen, self.anims,
                      self.anim_done, self.fades, self.home, self.border_now,
                      self.border_anims):
                d.pop(h, None)
            self.floating.discard(h)
            self.ignored.discard(h)
            for ws in self.spaces:
                if h in ws:
                    ws.remove(h)

    def scan(self):
        found = []

        def cb(h, _):
            if self.usable(h) and user32.MonitorFromWindow(h, 2) == self.monitor:
                found.append(h)
            return True

        user32.EnumWindows(EnumProc(cb), 0)
        self.forget_closed()
        now = time.time()
        settled = now - self.last_switch > max(0.6, self.anim_ms() / 1000 + 0.3)
        if settled:
            for i, ws in enumerate(self.spaces):
                if i == self.current:    # minimised / closed to tray
                    ws[:] = [h for h in ws if h in found]
                else:                    # re-shown by the app itself
                    ws[:] = [h for h in ws if h not in found]
        known = {h for ws in self.spaces for h in ws}
        for h in [h for h in self.seen if h not in found]:
            del self.seen[h]
        for h in found:
            if h in known or not settled:
                continue
            # wait a moment so splash screens and popups can disappear
            if now - self.seen.setdefault(h, now) < 0.3:
                continue
            new = h not in self.saved
            if new:
                self.adopt(h)
            rule = self.info[h]["rule"]
            if rule.get("ignore"):
                continue
            target = self.current
            if new:
                if rule.get("float"):
                    self.floating.add(h)
                if "workspace" in rule:
                    target = max(0, min(len(self.spaces), int(rule["workspace"])) - 1)
            if self.cfg["new_window"] == "first":
                self.spaces[target].insert(0, h)
            else:
                self.spaces[target].append(h)
            if new and ("size" in rule or "position" in rule or rule.get("center")):
                self.floating.add(h)
                self.place_floating(h, rule)
            if new and target == self.current and time.time() - self.t_start > 2:
                self.begin_fade(h)
            if target != self.current:
                self.set_hidden(h, True)

    def place_floating(self, h, rule):
        l, t, r, b = borders_of(h)
        x0, y0, x1, y1 = rect_of(h)
        w, ht = x1 - x0 - l - r, y1 - y0 - t - b
        if "size" in rule:
            w, ht = int(rule["size"][0]), int(rule["size"][1])
        if rule.get("center"):
            x = self.area.left + (self.area.right - self.area.left - w) // 2
            y = self.area.top + (self.area.bottom - self.area.top - ht) // 2
        elif "position" in rule:
            x, y = self.area.left + int(rule["position"][0]), self.area.top + int(rule["position"][1])
        else:
            x, y = x0 + l, y0 + t
        if user32.IsZoomed(h):
            user32.ShowWindowAsync(h, SW_RESTORE)
        user32.SetWindowPos(h, None, x - l, y - t, w + l + r, ht + t + b, SWP_FLAGS)

    def hide_taskbar(self):
        for cls in ("Shell_TrayWnd", "Shell_SecondaryTrayWnd"):
            h = user32.FindWindowExW(None, None, cls, None)
            while h:
                if user32.IsWindowVisible(h):
                    self.tell_guard({"taskbar": h})
                    self.hidden_bars.add(h)
                    user32.ShowWindowAsync(h, SW_HIDE)
                h = user32.FindWindowExW(None, h, cls, None)

    # ---- layout ----
    # ---- animation ----
    def anim_on(self):
        return bool(self.cfg["animations"]["enabled"])

    def anim_ms(self):
        return max(30, int(self.cfg["animations"]["duration"]))

    def start_anim(self, h, start, end, hide=False):
        self.anims[h] = {"from": tuple(start), "to": tuple(end), "t0": time.time(),
                         "dur": self.anim_ms() / 1000.0, "hide": hide}

    def slide_out(self, h, dx):
        cur = rect_of(h)
        running = self.anims.get(h)
        base = tuple(running["to"]) if running and not running["hide"] else cur
        self.home[h] = base
        self.tell_guard({"hide": h, "value": True})
        self.start_anim(h, cur, (base[0] + dx, base[1], base[2] + dx, base[3]), hide=True)

    def begin_fade(self, h):
        if (not self.anim_on() or self.cfg["animations"]["window_open"] != "fade"
                or self.saved[h]["layered"]):
            return
        ex = user32.GetWindowLongW(h, GWL_EXSTYLE)
        if not ex & WS_EX_LAYERED:
            user32.SetWindowLongW(h, GWL_EXSTYLE, ex | WS_EX_LAYERED)
        user32.SetLayeredWindowAttributes(h, 0, 0, 2)
        self.fades[h] = {"t0": time.time(), "dur": self.anim_ms() / 1000.0 * 1.2}

    def set_border(self, h, border):
        prev = self.border_now.get(h)
        if (prev is None or not self.anim_on() or not self.cfg["animations"]["border"]
                or prev == 0xFFFFFFFF or border == 0xFFFFFFFF):
            self.border_anims.pop(h, None)
            self.border_now[h] = border
            dwm_set(h, DWM_BORDER, border)
        elif prev != border and self.border_anims.get(h, {}).get("to") != border:
            self.border_anims[h] = {"from": prev, "to": border, "t0": time.time()}

    def tint(self, h, t):
        if not self.cfg["tint_titlebars"]:
            dwm_set(h, 35, 0xFFFFFFFF)
            dwm_set(h, 36, 0xFFFFFFFF)
            if self.saved[h].get("dark") is not None:
                dwm_set(h, 20, self.saved[h]["dark"])
            return
        bg = t["bg"]
        dark = sum(int(bg[i:i + 2], 16) for i in (1, 3, 5)) / 3 < 128
        dwm_set(h, 20, 1 if dark else 0)
        dwm_set(h, 35, colorref(bg))
        dwm_set(h, 36, colorref(t["fg"]))

    def set_titlebar(self, h, hide):
        saved, info = self.saved.get(h), self.info.get(h)
        if not saved or not info or not user32.IsWindow(h):
            return
        caption = 0x00C00000             # WS_BORDER | WS_DLGFRAME
        can = ((saved["style"] & caption) == caption and saved["style"] & WS_THICKFRAME
               and not info["rule"].get("titlebar")
               and info["class"] != "applicationframewindow")
        cur = user32.GetWindowLongW(h, GWL_STYLE)
        new = (cur & ~caption) if (hide and can) else (cur | (saved["style"] & caption))
        if new != cur:
            user32.SetWindowLongW(h, GWL_STYLE, new)
            user32.SetWindowPos(h, None, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0004 | 0x0010 | 0x0020)
            self.moves.pop(h, None)
            self.anim_done.pop(h, None)

    def animate(self):
        cfg = self.cfg["animations"]
        try:
            now, curve = time.time(), cfg["curve"]
            for h, a in list(self.anims.items()):
                if not user32.IsWindow(h) or h in self.ignored:
                    del self.anims[h]
                    continue
                k = (now - a["t0"]) / a["dur"]
                done = k >= 1
                e = 1.0 if done else ease(curve, k)
                r = [int(round(lerp(f, t, e))) for f, t in zip(a["from"], a["to"])]
                if not cfg["resize"]:
                    r[2], r[3] = r[0] + a["to"][2] - a["to"][0], r[1] + a["to"][3] - a["to"][1]
                if not user32.SetWindowPos(h, None, r[0], r[1], max(1, r[2] - r[0]),
                                           max(1, r[3] - r[1]), SWP_FLAGS):
                    self.ignored.add(h)
                    del self.anims[h]
                    continue
                if done:
                    del self.anims[h]
                    self.anim_done[h] = tuple(a["to"])
                    if a["hide"]:
                        user32.ShowWindowAsync(h, SW_HIDE)
            for h, f in list(self.fades.items()):
                k = (now - f["t0"]) / f["dur"]
                if not user32.IsWindow(h) or k >= 1:
                    del self.fades[h]
                    self.looks.pop(h, None)      # let decorate set the final opacity
                    continue
                user32.SetLayeredWindowAttributes(h, 0, max(0, min(255, int(255 * ease(curve, k)))), 2)
            for h, b in list(self.border_anims.items()):
                k = (now - b["t0"]) / 0.2
                if not user32.IsWindow(h):
                    del self.border_anims[h]
                    continue
                c = b["to"] if k >= 1 else lerp_color(b["from"], b["to"], ease("ease_out", k))
                dwm_set(h, DWM_BORDER, c)
                self.border_now[h] = c
                if k >= 1:
                    del self.border_anims[h]
        except Exception as e:
            print("Animation warning:", e)
        self.root.after(max(8, 1000 // max(1, int(cfg["fps"]))), self.animate)

    def move(self, h, rect):
        if user32.IsZoomed(h):
            user32.ShowWindowAsync(h, 4)           # restore, don't activate
            return
        x, y, w, ht = rect
        l, t, r, b = borders_of(h)
        want = (x - l, y - t, x + w + r, y + ht + b)
        have = rect_of(h)
        running = self.anims.get(h)
        if running and running["to"] == want and not running["hide"]:
            return                                 # already on its way
        if all(abs(a - c) <= 1 for a, c in zip(want, have)):
            self.moves.pop(h, None)
            self.anim_done.pop(h, None)
            return
        if (self.anim_on() and self.anim_done.get(h) != want
                and not self.moves.get(h, {}).get("tries")):
            self.start_anim(h, have, want)
            return
        now = time.time()
        state = self.moves.get(h)
        if not state or state["want"] != want:
            state = self.moves[h] = {"want": want, "tries": 0, "at": 0}
        if now - state["at"] < 0.4:
            return                                 # give the app time to react
        if state["tries"] >= 2:
            # it refuses to shrink: remember its real limit and re-plan
            info = self.info[h]
            mw, mh = info["min"]
            real_w, real_h = have[2] - have[0] - l - r, have[3] - have[1] - t - b
            if real_w > w + 2:
                mw = max(mw, real_w)
            if real_h > ht + 2:
                mh = max(mh, real_h)
            info["min"] = (mw, mh)
        if state["tries"] >= 4:
            return                                 # stop fighting the app
        state["tries"] += 1
        state["at"] = now
        if not user32.SetWindowPos(h, None, want[0], want[1], want[2] - want[0],
                                   want[3] - want[1], SWP_FLAGS):
            self.ignored.add(h)                    # e.g. admin windows

    def work_area(self, tiled=2):
        c, b = self.cfg, self.cfg["bar"]
        off = not self.gaps_on or (c["smart_gaps"] and tiled <= 1)
        gap = 0 if off else int(self.ws_cfg("gap_outer", c["gap_outer"]))
        sides = {k: (0 if off else int(v)) for k, v in c["gap_sides"].items()}
        x = self.area.left + gap + sides.get("left", 0)
        y = self.area.top + gap + sides.get("top", 0)
        w = self.area.right - self.area.left - 2 * gap - sides.get("left", 0) - sides.get("right", 0)
        h = self.area.bottom - self.area.top - 2 * gap - sides.get("top", 0) - sides.get("bottom", 0)
        if b["enabled"] and self.bar_on:
            taken = int(b["height"]) + int(b["margin"])
            h -= taken
            if b["position"] != "bottom":
                y += taken
        return (x, y, w, h)

    def tile(self):
        ws = self.spaces[self.current]
        wins = [h for h in ws if h not in self.floating]
        area = self.work_area(len(wins))
        self.targets = {}
        if self.fullscreen in wins:
            self.move(self.fullscreen, area)
            return
        mins = []
        for h in wins:
            mw, mh = self.info[h]["rule"].get("min_size", self.info[h]["min"])
            mins.append((int(mw), int(mh)))
        placed, overflow = plan(self.layout, area, mins,
                                self.inner_gap(), self.ratio)
        for i, rect in placed.items():
            self.targets[wins[i]] = rect
            self.move(wins[i], rect)
        for i in overflow:               # too big to tile: centre it instead
            x, y, w, h = area
            mw, mh = min(mins[i][0], w), min(mins[i][1], h)
            cw, ch = max(mw, w * 2 // 3), max(mh, h * 2 // 3)
            self.move(wins[i], (x + (w - cw) // 2, y + (h - ch) // 2, cw, ch))

    def hover_focus(self):
        if user32.GetAsyncKeyState(0x01) & 0x8000:
            return
        p = W.POINT()
        user32.GetCursorPos(ctypes.byref(p))
        for h in self.spaces[self.current]:
            l, t, r, b = rect_of(h)
            if l <= p.x < r and t <= p.y < b:
                if h != self.hover_last and h != user32.GetForegroundWindow():
                    user32.SetForegroundWindow(h)
                self.hover_last = h
                return
        self.hover_last = None

    def mouse_swap(self):
        """True while dragging. Dropping a tiled window on another swaps them."""
        down = bool(user32.GetAsyncKeyState(0x01) & 0x8000)
        released, self.mouse_was_down = self.mouse_was_down and not down, down
        if released:
            ws = self.spaces[self.current]
            h = user32.GetForegroundWindow()
            if h in self.targets and h in ws:
                p = W.POINT()
                user32.GetCursorPos(ctypes.byref(p))
                for other, (x, y, w, ht) in self.targets.items():
                    if (other != h and other in ws and x <= p.x < x + w
                            and y <= p.y < y + ht):
                        i, j = ws.index(h), ws.index(other)
                        ws[i], ws[j] = ws[j], ws[i]
                        break
            self.moves.clear()
        return down

    def decorate(self):
        c, t = self.cfg, self.theme()
        active = user32.GetForegroundWindow()
        corners = {"round": 2, "small": 3, "square": 1}
        for h in self.spaces[self.current]:
            on = h == active
            if on:
                self.focused[self.current] = h
            if h in self.fades:
                continue
            rule = self.info[h]["rule"]
            corner = corners.get(rule.get("corners", c["corners"]), 2)
            alpha = (rule.get("opacity", c["active_opacity"]) if on else
                     rule.get("inactive_opacity", rule.get("opacity", c["inactive_opacity"])))
            alpha = max(50, min(255, int(alpha)))
            border = (colorref(rule.get("border", t["accent"]) if on else t["dim"])
                      if c["borders"] else 0xFFFFFFFF)
            look = (alpha, border, corner)
            if self.looks.get(h) == look:
                continue                       # only repaint on change
            self.looks[h] = look
            self.set_border(h, border)
            dwm_set(h, DWM_CORNER, corner)
            self.tint(h, t)
            if self.saved[h]["layered"]:       # app manages its own alpha
                continue
            ex = user32.GetWindowLongW(h, GWL_EXSTYLE)
            if alpha < 255 and not ex & WS_EX_LAYERED:
                user32.SetWindowLongW(h, GWL_EXSTYLE, ex | WS_EX_LAYERED)
            if alpha < 255 or ex & WS_EX_LAYERED:
                user32.SetLayeredWindowAttributes(h, 0, alpha, 2)

    # ---- actions ----
    def switch(self, n):
        if n == self.current or not 0 <= n < len(self.spaces):
            return
        slide = self.anim_on() and self.cfg["animations"]["workspace"] == "slide"
        sc = self.screen
        shift = (sc.right - sc.left) + 60
        direction = 1 if n > self.current else -1
        for h in self.spaces[self.current]:
            if slide and user32.IsWindowVisible(h) and not user32.IsIconic(h):
                self.slide_out(h, -direction * shift)
            else:
                self.set_hidden(h, True)
        self.current, self.fullscreen = n, None
        self.anim_done.clear()
        for h in self.spaces[n]:
            home = self.home.get(h) if slide else None
            if not home:
                self.set_hidden(h, False)
                continue
            running = self.anims.get(h)
            if running and running["hide"]:          # still leaving: turn it around
                start = rect_of(h)
            else:
                start = (home[0] + direction * shift, home[1],
                         home[2] + direction * shift, home[3])
                user32.SetWindowPos(h, None, start[0], start[1], start[2] - start[0],
                                    start[3] - start[1], SWP_FLAGS)
            self.set_hidden(h, False)
            self.start_anim(h, start, home)
        ws = self.spaces[n]
        if ws:
            last = self.focused.get(n)
            user32.SetForegroundWindow(last if last in ws else ws[0])
        self.moves.clear()
        self.targets = {}
        self.last_switch = time.time()

    def handle(self, command):
        action, _, arg = command.partition(" ")
        ws = self.spaces[self.current]
        active = user32.GetForegroundWindow()
        if action == "quit":
            self.running = False
        elif action == "workspace":
            self.switch(int(arg) - 1)
        elif action == "launcher":
            self.toggle_launcher()
        elif action == "terminal":
            try:
                os.startfile(self.cfg["terminal"])
            except OSError:
                subprocess.Popen(["cmd.exe"], creationflags=0x10)  # new console
        elif action == "exec":
            self.start(arg)
        elif action == "settings":
            self.open_settings()
        elif action == "reload":
            self.reload()
        elif action == "edit_config":
            subprocess.Popen(["notepad.exe", CONFIG_PATH])
        elif action == "layout":
            if arg in LAYOUTS:
                self.layout = arg
            else:
                i = LAYOUTS.index(self.layout) if self.layout in LAYOUTS else 0
                self.layout = LAYOUTS[(i + 1) % len(LAYOUTS)]
            self.moves.clear()
        elif action == "theme":
            names = list({**THEMES, **self.cfg["custom_themes"]})
            if arg in names:
                self.cfg["theme"] = arg
            else:
                i = names.index(self.cfg["theme"]) if self.cfg["theme"] in names else -1
                self.cfg["theme"] = names[(i + 1) % len(names)]
            self.build_bar()
            self.looks.clear()
        elif action in ("workspace_next", "workspace_prev"):
            step = 1 if action.endswith("next") else -1
            self.switch((self.current + step) % len(self.spaces))
        elif action == "toggle_bar":
            self.bar_on = not self.bar_on
            if self.bar:
                if self.bar_on and not self.paused:
                    self.bar.deiconify()
                else:
                    self.bar.withdraw()
            self.moves.clear()
        elif action == "toggle_gaps":
            self.gaps_on = not self.gaps_on
            self.moves.clear()
        elif action == "toggle_animations":
            self.cfg["animations"]["enabled"] = not self.cfg["animations"]["enabled"]
        elif action == "shell":
            subprocess.Popen(arg, shell=True, creationflags=0x08000000)
        elif action in ("grow", "shrink"):
            delta = 0.05 if action == "grow" else -0.05
            self.ratio = max(0.2, min(0.8, self.ratio + delta))
        elif action in ("focus_next", "focus_prev", "swap_next", "swap_prev") and ws:
            i = ws.index(active) if active in ws else 0
            j = (i + (1 if action.endswith("next") else -1)) % len(ws)
            if action.startswith("swap"):
                ws[i], ws[j] = ws[j], ws[i]
            else:
                user32.SetForegroundWindow(ws[j])
        elif active in ws:
            if action == "close":
                user32.PostMessageW(active, 0x0010, 0, 0)          # WM_CLOSE
            elif action == "float":
                self.floating ^= {active}
            elif action == "fullscreen":
                self.fullscreen = None if self.fullscreen == active else active
            elif action == "promote":
                ws.remove(active)
                ws.insert(0, active)
            elif action in ("send_next", "send_prev"):
                step = 1 if action.endswith("next") else -1
                self.handle(f"send {(self.current + step) % len(self.spaces) + 1}")
            elif action == "send":
                n = int(arg) - 1
                if n != self.current and 0 <= n < len(self.spaces):
                    ws.remove(active)
                    self.spaces[n].append(active)
                    self.set_hidden(active, True)
                    self.last_switch = time.time()

    def hotkey_thread(self):
        self.hotkey_tid = kernel32.GetCurrentThreadId()
        msg = W.MSG()
        user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 0)    # create queue
        table = {}

        def register():
            for i in table:
                user32.UnregisterHotKey(None, i)
            table.clear()
            for i, (combo, command) in enumerate(self.cfg["keys"].items(), 1):
                word, _, arg = command.partition(" ")
                if (word in ("workspace", "send") and arg.isdigit()
                        and int(arg) > self.cfg["workspaces"]):
                    continue
                try:
                    mod, vk = parse_key(combo)
                except (KeyError, ValueError):
                    print("Unknown key in config:", combo)
                    continue
                if user32.RegisterHotKey(None, i, mod | 0x4000, vk):
                    table[i] = command
                else:
                    print("Shortcut already taken by another app:", combo)

        register()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            if msg.message == 0x8001:                            # reload
                register()
            elif msg.message == 0x0312 and msg.wParam in table:  # WM_HOTKEY
                self.events.put(table[msg.wParam])

    def poll_events(self):
        while not self.events.empty():
            try:
                self.handle(self.events.get())
            except Exception as e:
                print("Action failed:", e)
        if not self.running:
            self.root.quit()
            return
        self.root.after(20, self.poll_events)

    def tick(self):
        try:
            if self.guard.poll() is not None:
                self.root.quit()
                return
            if self.config_mtime() != self.mtime:
                self.reload()
            self.update_monitor()
            if self.cfg["hide_taskbar"]:
                self.hide_taskbar()
            self.scan()
            active = user32.GetForegroundWindow()
            covered = active in self.spaces[self.current] and self.covers_screen(active)
            if covered != self.paused:           # fullscreen video or F11
                self.paused = covered
                if self.bar:
                    self.bar.withdraw() if covered or not self.bar_on else self.bar.deiconify()
            if not covered and not self.mouse_swap():
                self.tile()
            self.decorate()
            if self.cfg["focus_follows_mouse"] and not self.launcher and not covered:
                self.hover_focus()
            self.draw_bar()
        except OSError as e:                 # guard gone: stop changing things
            print("Stopping:", e)
            self.root.quit()
            return
        except Exception as e:
            print("Warning:", e)
        self.root.after(120, self.tick)

    def run(self):
        threading.Thread(target=self.hotkey_thread, daemon=True).start()
        for cmd in self.cfg["autostart"]:
            try:
                subprocess.Popen(str(cmd), shell=True, creationflags=0x08000000)
            except OSError as e:
                print("Autostart failed:", cmd, e)
        self.root.after(100, self.tick)
        self.root.after(100, self.poll_events)
        self.root.after(100, self.animate)
        try:
            self.root.mainloop()
        except KeyboardInterrupt:
            pass
        finally:
            self.guard.stdin.close()         # triggers the full restore
            self.guard.wait(timeout=10)
            print("Stopped. Windows restored.")


def main():
    if "--guard" in sys.argv:
        guard()
        return
    set_dpi_aware()
    kernel32.CreateMutexW(None, False, "hyprwin_single_instance")
    if ctypes.get_last_error() == 183:
        sys.exit("hyprwin is already running.")
    print("hyprwin running. Alt+Shift+Space: apps. Alt+Shift+E or Ctrl+C: stop.")
    print("Settings:", CONFIG_PATH)
    HyprWin().run()


if __name__ == "__main__":
    main()
