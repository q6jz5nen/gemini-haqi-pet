import ctypes
import logging
import math
import os
import random
import sys
import time
import traceback
from contextlib import ExitStack
from ctypes import wintypes
from logging.handlers import RotatingFileHandler

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
ASSETS_DIR = os.path.join(BASE_DIR, "assets")
LOG_PATH = os.path.join(BASE_DIR, "pet.log")
CHROMA = "#010203"
CHROMA_RGB = (1, 2, 3)
ALPHA_THRESHOLD = 140
MUTEX_NAME = "Local\\GeminiPeekPet_SingleInstance_v1"
WINDOW_TITLE = "Gemini娘哈气小桌宠"
ERROR_ALREADY_EXISTS = 183
SPI_GETWORKAREA = 0x0030
HWND_TOPMOST = -1
SW_SHOWNOACTIVATE = 4
SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOACTIVATE = 0x0010
SWP_SHOWWINDOW = 0x0040

logger = logging.getLogger(__name__)
logger.propagate = False
log_handler = RotatingFileHandler(
    LOG_PATH, maxBytes=128 * 1024, backupCount=1,
    encoding="utf-8", errors="backslashreplace", delay=True,
)
log_handler.setFormatter(logging.Formatter("[%(asctime)s] %(message)s", "%Y-%m-%d %H:%M:%S"))
logger.addHandler(log_handler)


def log_error(msg):
    if len(msg) > 8192:
        msg = "[前文已截断]\n" + msg[-8192:]
    logger.error("%s", msg)


def report_exception(exc_type, exc_val, exc_tb):
    log_error("".join(traceback.format_exception(exc_type, exc_val, exc_tb)))


# Install before importing the GUI so pythonw logs import failures as well.
if __name__ == "__main__":
    sys.excepthook = report_exception

import tkinter as tk
from tkinter import messagebox
from PIL import Image, ImageFilter, ImageTk

kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
user32 = ctypes.WinDLL("user32", use_last_error=True)

PURR_LINES = [
    "呼噜呼噜…",
    "唔～好舒服喵",
    "再摸一下嘛～",
    "呼噜…蹭蹭",
    "软乎乎的…",
]

EAR_TWITCH_LINES = [
    "（耳朵啪哒抖了抖）",
    "呼噜噜…耳尖痒痒的喵",
    "唔喵～摸到舒服的地方啦",
    "（呆毛跟着晃了晃）",
    "耳朵都软掉啦…呼噜",
]

SHY_LINES = [
    "呜…别戳啦！",
    "喵！？被发现啦！",
    "轻点嘛～脸红了",
    "尾巴藏好啦…",
    "唔…刚才不算！",
]

SHY_EAR_LINES = [
    "呜呜…耳朵都红透啦！",
    "别、别再戳了喵…（耳朵抖）",
    "害羞到耳尖发麻了啦！",
    "再戳本喵要生气咯…",
]

HISS_LINES = [
    "哈——！！",
    "再戳就挠你喵！",
    "炸毛警告——！",
    "不许再点本喵啦！",
]

HISS_BIG_LINES = [
    "还敢点？！凑过来咬你咯！！",
    "哈——！！已经贴很近了喵！",
    "最后警告——要扑上来啦！！",
]


def acquire_single_instance():
    create_mutex = kernel32.CreateMutexW
    create_mutex.argtypes = (wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR)
    create_mutex.restype = wintypes.HANDLE
    ctypes.set_last_error(0)
    handle = create_mutex(None, False, MUTEX_NAME)
    error = ctypes.get_last_error()
    if not handle:
        raise ctypes.WinError(error)
    if error == ERROR_ALREADY_EXISTS:
        release_mutex(handle)
        return None
    return handle


def release_mutex(handle):
    close_handle = kernel32.CloseHandle
    close_handle.argtypes = (wintypes.HANDLE,)
    close_handle.restype = wintypes.BOOL
    if not close_handle(handle):
        log_error(f"CloseHandle failed: {ctypes.WinError(ctypes.get_last_error())}")


def wake_existing_instance():
    find_window = user32.FindWindowW
    find_window.argtypes = (wintypes.LPCWSTR, wintypes.LPCWSTR)
    find_window.restype = wintypes.HWND
    hwnd = find_window(None, WINDOW_TITLE)
    if not hwnd:
        return False

    show_window = user32.ShowWindow
    show_window.argtypes = (wintypes.HWND, ctypes.c_int)
    show_window.restype = wintypes.BOOL
    show_window(hwnd, SW_SHOWNOACTIVATE)

    set_pos = user32.SetWindowPos
    set_pos.argtypes = (
        wintypes.HWND, wintypes.HWND,
        ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
        wintypes.UINT,
    )
    set_pos.restype = wintypes.BOOL

    rect = wintypes.RECT()
    work = wintypes.RECT()
    flags = SWP_NOSIZE | SWP_NOACTIVATE | SWP_SHOWWINDOW
    x = y = 0
    if (
        user32.GetWindowRect(hwnd, ctypes.byref(rect))
        and user32.SystemParametersInfoW(SPI_GETWORKAREA, 0, ctypes.byref(work), 0)
    ):
        w, h = rect.right - rect.left, rect.bottom - rect.top
        if rect.right <= work.left + 20 or rect.left >= work.right - 20 or rect.bottom <= work.top + 20 or rect.top >= work.bottom - 20:
            x = max(work.left, work.right - w - 40)
            y = max(work.top, work.bottom - h + 14)
        else:
            flags |= SWP_NOMOVE
    else:
        flags |= SWP_NOMOVE

    return bool(set_pos(hwnd, HWND_TOPMOST, x, y, 0, 0, flags))


