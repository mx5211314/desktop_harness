# -*- coding: utf-8 -*-
"""
蓝色小鲸鱼薪资桌宠 · Whale Salary Pet（办公室治愈/隐匿版）
==========================================================

一只常驻 Windows 桌面的圆润治愈系蓝色小鲸鱼，陪你上班、帮你记录薪资。
专为「不想被老板发现」设计：

  形象与互动
  ----------
  - 圆润蓝鲸鱼：白肚皮、大眼睛、粉紫腮红、头顶喷水、摆尾（PIL 预渲染多帧贴图）
  - 动作：呼吸、眨眼、摆尾、喷水、开心、下班犯困（随机触发，有陪伴感）
  - 单击：鼓励语 / 今日薪资；双击：薪资面板；右键：菜单（面板/设置/隐藏/退出）
  - 上班「今天也要努力搬砖呀！」下班「辛苦啦…」周日「今天休息，工资也照常计算哦！」
  - 透明背景、无边框、置顶、可拖动；老板键 Ctrl+Q 全局一键隐身（无托盘无任务栏）
  - 迷你形态为低调蓝点（隐匿），数据文件伪装为 widget.cfg

  薪资规则（严格按用户口径实现，勿改）
  ----------------------------------
  - 月薪固定税前 7000 元；每周日不上班，但周日计入薪资分摊（单休也摊全月）
  - 时薪 = 7000 ÷ 当月自然日天数 ÷ 11（薪资基准 11h/天，自动识别 28/29/30/31 天与闰年）
    （10 月 31 天 → ¥20.53/h；30 天 → ¥21.21/h）
  - 实际在岗三段 08:30-11:00 / 13:00-16:30 / 17:30-19:30 合计 8 小时，
    仅用于「工时展示」；薪资计算基准仍为 11h/天，两者分开处理
  - 计时窗口 8:30-19:30 全程连续（午休晚饭也在公司，照算钱），8:30 自动开工
  - 双口径统计严格分开不重复相加：
    A 固定月薪累计 = 月薪 ÷ 当月自然日 × 已过天数（周日照常累计）
    B 工时折算 = 时薪 × 实际计时分钟（面板标注"参考，不重复计入"）
  - 月历标记周日休息日；薪资进度条按自然日推进；跨天/跨月/重启不丢数据

运行：双击 start_pet.pyw，或命令行 pythonw desktop_pet.py
打包：pyinstaller --onefile --noconsole --name WhaleSalaryPet desktop_pet.py
依赖：仅 Python 标准库（tkinter）；贴图由 render_whale.py（Pillow）离线生成
"""
from __future__ import annotations

import calendar
import ctypes
import json
import math
import os
import random
import socket
import sys
import tempfile
import time
from copy import deepcopy
from datetime import date, datetime, timedelta

import tkinter as tk
import tkinter.font as tkfont
from tkinter import messagebox, ttk

from pet_ui import ScrollFrame, apply_theme, fit_window, section as ui_section, _work_area

MAGENTA = "#FF00FF"  # 透明色：窗口内该色区域变透明
if getattr(sys, "frozen", False):
    # PyInstaller onefile：贴图在临时解包目录，数据必须存 exe 旁边（否则重启即丢）
    BASE_DIR = os.path.dirname(os.path.abspath(sys.executable))          # 数据目录
    BUNDLE_DIR = getattr(sys, "_MEIPASS", BASE_DIR)                      # 只读资源目录
else:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))
    BUNDLE_DIR = BASE_DIR
DATA_FILE = os.path.join(BASE_DIR, "widget.cfg")  # 伪装成普通配置文件
FONT = "Microsoft YaHei"
SINGLE_INSTANCE_PORT = 47821  # 单实例互斥端口

# 精致灰蓝系配色（低调不炸眼）
C_BODY = "#C9D2DC"
C_EDGE = "#9AA7B4"
C_BELLY = "#EEF2F6"
C_INNER = "#E5C9C9"
C_DARK = "#3E4653"
C_TEXT = "#444441"
C_MUTED = "#6E7278"
C_CARD = "#F1EFE8"
C_BLUE = "#185FA5"
C_GOLD = "#BA7517"
C_BLUSH = "#F2C4C4"

# 面板 / 对话框 UI 配色（浅色扁平风）
UI_BG = "#F3F6FB"
UI_CARD = "#FFFFFF"
UI_BORDER = "#DFE8F1"
UI_ACCENT = "#397EAF"
UI_ACCENT_D = "#2D678F"
UI_TEXT = "#24394D"
UI_MUTED = "#687C90"
UI_ORANGE = "#A46F33"

# 修饰键虚拟键码
VK_CTRL, VK_ALT, VK_SHIFT = 0x11, 0x12, 0x10
HOTKEYS = {
    "Ctrl+Q": ([VK_CTRL], 0x51),
    "Ctrl+Alt+H": ([VK_CTRL, VK_ALT], 0x48),
    "Ctrl+Alt+Q": ([VK_CTRL, VK_ALT], 0x51),
    "Ctrl+Alt+P": ([VK_CTRL, VK_ALT], 0x50),
}

POKE_QUOTES = [
    "今天也要努力搬砖呀！",
    "喷一口水，元气满满！",
    "钱包在悄悄变鼓哦。",
    "小鱼干…不对，工资在涨！",
    "你已经很努力啦，歇会儿~",
    "攒钱小鲸鱼陪你一起冲！",
]

WORK_QUOTES = [
    "今天也要努力搬砖呀！",
    "工位小鲸鱼已就位~",
    "每分钟都在进账哦！",
]
OFF_QUOTES = [
    "辛苦啦，今天也离攒钱自由更近一步！",
    "下班啦~小鲸鱼帮你看着钱包。",
    "今天辛苦了，奖励自己一条小鱼干！",
]
SUNDAY_QUOTE = "今天休息，工资也照常计算哦！"


def _fmt(v: float) -> str:
    return "¥{:,.2f}".format(v)


def _fmt_int(v: float) -> str:
    return "¥{:,.0f}".format(v)


def _h(hours: float) -> str:
    """小时数格式化：1 位小数，整数不带 .0（4.6057→4.6，16.0→16）。"""
    return "{:g}".format(round(hours, 1))


def _setup_fonts(root) -> None:
    """统一全局字体，消除"同一窗口字体对不上"的问题。

    原因：ttk 控件（如 Combobox）、下拉列表、菜单、系统弹窗不理会单控件的
    font 参数，会回退到 Tk 命名字体 / 主题默认字体（英文环境下是 Segoe UI），
    和显式指定雅黑的控件混排时字形、字号都不一致。
    这里把所有命名字体、ttk 样式、Combobox 下拉列表全部统一成微软雅黑。
    """
    for name in ("TkDefaultFont", "TkTextFont", "TkMenuFont", "TkHeadingFont",
                 "TkTooltipFont", "TkCaptionFont", "TkSmallCaptionFont",
                 "TkIconFont"):
        try:
            tkfont.nametofont(name).configure(family=FONT, size=11)
        except tk.TclError:
            pass
    try:
        style = ttk.Style(root)
        style.configure(".", font=(FONT, 11))
        style.configure("TCombobox", font=(FONT, 11))
        style.configure("TCheckbutton", font=(FONT, 11))
        style.configure("TEntry", font=(FONT, 11))
    except tk.TclError:
        pass
    root.option_add("*TCombobox*Listbox.font", (FONT, 11))
    root.option_add("*Font", (FONT, 11))


def _fit_text_font(text: str, max_px: int, start: int = 9, floor: int = 6):
    """返回一个宽度不超过 max_px 的字体（逐级缩小字号）。"""
    size = start
    f = tkfont.Font(family=FONT, size=size)
    while size > floor and f.measure(text) > max_px:
        size -= 1
        f = tkfont.Font(family=FONT, size=size)
    return f


