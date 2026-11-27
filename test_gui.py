# -*- coding: utf-8 -*-
"""真实 Tk 窗口冒烟测试：WHALE_GUI_TESTS=1 时启用，使用独立临时配置。"""
import os
from pathlib import Path
import tempfile
import time
import tkinter as tk
import unittest
from datetime import date
from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import patch

from desktop_pet import DesktopPetApp, PetData, _SettingsDialog, _AddMoneyDialog, _FlatButton
from pet_ui import fit_window


@unittest.skipUnless(os.environ.get("WHALE_GUI_TESTS") == "1", "设置 WHALE_GUI_TESTS=1 后运行窗口测试")
class GuiSmokeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.data = PetData(Path(self.temp.name) / "widget.cfg")
        with patch("desktop_pet.PetData", return_value=self.data), patch("desktop_pet.SINGLE_INSTANCE_PORT", 0):
            self.app = DesktopPetApp()
        self.addCleanup(self.app.quit)
        scaling = self.app.root.tk.call("tk", "scaling")
        self.addCleanup(lambda: self.app.root.tk.call("tk", "scaling", scaling))
        self.errors = []
        self.app.root.report_callback_exception = lambda *error: self.errors.append(error)
        self.app.root.update()

    def test_settings_layout_and_real_save(self):
        with patch.object(_SettingsDialog, "wait_window"):
            dialog = _SettingsDialog(self.app)
        dialog.geometry("+100+40")
        dialog.update()
        basis_y = dialog._basis.winfo_rooty()
        self.assertGreater(dialog._rest.winfo_rooty(), basis_y + dialog._basis.winfo_height())
        for start, end in zip(dialog._seg_s, dialog._seg_e):
            self.assertGreater(end.winfo_rootx(), start.winfo_rootx() + start.winfo_width())
        dialog._size.current(2)
        dialog._hotkey.set("Ctrl+Alt+H")
        dialog._save()
        self.app.root.update()
        self.assertTrue(dialog.saved)
        self.assertEqual(self.data.data["pet_size"], "l")
        self.assertEqual(PetData(self.data.path).data["hotkey"], "Ctrl+Alt+H")
        self.assertEqual(self.errors, [])

    def test_boss_key_hides_panel_and_restores_it(self):
        self.app.open_panel()
        self.app.root.update()
        self.assertEqual(self.app.panel.state(), "normal")
        self.app._toggle_hidden()
        self.assertEqual(self.app.root.state(), "withdrawn")
        self.assertEqual(self.app.panel.state(), "withdrawn")
        self.app._toggle_hidden()
        self.app.root.update()
        self.assertEqual(self.app.panel.state(), "normal")
        self.assertFalse(self.app.hidden)
        self.assertEqual(self.errors, [])

    def test_settings_apply_size_and_shortcut_immediately(self):
        def save_dialog():
            for dialog in self.app.root.winfo_children():
                if isinstance(dialog, _SettingsDialog):
                    dialog._size.current(2)
                    dialog._v_mini.set(False)
                    dialog._hotkey.set("Ctrl+Alt+H")
                    dialog._save()
        self.app.root.after(50, save_dialog)
        self.app.open_settings()
        self.app.root.update()
        self.assertEqual(self.app.W, 228)
        self.assertEqual(self.app.root.winfo_width(), 228)
        self.assertEqual(self.app._hotkey_combo[1], 0x48)
        self.assertEqual(self.errors, [])

    def test_hidden_mode_does_not_redraw_canvas(self):
        self.app._toggle_hidden()
        self.app._draw = unittest.mock.Mock()
        until = time.monotonic() + 1.2
        while time.monotonic() < until:
            self.app.root.update()
            time.sleep(.02)
        self.app._draw.assert_not_called()
        self.assertEqual(self.errors, [])

    def test_hidden_modal_restores_its_grab(self):
        with patch.object(_SettingsDialog, "wait_window"):
            dialog = _SettingsDialog(self.app)
        self.app.root.update()
        self.assertEqual(self.app.root.grab_current(), dialog)
        self.app._toggle_hidden()
        self.assertEqual(dialog.state(), "withdrawn")
        self.assertIsNone(self.app.root.grab_current())
        self.app._toggle_hidden()
        self.app.root.update()
        self.assertEqual(dialog.state(), "normal")
        self.assertEqual(self.app.root.grab_current(), dialog)
        dialog.destroy()
        self.assertEqual(self.errors, [])

    def test_panel_refresh_preserves_scroll_and_selection(self):
        today = date.today()
        for day in range(1, 25):
            self.data.set_timed_minutes(60, today.replace(day=day).isoformat())
        self.app.open_panel()
        self.app._panel_tabs.select(1)
        self.app.root.update()
        listing = self.app._list
        selected = today.replace(day=16).isoformat()
        listing.selection_set(selected)
        listing.yview_moveto(.5)
        view = listing.yview()[0]
        self.data.set_timed_minutes(120, today.replace(day=24).isoformat())
        self.app._refresh_panel()
        self.app.root.update()
        self.assertEqual(listing.selection(), (selected,))
        self.assertAlmostEqual(listing.yview()[0], view)
        self.assertEqual(self.errors, [])

    def make_settings(self):
        with patch.object(_SettingsDialog, "wait_window"):
            dialog = _SettingsDialog(self.app)
        self.app.root.update()
        self.addCleanup(lambda: dialog.destroy() if dialog.winfo_exists() else None)
        return dialog

    def test_salary_preview_uses_unsaved_values_without_mutating_data(self):
        dialog = self.make_settings()
        before = deepcopy(self.data.data)
        saved_before = Path(self.data.path).read_bytes() if Path(self.data.path).exists() else None
        dialog._salary.delete(0, "end")
        dialog._salary.insert(0, "9000")
        dialog._set_schedule_preset([("09:00", "12:00"), ("13:00", "18:00")])
        expected = 9000 / self.data._daily_divisor(date.today()) / 8
        self.assertIn("¥{:.2f}/h".format(expected), dialog._preview.cget("text"))
        self.assertIn("每天计时 8 小时", dialog._preview.cget("text"))
        self.assertEqual(self.data.data, before)
        saved_after = Path(self.data.path).read_bytes() if Path(self.data.path).exists() else None
        self.assertEqual(saved_after, saved_before)

    def test_manual_mode_preview_uses_new_schedule_and_invalid_input_is_safe(self):
        self.data.data["auto_schedule"] = False
        dialog = self.make_settings()
        dialog._set_schedule_preset([("09:00", "10:00")])
        self.assertIn("每天计时 1 小时", dialog._preview.cget("text"))
        dialog._salary.delete(0, "end")
        dialog._salary.insert(0, "NaN")
        dialog._update_preview()
        self.assertIn("填好月薪", dialog._preview.cget("text"))
        self.assertEqual(self.errors, [])

    def test_small_work_area_keeps_save_and_panel_actions_visible(self):
        self.app.open_panel()
        with patch("pet_ui._work_area", return_value=(0, 0, 1024, 600)):
            fit_window(self.app.panel, self.app.root, 590, 720)
            dialog = self.make_settings()
        self.app.root.update()
        for window, button in ((self.app.panel, self.app._work_button), (dialog, dialog._save_button)):
            self.assertLessEqual(window.winfo_height(), 528)
            self.assertGreater(button.winfo_rooty(), window.winfo_rooty())
            self.assertLessEqual(button.winfo_rooty()+button.winfo_height(),
                                 window.winfo_rooty()+window.winfo_height())
        page = dialog._salary_page
        self.assertGreater(page.content.winfo_height(), page.canvas.winfo_height())
        page.canvas.event_generate("<MouseWheel>", delta=-120)
        self.app.root.update()
        self.assertGreater(page.canvas.yview()[0], 0)
        self.assertEqual(self.errors, [])

    def test_settings_reflow_on_narrow_high_dpi_window(self):
        self.app.root.tk.call("tk", "scaling", 2.0)
        dialog = self.make_settings()
        dialog.geometry("480x600")
        self.app.root.update()
        self.assertTrue(dialog._form_stacked)
        self.assertEqual(dialog._basis.grid_info()["column"], 0)
        self.assertGreaterEqual(dialog._basis.winfo_width(), dialog._basis.winfo_reqwidth())
        dialog._tabs.select(1)
        self.app.root.update()
        self.assertEqual(self.errors, [])

    def test_notebook_tabs_have_equal_height_and_reopening_cleans_bindings(self):
        self.app.open_panel()
        self.app.root.update()
        tabs = self.app._panel_tabs
        style = __import__("tkinter").ttk.Style(self.app.root)
        self.assertEqual(tuple(map(int, self.app.root.tk.splitlist(
            style.lookup("Whale.TNotebook.Tab", "expand", ("selected",))))), (0, 0, 0, 0))
        tag = self.app._overview._wheel_tag
        self.assertTrue(self.app.root.bind_class(tag, "<MouseWheel>"))
        self.app._close_panel()
        self.assertFalse(self.app.root.bind_class(tag, "<MouseWheel>"))
        self.app.open_panel()
        self.app._panel_tabs.select(1)
        self.app.root.update()
        self.assertEqual(self.errors, [])

    def test_calendar_click_selects_day_and_shows_manual_note(self):
        today = date.today()
        key = today.replace(day=12).isoformat()
        rec = self.data.day_record(key)
        rec["manual"].append({"amount": 88, "note": "稿费已到账", "ts": 0})
        self.app.open_panel()
        self.app._panel_tabs.select(1)
        self.app.root.update()
        import calendar
        weeks = calendar.Calendar().monthdayscalendar(today.year, today.month)
        row, col = next((r, c) for r, week in enumerate(weeks) for c, day in enumerate(week) if day == 12)
        self.app._calendar_click(SimpleNamespace(x=(col+.5)*self.app._cal.winfo_width()/7, y=42+35*row))
        self.app.root.update()
        self.assertEqual(self.app._list.selection(), (key,))
        self.assertIn("稿费已到账", self.app._day_detail.cget("text"))
        self.assertIn("¥88.00", self.app._day_detail.cget("text"))

    def test_custom_rest_days_survive_settings_save(self):
        self.data.data["rest_weekdays"] = [1, 3]
        dialog = self.make_settings()
        self.assertIn("自定义", dialog._rest.get())
        dialog._save()
        self.assertTrue(dialog.saved)
        self.assertEqual(PetData(self.data.path).data["rest_weekdays"], [1, 3])

    def test_plaque_is_inside_canvas_at_each_pet_size(self):
        self.app.data.data["show_plaque"] = True
        self.app.mini = False
        for factor in (.85, 1, 1.2):
            self.app.W, self.app.H = int(190*factor), int(175*factor)
            self.app.canvas.delete("all")
            self.app._draw_plaque(self.app.canvas)
            left, top, right, bottom = self.app.canvas.bbox("all")
            self.assertGreaterEqual(left, 0)
            self.assertGreaterEqual(top, 0)
            self.assertLessEqual(right, self.app.W)
            self.assertLessEqual(bottom, self.app.H)

    def test_scaled_sprites_fit_canvas_and_plaque_clears_body(self):
        from desktop_pet import BUNDLE_DIR
        sprites = self.app._load_sprites()
        self.assertEqual(len(sprites), 13)
        for factor in (.85, 1, 1.2):
            self.app._size_factor = factor
            self.app.W, self.app.H = int(190*factor), int(175*factor)
            self.app._sprites = self.app._scale_sprites(sprites, factor)
            self.app.data.data["show_plaque"] = True
            self.app.mini = False
            self.app._resize()
            self.app._draw(time.time())
            for sprite in self.app._sprites.values():
                self.assertEqual((sprite.width(), sprite.height()), (self.app.W, self.app.H))
            image = self.app.canvas.find_withtag("whale")[0]
            _, image_top = self.app.canvas.coords(image)
            body_bottom = image_top + 138 * factor * 6/7
            plaque_top = self.app.canvas.bbox("plaque")[1]
            self.assertLess(body_bottom, plaque_top)
        # 对比真实 PNG 的像素，避免表情或喷水帧误生成成相同图片。
        for first, second in (("happy", "blink"), ("blink", "off"),
                               ("off", "sleepy"), ("spout2", "spout3")):
            a = tk.PhotoImage(file=str(Path(BUNDLE_DIR) / ("whale_"+first+".png")))
            b = tk.PhotoImage(file=str(Path(BUNDLE_DIR) / ("whale_"+second+".png")))
            self.assertNotEqual(a.tk.call(str(a), "data"), b.tk.call(str(b), "data"))

    def test_mini_bounds_and_progress_follow_body_at_high_dpi(self):
        self.app.mini = True
        self.data.set_timed_minutes(self.data.cap())
        for scaling in (1.0, 2.0):
            self.app.root.tk.call("tk", "scaling", scaling)
            for amount in (88, 8888, 99999, 1e20):
                with patch.object(self.data, "day_income", return_value=amount):
                    for hover in (False, True):
                        self.app.hover = hover
                        for dy in (-2, 0):
                            self.app.canvas.delete("all")
                            self.app._draw_mini(self.app.canvas, dy)
                            left, top, right, bottom = self.app.canvas.bbox("all")
                            self.assertGreaterEqual(left, 0)
                            self.assertGreaterEqual(top, 0)
                            self.assertLessEqual(right, self.app.MINI_SIZE)
                            self.assertLessEqual(bottom, self.app.MINI_SIZE)
                            arc = next(item for item in self.app.canvas.find_all()
                                       if self.app.canvas.type(item) == "arc")
                            self.assertAlmostEqual(float(self.app.canvas.itemcget(arc, "extent")), -359.9)
        self.assertEqual(self.errors, [])

    def test_expanding_and_resizing_clamp_to_work_area(self):
        self.app.mini = True
        self.app._resize()
        self.app.root.geometry("+620+450")
        self.app.root.update_idletasks()
        with patch("desktop_pet._work_area", return_value=(0, 0, 640, 480)):
            self.app._set_mini(False)
            self.assertLessEqual(self.app.root.winfo_x()+self.app.W, 640)
            self.assertLessEqual(self.app.root.winfo_y()+self.app.H, 480)
            self.app.root.geometry("+2000+2000")
            self.app._resize()
            self.assertLessEqual(self.app.root.winfo_x()+self.app.W, 640)
            self.assertLessEqual(self.app.root.winfo_y()+self.app.H, 480)
        self.assertEqual(PetData(self.data.path).data["window_pos"], [450, 305])

    def test_drag_threshold_saves_position_and_click_without_motion_is_immediate(self):
        self.data.data["animate"] = False
        self.app.mini = False
        self.app._resize()
        event = SimpleNamespace(x_root=self.app.root.winfo_x()+40,
                                y_root=self.app.root.winfo_y()+60)
        self.app._on_press(event)
        self.app._on_drag(SimpleNamespace(x_root=event.x_root+2, y_root=event.y_root+1))
        self.assertFalse(self.app._moved)
        self.app._on_release(event)
        self.assertEqual(self.app._action, "happy")
        self.assertEqual(self.app.hop_until, 0)
        self.assertEqual(self.app._whale_key(time.time()), "happy")
        self.assertTrue(self.app.canvas.find_withtag("whale"))
        with patch.object(self.app, "_poke") as poke:
            self.app._on_press(event)
            self.app._on_drag(SimpleNamespace(x_root=event.x_root-20, y_root=event.y_root-20))
            self.app._on_release(event)
            poke.assert_not_called()
        self.assertEqual(self.data.data["window_pos"],
                         [self.app.root.winfo_x(), self.app.root.winfo_y()])

    def test_double_click_does_not_trigger_release_reaction(self):
        event = SimpleNamespace(x_root=40, y_root=60)
        self.app._on_press(event)
        with patch.object(self.app, "_poke") as poke, patch.object(self.app, "open_panel") as panel:
            self.app._on_double_click(event)
            self.app._on_release(event)
            panel.assert_called_once()
            poke.assert_not_called()

    def test_native_buttons_support_keyboard_and_quick_amounts_accumulate(self):
        with patch.object(_AddMoneyDialog, "wait_window"):
            dialog = _AddMoneyDialog(self.app)
        self.addCleanup(lambda: dialog.destroy() if dialog.winfo_exists() else None)
        dialog._set_amount(10)
        dialog._set_amount(50)
        self.assertEqual(dialog._amount.get(), "60")
        # 使用界面已有的快捷按钮，避免将测试按钮追加到固定窗口的可视区域外。
        button = next(child for frame in dialog.winfo_children()[0].winfo_children()
                      for child in frame.winfo_children() if isinstance(child, _FlatButton))
        button.configure(command=lambda: dialog._note.insert(0, "已触发"))
        self.app.root.update()
        self.assertEqual(button.winfo_class(), "Button")
        self.assertTrue(button.cget("takefocus"))
        button.focus_force()
        # Windows 焦点通知异步到达，先让原生事件队列完成焦点切换。
        ready = tk.BooleanVar(master=dialog)
        dialog.after(80, lambda: ready.set(True))
        dialog.wait_variable(ready)
        self.assertIs(dialog.focus_get(), button)
        button.event_generate("<Return>")
        self.app.root.update()
        self.assertEqual(dialog._note.get(), "已触发")

    def test_chart_axis_stops_at_real_month_end(self):
        from unittest.mock import Mock
        self.app._chart = Mock()
        self.app._chart.winfo_width.return_value = 500
        self.data.data["start_date"] = "2026-02-01"
        self.data.set_timed_minutes(60, "2026-02-20")
        with patch("desktop_pet.date") as clock:
            clock.today.return_value = date(2026, 2, 20)
            self.app._draw_chart()
        ticks = [call.kwargs.get("text") for call in self.app._chart.create_text.call_args_list]
        self.assertIn("28", ticks)
        self.assertNotIn("31", ticks)


if __name__ == "__main__":
    unittest.main()