def load_sprite(filename, expected_size=None):
    path = os.path.join(ASSETS_DIR, filename)
    try:
        with Image.open(path, formats=("PNG",)) as src:
            if not all(2 <= side <= 1024 for side in src.size):
                raise ValueError(f"贴纸宽高须为 2–1024 像素：{path}（{src.size}）")
            if expected_size is not None and src.size != expected_size:
                raise ValueError(f"贴纸尺寸不一致：{path}（{src.size}，应为 {expected_size}）")
            image = src.convert("RGBA")
    except FileNotFoundError as exc:
        raise FileNotFoundError(f"缺少贴纸素材：{path}") from exc
    except (OSError, SyntaxError, Image.DecompressionBombError) as exc:
        raise ValueError(f"无法解码贴纸素材：{path}（{exc}）") from exc
    low, high = image.getchannel("A").getextrema()
    if low >= ALPHA_THRESHOLD or high < ALPHA_THRESHOLD:
        raise ValueError(f"贴纸须同时包含可见内容和透明背景：{path}")
    return image


def smoothstep(t):
    t = max(0.0, min(1.0, t))
    return t * t * (3.0 - 2.0 * t)


def warp_ear_ahoge(src, left_deg=0.0, right_deg=0.0, ahoge_deg=0.0, left_drop=0.0, right_drop=0.0):
    w, h = src.size
    step = 8
    y_cut = 168

    def src_coord(x, y):
        if y >= y_cut:
            return (x, y)
        sx, sy = float(x), float(y)

        if (left_deg != 0.0 or left_drop != 0.0) and x < 110 and y < 162:
            d_ear = math.hypot((x - 56) / 42.0, (y - 122) / 36.0)
            w_rad = 1.0 - smoothstep((d_ear - 0.35) / 0.85)
            w_y = smoothstep((154.0 - y) / 22.0)
            w_x = smoothstep((102.0 - x) / 22.0)
            wt = w_rad * w_y * w_x
            if wt > 0.0:
                rad = math.radians(left_deg * wt)
                px, py = 82.0, 146.0
                dx, dy = sx - px, sy - py
                c, s = math.cos(rad), math.sin(rad)
                sx = px + dx * c - dy * s
                sy = py + dx * s + dy * c - left_drop * wt

        if (right_deg != 0.0 or right_drop != 0.0) and x > 142 and y < 158:
            d_ear = math.hypot((x - 190) / 42.0, (y - 120) / 34.0)
            w_rad = 1.0 - smoothstep((d_ear - 0.35) / 0.85)
            w_y = smoothstep((150.0 - y) / 22.0)
            w_x = smoothstep((x - 150.0) / 22.0)
            wt = w_rad * w_y * w_x
            if wt > 0.0:
                rad = math.radians(-right_deg * wt)
                px, py = 170.0, 144.0
                dx, dy = sx - px, sy - py
                c, s = math.cos(rad), math.sin(rad)
                sx = px + dx * c - dy * s
                sy = py + dx * s + dy * c - right_drop * wt

        if ahoge_deg != 0.0 and 92 < x < 156 and 86 < y < 138:
            d_ah = math.hypot((x - 122) / 34.0, (y - 110) / 24.0)
            w_rad = 1.0 - smoothstep((d_ah - 0.3) / 0.85)
            w_y = smoothstep((134.0 - y) / 14.0)
            wt = w_rad * w_y
            if wt > 0.0:
                rad = math.radians(-ahoge_deg * wt)
                px, py = 114.0, 134.0
                dx, dy = sx - px, sy - py
                c, s = math.cos(rad), math.sin(rad)
                sx = px + dx * c - dy * s
                sy = py + dx * s + dy * c

        return (sx, sy)

    xs = list(range(0, w, step))
    if xs[-1] != w:
        xs.append(w)
    ys = list(range(0, y_cut, step))
    if ys[-1] != y_cut:
        ys.append(y_cut)

    pts = {(x, y): src_coord(x, y) for y in ys for x in xs}
    mesh = []
    for j in range(len(ys) - 1):
        y0, y1 = ys[j], ys[j + 1]
        for i in range(len(xs) - 1):
            x0, x1 = xs[i], xs[i + 1]
            nw, sw, se, ne = pts[(x0, y0)], pts[(x0, y1)], pts[(x1, y1)], pts[(x1, y0)]
            mesh.append(((x0, y0, x1, y1), (nw[0], nw[1], sw[0], sw[1], se[0], se[1], ne[0], ne[1])))
    mesh.append(((0, y_cut, w, h), (0, y_cut, 0, h, w, h, w, y_cut)))

    warped = src.transform((w, h), Image.Transform.MESH, mesh, resample=Image.Resampling.BICUBIC)
    warped.paste(src.crop((0, y_cut, w, h)), (0, y_cut))
    return warped


def composite_on_chroma(image):
    alpha = image.getchannel("A")
    mask = alpha.point(lambda a: 255 if a >= ALPHA_THRESHOLD else 0)
    rgb = image.convert("RGB")
    ext = rgb.getextrema()
    if ext[0][0] <= 1 and ext[1][0] <= 2 and ext[2][0] <= 3:
        px = rgb.load()
        for y in range(rgb.height):
            for x in range(rgb.width):
                if px[x, y] == CHROMA_RGB:
                    px[x, y] = (1, 2, 4)
    keyed = Image.new("RGB", image.size, CHROMA_RGB)
    keyed.paste(rgb, (0, 0), mask)
    return keyed


def get_work_area(root):
    width, height = root.winfo_screenwidth(), root.winfo_screenheight()
    try:
        get_area = user32.SystemParametersInfoW
        get_area.argtypes = (wintypes.UINT, wintypes.UINT, ctypes.POINTER(wintypes.RECT), wintypes.UINT)
        get_area.restype = wintypes.BOOL
        rect = wintypes.RECT()
        ctypes.set_last_error(0)
        if not get_area(SPI_GETWORKAREA, 0, ctypes.byref(rect), 0):
            raise ctypes.WinError(ctypes.get_last_error())
        area = (rect.left, rect.top, rect.right, rect.bottom)
        # Do not use physical coordinates that fall outside Tk's DPI-scaled screen.
        if 0 <= rect.left < rect.right <= width and 0 <= rect.top < rect.bottom <= height:
            return area
        log_error(f"Work area {area} does not fit Tk screen {width}x{height}")
    except (AttributeError, OSError) as exc:
        log_error(f"SystemParametersInfoW failed: {exc!r}")
    return 0, 0, width, max(1, height - 48)


