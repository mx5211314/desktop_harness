# -*- coding: utf-8 -*-
"""桌宠窗口共用的主题、滚动容器和屏幕内定位。"""
import ctypes
import tkinter as tk
from tkinter import ttk

BG = "#F3F6FB"
SURFACE = "#FFFFFF"
TEXT = "#24394D"
MUTED = "#687C90"
ACCENT = "#397EAF"
BORDER = "#DFE8F1"
FONT = "Microsoft YaHei"


def apply_theme(root):
    """只修改本程序命名样式，保留原生控件的键盘行为。"""
    style = ttk.Style(root)
    style.theme_use("clam")
    style.configure("Whale.TNotebook", background=BG, borderwidth=0,
                    bordercolor=BG, lightcolor=BG, darkcolor=BG, tabmargins=(0, 0, 0, 10))
    style.configure("Whale.TNotebook.Tab", padding=(18, 9), background=BG,
                    foreground=MUTED, font=(FONT, 10), borderwidth=0,
                    bordercolor=BG, lightcolor=BG, darkcolor=BG)
    style.map("Whale.TNotebook.Tab", background=[("selected", SURFACE)],
              foreground=[("selected", ACCENT)],
              expand=[("selected", (0, 0, 0, 0)), ("!selected", (0, 0, 0, 0))],
              padding=[("selected", (18, 9)), ("!selected", (18, 9))])
    style.configure("Whale.TCombobox", padding=6, foreground=TEXT, fieldbackground=SURFACE,
                    background=BG, bordercolor=BORDER, arrowcolor=MUTED)
    style.map("Whale.TCombobox", fieldbackground=[("readonly", SURFACE)],
              foreground=[("readonly", TEXT)], selectbackground=[("readonly", SURFACE)],
              selectforeground=[("readonly", TEXT)])
    style.configure("Whale.Treeview", background=SURFACE, fieldbackground=SURFACE,
                    foreground=TEXT, rowheight=32, font=(FONT, 10), borderwidth=0)
    style.configure("Whale.Treeview.Heading", background=BG, foreground=MUTED,
                    font=(FONT, 10), padding=(8, 8), relief="flat")
    style.map("Whale.Treeview", background=[("selected", "#DFEDF9")],
              foreground=[("selected", TEXT)])
    style.configure("Whale.Vertical.TScrollbar", background="#CCD9E5",
                    troughcolor=BG, borderwidth=0, arrowsize=12)


def _work_area(window):
    """读取窗口所在显示器的工作区，避开任务栏；不可用时回退屏幕尺寸。"""
    try:
        from ctypes import wintypes

        class MonitorInfo(ctypes.Structure):
            _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT),
                        ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]

        user32 = ctypes.windll.user32
        user32.MonitorFromWindow.argtypes = [wintypes.HWND, wintypes.DWORD]
        user32.MonitorFromWindow.restype = wintypes.HANDLE
        user32.GetMonitorInfoW.argtypes = [wintypes.HANDLE, ctypes.POINTER(MonitorInfo)]
        user32.GetMonitorInfoW.restype = wintypes.BOOL
        monitor = user32.MonitorFromWindow(window.winfo_id(), 2)
        info = MonitorInfo()
        info.cbSize = ctypes.sizeof(info)
        if user32.GetMonitorInfoW(monitor, ctypes.byref(info)):
            r = info.rcWork
            return r.left, r.top, r.right, r.bottom
    except (AttributeError, OSError, tk.TclError):
        pass
    return 0, 0, window.winfo_screenwidth(), window.winfo_screenheight()


def fit_window(window, anchor, width=570, height=680):
    """根据可用工作区限制尺寸并居中，底部操作区始终留在窗口内。"""
    window.update_idletasks()
    left, top, right, bottom = _work_area(anchor)
    width = min(width, max(260, right - left - 32))
    height = min(height, max(280, bottom - top - 72))
    x = min(max(left + 16, anchor.winfo_x() - width // 2), right - width - 16)
    y = top + max(12, (bottom - top - height - 32) // 2)
    window.minsize(min(460, width), min(440, height))
    window.geometry("{}x{}{:+d}{:+d}".format(width, height, int(x), int(y)))


def section(parent, title, subtitle=None):
    frame = tk.Frame(parent, bg=SURFACE, padx=18, pady=16,
                     highlightthickness=1, highlightbackground=BORDER)
    frame.pack(fill="x", padx=2, pady=(0, 12))
    tk.Label(frame, text=title, font=(FONT, 11, "bold"),
             bg=SURFACE, fg=TEXT, anchor="w").pack(fill="x")
    if subtitle:
        label = tk.Label(frame, text=subtitle, font=(FONT, 9), bg=SURFACE, fg=MUTED,
                         justify="left", anchor="w", wraplength=450)
        label.pack(fill="x", pady=(4, 8))
        label.bind("<Configure>", lambda e: label.configure(wraplength=max(100, e.width)))
    return frame


class ScrollFrame(tk.Frame):
    """局部绑定滚轮，不使用 bind_all，也不影响其他窗口。"""
    def __init__(self, parent):
        super().__init__(parent, bg=BG)
        self.canvas = tk.Canvas(self, bg=BG, bd=0, highlightthickness=0, width=440, height=160)
        self.scrollbar = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview,
                                       style="Whale.Vertical.TScrollbar")
        self.canvas.configure(yscrollcommand=self.scrollbar.set)
        self.scrollbar.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)
        self.content = tk.Frame(self.canvas, bg=BG)
        self._item = self.canvas.create_window((0, 0), window=self.content, anchor="nw")
        self.content.bind("<Configure>", self._update_region)
        self.canvas.bind("<Configure>", self._resize)
        self._wheel_tag = "WhaleWheel_{}".format(id(self))
        self.bind_class(self._wheel_tag, "<MouseWheel>", self._wheel)
        self.canvas.bind("<MouseWheel>", self._wheel)

    def _resize(self, event):
        self.canvas.itemconfigure(self._item, width=event.width)

    def _update_region(self, event=None):
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))

    def _wheel(self, event):
        if event.delta and self.content.winfo_height() > self.canvas.winfo_height():
            self.canvas.yview_scroll(-int(event.delta / 120) or (-1 if event.delta > 0 else 1), "units")
            return "break"

    def bind_content(self):
        def bind_children(widget):
            # 下拉框和明细表保留自己的滚动行为。
            if not isinstance(widget, (ttk.Combobox, ttk.Treeview, tk.Listbox, tk.Entry)):
                tags = widget.bindtags()
                if self._wheel_tag not in tags:
                    widget.bindtags((tags[0], self._wheel_tag) + tags[1:])
            for child in widget.winfo_children():
                bind_children(child)
        bind_children(self.content)

    def destroy(self):
        self.unbind_class(self._wheel_tag, "<MouseWheel>")
        super().destroy()