class PetData:
    """数据层：收入记录与持久化，不依赖 GUI，可独立测试。"""

    def __init__(self, path: str = DATA_FILE):
        self.path = os.fspath(path)
        self.last_error = None
        self.load_warning = None
        self.first_run = not os.path.exists(path)
        self.data = {
            "monthly_salary": 7000.0,
            "start_date": "2026-10-15",  # 入职/计薪起始日（月中入职从这天起算）
            # 日薪分母口径：calendar=当月总天数(30/31，单休也摊全月) / workdays=当月工作日(排除休息日)
            "salary_basis": "calendar",
            # 计时时段：每天 8:30-19:30 全程 11 小时（午休晚饭也在公司，照算）
            "work_segments": [["08:30", "19:30"]],
            "rest_weekdays": [6],  # 0=周一 … 6=周日；周日休息
            "auto_schedule": True,
            "work_minutes_per_day": 660,
            "mini_mode": True,
            "show_mini_amount": True,
            "show_plaque": False,
            "animate": False,
            "pet_size": "m",        # s/m/l 三档
            "auto_hide": False,     # 闲置 5 分钟自动收起小点
            "hotkey": "Ctrl+Q",
            "window_pos": None,
            "records": {},
        }
        self._load()

    def _load(self):
        if self.first_run and not os.path.exists(self.path + ".bak"):
            self.data["model_v2_11h"] = True
            return
        for path in (self.path, self.path + ".bak"):
            try:
                with open(path, "r", encoding="utf-8") as f:
                    loaded = json.load(f)
                if not isinstance(loaded, dict):
                    raise ValueError("配置根节点必须是对象")
                self.data.update(loaded)
                self.first_run = False
                self._migrate()
                self._normalize()
                if path != self.path:
                    self.load_warning = "配置损坏，已从备份恢复；原文件会在下次保存时替换。"
                return
            except (OSError, ValueError, TypeError) as exc:
                self.load_warning = "配置读取失败，已使用默认值：{}".format(exc)
        self.data["model_v2_11h"] = True

    @staticmethod
    def _number(value, default=0.0):
        try:
            value = float(value)
            return value if math.isfinite(value) else default
        except (TypeError, ValueError, OverflowError):
            return default

    def _normalize(self):
        """隔离损坏字段，尽量保留可用的历史工时和手动收入。"""
        d = self.data
        d["monthly_salary"] = max(0.0, self._number(d.get("monthly_salary"), 7000.0))
        d["work_minutes_per_day"] = max(1.0, self._number(d.get("work_minutes_per_day"), 660.0))
        if d.get("salary_basis") not in ("calendar", "workdays"):
            d["salary_basis"] = "calendar"
        if not isinstance(d.get("rest_weekdays"), list):
            d["rest_weekdays"] = [6]
        d["rest_weekdays"] = sorted({v for v in d["rest_weekdays"]
                                     if type(v) is int and 0 <= v <= 6})
        if not isinstance(d.get("work_segments"), list) or not self.schedule_segments():
            d["work_segments"] = [["08:30", "19:30"]]
        else:
            d["work_segments"] = [["{:02d}:{:02d}".format(s // 60, s % 60),
                                    "{:02d}:{:02d}".format(e // 60, e % 60)]
                                   for s, e in self.schedule_segments()]
        if d.get("pet_size") not in ("s", "m", "l"):
            d["pet_size"] = "m"
        if d.get("hotkey") not in tuple(HOTKEYS):
            d["hotkey"] = "Ctrl+Q"
        for key, default in (("auto_schedule", True), ("mini_mode", True),
                             ("show_mini_amount", True), ("show_plaque", False),
                             ("animate", False), ("auto_hide", False)):
            if type(d.get(key)) is not bool:
                d[key] = default
        pos = d.get("window_pos")
        if (not isinstance(pos, list) or len(pos) != 2
                or any(type(v) not in (int, float) or not math.isfinite(v) for v in pos)):
            d["window_pos"] = None
        if self._parse_date(d.get("start_date")) is None:
            d["start_date"] = "2026-10-15"
        records = d.get("records")
        clean = {}
        for month, days in (records.items() if isinstance(records, dict) else ()):
            if not isinstance(days, dict):
                continue
            for day, rec in days.items():
                if not isinstance(day, str) or not self._parse_date(day) or day[:7] != month:
                    continue
                if not isinstance(rec, dict):
                    continue
                rec["timed_minutes"] = max(0.0, self._number(rec.get("timed_minutes")))
                rec["excluded_minutes"] = max(0.0, self._number(rec.get("excluded_minutes")))
                rec["paused"] = rec.get("paused") is True
                manual = rec.get("manual")
                rec["manual"] = [
                    {"ts": self._number(item.get("ts")),
                     "amount": self._number(item.get("amount")),
                     "note": str(item.get("note", ""))}
                    for item in (manual if isinstance(manual, list) else [])
                    if isinstance(item, dict)
                ]
                clean.setdefault(month, {})[day] = rec
        d["records"] = clean

    def _migrate(self):
        """配置升级迁移。

        v2（2026-10-19 最终口径，一次性强制迁移，用 model_v2_11h 标记防重跑）：
          - 日薪 = 月薪 ÷ 当月总天数（单休、周日也摊进分母）
          - 计时时段 = 每天 8:30-19:30 全程 11 小时（660 分钟）

        旧版字段（daily_salary + 连续 work_start/work_end）在此一并清理。
        """
        d = self.data
        if not d.get("model_v2_11h"):
            if "daily_salary" in d:
                try:
                    ms = self._number(d.get("daily_salary"), 7000.0 / 30) * 30.0
                except (TypeError, ValueError):
                    ms = 7000.0
                # 月薪按整数元取整：旧日薪 233.33×30=6999.9 → 7000
                d["monthly_salary"] = round(ms)
            d["salary_basis"] = "calendar"
            d["work_segments"] = [["08:30", "19:30"]]
            d["work_minutes_per_day"] = 660
            d["model_v2_11h"] = True
        if "work_segments" not in d:
            d["work_segments"] = [["08:30", "19:30"]]
        if "rest_weekdays" not in d:
            d["rest_weekdays"] = [6]
        if "salary_basis" not in d:
            d["salary_basis"] = "calendar"
        if "start_date" not in d:
            d["start_date"] = "2026-10-15"
        for old in ("daily_salary", "work_start", "work_end"):
            d.pop(old, None)

    @staticmethod
    def _atomic_write(path, content):
        tmp = None
        try:
            with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", delete=False,
                                             dir=os.path.dirname(os.path.abspath(path)),
                                             prefix=os.path.basename(path) + ".", suffix=".tmp") as f:
                tmp = f.name
                f.write(content)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, path)
        finally:
            if tmp and os.path.exists(tmp):
                os.unlink(tmp)

    def save(self) -> bool:
        """原子保存并保留上一份有效配置；失败时向调用方返回原因。"""
        try:
            content = json.dumps(self.data, ensure_ascii=False, indent=1, allow_nan=False)
            previous = None
            try:
                with open(self.path, "r", encoding="utf-8") as f:
                    previous = f.read()
            except FileNotFoundError:
                pass
            if content != previous:
                if previous is not None:
                    try:
                        valid = isinstance(json.loads(previous), dict)
                    except ValueError:
                        valid = False
                    if valid:
                        self._atomic_write(self.path + ".bak", previous)
                self._atomic_write(self.path, content)
            self.last_error = None
            return True
        except (OSError, ValueError, TypeError) as exc:
            self.last_error = str(exc)
            return False

    @staticmethod
    def today_str() -> str:
        return date.today().isoformat()

    @staticmethod
    def month_str() -> str:
        return date.today().strftime("%Y-%m")

    def day_record(self, day: str | None = None, create: bool = True):
        d = day or self.today_str()
        if create:
            recs = self.data.setdefault("records", {}).setdefault(d[:7], {})
        else:
            recs = self.data.get("records", {}).get(d[:7], {})
        rec = recs.get(d)
        if rec is None and create:
            rec = {"timed_minutes": 0.0, "manual": []}
            recs[d] = rec
        return rec

    @staticmethod
    def _parse_hm(s, default: int) -> int:
        try:
            h, m = str(s).split(":")
            h, m = int(h), int(m)
            if not (0 <= h < 24 and 0 <= m < 60):
                return default
            return h * 60 + m
        except (ValueError, AttributeError):
            return default

    def schedule_segments(self) -> list:
        """工作时段列表 [(start_min, end_min), ...]。"""
        segs = []
        raw = self.data.get("work_segments", [])
        for seg in (raw if isinstance(raw, list) else []):
            if not isinstance(seg, (list, tuple)) or len(seg) < 2:
                continue
            s = self._parse_hm(seg[0], -1)
            e = self._parse_hm(seg[1], -1)
            if 0 <= s < e:
                segs.append((s, e))
        merged = []
        for s, e in sorted(segs):
            if merged and s <= merged[-1][1]:
                merged[-1] = (merged[-1][0], max(merged[-1][1], e))
            else:
                merged.append((s, e))
        return merged

    def schedule_minutes(self) -> float:
        """自动排班每日总工时（分钟），重叠时段只计算一次。"""
        return float(sum(e - s for s, e in self.schedule_segments()))

    def schedule_summary(self) -> str:
        return " / ".join("{:02d}:{:02d}-{:02d}:{:02d}".format(s // 60, s % 60, e // 60, e % 60)
                          for s, e in self.schedule_segments())

    def in_work_window(self, now: float | None = None) -> bool:
        """当前是否在自动排班的工作时段内。手动模式（auto_schedule=False）恒为 True。

        休息日（默认周日）整日不工作；其余时段需落在某一段之内。
        """
        if not self.data.get("auto_schedule", True):
            return True
        t = datetime.now() if now is None else datetime.fromtimestamp(now)
        if not self._employed_on(t.date()):
            return False
        if t.weekday() in self.data.get("rest_weekdays", [6]):
            return False
        minutes = t.hour * 60 + t.minute + t.second / 60.0
        for s, e in self.schedule_segments():
            if s <= minutes < e:
                return True
        return False

    def cap(self) -> float:
        if self.data.get("auto_schedule", True):
            return self.schedule_minutes()
        try:
            v = float(self.data.get("work_minutes_per_day", 480))
        except (TypeError, ValueError):
            v = 480.0
        return v if v > 0 else 480.0

    @staticmethod
    def _workday_count(year: int, month: int, rest_weekdays: list) -> int:
        """当月非休息日（工作日）天数。"""
        ndays = calendar.monthrange(year, month)[1]
        count = 0
        for day in range(1, ndays + 1):
            if datetime(year, month, day).weekday() not in rest_weekdays:
                count += 1
        return count

    def _daily_divisor(self, today: date) -> int:
        """算日薪时的分母：按「当月工作日」或「当月总天数」。"""
        if self.data.get("salary_basis", "workdays") == "calendar":
            return calendar.monthrange(today.year, today.month)[1]
        return self._workday_count(today.year, today.month,
                                   self.data.get("rest_weekdays", [6]))

    def daily_salary(self, today: date | None = None) -> float:
        today = today or date.today()
        div = self._daily_divisor(today)
        if div <= 0:
            return 0.0
        try:
            monthly = float(self.data.get("monthly_salary", 0.0))
        except (TypeError, ValueError):
            monthly = 0.0
        return monthly / div

    def projected_month_total(self, today: date | None = None) -> float:
        """满勤预估：本月底能累计到多少（按入职日起算的在职天数）。

        calendar 口径：在职自然日 × 日薪（含周日带薪）
        workdays 口径：在职工作日 × 日薪
        月中入职时本月自然拿不满月薪，整月（如 11 月起）满勤 = 月薪。
        """
        today = today or date.today()
        daily = self.daily_salary(today)
        s = self._start_day_of_month(today)
        if self.data.get("salary_basis", "workdays") == "calendar":
            return round(daily * (calendar.monthrange(today.year, today.month)[1] - s + 1), 2)
        rest = set(self.data.get("rest_weekdays", [6]))
        wd = sum(1 for day in range(s, calendar.monthrange(today.year, today.month)[1] + 1)
                 if datetime(today.year, today.month, day).weekday() not in rest)
        return round(daily * wd, 2)

    def _start_day_of_month(self, today: date) -> int:
        """本月计薪起始日：入职日在本月则从入职日起算，否则从 1 号。"""
        sd = self._parse_date(self.data.get("start_date"))
        if sd and (sd.year, sd.month) > (today.year, today.month):
            return calendar.monthrange(today.year, today.month)[1] + 1
        if sd and sd.year == today.year and sd.month == today.month:
            return max(1, min(sd.day, calendar.monthrange(today.year, today.month)[1]))
        return 1

    def _employed_on(self, day: date) -> bool:
        start = self._parse_date(self.data.get("start_date"))
        return start is None or day >= start

    @staticmethod
    def _parse_date(v):
        try:
            return datetime.strptime(str(v), "%Y-%m-%d").date()
        except (TypeError, ValueError):
            return None

    def month_billed_days(self, today: date | None = None) -> int:
        """本月已计薪自然日天数：已过天数中 ≥ 计薪起始日 的部分（含今天）。"""
        today = today or date.today()
        s = self._start_day_of_month(today)
        return max(0, today.day - s + 1)

    def rest_pay_days(self, today: date | None = None) -> int:
        """本月已过、且没有计时收入的休息日天数（应带薪，从入职日起算）。"""
        today = today or date.today()
        if self.data.get("salary_basis", "workdays") != "calendar":
            return 0
        rest = set(self.data.get("rest_weekdays", [6]))
        if not rest:
            return 0
        s = self._start_day_of_month(today)
        records = self.month_days(today)
        count = 0
        for day in range(s, today.day + 1):
            t = datetime(today.year, today.month, day)
            if t.weekday() not in rest:
                continue
            rec = records.get(t.strftime("%Y-%m-%d"))
            if not rec or rec.get("timed_minutes", 0.0) <= 0:
                count += 1
        return count

    def month_rest_pay(self, today: date | None = None) -> float:
        """休息日带薪：单休也摊全月 → 休息日不上班也按日薪计入。"""
        return round(self.rest_pay_days(today) * self.daily_salary(today), 2)

    def per_minute(self, today: date | None = None) -> float:
        cap = self.cap()
        if cap <= 0:
            return 0.0
        return self.daily_salary(today) / cap

    def add_manual(self, amount: float, note: str = "") -> float:
        amount = float(amount)
        if not math.isfinite(amount) or round(amount, 2) <= 0:
            raise ValueError("金额必须为大于 0 的有限数字，且不少于 0.01 元")
        rec = self.day_record()
        rec.setdefault("manual", []).append(
            {"ts": time.time(), "amount": round(float(amount), 2), "note": note}
        )
        self.save()
        return self.day_income()

    def set_timed_minutes(self, minutes: float, day: str | None = None) -> float:
        minutes = max(0.0, min(self._number(minutes), self.cap()))
        self.day_record(day)["timed_minutes"] = minutes
        return minutes

    def scheduled_elapsed(self, now: datetime) -> float:
        """当天截至指定时间已过的排班分钟数。"""
        if not self._employed_on(now.date()) or now.weekday() in self.data.get("rest_weekdays", [6]):
            return 0.0
        nm = now.hour * 60 + now.minute + now.second / 60.0 + now.microsecond / 60000000.0
        return sum(max(0.0, min(nm, e) - s) for s, e in self.schedule_segments())

    def accrue_interval(self, start: float, end: float) -> float:
        """按日期拆分计时间隔，休眠和跨天也只累计排班内的交集。"""
        if end <= start:
            return 0.0
        cursor = datetime.fromtimestamp(start)
        until = datetime.fromtimestamp(end)
        added = 0.0
        automatic = self.data.get("auto_schedule", True)
        segments = self.schedule_segments()
        while cursor < until:
            midnight = datetime.combine(cursor.date() + timedelta(days=1), datetime.min.time())
            stop = min(until, midnight)
            minutes = 0.0
            if automatic:
                if self._employed_on(cursor.date()) and cursor.weekday() not in self.data.get("rest_weekdays", [6]):
                    base = datetime.combine(cursor.date(), datetime.min.time())
                    for s, e in segments:
                        lo = max(cursor, base + timedelta(minutes=s))
                        hi = min(stop, base + timedelta(minutes=e))
                        minutes += max(0.0, (hi - lo).total_seconds() / 60.0)
            else:
                minutes = (stop - cursor).total_seconds() / 60.0
            key = cursor.date().isoformat()
            rec = self.day_record(key, create=False)
            if minutes > 0 and not (automatic and rec and rec.get("paused")):
                previous = rec.get("timed_minutes", 0.0) if rec else 0.0
                added += self.set_timed_minutes(previous + minutes, key) - previous
            cursor = stop
        return added

    def backfill_today(self, now: datetime | None = None) -> float:
        """重启补算：当天计时窗口内已流逝、但程序未运行的时间也计入。

        日薪按 11h 时间窗走，中途退出/关机不该丢钱 → 每次启动先补齐当天应得工时。
        手动暂停（rec["paused"]=True）或手动计时模式下不补算，尊重用户意图。
        只增不减（已记录的计时分钟不倒退）。
        """
        if not self.data.get("auto_schedule", True):
            return 0.0
        now = now or datetime.now()
        day = now.date().isoformat()
        rec = self.day_record(day, create=False)
        if rec and rec.get("paused"):
            return 0.0
        excluded = self._number(rec.get("excluded_minutes")) if rec else 0.0
        minutes = min(max(0.0, self.scheduled_elapsed(now) - excluded), self.cap())
        existing = float(rec.get("timed_minutes", 0.0)) if rec else 0.0
        if minutes > existing + 0.01:
            self.set_timed_minutes(minutes, day)
            return minutes
        return 0.0

    def timed_income(self, day: str | None = None) -> float:
        rec = self.day_record(day, create=False)
        return (rec.get("timed_minutes", 0.0) if rec else 0.0) * self.per_minute(self._parse_date(day))

    def manual_income(self, day: str | None = None) -> float:
        rec = self.day_record(day, create=False)
        if not rec:
            return 0.0
        return sum(i.get("amount", 0.0) for i in rec.get("manual", []))

    def day_income(self, day: str | None = None) -> float:
        return round(self.timed_income(day) + self.manual_income(day), 2)

    # ---- 双口径统计（严格区分，不重复相加）----
    # 口径A 固定月薪累计：按当月自然日时间进度平均分摊，周日也照常累计
    # 口径B 工时折算：时薪 × 实际计时分钟（只算真正在计时的时间）

    def month_days_in_month(self, today: date | None = None) -> int:
        """当月自然日总数（自动识别 28/29/30/31，含闰年）。"""
        today = today or date.today()
        return calendar.monthrange(today.year, today.month)[1]

    def month_days_passed(self, today: date | None = None) -> int:
        """本月已过自然日天数（含今天）。"""
        today = today or date.today()
        return today.day

    def month_days_left(self, today: date | None = None) -> int:
        """本月剩余自然日天数。"""
        today = today or date.today()
        return self.month_days_in_month(today) - today.day

    def month_salary_progress(self, today: date | None = None) -> float:
        """口径A：固定月薪按自然日进度累计（周日也照常计入，从入职日起算）。"""
        today = today or date.today()
        try:
            monthly = float(self.data.get("monthly_salary", 0.0))
        except (TypeError, ValueError):
            monthly = 0.0
        if self.data.get("salary_basis") == "workdays":
            rest = self.data.get("rest_weekdays", [6])
            days = sum(date(today.year, today.month, n).weekday() not in rest
                       for n in range(self._start_day_of_month(today), today.day + 1))
            return self.daily_salary(today) * days
        return monthly / self.month_days_in_month(today) * self.month_billed_days(today)

    def month_manual_income(self) -> float:
        total = 0.0
        for rec in self.month_days().values():
            total += sum(i.get("amount", 0.0) for i in rec.get("manual", []))
        return total

    def month_work_income(self, today: date | None = None) -> float:
        """口径B：本月工时折算收入 = 累计计时分钟 × 时薪（不含周日/不计时时段）。"""
        return self.month_total_minutes(today) * self.per_minute(today)

    def month_income(self) -> float:
        """本月总收入 = 固定月薪进度累计 + 手动外快（工时折算单独展示，不重复相加）。"""
        return round(self.month_salary_progress() + self.month_manual_income(), 2)

    def actual_hours(self, minutes: float) -> float:
        """实际在岗工时（小时）：三段合计 8h/11h 基准折算。

        计时按 11h/天基准（8:30-19:30 全程），实际在岗为三段共 8h，
        两者同比例换算：在岗小时 = 计时分钟 × 8/11 ÷ 60。
        """
        return float(minutes) * 8.0 / 11.0 / 60.0

    def day_actual_hours(self) -> float:
        rec = self.day_record(create=False)
        return self.actual_hours(rec.get("timed_minutes", 0.0) if rec else 0.0)

    def month_actual_hours(self) -> float:
        return self.actual_hours(self.month_total_minutes())

    def month_days(self, today: date | None = None) -> dict:
        month = today.strftime("%Y-%m") if today else self.month_str()
        return self.data.get("records", {}).get(month, {})

    def hourly_rate(self, today: date | None = None) -> float:
        """时薪 = 日薪 ÷ 每日计时小时数（面板/设置统一用这一个口径）。"""
        cap = self.cap()
        if cap <= 0:
            return 0.0
        return self.daily_salary(today) / cap * 60.0

    def month_worked_days(self) -> int:
        """本月有计时或手动收入记录的天数（已工作天数）。"""
        count = 0
        for rec in self.month_days().values():
            if rec.get("timed_minutes", 0.0) > 0 or rec.get("manual"):
                count += 1
        return count

    def month_total_minutes(self, today: date | None = None) -> float:
        """本月累计计时分钟数。"""
        return float(sum(rec.get("timed_minutes", 0.0)
                         for rec in self.month_days(today).values()))


class DesktopPetApp:
    MINI, MINI_SIZE = 32, 32

    def __init__(self):
        self.data = PetData()
        self._lock_socket = self._ensure_single_instance()
        if self._lock_socket is None:
            return

        self.root = tk.Tk()
        self.root.title("桌面小组件")
        self.root.overrideredirect(True)
        self.root.attributes("-topmost", True)
        self.root.configure(bg=MAGENTA)
        self.root.attributes("-transparentcolor", MAGENTA)

        _setup_fonts(self.root)
        apply_theme(self.root)
        self._size_factor = {"s": 0.85, "m": 1.0, "l": 1.2}.get(
            self.data.data.get("pet_size", "m"), 1.0)
        self.W = int(190 * self._size_factor)
        self.H = int(175 * self._size_factor)
        self._sprites = self._scale_sprites(self._load_sprites(), self._size_factor)

        sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        pos = self.data.data.get("window_pos") or [sw - 70, sh - 150]
        self.root.geometry("{}x{}+{}+{}".format(self.MINI_SIZE, self.MINI_SIZE, int(pos[0]), int(pos[1])))

        self.canvas = tk.Canvas(
            self.root, width=self.MINI_SIZE, height=self.MINI_SIZE, bg=MAGENTA, highlightthickness=0
        )
        self.canvas.pack()

        # 运行状态
        self.mini = bool(self.data.data.get("mini_mode", True))
        if self.data.first_run:
            self.mini = False  # 首次启动用完整形态做引导
        self.hidden = False
        self.hover = False
        self.working = False
        self.session_start = 0.0
        self.base_minutes = 0.0
        self.frame = 0
        self.blink_next = time.time() + random.uniform(2.0, 5.0)
        self.blink_until = 0.0
        self.hop_until = 0.0
        # 随机动作状态机：spout 喷水 / tail 摆尾 / happy 开心
        self._action = None          # "spout" | "tail" | "happy"
        self._action_until = 0.0
        self._next_spout = time.time() + random.uniform(8, 20)
        self._next_tail = time.time() + random.uniform(4, 10)
        self.bubble_text = None
        self.bubble_until = 0.0
        self.panel = None
        self._tip = None
        self._drag = None
        self._moved = False
        self._today = self.data.today_str()
        self._last_activity = time.time()
        self._closing = False
        self._hotkey_down = False
        self._hidden_windows = []
        self._hidden_grab = None
        self._last_accrual = time.time()
        self._last_monotonic = time.monotonic()
        self._last_save = time.monotonic()
        self._last_panel_refresh = 0.0
        self._hotkey_combo = HOTKEYS.get(self.data.data.get("hotkey"), HOTKEYS["Ctrl+Q"])
        self._last_in_win = None
        self._manual_pause = False

        self._var_top = tk.BooleanVar(value=True)
        self._bind_events()
        self._build_menu()
        self._resize()

        if self.data.first_run:
            self.show_bubble("我是你的小鲸鱼~\n老板键 Ctrl+Q 一键隐身\n双击看收入 · 单击聊聊天 · 右键有菜单", 6.0)
        else:
            if self.data.data.get("auto_schedule") and self.data.in_work_window():
                status = "自动排班计时中"
            elif self.data.data.get("auto_schedule"):
                segs = self.data.schedule_segments()
                first = segs[0][0] // 60 if segs else 8
                status = "休息中，明早 {} 点自动开工".format(first)
            else:
                status = "右键可开始计时"
            self.show_bubble("今日 {}\n{}\n（老板键 {} 隐身）".format(
                _fmt(self.data.day_income()), status, self.data.data.get("hotkey")), 3.5)

        self._poll_hotkey()
        # 重启补算：当天窗口内已流逝但程序未运行的时间（中途退出/关机）自动补齐
        backfilled = self.data.backfill_today()
        if backfilled > 0.5:
            self._save_data()
            self.show_bubble("已自动补算 {} 分钟\n今日 {}".format(
                int(round(backfilled)), _fmt(self.data.day_income())), 4.0)
        if self.data.load_warning:
            self.show_bubble(self.data.load_warning, 6.0)
        self._tick()

    @staticmethod
    def _load_sprites() -> dict:
        """加载预渲染小鲸鱼帧（render_whale.py 生成）；缺失时返回空走矢量回退。"""
        sprites = {}
        names = ["idle0", "idle1", "blink", "happy", "sleepy", "off",
                 "tail0", "tail1", "tail2",
                 "spout0", "spout1", "spout2", "spout3"]
        for n in names:
            try:
                sprites[n] = tk.PhotoImage(
                    file=os.path.join(BUNDLE_DIR, "whale_{}.png".format(n)))
            except tk.TclError:
                return {}
        return sprites

    @staticmethod
    def _scale_sprites(sprites: dict, factor: float) -> dict:
        """使用 Tk 缩放并裁去取整留白，使帧尺寸始终与画布一致。"""
        if abs(factor - 1.0) < 0.02:
            return sprites
        z = 6
        sub = max(2, int(round(z / factor)))
        out = {}
        for k, ph in sprites.items():
            try:
                scaled = ph.zoom(z, z).subsample(sub, sub)
                width, height = int(ph.width() * factor), int(ph.height() * factor)
                out[k] = tk.PhotoImage(master=ph.tk, width=width, height=height)
                out[k].tk.call(str(out[k]), "copy", str(scaled), "-from", 0, 0, width, height)
            except tk.TclError:
                out[k] = ph
        return out

    # ---------- 单实例 ----------
    def _ensure_single_instance(self):
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            s.bind(("127.0.0.1", SINGLE_INSTANCE_PORT))
            s.listen(1)
            return s
        except OSError:
            s.close()
            messagebox.showinfo("赚账宠", "桌宠已经在运行啦。\n按 {} 可以隐藏 / 唤回。".format(
                self.data.data.get("hotkey", "Ctrl+Q")))
            return None

    # ---------- 事件 ----------
    def _bind_events(self):
        c = self.canvas
        c.bind("<ButtonPress-1>", self._on_press)
        c.bind("<B1-Motion>", self._on_drag)
        c.bind("<ButtonRelease-1>", self._on_release)
        c.bind("<Double-Button-1>", self._on_double_click)
        c.bind("<Button-3>", self._on_right_click)
        c.bind("<Enter>", lambda e: self._set_hover(True))
        c.bind("<Leave>", lambda e: self._set_hover(False))

    def _set_hover(self, on: bool):
        self.hover = on
        self._last_activity = time.time()
        self.canvas.configure(cursor="hand2" if on else "")
        try:
            self.root.attributes("-alpha", 1.0 if on else 0.78)
        except tk.TclError:
            pass
        if not self.hidden:
            self._draw(time.time())

    def _on_press(self, e):
        self._last_activity = time.time()
        self._drag = (e.x_root - self.root.winfo_x(), e.y_root - self.root.winfo_y())
        self._press_origin = (e.x_root, e.y_root)
        self._moved = False

    def _on_drag(self, e):
        if not self._drag:
            return
        # 允许点击时的轻微手抖；越过阈值后始终按拖动处理。
        if not self._moved:
            px, py = self._press_origin
            if max(abs(e.x_root - px), abs(e.y_root - py)) < 4:
                return
            self._moved = True
            self.canvas.configure(cursor="fleur")
            if self._tip is not None:
                self._tip.hide()
        dx, dy = self._drag
        nx, ny = e.x_root - dx, e.y_root - dy
        self.root.geometry("+{}+{}".format(nx, ny))

    def _on_release(self, e):
        self._last_activity = time.time()
        if self._drag and self._moved:
            self._place_pet()
            self.data.data["window_pos"] = [self.root.winfo_x(), self.root.winfo_y()]
            self._save_data()
        elif self._drag:
            if self.mini:
                self._set_mini(False)
            else:
                self._poke()
        self._drag = None
        self.canvas.configure(cursor="hand2" if self.hover else "")

    def _on_double_click(self, e):
        self._drag = None
        if self._tip is not None:
            self._tip.hide()
        self.open_panel()

    def _poke(self):
        now = time.time()
        self.hop_until = now + 0.4 if self.data.data.get("animate") else 0.0
        self._action, self._action_until = "happy", now + 0.8
        t = datetime.now()
        if t.weekday() == 6:
            quote = SUNDAY_QUOTE
        elif self.working or self.data.in_work_window():
            quote = random.choice(WORK_QUOTES)
        else:
            quote = random.choice(OFF_QUOTES)
        self.show_bubble(quote + "\n今日已赚 " + _fmt(self.data.day_income()), 3.0)
        if not self.hidden:
            self._draw(now)

    def _on_right_click(self, e):
        self.menu.entryconfigure(1, label="暂停计时" if self.working else "开始今天的工作",
                                 command=self._pause_work if self.working else self._start_work)
        try:
            self.menu.tk_popup(e.x_root, e.y_root)
        finally:
            self.menu.grab_release()

    def _build_menu(self):
        m = tk.Menu(self.root, tearoff=0, font=(FONT, 11))
        m.add_command(label="展开 / 收起小点", command=lambda: self._set_mini(not self.mini))
        m.add_command(label="暂停计时" if self.working else "开始今天的工作",
                      command=self._pause_work if self.working else self._start_work)
        m.add_command(label="记一笔…", command=self.open_add_money)
        m.add_command(label="收入面板", command=self.open_panel)
        m.add_command(label="设置…", command=self.open_settings)
        m.add_separator()
        m.add_command(label="立即隐身（老板键）", command=self._toggle_hidden)
        m.add_separator()
        m.add_command(label="退出", command=self.quit)
        self.menu = m

    # ---------- 形态切换 ----------
    def _resize(self):
        if self.mini:
            self.canvas.config(width=self.MINI_SIZE, height=self.MINI_SIZE)
            self.root.geometry("{}x{}".format(self.MINI_SIZE, self.MINI_SIZE))
        else:
            self.canvas.config(width=self.W, height=self.H)
            self.root.geometry("{}x{}".format(self.W, self.H))
        self._place_pet()
        if not self.hidden:
            self._draw(time.time())

    def _place_pet(self, x=None, y=None):
        """切换形态、启动或松开拖动时，保留在当前显示器工作区内。"""
        self.root.update_idletasks()
        left, top, right, bottom = _work_area(self.root)
        width, height = (self.MINI_SIZE, self.MINI_SIZE) if self.mini else (self.W, self.H)
        x = self.root.winfo_x() if x is None else x
        y = self.root.winfo_y() if y is None else y
        x = max(left, min(int(x), right - width))
        y = max(top, min(int(y), bottom - height))
        # 显式的 + 前缀让副屏负坐标按绝对位置解释。
        self.root.geometry("+{}+{}".format(x, y))
        self.root.update_idletasks()

    def _set_mini(self, mini: bool):
        if mini == self.mini:
            return
        # 保持窗口中心不变
        cx = self.root.winfo_x() + (self.MINI_SIZE if self.mini else self.W) / 2
        cy = self.root.winfo_y() + (self.MINI_SIZE if self.mini else self.H) / 2
        self.mini = mini
        self.data.data["mini_mode"] = mini
        self._resize()
        w = self.MINI_SIZE if mini else self.W
        h = self.MINI_SIZE if mini else self.H
        self._place_pet(cx - w / 2, cy - h / 2)
        if self._tip is not None:
            self._tip.hide()
        self.data.data["window_pos"] = [self.root.winfo_x(), self.root.winfo_y()]
        self._save_data()

    # ---------- 隐身 ----------
    def _toggle_hidden(self):
        if self.hidden:
            # 静默唤回，不弹任何提示（避免暴露）
            self.root.deiconify()
            self.root.lift()
            self.hidden = False
            self._last_activity = time.time()
            for window in self._hidden_windows:
                if window.winfo_exists():
                    window.deiconify()
                    window.lift()
            self._hidden_windows = []
            if self._hidden_grab is not None and self._hidden_grab.winfo_exists():
                self._hidden_grab.grab_set()
            self._hidden_grab = None
        else:
            self._hidden_windows = [w for w in self.root.winfo_children()
                                    if isinstance(w, tk.Toplevel) and w.state() != "withdrawn"
                                    and w is not self._tip]
            self._hidden_grab = self.root.grab_current()
            if self._hidden_grab is not None:
                self._hidden_grab.grab_release()
            for window in self._hidden_windows:
                window.withdraw()
            self.root.withdraw()
            self.hidden = True
            self.bubble_text = None
            self.bubble_until = 0.0
            if self._tip is not None:
                self._tip.hide()

    def _poll_hotkey(self):
        """由 Tk 主线程检查当前快捷键，避免后台线程访问已销毁的窗口。"""
        if self._closing:
            return
        try:
            user32 = ctypes.windll.user32
            mods, vk = self._hotkey_combo
            pressed = (all(user32.GetAsyncKeyState(m) & 0x8000 for m in mods)
                       and bool(user32.GetAsyncKeyState(vk) & 0x8000))
            if pressed and not self._hotkey_down:
                self._toggle_hidden()
            self._hotkey_down = pressed
        except (AttributeError, OSError):
            pass
        self._hotkey_timer = self.root.after(50, self._poll_hotkey)

    def _save_data(self):
        if self.data.save():
            self._last_save = time.monotonic()
            return True
        self.show_bubble("保存失败，数据仍在内存中\n请检查目录权限或磁盘空间", 5.0)
        return False

    # ---------- 计时 ----------
    def _start_work(self, announce: bool = True):
        if self.working:
            return
        now = time.time()
        if self.data.data.get("auto_schedule", True) and not self.data.in_work_window(now):
            if announce:
                self.show_bubble("当前不在计时时段内\n可在设置中关闭自动排班后手动计时", 3.0)
            return
        self._manual_pause = False
        rec = self.data.day_record()
        resumed = bool(rec.pop("paused", False))
        existing = float(rec.get("timed_minutes", 0.0)) if rec else 0.0
        if resumed and self.data.data.get("auto_schedule", True):
            rec["excluded_minutes"] = max(0.0, self.data.scheduled_elapsed(datetime.fromtimestamp(now)) - existing)
        if existing >= self.data.cap():
            if announce:
                self.show_bubble("今天的工时已经满了，好好休息", 3.0)
            self.working = False
            return
        self.base_minutes = existing  # 恢复当天已有计时，重启/暂停不丢
        self.session_start = time.time()
        self._last_accrual = now
        self._last_monotonic = time.monotonic()
        self.working = True
        if resumed:
            self._save_data()
        if announce:
            self.show_bubble("开始计时\n每分钟 " + _fmt(self.data.per_minute()), 3.0)

    def _pause_work(self):
        if not self.working:
            return
        self._accrue(time.time())
        self.working = False
        self._manual_pause = True
        rec = self.data.day_record()
        rec["paused"] = True  # 持久化：重启后不自动补算/重启，尊重暂停意图
        self._save_data()
        self.show_bubble("已暂停\n今日 " + _fmt(self.data.day_income()), 2.5)

    def _auto_schedule_update(self):
        """自动排班：到点自动开工 / 收工。手动暂停后当日内不再自动重启。"""
        if not self.data.data.get("auto_schedule", True):
            return
        rec = self.data.day_record(create=False)
        paused_today = bool(rec and rec.get("paused"))
        in_win = self.data.in_work_window()
        if in_win != self._last_in_win:
            self._last_in_win = in_win
            self._manual_pause = False
        if in_win and not self.working and not self._manual_pause and not paused_today:
            if self.base_minutes < self.data.cap():
                self._start_work(announce=False)
                self.show_bubble("到点自动开工\n每分钟 " + _fmt(self.data.per_minute()), 4.0)
        elif not in_win and self.working:
            # 自动收工不写入手动暂停标记，下一时段仍可继续。
            self.working = False
            self._save_data()
            self.show_bubble("到点自动收工\n今日 " + _fmt(self.data.day_income()), 4.0)

    def _accrue(self, now: float):
        monotonic = time.monotonic()
        if self.data.data.get("auto_schedule", True):
            self.data.accrue_interval(self._last_accrual, now)
        elif self.working:
            elapsed = max(0.0, monotonic - self._last_monotonic)
            self.data.accrue_interval(now - elapsed, now)
        self._last_accrual = now
        self._last_monotonic = monotonic
        rec = self.data.day_record(create=False)
        self.base_minutes = rec.get("timed_minutes", 0.0) if rec else 0.0
        if self.working and self.base_minutes >= self.data.cap():
            self.working = False
            self._save_data()
            self.show_bubble("今天的目标工时已完成\n今日 " + _fmt(self.data.day_income()), 4.0)
        if monotonic - self._last_save >= 30:
            self._save_data()
            self._last_save = monotonic

    def _check_new_day(self):
        today = self.data.today_str()
        if today != self._today:
            self._save_data()
            self._today = today
            rec = self.data.day_record(create=False)
            self.base_minutes = rec.get("timed_minutes", 0.0) if rec else 0.0
            self._manual_pause = False
            if self.data.data.get("auto_schedule", True):
                self.working = False
            self._last_in_win = None
            self.show_bubble("新的一天，从赚米开始", 3.0)

    # ---------- 主循环 ----------
    def _tick(self):
        if self._closing:
            return
        self.frame += 1
        now = time.time()
        self._accrue(now)
        self._check_new_day()
        self._auto_schedule_update()
        if now >= self.blink_next:
            self.blink_until = now + 0.14
            self.blink_next = now + random.uniform(2.5, 5.5)
        self._update_actions(now)
        self._auto_hide_check(now)
        if not self.hidden:
            self._draw(now)
            if time.monotonic() - self._last_panel_refresh >= 1:
                self._refresh_panel()
                self._last_panel_refresh = time.monotonic()
        self._tick_timer = self.root.after(self._tick_delay(now), self._tick)

    def _tick_delay(self, now):
        active = (not self.mini and (self.data.data.get("animate") or self._action
                                    or now < self.hop_until))
        return 100 if not self.hidden and active else 1000

    def _auto_hide_check(self, now: float):
        """闲置 5 分钟自动收起小点（可在设置关闭）。"""
        if not self.data.data.get("auto_hide") or self.mini or self.hidden:
            return
        if now - self._last_activity > 300:
            self._set_mini(True)
            self.show_bubble("闲置太久，小鲸鱼先收起来啦\n右键可再展开", 3.0)
            self._last_activity = now

    def _update_actions(self, now: float):
        """随机动作调度：喷水 / 摆尾，制造陪伴感。"""
        if self._action and now >= self._action_until:
            self._action = None
        if self.hidden or self.mini or not self.data.data.get("animate"):
            return
        if self._action:
            return
        if self._mood() == "off":
            return  # 休息时保留安静的呼吸，不被随机喷水打断。
        if now >= self._next_spout:
            self._action, self._action_until = "spout", now + 0.8
            self._next_spout = now + random.uniform(10, 25)
        elif now >= self._next_tail:
            self._action, self._action_until = "tail", now + 0.6
            self._next_tail = now + random.uniform(6, 14)

    # ---------- 绘制 ----------
    def _mood(self) -> str:
        """表情状态：work 开心 / off 疲惫（收工后）/ idle 平静。"""
        if self.working:
            return "work"
        if self.data.data.get("auto_schedule") and not self.data.in_work_window():
            return "off"
        return "idle"

    def _draw(self, now: float):
        c = self.canvas
        c.delete("all")
        dy = 0.0
        if self.mini:
            if self.working and self.data.data.get("animate"):
                dy = -abs(math.sin(now * 5.0)) * 2  # 迷你形态也有轻微活跃感
        elif self.data.data.get("animate"):
            dy = -abs(math.sin(now * 5.0)) * 3 if self.working else math.sin(now * 1.8) * 1.5
        if self.data.data.get("animate") and now < self.hop_until:
            dy += -math.sin((self.hop_until - now) / 0.4 * math.pi) * 6
        if self.mini:
            self._draw_mini(c, dy)
        else:
            self._draw_whale(c, dy, now)
            if self.data.data.get("show_plaque"):
                self._draw_plaque(c)

    # ---------- 小鲸鱼绘制 ----------
    def _whale_key(self, now: float) -> str:
        """根据动作状态机 + 心情 + 眨眼选当前帧。"""
        if not self.data.data.get("animate") and self._action != "happy":
            return "happy" if self.working else ("off" if self._mood() == "off" else "idle0")
        if self._action == "spout":
            f = int((self._action_until - now) / 0.2)  # 0.8s -> 0..3
            return "spout{}".format(max(0, min(3, 3 - f)))
        if self._action == "tail":
            f = (0, 1, 2, 1)[int(now * 8) % 4]
            return "tail{}".format(f)
        if self._action == "happy" or (self.working and self.hover):
            return "happy"
        mood = self._mood()
        if now < self.blink_until and mood != "off":
            return "blink"
        if mood == "work":
            return "tail{}".format((0, 1, 2, 1)[int(now * 2.5) % 4])
        if mood == "off":
            return "off"
        return "idle{}".format(int(now / 1.2) % 2)

    def _draw_whale(self, c, dy: float, now: float):
        if not self._sprites:
            self._draw_whale_legacy(c, dy)
            return
        key = self._whale_key(now)
        sprites = self._sprites
        with_plaque = self.data.data.get("show_plaque")
        if with_plaque:
            # 收入牌使用紧凑贴图；保留顶部喷水空间，避免整体上移裁掉水花。
            if getattr(self, "_plaque_sprite_source", None) is not self._sprites:
                self._plaque_sprites = self._scale_sprites(self._sprites, 6/7)
                self._plaque_sprite_source = self._sprites
            sprites = self._plaque_sprites
        ph = sprites.get(key) or sprites.get("idle0")
        x = (self.W - ph.width()) / 2
        y = 0 if with_plaque else self.H - ph.height()
        c.create_image(x, y + dy,
                       image=ph, anchor="nw", tags="whale")
        # 困倦 Zzz（下班休息且非动画帧时偶发）
        if (self.data.data.get("animate") and self._mood() == "off"
                and self._action is None):
            fx, fy = self.W - 24 * self._size_factor, self.H - 120 * self._size_factor
            c.create_text(fx, fy + math.sin(now * 1.1) * 2, text="z", font=(FONT, -12),
                          fill="#8FA6BE", anchor="center")

    def _draw_bubble(self, c):
        lines = self.bubble_text.split("\n")
        w, lh = 150, 18
        h = 10 + len(lines) * lh
        c.create_oval(10, 2, 10 + w, 2 + h, fill="#FFFFFF", outline="#D3D1C7", width=1)
        c.create_polygon([(76, h), (88, h), (82, h + 7)], fill="#FFFFFF", outline="")
        for i, line in enumerate(lines):
            c.create_text(10 + w / 2, 12 + i * lh, text=line, font=(FONT, 11),
                          fill=C_TEXT, anchor="center")

    def _draw_mini(self, c, dy: float = 0.0):
        hover = self.hover
        fill = "#9CCBEE" if hover else "#8FBEE4"   # 迷你小鲸鱼蓝点
        pad = -1 if hover else 0  # 悬停时微微放大
        # 小尾鳍
        c.create_polygon(23, 13 + dy, 30, 8 + dy, 29, 16 + dy,
                         30, 22 + dy, 23, 19 + dy,
                      fill="#7FB0DC", outline="#5E92C2", width=1)
        # 圆点本体
        c.create_oval(2 + pad, 4 + pad + dy, 27 - pad, 29 - pad + dy,
                      fill=fill, outline="#5E92C2", width=1)
        # 当日完成度进度环（贴在圆点边缘，从正上方顺时针走）
        rec = self.data.day_record(create=False)
        timed = rec.get("timed_minutes", 0.0) if rec else 0.0
        p = max(0.0, min(1.0, timed / max(1, self.data.cap())))
        if p > 0:
            c.create_arc(3, 5 + dy, 26, 28 + dy, start=90, extent=-359.9 * p,
                         outline=UI_ACCENT, width=2, style="arc")
        # 高光 + 小眼睛
        c.create_oval(5, 8 + dy, 10, 12 + dy, fill="#DFF0FC", outline="")
        c.create_oval(9, 12 + dy, 11, 14 + dy, fill="#2E4A66", outline="")
        c.create_oval(17, 12 + dy, 19, 14 + dy, fill="#2E4A66", outline="")
        if self.data.data.get("show_mini_amount", True):
            amount = self.data.day_income()
            if amount >= 1e8:
                txt = "¥{:g}亿".format(round(amount / 1e8, 1))
            elif amount >= 1e4:
                txt = "¥{:g}万".format(round(amount / 1e4, 1))
            elif amount >= 1000:
                txt = "¥{:g}千".format(round(amount / 1000, 1))
            else:
                txt = _fmt_int(amount)
            if getattr(self, "_mini_font_key", None) != txt:
                self._mini_font_key = txt
                self._mini_font = tkfont.Font(family=FONT, size=-9)
                if self._mini_font.measure(txt) > 22:
                    self._mini_font.configure(size=-7)
                if self._mini_font.measure(txt) > 22:
                    txt = "¥…"
                self._mini_font_text = txt
            f = self._mini_font
            c.create_text(14.5, 21 + dy, text=self._mini_font_text,
                           font=f, fill="#2E4A66", anchor="center")

    def _draw_whale_legacy(self, c, dy: float):
        """贴图缺失时的矢量简笔鲸鱼回退。"""
        W, H = self.W, self.H
        s = self._size_factor
        bx0, by0 = int(W * 0.08), int(H * 0.32)
        bx1, by1 = int(W * 0.82), int(H * 0.97)
        c.create_oval(bx0, by0 + dy, bx1, by1 + dy,
                      fill="#84BAE9", outline="#3E6FA0", width=2)
        c.create_oval(int(W * 0.22), int(H * 0.60) + dy,
                      int(W * 0.66), int(H * 0.92) + dy,
                      fill="#F6FBFF", outline="")
        # 尾鳍
        c.create_oval(bx1 - 6, int(H * 0.42) + dy, bx1 + 26 * s, int(H * 0.72) + dy,
                      fill="#68A4DA", outline="#3E6FA0", width=2)
        # 眼睛 + 高光
        for ex in (int(W * 0.30), int(W * 0.54)):
            c.create_oval(ex, int(H * 0.44) + dy, ex + 12 * s, int(H * 0.44) + 12 * s + dy,
                          fill=C_DARK, outline="")
            c.create_oval(ex + 2, int(H * 0.44) + 2 + dy, ex + 6, int(H * 0.44) + 6 + dy,
                          fill="#FFFFFF", outline="")
        # 腮红 / 嘴 / 喷水孔
        c.create_oval(int(W * 0.18), int(H * 0.55) + dy, int(W * 0.30), int(H * 0.62) + dy,
                      fill="#F4C5D8", outline="")
        c.create_oval(int(W * 0.62), int(H * 0.55) + dy, int(W * 0.74), int(H * 0.62) + dy,
                      fill="#F4C5D8", outline="")
        c.create_arc(int(W * 0.44), int(H * 0.52) + dy, int(W * 0.56), int(H * 0.62) + dy,
                     start=25, extent=130, style="arc", fill=C_DARK, width=2)
        c.create_oval(int(W * 0.46), int(H * 0.20) + dy, int(W * 0.54), int(H * 0.28) + dy,
                      fill="#68A4DA", outline="#3E6FA0", width=1)

    def _draw_plaque(self, c):
        s = self.W / 190
        left, right = 12 * s, self.W - 12 * s
        top, bottom = self.H - 46 * s, self.H - 3 * s
        radius = 8 * s
        c.create_polygon(left + radius, top, right - radius, top, right, top,
                         right, top + radius, right, bottom - radius, right, bottom,
                         right - radius, bottom, left + radius, bottom, left, bottom,
                         left, bottom - radius, left, top + radius, left, top,
                         smooth=True, splinesteps=12, fill=UI_CARD, outline=UI_BORDER, width=1,
                         tags="plaque")
        text = "今日 " + _fmt(self.data.day_income())
        font_key = (text, self.W, float(self.root.tk.call("tk", "scaling")))
        if getattr(self, "_plaque_font_key", None) != font_key:
            self._plaque_font = tkfont.Font(family=FONT, size=-max(9, int(13 * s)), weight="bold")
            while abs(self._plaque_font.cget("size")) > 8 and self._plaque_font.measure(text) > right-left-12:
                self._plaque_font.configure(size=self._plaque_font.cget("size") + 1)
            self._plaque_font_key = font_key
        c.create_text(self.W / 2, top + 12 * s, text=text,
                      font=self._plaque_font, fill=UI_TEXT, anchor="center", tags="plaque")
        rec = self.data.day_record(create=False)
        timed = rec.get("timed_minutes", 0.0) if rec else 0.0
        p = max(0.0, min(1.0, timed / max(1, self.data.cap())))
        x0, x1, y = left + 10 * s, right - 10 * s, top + 24 * s
        c.create_line(x0, y, x1, y, fill=UI_BORDER, width=3, capstyle="round", tags="plaque")
        if p > 0:
            c.create_line(x0, y, x0 + (x1 - x0) * p, y, fill=UI_ACCENT,
                           width=3, capstyle="round", tags="plaque")
        c.create_text(self.W / 2, top + 35 * s, text="本月 " + _fmt(self.data.month_income()),
                      font=(FONT, -max(8, int(10 * s))), fill=UI_MUTED,
                      anchor="center", tags="plaque")

    def show_bubble(self, text: str, seconds: float = 3.0):
        self.bubble_text = text
        self.bubble_until = time.time() + seconds
        if not self.hidden:
            # 独立气泡自动换行，避免多行提示盖住鲸鱼或超出小画布。
            if self._tip is None:
                self._tip = _BubbleTip(self)
            x = self.root.winfo_x() + (self.MINI_SIZE if self.mini else self.W) / 2
            y = self.root.winfo_y()
            self._tip.show(text, seconds, x, y)
        elif self._tip is not None:
            self._tip.hide()

    # ---------- 面板 ----------
    def open_panel(self):
        if self.panel is not None and self.panel.winfo_exists():
            self.panel.deiconify()
            self.panel.lift()
            self.panel.focus_force()
            return
        p = self.panel = tk.Toplevel(self.root)
        p.title("收入面板 · 小鲸鱼")
        p.attributes("-topmost", True)
        p.configure(bg=UI_BG)
        p.protocol("WM_DELETE_WINDOW", self._close_panel)
        p.bind("<Escape>", lambda e: self._close_panel())
        p.bind("<Control-comma>", lambda e: self.open_settings())
        header = tk.Frame(p, bg=UI_BG)
        header.pack(fill="x", padx=22, pady=(18, 12))
        tk.Label(header, text="我的赚账本", font=(FONT, 19, "bold"), bg=UI_BG, fg=UI_TEXT).pack(side="left")
        self._status_badge = tk.Label(header, text="", font=(FONT, 10), padx=10, pady=5,
                                      bg="#E5EFF8", fg=UI_ACCENT)
        self._status_badge.pack(side="right")

        # 操作固定在底部，内容在各自页面内滚动。
        footer = tk.Frame(p, bg=UI_CARD, padx=20, pady=12, highlightthickness=1,
                          highlightbackground=UI_BORDER)
        footer.pack(side="bottom", fill="x")
        self._status = tk.Label(footer, text="", font=(FONT, 9), bg=UI_CARD, fg=UI_MUTED,
                                anchor="w", justify="left", wraplength=510)
        self._status.pack(fill="x", pady=(0, 9))
        self._status.bind("<Configure>", lambda e: self._status.configure(wraplength=max(100, e.width)))
        actions = tk.Frame(footer, bg=UI_CARD)
        actions.pack(fill="x")
        _FlatButton(actions, "＋ 记一笔", self.open_add_money, primary=True).pack(side="left")
        self._work_button = _FlatButton(actions, "暂停计时", self._toggle_work)
        self._work_button.pack(side="left", padx=8)
        _FlatButton(actions, "设置", self.open_settings).pack(side="right")

        self._panel_tabs = ttk.Notebook(p, style="Whale.TNotebook")
        self._panel_tabs.pack(fill="both", expand=True, padx=18, pady=(0, 8))
        self._overview = ScrollFrame(self._panel_tabs)
        self._records_page = ScrollFrame(self._panel_tabs)
        self._panel_tabs.add(self._overview, text="收入概览")
        self._panel_tabs.add(self._records_page, text="日历与明细")
        self._panel_tabs.bind("<<NotebookTabChanged>>", lambda e: self._refresh_panel())
        overview = self._overview.content
        hero = tk.Frame(overview, bg="#E7F1FA", padx=20, pady=18)
        hero.pack(fill="x", padx=2, pady=(0, 14))
        tk.Label(hero, text="本月累计收入", font=(FONT, 11), bg="#E7F1FA", fg=UI_ACCENT).pack(anchor="w")
        self._lbl_month = tk.Label(hero, text="", font=(FONT, 31, "bold"), bg="#E7F1FA", fg="#235C85")
        self._lbl_month.pack(anchor="w", pady=(3, 4))
        self._lbl_month_head = tk.Label(hero, text="", font=(FONT, 10), bg="#E7F1FA", fg=UI_MUTED)
        self._lbl_month_head.pack(anchor="w")
        self._lbl_month_head2 = tk.Label(hero, text="", font=(FONT, 9), bg="#E7F1FA", fg=UI_MUTED)
        self._lbl_month_head2.pack(anchor="w", pady=(6, 0))
        cards = tk.Frame(overview, bg=UI_BG)
        cards.pack(fill="x", pady=(0, 14))
        self._lbl_today = self._card(cards, "今日计时＋外快", UI_ACCENT, 0)
        self._lbl_extra = self._card(cards, "本月外快", UI_ORANGE, 1)
        self._lbl_rate = self._card(cards, "当前时薪", UI_TEXT, 2)
        for i in range(3):
            cards.columnconfigure(i, weight=1, uniform="stats")
        progress = ui_section(overview, "这个月，慢慢攒")
        self._lbl_prog2 = tk.Label(progress, text="", font=(FONT, 10), bg=UI_CARD, fg=UI_TEXT,
                                   anchor="w", justify="left", wraplength=450)
        self._lbl_prog2.pack(fill="x", pady=(8, 0))
        self._prog = tk.Canvas(progress, width=440, height=20, bg=UI_CARD, highlightthickness=0)
        self._prog.pack(fill="x", pady=(5, 0))
        self._lbl_prog3 = tk.Label(progress, text="", font=(FONT, 9), bg=UI_CARD, fg=UI_MUTED,
                                   anchor="w", justify="left", wraplength=450)
        self._lbl_prog3.pack(fill="x", pady=(5, 0))
        work = ui_section(overview, "今天的工时")
        self._lbl_work1 = tk.Label(work, text="", font=(FONT, 12, "bold"), bg=UI_CARD, fg=UI_TEXT,
                                   anchor="w", justify="left", wraplength=450)
        self._lbl_work1.pack(fill="x", pady=(8, 4))
        self._lbl_work2 = tk.Label(work, text="", font=(FONT, 9), bg=UI_CARD, fg=UI_MUTED,
                                   anchor="w", justify="left", wraplength=450)
        self._lbl_work2.pack(fill="x")
        trend = ui_section(overview, "每日计时收入", "仅含工时折算与手动外快，不重复加上固定月薪。")
        self._chart = tk.Canvas(trend, width=440, height=154, bg=UI_CARD, highlightthickness=0)
        self._chart.pack(fill="x")
        for label in (self._lbl_prog2, self._lbl_prog3, self._lbl_work1, self._lbl_work2):
            label.bind("<Configure>", lambda e, lb=label: lb.configure(wraplength=max(100, e.width)))
        self._prog.bind("<Configure>", lambda e: self._draw_progress(*self._progress_values))
        self._chart.bind("<Configure>", lambda e: self._draw_chart())

        records = self._records_page.content
        cal = ui_section(records, "本月日历", "蓝圈是今天，圆点表示有记录；点击日期查看收入。")
        self._cal = tk.Canvas(cal, width=440, height=212, bg=UI_CARD, highlightthickness=0)
        self._cal.pack(fill="x")
        self._cal.bind("<Configure>", lambda e: self._draw_calendar())
        self._cal.bind("<Button-1>", self._calendar_click)
        self._cal.configure(cursor="hand2")
        detail = ui_section(records, "每日明细", "计时与外快分列展示；选择记录查看当日备注。")
        columns = ("day", "hours", "timed", "manual")
        self._list = ttk.Treeview(detail, columns=columns, show="headings", height=6,
                                   style="Whale.Treeview", selectmode="browse")
        for key, title, width, anchor in (("day", "日期", 65, "w"), ("hours", "计时(h)", 75, "e"),
                                         ("timed", "计时收入", 130, "e"), ("manual", "外快", 110, "e")):
            self._list.heading(key, text=title, anchor=anchor)
            self._list.column(key, width=width, minwidth=50, anchor=anchor)
        self._list.pack(side="left", fill="both", expand=True, pady=(4, 0))
        sb = ttk.Scrollbar(detail, orient="vertical", command=self._list.yview, style="Whale.Vertical.TScrollbar")
        sb.pack(side="right", fill="y")
        self._list.configure(yscrollcommand=sb.set)
        self._list.bind("<<TreeviewSelect>>", self._show_day_detail)
        self._day_detail = tk.Label(records, text="", font=(FONT, 10), bg=UI_BG, fg=UI_MUTED,
                                    justify="left", anchor="w", wraplength=470, padx=6, pady=8)
        self._day_detail.pack(fill="x")
        self._day_detail.bind("<Configure>", lambda e: self._day_detail.configure(wraplength=max(100, e.width-12)))
        self._record_rows = {}
        self._selected_day = None
        self._progress_values = (0, 0, 0)
        self._overview.bind_content()
        self._records_page.bind_content()
        fit_window(p, self.root, 590, 720)
        p.bind("<Control-1>", lambda e: self._panel_tabs.select(0))
        p.bind("<Control-2>", lambda e: self._panel_tabs.select(1))
        self._refresh_panel()

    def _toggle_work(self):
        if self.working:
            self._pause_work()
        else:
            self._start_work()
        self._refresh_panel()

    def _show_day_detail(self, event=None):
        selected = self._list.selection()
        if selected:
            self._selected_day = selected[0]
        day = self._selected_day
        if not day:
            self._day_detail.configure(text="本月还没有计时记录，开始工作后会显示在这里。" if not self._record_rows
                                       else "选择一条记录，查看当天的收入与备注。")
            return
        rec = self.data.day_record(day, create=False) or {}
        notes = [str(item.get("note", "")).strip() for item in rec.get("manual", [])]
        note = "；".join(n for n in notes if n)
        text = "{}  ·  计时 {}  ·  外快 {}".format(day, _fmt(self.data.timed_income(day)),
                                                          _fmt(self.data.manual_income(day)))
        self._day_detail.configure(text=text + ("\n备注：" + note[:240] if note else "\n当天没有额外备注。"))

    def _select_calendar_day(self, day):
        self._selected_day = day
        self._list.selection_remove(*self._list.selection())
        if self._list.exists(day):
            self._list.selection_set(day)
            self._list.see(day)
        self._show_day_detail()

    def _calendar_click(self, event):
        cell = max(280, self._cal.winfo_width()) / 7
        row, col = int((event.y - 25) // 35), int(event.x // cell)
        weeks = calendar.Calendar(firstweekday=0).monthdayscalendar(date.today().year, date.today().month)
        if 0 <= row < len(weeks) and 0 <= col < 7 and weeks[row][col]:
            self._select_calendar_day(date.today().replace(day=weeks[row][col]).isoformat())


    def _card(self, parent, title: str, color: str, col: int):
        f = tk.Frame(parent, bg=UI_CARD, highlightthickness=1, highlightbackground=UI_BORDER)
        f.grid(row=0, column=col, sticky="nsew", padx=(2 if col == 0 else 5, 2), pady=0)
        tk.Label(f, text=title, font=(FONT, 9), bg=UI_CARD, fg=UI_MUTED).pack(anchor="w", padx=12, pady=(12, 4))
        label = tk.Label(f, text="", font=(FONT, 14, "bold"), bg=UI_CARD, fg=color)
        label.pack(anchor="w", padx=12, pady=(0, 12))
        return label


    def _close_panel(self):
        if self.panel is not None:
            self.panel.destroy()
            self.panel = None

    def _refresh_panel(self):
        if self.panel is None or not self.panel.winfo_exists():
            return
        today, d = date.today(), self.data
        monthly = float(d.data.get("monthly_salary", 0) or 0)
        prog_amt = d.month_salary_progress(today)
        pct = min(1.0, prog_amt / monthly) if monthly > 0 else 0.0
        self._lbl_today.config(text=_fmt(d.day_income()))
        self._lbl_month.config(text=_fmt(d.month_income()))
        self._lbl_extra.config(text=_fmt(d.month_manual_income()))
        self._lbl_rate.config(text="{:.2f}/h".format(d.hourly_rate(today)))
        self._lbl_month_head.config(text="固定月薪进度 {}  ＋  外快 {}".format(_fmt(prog_amt), _fmt(d.month_manual_income())))
        self._lbl_month_head2.config(text="{} 年 {} 月  ·  已过 {} / {} 天  ·  在职 {} 天".format(
            today.year, today.month, today.day, d.month_days_in_month(today), d.month_billed_days(today)))
        basis = "按自然日，休息日带薪" if d.data.get("salary_basis") == "calendar" else "按工作日，休息日不计薪"
        self._lbl_prog2.config(text="月薪目标 {}  ·  已累计 {:.1f}%".format(_fmt_int(monthly), pct * 100))
        self._progress_values = (pct, prog_amt, monthly)
        self._draw_progress(*self._progress_values)
        self._lbl_prog3.config(text="{}\n日薪 {}  ·  工时折算 {} 仅供参考".format(basis, _fmt(d.daily_salary(today)), _fmt(d.month_work_income())))
        rec = d.day_record(create=False) or {}
        timed = rec.get("timed_minutes", 0)
        self._lbl_work1.config(text="今日在岗 {} / 8 小时   ·   计时完成 {:.0f}%".format(
            _h(d.day_actual_hours()), min(100, timed / d.cap() * 100)))
        self._lbl_work2.config(text="计时基准 {:g}h/天  ·  本月累计在岗 {}h\n排班 {}".format(
            d.cap() / 60, _h(d.month_actual_hours()), d.schedule_summary()))
        if self.working:
            badge, color = "● 计时中", "#317B68"
        elif rec.get("paused"):
            badge, color = "Ⅱ 已暂停", "#956B29"
        elif timed >= d.cap():
            badge, color = "今日已完成", UI_ACCENT
        else:
            badge, color = "休息中", UI_MUTED
        self._status_badge.config(text=badge, fg=color)
        self._work_button.config(text="暂停计时" if self.working else "继续计时" if rec.get("paused") else "开始计时")
        mode = "自动排班" if d.data.get("auto_schedule") else "手动计时"
        self._status.config(text="{}  ·  {} 隐身 / 唤回  ·  Esc 关闭面板".format(mode, d.data.get("hotkey")))
        if self.panel.state() == "withdrawn":
            return
        self._draw_chart()
        rows = {}
        for day, record in sorted(d.month_days().items()):
            rows[day] = (day[5:], _h(record.get("timed_minutes", 0) / 60),
                         _fmt(d.timed_income(day)), _fmt(d.manual_income(day)))
        if rows != self._record_rows:
            view = self._list.yview()
            for key in set(self._record_rows) - set(rows):
                self._list.delete(key)
            for index, (day, values) in enumerate(rows.items()):
                if self._list.exists(day):
                    if self._record_rows.get(day) != values:
                        self._list.item(day, values=values)
                    self._list.move(day, "", index)
                else:
                    self._list.insert("", index, iid=day, values=values)
            self._record_rows = rows
            if view:
                self._list.yview_moveto(view[0])
        self._show_day_detail()
        self._draw_calendar()


    def _draw_progress(self, pct: float, got: float, monthly: float):
        c = self._prog
        c.delete("all")
        width = max(100, c.winfo_width()) - 12
        c.create_line(6, 10, 6 + width, 10, fill="#DFE8F1", width=7, capstyle="round")
        if pct > 0:
            c.create_line(6, 10, 6 + width * min(1, pct), 10, fill=UI_ACCENT, width=7, capstyle="round")


    def _draw_calendar(self):
        c = self._cal
        c.delete("all")
        today, d = date.today(), self.data
        rest = d.data.get("rest_weekdays", [6])
        width = max(280, c.winfo_width())
        cell = width / 7
        weeks = calendar.Calendar(firstweekday=0).monthdayscalendar(today.year, today.month)
        c.configure(height=30 + len(weeks) * 35)
        for col, title in enumerate("一二三四五六日"):
            c.create_text((col + .5) * cell, 12, text=title, font=(FONT, 9),
                          fill="#A97756" if col in rest else UI_MUTED)
        for row, week in enumerate(weeks):
            for col, day in enumerate(week):
                if not day:
                    continue
                x, y = (col + .5) * cell, 42 + row * 35
                key = today.replace(day=day).isoformat()
                tag = "day_{}".format(day)
                if day == today.day:
                    c.create_oval(x-13, y-13, x+13, y+13, fill=UI_ACCENT, outline="", tags=tag)
                color = "#FFFFFF" if day == today.day else "#A7B4C0" if day > today.day else "#A97756" if col in rest else UI_TEXT
                c.create_text(x, y, text=str(day), font=(FONT, 10), fill=color, tags=tag)
                if key in d.month_days():
                    c.create_oval(x-2, y+15, x+2, y+19, fill=UI_ACCENT, outline="", tags=tag)


    def _draw_chart(self):
        c = self._chart
        c.delete("all")
        width, height = max(280, c.winfo_width()), 154
        today = date.today()
        count = calendar.monthrange(today.year, today.month)[1]
        values = [self.data.day_income(today.replace(day=n).isoformat()) for n in range(1, count+1)]
        if not any(values):
            c.create_text(width/2, height/2, text="还没有记录，今天开始慢慢攒。", font=(FONT, 10), fill=UI_MUTED)
            return
        peak = max(values)
        left, right, base, ceiling = 62, width-12, height-26, 22
        c.create_text(0, 0, text="元", font=(FONT, 9), fill=UI_MUTED, anchor="nw")
        for factor in (0, .5, 1):
            y = base - factor * (base-ceiling)
            c.create_line(left, y, right, y, fill=UI_BORDER)
            c.create_text(left-8, y, text="{:,.0f}".format(peak*factor), font=(FONT, 8), fill=UI_MUTED, anchor="e")
        step = (right-left)/count
        for index, value in enumerate(values):
            x = left + (index+.5)*step
            if value > 0:
                c.create_rectangle(x-step*.3, base-value/peak*(base-ceiling), x+step*.3, base,
                                   fill=UI_ACCENT if index+1 == today.day else "#B5D2E9", outline="")
        for day in sorted({1, 10, 20, count}):
            c.create_text(left+(day-.5)*step, base+14, text=str(day), font=(FONT, 9), fill=UI_MUTED)


    # ---------- 对话框 ----------
    def open_add_money(self):
        dlg = _AddMoneyDialog(self)
        if dlg.result:
            amount, note = dlg.result
            self.data.add_manual(amount, note)
            if self.data.last_error:
                messagebox.showwarning("保存失败", self.data.last_error, parent=self.root)
            self.show_bubble("记一笔 {}\n今日 {}".format(_fmt(amount), _fmt(self.data.day_income())), 3.0)
            self._refresh_panel()

    def open_settings(self):
        dlg = _SettingsDialog(self)
        if dlg.saved:
            self._hotkey_combo = HOTKEYS.get(self.data.data.get("hotkey"), HOTKEYS["Ctrl+Q"])
            self._hotkey_down = False
            factor = {"s": 0.85, "m": 1.0, "l": 1.2}[self.data.data["pet_size"]]
            if factor != self._size_factor:
                self._size_factor = factor
                self.W, self.H = int(190 * factor), int(175 * factor)
                self._sprites = self._scale_sprites(self._load_sprites(), factor)
            self._set_mini(self.data.data["mini_mode"])
            self._resize()
            self._refresh_panel()
            self._auto_schedule_update()
            self.show_bubble("每分钟 {}\n设置已保存".format(_fmt(self.data.per_minute())), 2.5)

    # ---------- 退出 ----------
    def quit(self):
        self._accrue(time.time())
        self.data.data["window_pos"] = [self.root.winfo_x(), self.root.winfo_y()]
        if not self._save_data() and not messagebox.askyesno(
                "保存失败", "数据尚未保存：{}\n仍要退出吗？".format(self.data.last_error), parent=self.root):
            return
        self._closing = True
        self.working = False
        for name in ("_hotkey_timer", "_tick_timer"):
            timer = getattr(self, name, None)
            if timer is not None:
                self.root.after_cancel(timer)
        if self._tip is not None:
            self._tip.destroy()
        self._lock_socket.close()
        self.root.destroy()


class _BubbleTip(tk.Toplevel):
    """独立气泡小窗：mini 形态太小，用它在小点上方显示提示。"""

    def __init__(self, app: "DesktopPetApp"):
        super().__init__(app.root)
        self.app = app
        self.overrideredirect(True)
        self.attributes("-topmost", True)
        self.configure(bg="#FFFFFF")
        self.withdraw()
        self.label = tk.Label(self, text="", font=(FONT, 11), bg="#FFFFFF",
                              fg=UI_TEXT, justify="left", padx=14, pady=10, wraplength=290,
                              highlightthickness=1, highlightbackground=UI_BORDER)
        self.label.pack()
        self._timer = None

    def show(self, text: str, seconds: float, x: int, y: int):
        left, top, right, bottom = _work_area(self.app.root)
        self.label.config(text=text, wraplength=min(290, max(120, right-left-48)))
        self.update_idletasks()
        w = max(60, self.winfo_reqwidth())
        h = self.winfo_reqheight()
        x = max(left+4, min(int(x - w / 2), right-w-4))
        y = int(y-h-10) if y-h-10 >= top else int(y + self.app.root.winfo_height()+10)
        y = max(top+4, min(y, bottom-h-4))
        self.geometry("{:+d}{:+d}".format(x, y))
        self.deiconify()
        self.lift()
        if self._timer:
            self.after_cancel(self._timer)
        self._timer = self.after(int(seconds * 1000), self.hide)

    def hide(self):
        try:
            if self._timer is not None:
                self.after_cancel(self._timer)
                self._timer = None
            self.withdraw()
        except tk.TclError:
            pass

    def destroy(self):
        self.hide()
        super().destroy()


class _FlatButton(tk.Button):
    """支持 Tab、空格和回车的原生扁平按钮。"""

    def __init__(self, parent, text, command, primary=False, **kw):
        self._bg = UI_ACCENT if primary else "#E9EFF5"
        self._bg_hover = UI_ACCENT_D if primary else "#DCE7F1"
        fg = "#FFFFFF" if primary else UI_TEXT
        super().__init__(parent, text=text, command=command, font=(FONT, 10),
                         bg=self._bg, fg=fg, activebackground=self._bg_hover, activeforeground=fg,
                         relief="flat", bd=0, padx=14, pady=8, cursor="hand2",
                         highlightthickness=1, highlightbackground=self._bg, highlightcolor=UI_ACCENT,
                         takefocus=True, **kw)
        self.bind("<Enter>", lambda e: self.config(bg=self._bg_hover))
        self.bind("<Leave>", lambda e: self.config(bg=self._bg))
        self.bind("<Return>", lambda e: (self.invoke(), "break")[-1])



def _mk_entry(parent, width):
    """美化版输入框：扁平 + 细边框 + 聚焦高亮。"""
    return tk.Entry(parent, width=width, font=(FONT, 11), relief="flat",
                    highlightthickness=1, highlightbackground=UI_BORDER,
                    highlightcolor=UI_ACCENT, bg="#FFFFFF", fg=UI_TEXT,
                    insertbackground=UI_TEXT)


class _AddMoneyDialog(tk.Toplevel):
    def __init__(self, app: "DesktopPetApp"):
        super().__init__(app.root)
        self.app, self.result = app, None
        self.title("记一笔 · 小鲸鱼")
        self.attributes("-topmost", True)
        self.resizable(False, False)
        self.configure(bg=UI_BG)
        self.transient(app.root)
        f = tk.Frame(self, bg=UI_BG, padx=24, pady=20)
        f.pack(fill="both", expand=True)
        tk.Label(f, text="今天又多赚了一点", font=(FONT, 17, "bold"), bg=UI_BG, fg=UI_TEXT).pack(anchor="w")
        tk.Label(f, text="奖金、兼职、零花钱，都可以记在这里。", font=(FONT, 10), bg=UI_BG, fg=UI_MUTED).pack(anchor="w", pady=(6, 20))
        tk.Label(f, text="金额（元）", font=(FONT, 10), bg=UI_BG, fg=UI_TEXT).pack(anchor="w")
        self._amount = _mk_entry(f, 24)
        self._amount.configure(font=(FONT, 22))
        self._amount.pack(fill="x", ipady=9, pady=(6, 12))
        shortcuts = tk.Frame(f, bg=UI_BG)
        shortcuts.pack(fill="x", pady=(0, 16))
        for value in (10, 50, 100, 200):
            _FlatButton(shortcuts, "＋{}".format(value), lambda n=value: self._set_amount(n)).pack(side="left", padx=(0, 6))
        tk.Label(f, text="备注（可选）", font=(FONT, 10), bg=UI_BG, fg=UI_TEXT).pack(anchor="w")
        self._note = _mk_entry(f, 24)
        self._note.pack(fill="x", ipady=8, pady=(6, 20))
        buttons = tk.Frame(f, bg=UI_BG)
        buttons.pack(fill="x")
        _FlatButton(buttons, "记下这笔收入", self._ok, primary=True).pack(side="right")
        _FlatButton(buttons, "取消", self.destroy).pack(side="right", padx=8)
        self.bind("<Return>", lambda e: self._ok())
        self.bind("<Escape>", lambda e: self.destroy())
        fit_window(self, app.root, 440, 440)
        self._amount.focus_force()
        self.grab_set()
        self.wait_window(self)

    def _set_amount(self, amount):
        raw = self._amount.get().strip()
        try:
            current = float(raw) if raw else 0
            if not math.isfinite(current):
                current = 0
        except ValueError:
            current = 0
        self._amount.delete(0, "end")
        self._amount.insert(0, "{:g}".format(max(0, current) + amount))
        self._amount.focus_set()


    def _ok(self):
        raw = self._amount.get().strip()
        try:
            v = float(raw)
        except ValueError:
            messagebox.showwarning("赚账宠", "请输入正确的金额数字", parent=self)
            return
        if not math.isfinite(v) or round(v, 2) <= 0:
            messagebox.showwarning("赚账宠", "金额必须为大于 0 的有限数字，且不少于 0.01 元", parent=self)
            return
        self.result = (round(v, 2), self._note.get().strip())
        self.destroy()


class _SettingsDialog(tk.Toplevel):
    SIZE_OPTIONS = [("小", "s"), ("中（默认）", "m"), ("大", "l")]
    REST_OPTIONS = [
        ("仅周日休息", [6]),
        ("周六、周日都休息", [5, 6]),
        ("不休息（全周上班）", []),
    ]
    BASIS_OPTIONS = [
        ("自然日分摊（休息日带薪）", "calendar"),
        ("工作日分摊（排除休息日）", "workdays"),
    ]

    def __init__(self, app: "DesktopPetApp"):
        super().__init__(app.root)
        self.app, self.saved = app, False
        self.title("设置 · 小鲸鱼")
        self.attributes("-topmost", True)
        self.configure(bg=UI_BG)
        self.transient(app.root)
        d = app.data.data
        header = tk.Frame(self, bg=UI_BG, padx=22, pady=18)
        header.pack(fill="x")
        tk.Label(header, text="让小鲸鱼更懂你", font=(FONT, 18, "bold"), bg=UI_BG, fg=UI_TEXT).pack(anchor="w")
        tk.Label(header, text="薪资、排班和陪伴方式，都在这里调整。", font=(FONT, 10), bg=UI_BG, fg=UI_MUTED).pack(anchor="w", pady=(5, 0))
        footer = tk.Frame(self, bg=UI_CARD, padx=20, pady=12, highlightthickness=1, highlightbackground=UI_BORDER)
        footer.pack(side="bottom", fill="x")
        self._preview = tk.Label(footer, text="", font=(FONT, 10), bg=UI_CARD, fg=UI_ACCENT, anchor="w", justify="left", wraplength=490)
        self._preview.pack(fill="x", pady=(0, 10))
        self._preview.bind("<Configure>", lambda e: self._preview.configure(wraplength=max(100, e.width)))
        buttons = tk.Frame(footer, bg=UI_CARD)
        buttons.pack(fill="x")
        tk.Label(buttons, text="保存后立即生效", font=(FONT, 9), bg=UI_CARD, fg=UI_MUTED).pack(side="left")
        self._save_button = _FlatButton(buttons, "保存设置", self._save, primary=True)
        self._save_button.pack(side="right")
        _FlatButton(buttons, "取消", self.destroy).pack(side="right", padx=8)
        self._tabs = ttk.Notebook(self, style="Whale.TNotebook")
        self._tabs.pack(fill="both", expand=True, padx=18, pady=(0, 8))
        self._salary_page, self._display_page = ScrollFrame(self._tabs), ScrollFrame(self._tabs)
        self._tabs.add(self._salary_page, text="薪资与排班")
        self._tabs.add(self._display_page, text="外观与操作")
        salary = ui_section(self._salary_page.content, "薪资规则", "固定月薪与工时折算分别展示，收入不会重复相加。")
        f = tk.Frame(salary, bg=UI_CARD)
        f.pack(fill="x", pady=(6, 0))
        f.columnconfigure(1, weight=1)
        def label(parent, text, row):
            tk.Label(parent, text=text, font=(FONT, 10), bg=UI_CARD, fg=UI_TEXT).grid(row=row, column=0, sticky="w", padx=(0, 16), pady=9)
        label(f, "税前月薪（元）", 0)
        self._salary = _mk_entry(f, 18)
        self._salary.insert(0, str(d.get("monthly_salary", 7000)))
        self._salary.grid(row=0, column=1, sticky="ew", ipady=7)
        label(f, "计薪起始日", 1)
        self._start = _mk_entry(f, 18)
        self._start.insert(0, str(d.get("start_date", "2026-10-15")))
        self._start.grid(row=1, column=1, sticky="ew", ipady=7)
        label(f, "日薪分摊方式", 2)
        self._basis = ttk.Combobox(f, state="readonly", width=24, style="Whale.TCombobox", values=[t for t, _ in self.BASIS_OPTIONS])
        self._basis.current(next((i for i, (_, v) in enumerate(self.BASIS_OPTIONS) if v == d.get("salary_basis")), 0))
        self._basis.grid(row=2, column=1, sticky="ew", pady=4)
        label(f, "每周休息日", 3)
        rest = d.get("rest_weekdays", [6])
        self.REST_OPTIONS = list(type(self).REST_OPTIONS)
        if not any(v == rest for _, v in self.REST_OPTIONS):
            self.REST_OPTIONS.append(("自定义：" + "、".join("周" + "一二三四五六日"[i] for i in rest), list(rest)))
        self._rest = ttk.Combobox(f, state="readonly", width=24, style="Whale.TCombobox", values=[t for t, _ in self.REST_OPTIONS])
        self._rest.current(next(i for i, (_, v) in enumerate(self.REST_OPTIONS) if v == rest))
        self._rest.grid(row=3, column=1, sticky="ew", pady=4)
        # 宽窗口并排，窄窗口或高 DPI 时自动上下排布。
        form_fields = []
        for row, control in enumerate((self._salary, self._start, self._basis, self._rest)):
            caption = next(w for w in f.grid_slaves(row=row, column=0) if isinstance(w, tk.Label))
            form_fields.append((caption, control))
        self._form_stacked = None
        def reflow_form(event):
            stacked = event.width < int(350 * self.tk.call("tk", "scaling"))
            if self._form_stacked == stacked:
                return
            self._form_stacked = stacked
            for row, (caption, control) in enumerate(form_fields):
                caption.grid_configure(row=row*2 if stacked else row, column=0,
                                       columnspan=2 if stacked else 1, pady=(8, 4) if stacked else 9)
                control.grid_configure(row=row*2+1 if stacked else row, column=0 if stacked else 1,
                                       columnspan=2 if stacked else 1, pady=(0, 6) if stacked else 4)
        f.bind("<Configure>", reflow_form)
        schedule = ui_section(self._salary_page.content, "每天的计时时段", "填写 HH:MM；最多三段，可留空。连续排班包含午休，分段排班仅累计所填时段。")
        presets = tk.Frame(schedule, bg=UI_CARD)
        presets.pack(fill="x", pady=(0, 10))
        _FlatButton(presets, "连续 11 小时", lambda: self._set_schedule_preset([("08:30", "19:30")])).pack(side="left")
        _FlatButton(presets, "三段共 8 小时", lambda: self._set_schedule_preset([("08:30", "11:00"), ("13:00", "16:30"), ("17:30", "19:30")])).pack(side="left", padx=8)
        times = tk.Frame(schedule, bg=UI_CARD)
        times.pack(fill="x")
        times.columnconfigure(1, weight=1)
        self._seg_s, self._seg_e = [], []
        segments = d.get("work_segments", [["08:30", "19:30"]])
        for i in range(3):
            start, end = segments[i] if i < len(segments) else ("", "")
            label(times, "时段 {}".format(i+1), i)
            row = tk.Frame(times, bg=UI_CARD)
            row.grid(row=i, column=1, sticky="ew", pady=4)
            row.columnconfigure((0, 2), weight=1)
            a, b = _mk_entry(row, 8), _mk_entry(row, 8)
            a.insert(0, start)
            b.insert(0, end)
            a.grid(row=0, column=0, sticky="ew", ipady=6)
            tk.Label(row, text="—", font=(FONT, 10), bg=UI_CARD, fg=UI_MUTED).grid(row=0, column=1, padx=8)
            b.grid(row=0, column=2, sticky="ew", ipady=6)
            self._seg_s.append(a)
            self._seg_e.append(b)
        self._v_mini = tk.BooleanVar(master=self, value=d.get("mini_mode", True))
        self._v_amt = tk.BooleanVar(master=self, value=d.get("show_mini_amount", True))
        self._v_plaque = tk.BooleanVar(master=self, value=d.get("show_plaque", False))
        self._v_anim = tk.BooleanVar(master=self, value=d.get("animate", False))
        self._v_auto = tk.BooleanVar(master=self, value=d.get("auto_schedule", True))
        self._v_hide = tk.BooleanVar(master=self, value=d.get("auto_hide", False))
        def check(parent, text, var):
            tk.Checkbutton(parent, text=text, variable=var, font=(FONT, 10), bg=UI_CARD, fg=UI_TEXT,
                           activebackground=UI_CARD, activeforeground=UI_TEXT, selectcolor="#EDF4FC",
                           highlightthickness=0, anchor="w", takefocus=True).pack(fill="x", pady=6)
        check(schedule, "到点自动开工 / 收工", self._v_auto)
        display = ui_section(self._display_page.content, "小鲸鱼的样子", "喜欢安静陪伴，可以关闭动画；需要低调时就收成小点。")
        for text, var in (("默认收成迷你小点", self._v_mini), ("小点内显示今日收入", self._v_amt),
                          ("显示收入牌", self._v_plaque), ("开启动画（呼吸 / 摆尾）", self._v_anim)):
            check(display, text, var)
        sizing = tk.Frame(display, bg=UI_CARD)
        sizing.pack(fill="x", pady=(10, 0))
        sizing.columnconfigure(1, weight=1)
        label(sizing, "桌宠大小", 0)
        self._size = ttk.Combobox(sizing, state="readonly", width=18, style="Whale.TCombobox", values=[t for t, _ in self.SIZE_OPTIONS])
        self._size.current(next((i for i, (_, v) in enumerate(self.SIZE_OPTIONS) if v == d.get("pet_size")), 1))
        self._size.grid(row=0, column=1, sticky="ew")
        controls = ui_section(self._display_page.content, "低调陪伴", "老板键会一起收起桌宠、面板和设置窗口，再按一次即可唤回。")
        check(controls, "闲置 5 分钟后自动收成小点", self._v_hide)
        hotkeys = tk.Frame(controls, bg=UI_CARD)
        hotkeys.pack(fill="x", pady=(8, 0))
        hotkeys.columnconfigure(1, weight=1)
        label(hotkeys, "老板键", 0)
        self._hotkey = ttk.Combobox(hotkeys, state="readonly", width=18, style="Whale.TCombobox", values=list(HOTKEYS))
        self._hotkey.set(d.get("hotkey", "Ctrl+Q"))
        self._hotkey.grid(row=0, column=1, sticky="ew")
        ui_section(self._display_page.content, "数据保存在本机", "widget.cfg 与程序在同一目录；widget.cfg.bak 保留上次有效配置。设置修改只在点击保存后写入。")
        for entry in [self._salary, self._start] + self._seg_s + self._seg_e:
            entry.bind("<KeyRelease>", self._update_preview)
        self._basis.bind("<<ComboboxSelected>>", self._update_preview)
        self._rest.bind("<<ComboboxSelected>>", self._update_preview)
        self._salary_page.bind_content()
        self._display_page.bind_content()
        self.bind("<Escape>", lambda e: self.destroy())
        self.bind("<Control-Return>", lambda e: self._save())
        self._update_preview()
        fit_window(self, app.root, 600, 710)
        self.grab_set()
        self._salary.focus_set()
        self.wait_window(self)

    def _set_schedule_preset(self, segments):
        for i, (a, b) in enumerate(zip(self._seg_s, self._seg_e)):
            start, end = segments[i] if i < len(segments) else ("", "")
            a.delete(0, "end")
            b.delete(0, "end")
            a.insert(0, start)
            b.insert(0, end)
        self._update_preview()

    def _update_preview(self, event=None):
        try:
            salary = float(self._salary.get())
            if not math.isfinite(salary) or salary <= 0:
                raise ValueError
            segments = []
            for a, b in zip(self._seg_s, self._seg_e):
                if not a.get().strip() and not b.get().strip():
                    continue
                start, end = self._parse_hm(a.get()), self._parse_hm(b.get())
                if start >= end:
                    raise ValueError
                segments.append((start, end))
            segments.sort()
            if not segments or any(a[1] > b[0] for a, b in zip(segments, segments[1:])):
                raise ValueError
            if PetData._parse_date(self._start.get()) is None:
                raise ValueError
            preview = PetData.__new__(PetData)
            preview.data = dict(self.app.data.data)
            preview.data.update(monthly_salary=salary, start_date=self._start.get(),
                                salary_basis=self.BASIS_OPTIONS[self._basis.current()][1],
                                rest_weekdays=self.REST_OPTIONS[self._rest.current()][1],
                                work_minutes_per_day=sum(b-a for a, b in segments),
                                work_segments=[["{:02d}:{:02d}".format(a//60, a%60), "{:02d}:{:02d}".format(b//60, b%60)] for a, b in segments])
            self._preview.config(text="预览  日薪 {}   ·   时薪 {}/h\n每天计时 {:g} 小时   ·   本月满勤 {}".format(
                _fmt(preview.daily_salary()), _fmt(preview.hourly_rate()), preview.cap()/60, _fmt(preview.projected_month_total())), fg=UI_ACCENT)
        except (ValueError, TypeError, IndexError):
            self._preview.config(text="填好月薪、日期与时段，即可预览日薪和时薪。", fg=UI_MUTED)


    @staticmethod
    def _parse_hm(s):
        parts = s.strip().split(":")
        if len(parts) != 2:
            raise ValueError
        h, m = int(parts[0]), int(parts[1])
        if not (0 <= h < 24 and 0 <= m < 60):
            raise ValueError
        return h * 60 + m

    def _save(self):
        try:
            salary = float(self._salary.get().strip())
        except ValueError:
            messagebox.showwarning("赚账宠", "月薪必须是数字", parent=self)
            return
        if not math.isfinite(salary) or salary <= 0:
            messagebox.showwarning("赚账宠", "月薪必须为大于 0 的有限数字", parent=self)
            return

        start_v = self._start.get().strip()
        if PetData._parse_date(start_v) is None:
            messagebox.showwarning("赚账宠", "入职日期格式应为 YYYY-MM-DD\n例如 2026-10-15", parent=self)
            return

        rest = self.REST_OPTIONS[self._rest.current()][1]

        segs = []
        for s_e, e_e in zip(self._seg_s, self._seg_e):
            sv, ev = s_e.get().strip(), e_e.get().strip()
            if not sv and not ev:
                continue
            if not sv or not ev:
                messagebox.showwarning("赚账宠", "时段需要同时填写开始和结束时间", parent=self)
                return
            try:
                s, e = self._parse_hm(sv), self._parse_hm(ev)
            except ValueError:
                messagebox.showwarning("赚账宠", "时间格式应为 HH:MM，例如 08:30", parent=self)
                return
            if s >= e:
                messagebox.showwarning("赚账宠", "每个时段的结束时间要晚于开始时间", parent=self)
                return
            segs.append(["{:02d}:{:02d}".format(s // 60, s % 60),
                         "{:02d}:{:02d}".format(e // 60, e % 60)])
        if not segs:
            messagebox.showwarning("赚账宠", "请至少填写一个工作时段", parent=self)
            return

        segs.sort()
        if any(self._parse_hm(a[1]) > self._parse_hm(b[0]) for a, b in zip(segs, segs[1:])):
            messagebox.showwarning("赚账宠", "工作时段不能重叠，请调整后再保存", parent=self)
            return

        self.app._accrue(time.time())
        d = self.app.data.data
        previous = deepcopy(d)
        d["monthly_salary"] = round(salary, 2)
        d["start_date"] = start_v
        d["salary_basis"] = self.BASIS_OPTIONS[self._basis.current()][1]
        d["rest_weekdays"] = rest
        d["work_segments"] = segs
        d["work_minutes_per_day"] = int(sum(
            self._parse_hm(e) - self._parse_hm(s) for s, e in segs))
        d["mini_mode"] = self._v_mini.get()
        d["show_mini_amount"] = self._v_amt.get()
        d["show_plaque"] = self._v_plaque.get()
        d["animate"] = self._v_anim.get()
        d["auto_schedule"] = self._v_auto.get()
        d["auto_hide"] = self._v_hide.get()
        d["pet_size"] = self.SIZE_OPTIONS[self._size.current()][1]
        d["hotkey"] = self._hotkey.get()
        self.app.data.set_timed_minutes(self.app.base_minutes)
        if not self.app.data.save():
            d.clear()
            d.update(previous)
            messagebox.showwarning("保存失败", self.app.data.last_error, parent=self)
            return
        self.saved = True
        self.destroy()


def main():
    app = DesktopPetApp()
    if app._lock_socket is None:
        return
    app.root.mainloop()


if __name__ == "__main__":
    main()