def format_pos(x, y):
    # The leading '+' selects absolute offsets even for negative coordinates.
    return f"+{int(x)}+{int(y)}"


class GeminiPeekPet:
    def __init__(self, root):
        self.root = root
        self.closing = False
        self.root.title(WINDOW_TITLE)
        self.root.overrideredirect(True)
        self.topmost = True
        self.root.wm_attributes("-topmost", True)
        self.root.config(bg=CHROMA)
        try:
            self.root.wm_attributes("-transparentcolor", CHROMA)
        except tk.TclError as exc:
            log_error(f"Tk 色键透明不可用，改用普通背景：{exc}")
        self.root.protocol("WM_DELETE_WINDOW", self.quit)

        idle = load_sprite("idle_full.png")
        self.pet_w, self.pet_h = idle.size
        purr = load_sprite("purr_full.png", idle.size)
        shy = load_sprite("shy_full.png", idle.size)
        hiss = load_sprite("hiss.png", idle.size)
        self.hiss_big_img = load_sprite("hiss_big.png")
        self.jumpscare_img = load_sprite("hiss_jumpscare.png")
        self.jumpscare_lunge_img = load_sprite("hiss_jumpscare_lunge.png")
        self.jumpscare_claw_img = load_sprite("hiss_jumpscare_claw.png")
        self.jumpscare_tail_img = load_sprite("hiss_jumpscare_tail.png")
        self.jumpscare_puffed_tail_img = load_sprite("hiss_jumpscare_puffed_tail.png")

        self.bubble_pad_top = 46
        self.bounce_pad = 28
        self.win_w = self.pet_w + 56
        self.win_h = self.pet_h + self.bubble_pad_top + self.bounce_pad

        def photo(image, sx=1, sy=1):
            if sx != 1 or sy != 1:
                # Resize with alpha intact; filtering RGB color-key pixels makes the halo opaque.
                size = (int(self.pet_w * sx), int(self.pet_h * sy))
                image = image.resize(size, Image.Resampling.LANCZOS)
            return ImageTk.PhotoImage(composite_on_chroma(image), master=self.root)

        self.tk_idle = photo(idle)
        self.tk_purr = photo(purr)
        self.tk_purr_squash = photo(purr, 1.03, 0.96)
        purr_ear_img = warp_ear_ahoge(
            purr, left_deg=14, right_deg=14, left_drop=3.5, right_drop=3.5, ahoge_deg=-8
        )
        purr_ahoge_img = warp_ear_ahoge(purr, ahoge_deg=10)
        self.tk_purr_ear_both = photo(purr_ear_img)
        self.tk_purr_ahoge_sway = photo(purr_ahoge_img)
        self.tk_shy = photo(shy)
        self.tk_shy_squash = photo(shy, 1.04, 0.95)
        self.tk_shy_pop = photo(shy, 0.98, 1.02)
        self.tk_shy_ear_both = photo(
            warp_ear_ahoge(shy, left_deg=14, right_deg=14, left_drop=3.5, right_drop=3.5, ahoge_deg=-8)
        )
        self.tk_shy_ahoge_sway = photo(
            warp_ear_ahoge(shy, ahoge_deg=10)
        )
        self.tk_hiss = photo(hiss)
        self.tk_hiss_jump = photo(hiss, 0.97, 1.04)
        self.tk_hiss_land = photo(hiss, 1.04, 0.95)
        self.tk_hiss_big = ImageTk.PhotoImage(composite_on_chroma(self.hiss_big_img), master=self.root)

        # Pre-bake combined RGBA (tail behind head) frames so Tk chroma-key never punches out the tail.
        purr_tail_side = max(2, int(round(self.pet_w * 0.45)))
        purr_tail_scaled = self.jumpscare_tail_img.convert("RGBA").resize(
            (purr_tail_side, purr_tail_side), Image.Resampling.LANCZOS
        )
        alpha_border = purr_tail_scaled.getchannel("A").filter(ImageFilter.MaxFilter(7))
        white_halo = Image.new("RGBA", purr_tail_scaled.size, (255, 255, 255, 255))
        white_halo.putalpha(alpha_border)
        purr_tail_bordered = Image.alpha_composite(white_halo, purr_tail_scaled)

        pt_piv_x = int(round(purr_tail_side * 0.28))
        pt_piv_y = int(round(purr_tail_side * 0.88))
        pt_pad = int(round(purr_tail_side * 1.9))
        pt_centered = Image.new("RGBA", (pt_pad, pt_pad), (0, 0, 0, 0))
        pt_centered.paste(purr_tail_bordered, (pt_pad // 2 - pt_piv_x, pt_pad // 2 - pt_piv_y))
        rotated_purr_tails = [
            pt_centered.rotate(deg, resample=Image.Resampling.BICUBIC)
            for deg in (-24, -16, -8, 0, 8, 16, 24)
        ]

        def bake_purr_wag_set(head_rgba):
            comp_w = self.win_w
            comp_h = self.pet_h
            hx = (comp_w - self.pet_w) // 2
            tx = comp_w // 2 + int(round(self.pet_w * 0.16)) - pt_pad // 2
            ty = comp_h - int(round(self.pet_h * 0.27)) - pt_pad // 2
            out = []
            for rot_tail in rotated_purr_tails:
                combined = Image.new("RGBA", (comp_w, comp_h), (0, 0, 0, 0))
                combined.alpha_composite(rot_tail, (tx, ty))
                combined.alpha_composite(head_rgba, (hx, 0))
                out.append(ImageTk.PhotoImage(composite_on_chroma(combined), master=self.root))
            return out

        self.purr_wag_sets = {
            "base": bake_purr_wag_set(purr),
            "ear": bake_purr_wag_set(purr_ear_img),
            "ahoge": bake_purr_wag_set(purr_ahoge_img),
        }
        self.purr_tail_active = False
        self.purr_tail_idx = 0
        self.purr_pose = "base"
        self.purr_dy = 0

        self.tk_jumpscare = None
        self.jumpscare_frames = None
        self.jumpscare_size = 0
        self.overlay = None

        self.canvas = tk.Canvas(
            self.root,
            width=self.win_w,
            height=self.win_h,
            bg=CHROMA,
            highlightthickness=0,
            bd=0,
        )
        self.canvas.pack()

        self.base_x = self.win_w // 2
        self.base_y = self.win_h - 6

        self.sprite_id = self.canvas.create_image(
            self.base_x, self.base_y, image=self.tk_idle, anchor="s"
        )

        self.bubble_bg_id = None
        self.bubble_text_id = None

        self.state = "idle"
        self.combo_count = 0
        self.last_click_time = 0.0
        self.after_jobs = set()
        self.menu_open = False

        self.drag_start_x = 0
        self.drag_start_y = 0
        self.win_start_x = 0
        self.win_start_y = 0
        self.moved = False

        self.menu = tk.Menu(self.root, tearoff=0)
        self.menu.add_command(label="呼噜一下 (第1下)", command=self.show_purr)
        self.menu.add_command(label="呼噜双耳耸动 (第2下)", command=self.show_purr_ear_twitch)
        self.menu.add_command(label="害羞挡脸 (第3下)", command=self.show_shy)
        self.menu.add_command(label="害羞双耳耸动 (第4下)", command=self.show_shy_ear_twitch)
        self.menu.add_command(label="炸毛哈气 (第5下)", command=self.show_hiss)
        self.menu.add_command(label="4倍探头大哈气 (第6下)", command=self.show_hiss_big)
        self.menu.add_command(label="终极鬼突脸 (第7下)", command=self.show_jumpscare)
        self.menu.add_command(label="恢复暗中观察", command=self.relax_to_idle)
        self.menu.add_separator()
        self.menu.add_command(label="回到任务栏边缘", command=self.snap_to_taskbar)
        self.menu.add_command(label="切换置顶", command=self.toggle_topmost)
        self.menu.add_separator()
        self.menu.add_command(label="退出桌宠", command=self.quit)

        self.canvas.bind("<ButtonPress-1>", self.on_press)
        self.canvas.bind("<B1-Motion>", self.on_drag)
        self.canvas.bind("<ButtonRelease-1>", self.on_release)
        self.canvas.bind("<ButtonRelease-3>", self.on_right_click)
        self.root.bind("<Escape>", lambda _e: self.quit())

        self.snap_to_taskbar()

    def close_overlay(self):
        if self.overlay is not None:
            try:
                self.overlay.destroy()
            except tk.TclError:
                pass
            self.overlay = None
        if not self.closing:
            try:
                if self.root.state() == "withdrawn":
                    self.root.deiconify()
                self.apply_topmost()
            except tk.TclError:
                pass

    def quit(self):
        if self.closing:
            return
        self.closing = True
        self.cancel_pending_jobs()
        self.close_overlay()
        self.root.quit()

    def snap_to_taskbar(self):
        left, top, right, bottom = get_work_area(self.root)
        x = max(left, right - self.win_w - 40)
        y = max(top, bottom - self.win_h + 14)
        self.root.geometry(f"{self.win_w}x{self.win_h}{format_pos(x, y)}")

    def apply_topmost(self):
        self.root.wm_attributes("-topmost", self.topmost)
        if self.topmost:
            self.root.lift()

    def toggle_topmost(self):
        self.topmost = not self.topmost
        self.apply_topmost()

    def cancel_pending_jobs(self):
        jobs, self.after_jobs = self.after_jobs, set()
        for job in jobs:
            try:
                self.root.after_cancel(job)
            except tk.TclError as exc:
                log_error(f"after_cancel({job}) failed: {exc}")

    def safe_after(self, delay_ms, fn):
        if self.closing:
            return

        def wrapped():
            if job in self.after_jobs:
                self.after_jobs.remove(job)
                if not self.closing:
                    fn()

        job = self.root.after(delay_ms, wrapped)
        self.after_jobs.add(job)

    def hide_bubble(self):
        if self.bubble_bg_id is not None:
            self.canvas.delete(self.bubble_bg_id)
            self.bubble_bg_id = None
        if self.bubble_text_id is not None:
            self.canvas.delete(self.bubble_text_id)
            self.bubble_text_id = None

    def show_bubble(self, text, ty=26, bg_color="#fff6fb", border_color="#8b65c9"):
        self.hide_bubble()
        tx = self.base_x
        self.bubble_text_id = self.canvas.create_text(
            tx,
            ty,
            text=text,
            fill="#3a285c",
            font=("Microsoft YaHei UI", 10, "bold"),
        )
        bbox = self.canvas.bbox(self.bubble_text_id)
        if bbox:
            pad_x, pad_y = 11, 5
            x0, y0, x1, y1 = bbox[0] - pad_x, bbox[1] - pad_y, bbox[2] + pad_x, bbox[3] + pad_y
            r = (y1 - y0) // 2
            pts = [
                x0 + r, y0,
                x1 - r, y0,
                x1, y0,
                x1, y0 + r,
                x1, y1 - r,
                x1, y1,
                x1 - r, y1,
                x0 + r, y1,
                x0, y1,
                x0, y1 - r,
                x0, y0 + r,
                x0, y0,
            ]
            self.bubble_bg_id = self.canvas.create_polygon(
                pts,
                smooth=True,
                fill=bg_color,
                outline=border_color,
                width=2,
            )
            self.canvas.tag_raise(self.bubble_text_id, self.bubble_bg_id)

    def stop_purr_tail_wag(self):
        self.purr_tail_active = False

    def start_purr_tail_wag(self, pose="base", dy=0):
        self.purr_tail_active = True
        self.purr_tail_idx = 0
        self.purr_pose = pose
        self.purr_dy = dy
        wag_seq = (3, 4, 5, 6, 5, 4, 3, 2, 1, 0, 1, 2)

        def tick():
            if not self.purr_tail_active or self.closing:
                return
            idx = wag_seq[self.purr_tail_idx % len(wag_seq)]
            self.purr_tail_idx += 1
            frame = self.purr_wag_sets[self.purr_pose][idx]
            self.canvas.itemconfig(self.sprite_id, image=frame)
            self.canvas.coords(self.sprite_id, self.base_x, self.base_y + self.purr_dy)
            self.safe_after(38, tick)

        tick()

    def show_purr(self):
        self.close_overlay()
        self.state = "purr"
        self.cancel_pending_jobs()

        self.start_purr_tail_wag(pose="base", dy=2)

        def settle():
            self.purr_dy = 0

        self.safe_after(95, settle)
        self.show_bubble(random.choice(PURR_LINES), ty=112, bg_color="#fff9f0", border_color="#e092b8")
        self.safe_after(3000, self.relax_to_idle)

    def show_purr_ear_twitch(self):
        self.close_overlay()
        self.state = "purr_ear_twitch"
        self.cancel_pending_jobs()

        def set_pose(pose, dy=0):
            self.purr_pose = pose
            self.purr_dy = dy

        self.start_purr_tail_wag(pose="ear", dy=2)
        self.show_bubble(
            random.choice(EAR_TWITCH_LINES),
            ty=112,
            bg_color="#fff7f2",
            border_color="#e089b4",
        )

        steps = (
            (140, "ahoge", -1),
            (260, "ear", 1),
            (400, "ahoge", 0),
            (540, "base", 0),
        )
        for delay, pose, dy in steps:
            self.safe_after(delay, lambda p=pose, y=dy: set_pose(p, y))
        self.safe_after(1900, self.relax_to_idle)

    def show_shy(self):
        self.close_overlay()
        self.stop_purr_tail_wag()
        self.state = "shy"
        self.cancel_pending_jobs()

        self.canvas.itemconfig(self.sprite_id, image=self.tk_shy_squash)
        self.canvas.coords(self.sprite_id, self.base_x, self.base_y + 2)

        def step1():
            self.canvas.itemconfig(self.sprite_id, image=self.tk_shy_pop)
            self.canvas.coords(self.sprite_id, self.base_x, self.base_y - 4)

        def step2():
            self.canvas.itemconfig(self.sprite_id, image=self.tk_shy)
            self.canvas.coords(self.sprite_id, self.base_x, self.base_y)

        for delay, fn in ((70, step1), (165, step2)):
            self.safe_after(delay, fn)

        self.show_bubble(random.choice(SHY_LINES), ty=106, bg_color="#fff2f7", border_color="#8b65c9")
        self.safe_after(2400, self.relax_to_idle)

    def show_shy_ear_twitch(self):
        self.close_overlay()
        self.stop_purr_tail_wag()
        self.state = "shy_ear_twitch"
        self.cancel_pending_jobs()

        def set_frame(img, dy=0):
            self.canvas.itemconfig(self.sprite_id, image=img)
            self.canvas.coords(self.sprite_id, self.base_x, self.base_y + dy)

        set_frame(self.tk_shy_ear_both, dy=2)
        self.show_bubble(
            random.choice(SHY_EAR_LINES),
            ty=106,
            bg_color="#fff0f6",
            border_color="#9d6ad6",
        )

        steps = (
            (140, self.tk_shy_ahoge_sway, -1),
            (260, self.tk_shy_ear_both, 1),
            (400, self.tk_shy_ahoge_sway, 0),
            (540, self.tk_shy, 0),
        )
        for delay, frame, dy in steps:
            self.safe_after(delay, lambda f=frame, y=dy: set_frame(f, y))
        self.safe_after(1900, self.relax_to_idle)

    def show_hiss(self):
        self.close_overlay()
        self.stop_purr_tail_wag()
        self.state = "hiss"
        self.cancel_pending_jobs()

        self.canvas.itemconfig(self.sprite_id, image=self.tk_hiss_jump)
        self.canvas.coords(self.sprite_id, self.base_x, self.base_y - 8)

        def land():
            self.canvas.itemconfig(self.sprite_id, image=self.tk_hiss_land)
            self.canvas.coords(self.sprite_id, self.base_x, self.base_y + 2)

        def settle():
            self.canvas.itemconfig(self.sprite_id, image=self.tk_hiss)
            self.canvas.coords(self.sprite_id, self.base_x, self.base_y)

        for delay, fn in ((100, land), (190, settle)):
            self.safe_after(delay, fn)

        self.show_bubble(random.choice(HISS_LINES), ty=86, bg_color="#fff0ec", border_color="#e05a6d")
        self.safe_after(2200, self.relax_to_idle)

    def _create_overlay(self, w, h, x, y):
        self.close_overlay()
        top = tk.Toplevel(self.root)
        top.overrideredirect(True)
        top.wm_attributes("-topmost", True)
        top.config(bg=CHROMA)
        try:
            top.wm_attributes("-transparentcolor", CHROMA)
        except tk.TclError as exc:
            log_error(f"浮层透明不可用：{exc}")
        top.geometry(f"{w}x{h}{format_pos(x, y)}")
        top.bind("<Escape>", lambda _e: self.relax_to_idle())
        self.overlay = top
        return top

    def show_hiss_big(self):
        self.state = "hiss_big"
        self.cancel_pending_jobs()

        bw, bh = self.hiss_big_img.size
        pad_top = 46
        ow, oh = bw + 20, bh + pad_top
        left, top_edge, right, bottom = get_work_area(self.root)
        # Anchor near current pet bottom-center, clamped cleanly inside work area
        pet_cx = self.root.winfo_x() + self.win_w // 2
        pet_bottom = self.root.winfo_y() + self.win_h
        ox = max(left, min(right - ow, pet_cx - ow // 2))
        oy = max(top_edge, min(bottom - oh + 24, pet_bottom - oh + 10))

        ov = self._create_overlay(ow, oh, ox, oy)
        self.root.withdraw()
        cv = tk.Canvas(ov, width=ow, height=oh, bg=CHROMA, highlightthickness=0, bd=0)
        cv.pack()
        cv.create_image(ow // 2, oh - 4, image=self.tk_hiss_big, anchor="s")

        text = random.choice(HISS_BIG_LINES)
        tid = cv.create_text(ow // 2, 162, text=text, fill="#5a1826", font=("Microsoft YaHei UI", 12, "bold"))
        bbox = cv.bbox(tid)
        if bbox:
            px, py = 14, 6
            x0, y0, x1, y1 = bbox[0] - px, bbox[1] - py, bbox[2] + px, bbox[3] + py
            r = (y1 - y0) // 2
            pts = [x0+r, y0, x1-r, y0, x1, y0, x1, y0+r, x1, y1-r, x1, y1, x1-r, y1, x0+r, y1, x0, y1, x0, y1-r, x0, y0+r, x0, y0]
            bg = cv.create_polygon(pts, smooth=True, fill="#ffece8", outline="#e0485e", width=2)
            cv.tag_raise(tid, bg)

        # Clicking the big hiss triggers the next combo step (jumpscare)!
        cv.bind("<ButtonRelease-1>", lambda _e: self.handle_click())
        cv.bind("<ButtonRelease-3>", self.on_right_click)
        self.safe_after(2200, self.relax_to_idle)

    def _ensure_jumpscare_frames(self, side):
        if self.jumpscare_frames is not None and self.jumpscare_size == side:
            return self.jumpscare_frames
        hit_base = self.jumpscare_img.convert("RGBA")
        claw_base = self.jumpscare_claw_img.convert("RGBA")
        lunge_base = self.jumpscare_lunge_img.convert("RGBA")

        def bake(img, sx, sy, filter_mode=Image.Resampling.LANCZOS):
            w = max(2, int(round(side * sx)))
            h = max(2, int(round(side * sy)))
            return ImageTk.PhotoImage(
                composite_on_chroma(img.resize((w, h), filter_mode)),
                master=self.root,
            )

        lunge_scales = (0.26, 0.33, 0.41, 0.50, 0.60, 0.70, 0.80, 0.88, 0.95)

        # Build upright bristled defensive tail (Draft A) with white sticker outline.
        # Keep self.jumpscare_tail_img (smooth plush tail) untouched for purr frames.
        tail_base = self.jumpscare_puffed_tail_img.convert("RGBA")
        tail_side = max(2, int(round(side * 0.72)))
        tail_scaled = tail_base.resize((tail_side, tail_side), Image.Resampling.LANCZOS)
        t_mask = tail_scaled.getchannel("A").filter(ImageFilter.MaxFilter(9))
        t_halo = Image.new("RGBA", tail_scaled.size, (255, 255, 255, 255))
        t_halo.putalpha(t_mask)
        tail_outlined = Image.alpha_composite(t_halo, tail_scaled)

        piv_x, piv_y = int(round(tail_side * 0.50)), int(round(tail_side * 0.90))
        pad = int(round(tail_side * 1.85))
        tail_centered = Image.new("RGBA", (pad, pad), (0, 0, 0, 0))
        tail_centered.paste(tail_outlined, (pad // 2 - piv_x, pad // 2 - piv_y))

        # Pre-composite puffed tail behind body in RGBA so Tk chroma-key never clips the tail.
        comp_w = int(round(side * 1.32))
        comp_h = int(round(side * 1.24))
        head_shift_x = int(round(side * 0.06))
        head_shift_y = int(round(side * 0.07))
        head_ox = (comp_w - side) // 2 - head_shift_x
        head_oy = (comp_h - side) // 2 + head_shift_y
        tail_ox = head_ox + int(round(side * 0.85)) - pad // 2
        tail_oy = head_oy + int(round(side * 0.72)) - pad // 2

        hit_scaled = hit_base.resize((side, side), Image.Resampling.LANCZOS)
        claw_scaled = claw_base.resize((side, side), Image.Resampling.LANCZOS)

        def compose_with_tail(body_rgba, rot_tail, sx=1.0, sy=1.0, filter_mode=Image.Resampling.LANCZOS):
            combined = Image.new("RGBA", (comp_w, comp_h), (0, 0, 0, 0))
            combined.alpha_composite(rot_tail, (tail_ox, tail_oy))
            combined.alpha_composite(body_rgba, (head_ox, head_oy))
            if sx != 1.0 or sy != 1.0:
                nw = max(2, int(round(comp_w * sx)))
                nh = max(2, int(round(comp_h * sy)))
                combined = combined.resize((nw, nh), filter_mode)
            return ImageTk.PhotoImage(composite_on_chroma(combined), master=self.root)

        # Stiff upright high-frequency defensive tremble (NOT a happy wide pendulum wag).
        tremble_angles = (-14.5, -12.0, -10.0, -8.0, -5.5)
        rot_tails = [tail_centered.rotate(deg, resample=Image.Resampling.BICUBIC) for deg in tremble_angles]
        hit_tremble_frames = [compose_with_tail(hit_scaled, rt) for rt in rot_tails]
        mid_tail = rot_tails[2]

        frames = {
            "lunge": [bake(lunge_base, s, s, Image.Resampling.BILINEAR) for s in lunge_scales],
            "hit_sq1": compose_with_tail(hit_scaled, rot_tails[4], 1.12, 0.87, Image.Resampling.BILINEAR),
            "hit_rebound": compose_with_tail(hit_scaled, rot_tails[1], 0.95, 1.06, Image.Resampling.BILINEAR),
            "hit_sq2": compose_with_tail(hit_scaled, rot_tails[3], 1.04, 0.96, Image.Resampling.BILINEAR),
            "hit_settle": compose_with_tail(hit_scaled, mid_tail, 0.985, 1.015, Image.Resampling.BILINEAR),
            "hit_base": hit_tremble_frames[2],
            "hit_wag": hit_tremble_frames,
            "claw_base": compose_with_tail(claw_scaled, mid_tail),
            "claw_catch": compose_with_tail(claw_scaled, rot_tails[0], 1.03, 0.97, Image.Resampling.BILINEAR),
            "claw_drag": compose_with_tail(claw_scaled, rot_tails[3], 0.97, 1.035, Image.Resampling.BILINEAR),
            "draw_off_x": head_shift_x,
            "draw_off_y": -head_shift_y,
        }
        self.jumpscare_frames = frames
        self.tk_jumpscare = frames["hit_base"]
        self.jumpscare_size = side
        return frames

    def show_jumpscare(self):
        self.state = "jumpscare"
        self.cancel_pending_jobs()

        left, top_edge, right, bottom = get_work_area(self.root)
        work_w, work_h = right - left, bottom - top_edge
        side = max(440, min(820, int(min(work_w, work_h) * 0.78)))
        frames = self._ensure_jumpscare_frames(side)

        # Capture pet's real current position inside the work area before withdrawing.
        start_x = (self.root.winfo_x() + self.win_w // 2) - left
        start_y = (self.root.winfo_y() + self.win_h // 2) - top_edge
        start_x = max(40, min(work_w - 40, start_x))
        start_y = max(40, min(work_h - 40, start_y))
        target_x = work_w // 2
        target_y = work_h // 2
        arc_h = max(90, int(min(work_w, work_h) * 0.16))

        ov = self._create_overlay(work_w, work_h, left, top_edge)
        self.root.withdraw()
        cv = tk.Canvas(ov, width=work_w, height=work_h, bg=CHROMA, highlightthickness=0, bd=0)
        cv.pack()

        lunge_frames = frames["lunge"]
        hit_wag_frames = frames["hit_wag"]
        draw_ox = frames["draw_off_x"]
        draw_oy = frames["draw_off_y"]
        comp_cx = target_x + draw_ox
        comp_cy = target_y + draw_oy
        img_id = cv.create_image(start_x, start_y, image=lunge_frames[0], anchor="center")

        fx_ids = []
        trail_ids = []
        wag_state = {"active": False, "idx": 0}
        # High-frequency stiff defensive bristle-tremble sequence.
        wag_seq = (2, 4, 1, 3, 2, 0, 3, 1)

        def wag_tick():
            if not wag_state["active"] or self.overlay is not ov:
                return
            frame_idx = wag_seq[wag_state["idx"] % len(wag_seq)]
            wag_state["idx"] += 1
            cv.itemconfig(img_id, image=hit_wag_frames[frame_idx])
            cv.coords(img_id, comp_cx, comp_cy)
            self.safe_after(32, wag_tick)

        def start_tail_wag():
            if self.overlay is not ov or wag_state["active"]:
                return
            wag_state["active"] = True
            wag_state["idx"] = 0
            wag_tick()

        def stop_tail_wag():
            wag_state["active"] = False

        def clear_fx():
            for fid in fx_ids:
                try:
                    cv.delete(fid)
                except tk.TclError:
                    pass
            fx_ids.clear()

        def draw_impact_fx(stage):
            clear_fx()
            if stage == 0:
                rx, ry = side * 0.34, side * 0.28
                fx_ids.append(
                    cv.create_oval(
                        target_x - rx, target_y - ry, target_x + rx, target_y + ry,
                        outline="#ffffff", width=10,
                    )
                )
                for ang_deg in (-155, -130, -50, -25, 22, 158):
                    ang = math.radians(ang_deg)
                    x0 = target_x + math.cos(ang) * side * 0.38
                    y0 = target_y + math.sin(ang) * side * 0.31
                    x1 = target_x + math.cos(ang) * side * 0.50
                    y1 = target_y + math.sin(ang) * side * 0.41
                    fx_ids.append(
                        cv.create_line(x0, y0, x1, y1, fill="#ffe066", width=8, capstyle="round")
                    )
            elif stage == 1:
                rx, ry = side * 0.49, side * 0.40
                fx_ids.append(
                    cv.create_oval(
                        target_x - rx, target_y - ry, target_x + rx, target_y + ry,
                        outline="#f0f8ff", width=6,
                    )
                )
                for ang_deg in (-155, -130, -50, -25, 22, 158):
                    ang = math.radians(ang_deg)
                    x0 = target_x + math.cos(ang) * side * 0.46
                    y0 = target_y + math.sin(ang) * side * 0.37
                    x1 = target_x + math.cos(ang) * side * 0.57
                    y1 = target_y + math.sin(ang) * side * 0.46
                    fx_ids.append(
                        cv.create_line(x0, y0, x1, y1, fill="#fff2a6", width=5, capstyle="round")
                    )
            elif stage == 2:
                rx, ry = side * 0.58, side * 0.47
                fx_ids.append(
                    cv.create_oval(
                        target_x - rx, target_y - ry, target_x + rx, target_y + ry,
                        outline="#d8f0ff", width=3,
                    )
                )
            cv.tag_raise(img_id)

        def set_pose(image, x, y):
            if self.overlay is not ov:
                return False
            cv.itemconfig(img_id, image=image)
            cv.coords(img_id, x, y)
            return True

        # Stage 1: Parabolic arc leap from the pet's real position to the glass center (~290ms).
        n_lunge = len(lunge_frames)
        for i in range(1, n_lunge):
            t = i / (n_lunge - 1)
            ease = 1.0 - (1.0 - t) * (1.0 - t)
            lx = start_x + (target_x - start_x) * ease
            ly = start_y + (target_y - start_y) * ease - math.sin(math.pi * t) * arc_h
            img = lunge_frames[i]
            self.safe_after(
                i * 34,
                lambda im=img, x=lx, y=ly: set_pose(im, x, y),
            )

        # Stage 2: Glass impact with hitstop, expanding shockwave ring, and mochi rebound.
        t_hit = (n_lunge - 1) * 34 + 34  # ~306ms
        impact_steps = (
            (t_hit, frames["hit_sq1"], 0),
            (t_hit + 75, frames["hit_sq1"], 1),       # brief anime hitstop
            (t_hit + 125, frames["hit_rebound"], 2),
            (t_hit + 185, frames["hit_sq2"], -1),
            (t_hit + 245, frames["hit_settle"], None),
            (t_hit + 305, frames["hit_base"], None),
        )
        for delay, img, fx_stage in impact_steps:
            def do_hit(im=img, st=fx_stage):
                if not set_pose(im, comp_cx, comp_cy):
                    return
                if st == -1:
                    clear_fx()
                elif st is not None:
                    draw_impact_fx(st)
            self.safe_after(delay, do_hit)

        # Start stiff defensive tail trembling once she settles onto the glass.
        self.safe_after(t_hit + 310, start_tail_wag)

        # Stage 3: Switch to real paw-claw frame (sweat drop + extended tiny claws gripping the glass!).
        t_claw = t_hit + 1120
        self.safe_after(
            t_claw,
            lambda: (stop_tail_wag(), set_pose(frames["claw_catch"], comp_cx, comp_cy + 4)),
        )
        self.safe_after(t_claw + 140, lambda: set_pose(frames["claw_base"], comp_cx, comp_cy))

        # Stage 4: Realistic stick-slip friction glass slide physics!
        # Tiny human-girl claw tips anchor x-offsets relative to character center.
        paw_offsets_x = (-0.275, -0.23, -0.18, 0.18, 0.23, 0.275)
        paw_y0 = target_y + side * 0.14
        phys = {
            "y": float(target_y),
            "v": 0.0,
            "t": 0.0,
            "caught_idx": 0,
            "streak_started": False,
        }

        def update_streaks(curr_y):
            if not phys["streak_started"]:
                phys["streak_started"] = True
                for ox in paw_offsets_x:
                    sx = target_x + ox * side
                    tid = cv.create_line(sx, paw_y0, sx, paw_y0 + 4, fill="#f2fbff", width=3, capstyle="round")
                    trail_ids.append((tid, sx))
                cv.tag_raise(img_id)
            else:
                ey = curr_y + side * 0.14
                for tid, sx in trail_ids:
                    cv.coords(tid, sx, paw_y0, sx, max(paw_y0 + 4, ey))

        def slide_step():
            if self.overlay is not ov:
                return
            dt = 0.025
            phys["t"] += dt
            elapsed = phys["t"]

            # Brief stick-slip jerks as claws try to grip before losing traction completely.
            if elapsed < 0.14:
                # First slip
                phys["v"] = 180.0
                phys["y"] += phys["v"] * dt
                im = frames["claw_drag"]
            elif elapsed < 0.26:
                # Claws catch briefly!
                phys["v"] = 0.0
                im = frames["claw_catch"]
            elif elapsed < 0.40:
                # Second bigger slip
                phys["v"] = 310.0
                phys["y"] += phys["v"] * dt
                im = frames["claw_drag"]
            elif elapsed < 0.50:
                # Last tiny catch attempt
                phys["v"] = 45.0
                phys["y"] += phys["v"] * dt
                im = frames["claw_catch"]
            else:
                # Static friction completely broken: gravity + viscous glass drag!
                g = 2400.0
                drag = 1.4
                phys["v"] += (g - drag * phys["v"]) * dt
                phys["y"] += phys["v"] * dt
                im = frames["claw_drag"]

            if phys["y"] > target_y + 10:
                update_streaks(phys["y"])

            set_pose(im, comp_cx, phys["y"] + draw_oy)
            if phys["y"] - side * 0.52 > work_h + 24:
                self.relax_to_idle()
            else:
                self.safe_after(25, slide_step)

        self.safe_after(t_claw + 320, slide_step)

        # Click anywhere on jumpscare or Esc to dismiss immediately
        cv.bind("<ButtonRelease-1>", lambda _e: self.relax_to_idle())
        cv.bind("<ButtonRelease-3>", self.on_right_click)

    def handle_click(self):
        now = time.monotonic()
        if now - self.last_click_time > 3.2:
            self.combo_count = 0
        self.last_click_time = now
        self.combo_count += 1

        if self.combo_count == 1:
            self.show_purr()
        elif self.combo_count == 2:
            self.show_purr_ear_twitch()
        elif self.combo_count == 3:
            self.show_shy()
        elif self.combo_count == 4:
            self.show_shy_ear_twitch()
        elif self.combo_count == 5:
            self.show_hiss()
        elif self.combo_count == 6:
            self.show_hiss_big()
        else:
            self.show_jumpscare()

    def relax_to_idle(self):
        self.cancel_pending_jobs()
        self.close_overlay()
        self.stop_purr_tail_wag()
        self.state = "idle"
        self.combo_count = 0
        self.canvas.itemconfig(self.sprite_id, image=self.tk_idle)
        self.canvas.coords(self.sprite_id, self.base_x, self.base_y)
        self.hide_bubble()

    def on_press(self, event):
        self.drag_start_x = event.x_root
        self.drag_start_y = event.y_root
        self.win_start_x = self.root.winfo_x()
        self.win_start_y = self.root.winfo_y()
        self.moved = False

    def on_drag(self, event):
        dx = event.x_root - self.drag_start_x
        dy = event.y_root - self.drag_start_y
        if abs(dx) > 4 or abs(dy) > 4:
            self.moved = True
        if self.moved:
            self.root.geometry(format_pos(self.win_start_x + dx, self.win_start_y + dy))

    def on_release(self, _event):
        if not self.closing and not self.moved:
            self.handle_click()

    def on_right_click(self, event):
        if not self.closing and not self.menu_open:
            self.menu_open = True
            try:
                self.menu.tk_popup(event.x_root, event.y_root)
            finally:
                self.menu_open = False
        return "break"


def main():
    try:
        with ExitStack() as cleanup:
            mutex_handle = acquire_single_instance()
            if mutex_handle is None:
                wake_existing_instance()
                return 0
            cleanup.callback(release_mutex, mutex_handle)
            root = tk.Tk()
            cleanup.callback(root.destroy)
            root.report_callback_exception = report_exception
            root.withdraw()
            pet = GeminiPeekPet(root)
            cleanup.callback(pet.cancel_pending_jobs)
            root.deiconify()
            pet.apply_topmost()
            root.mainloop()
    except Exception as exc:
        report_exception(type(exc), exc, exc.__traceback__)
        try:
            messagebox.showerror("Gemini娘哈气小桌宠启动失败", f"{exc}\n日志：{LOG_PATH}")
        except tk.TclError as dialog_error:
            log_error(f"无法显示启动错误：{dialog_error}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
