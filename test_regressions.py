# -*- coding: utf-8 -*-
"""计时、配置和桌面交互的回归测试，无需打开桌宠窗口。"""
import json
import os
from pathlib import Path
import tempfile
import unittest
from copy import deepcopy
from datetime import date, datetime
from unittest.mock import Mock, patch

from desktop_pet import DesktopPetApp, HOTKEYS, PetData, _SettingsDialog


def stamp(day, hour, minute=0, second=0):
    return datetime.fromisoformat(day).replace(hour=hour, minute=minute, second=second).timestamp()


class DataTestCase(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "widget.cfg"
        self.data = PetData(self.path)


class TimingTests(DataTestCase):
    def test_backfill_writes_requested_day_only(self):
        got = self.data.backfill_today(datetime(2026, 10, 20, 17, 42))
        self.assertAlmostEqual(got, 552)
        self.assertEqual(list(self.data.data["records"]), ["2026-10"])
        self.assertAlmostEqual(self.data.day_record("2026-10-20")["timed_minutes"], 552)

    def test_reads_do_not_create_empty_months(self):
        self.assertEqual(self.data.day_income("2020-01-01"), 0)
        self.assertEqual(self.data.data["records"], {})

    def test_overlapping_windows_are_counted_once(self):
        self.data.data["work_segments"] = [["13:00", "16:00"], ["08:30", "14:00"]]
        self.assertEqual(self.data.schedule_segments(), [(510, 960)])
        self.assertEqual(self.data.cap(), 450)
        self.assertEqual(self.data.backfill_today(datetime(2026, 10, 20, 18)), 450)

    def test_invalid_time_ranges_are_ignored(self):
        self.data.data["work_segments"] = [["08:75", "19:30"], ["-1:00", "10:00"],
                                            ["09:00", "25:00"], ["10:00", "11:00"]]
        self.assertEqual(self.data.schedule_segments(), [(600, 660)])

    def test_multi_segment_sleep_counts_only_work(self):
        self.data.data["work_segments"] = [["08:30", "11:00"], ["13:00", "16:30"],
                                            ["17:30", "19:30"]]
        added = self.data.accrue_interval(stamp("2026-10-20", 10), stamp("2026-10-20", 14))
        self.assertEqual(added, 120)
        self.assertEqual(self.data.day_record("2026-10-20")["timed_minutes"], 120)

    def test_cross_month_is_split_and_capped_per_day(self):
        added = self.data.accrue_interval(stamp("2026-10-31", 19), stamp("2026-11-02", 9))
        self.assertEqual(added, 60)
        self.assertEqual(self.data.day_record("2026-10-31")["timed_minutes"], 30)
        self.assertEqual(self.data.day_record("2026-11-02")["timed_minutes"], 30)
        self.assertIsNone(self.data.day_record("2026-11-01", create=False))

    def test_many_small_ticks_do_not_drift(self):
        start = stamp("2026-10-20", 10)
        for i in range(600):
            self.data.accrue_interval(start + i * .1, start + (i + 1) * .1)
        self.assertAlmostEqual(self.data.day_record("2026-10-20")["timed_minutes"], 1, places=7)

    def test_paused_and_pre_employment_days_are_excluded(self):
        self.data.day_record("2026-10-20")["paused"] = True
        self.assertEqual(self.data.accrue_interval(stamp("2026-10-20", 9), stamp("2026-10-20", 10)), 0)
        self.assertEqual(self.data.backfill_today(datetime(2026, 10, 14, 18)), 0)
        self.assertFalse(self.data.in_work_window(stamp("2026-10-14", 10)))
        self.assertEqual(self.data.month_salary_progress(date(2026, 9, 30)), 0)
        self.assertEqual(self.data.projected_month_total(date(2026, 9, 30)), 0)

    def test_pause_resume_exclusion_survives_restart(self):
        day = "2026-10-20"
        self.data.set_timed_minutes(90, day)
        self.data.day_record(day)["excluded_minutes"] = 120
        self.assertTrue(self.data.save())
        restored = PetData(self.path)
        restored.backfill_today(datetime(2026, 10, 20, 14))
        self.assertEqual(restored.day_record(day)["timed_minutes"], 210)

    def test_historical_income_uses_historical_month(self):
        self.data.set_timed_minutes(660, "2026-10-20")
        self.data.set_timed_minutes(660, "2026-11-20")
        self.assertAlmostEqual(self.data.timed_income("2026-10-20"), 7000 / 31)
        self.assertAlmostEqual(self.data.timed_income("2026-11-20"), 7000 / 30)
        self.assertAlmostEqual(self.data.month_work_income(date(2026, 10, 20)), 7000 / 31)

    def test_workday_basis_excludes_rest_days(self):
        self.data.data["salary_basis"] = "workdays"
        friday = self.data.month_salary_progress(date(2026, 10, 17))
        sunday = self.data.month_salary_progress(date(2026, 10, 18))
        self.assertEqual(friday, sunday)
        self.assertAlmostEqual(friday, 7000 / 27 * 3)


class PersistenceTests(DataTestCase):
    def test_new_config_preserves_user_settings_on_first_reload(self):
        self.data.data["salary_basis"] = "workdays"
        self.data.data["work_segments"] = [["09:00", "18:00"]]
        self.assertTrue(self.data.save())
        restored = PetData(self.path)
        self.assertEqual(restored.data["salary_basis"], "workdays")
        self.assertEqual(restored.data["work_segments"], [["09:00", "18:00"]])

    def test_unchanged_save_does_not_write_to_disk(self):
        self.assertTrue(self.data.save())
        with patch("desktop_pet.os.replace") as replace:
            self.assertTrue(self.data.save())
        replace.assert_not_called()

    def test_valid_backup_recovers_corrupt_primary(self):
        self.data.set_timed_minutes(60, "2026-10-20")
        self.assertTrue(self.data.save())
        self.data.set_timed_minutes(120, "2026-10-20")
        self.assertTrue(self.data.save())
        backup = Path(str(self.path) + ".bak")
        self.path.write_text("{broken", encoding="utf-8")
        restored = PetData(self.path)
        self.assertEqual(restored.day_record("2026-10-20")["timed_minutes"], 60)
        self.assertIsNotNone(restored.load_warning)
        self.assertEqual(self.path.read_text(encoding="utf-8"), "{broken")
        before = backup.read_bytes()
        self.assertTrue(restored.save())
        self.assertEqual(backup.read_bytes(), before)

    def test_missing_primary_can_recover_from_backup(self):
        self.data.data["monthly_salary"] = 8000
        self.assertTrue(self.data.save())
        self.data.data["monthly_salary"] = 9000
        self.assertTrue(self.data.save())
        self.path.unlink()
        restored = PetData(self.path)
        self.assertFalse(restored.first_run)
        self.assertEqual(restored.data["monthly_salary"], 8000)

    def test_failed_replace_preserves_config_and_cleans_temp(self):
        self.assertTrue(self.data.save())
        before = self.path.read_bytes()
        self.data.data["monthly_salary"] = 8000
        original = os.replace

        def fail_primary(source, target):
            if str(target) == str(self.path):
                raise PermissionError("模拟目录只读")
            return original(source, target)

        with patch("desktop_pet.os.replace", side_effect=fail_primary):
            self.assertFalse(self.data.save())
        self.assertEqual(self.path.read_bytes(), before)
        self.assertIn("模拟目录只读", self.data.last_error)
        self.assertEqual(list(Path(self.temp.name).glob("*.tmp")), [])

    def test_malformed_fields_keep_valid_records(self):
        raw = {"model_v2_11h": True, "monthly_salary": "NaN", "records": {
            "2026-10": {"2026-10-20": {"timed_minutes": "60", "manual": [None,
                           {"amount": "9.9", "note": "保留"}, {"amount": "Infinity"}]},
                        "2026-10-21": []}, "bad": None},
               "rest_weekdays": None, "work_segments": None, "window_pos": ["bad"],
               "hotkey": [], "pet_size": {}, "auto_schedule": "false"}
        self.path.write_text(json.dumps(raw), encoding="utf-8")
        restored = PetData(self.path)
        self.assertEqual(restored.day_record("2026-10-20")["timed_minutes"], 60)
        self.assertEqual(restored.manual_income("2026-10-20"), 9.9)
        self.assertEqual(restored.data["monthly_salary"], 7000)
        self.assertEqual(restored.cap(), 660)
        self.assertTrue(restored.save())

    def test_nan_and_infinite_input_cannot_poison_records(self):
        for amount in (float("nan"), float("inf"), float("-inf"), -1, 0.001):
            with self.subTest(amount=amount), self.assertRaises(ValueError):
                self.data.add_manual(amount)
        self.assertEqual(self.data.data["records"], {})
        self.assertEqual(self.data.set_timed_minutes(float("nan")), 0)

    def test_nonfinite_data_cannot_replace_valid_config(self):
        self.assertTrue(self.data.save())
        before = self.path.read_bytes()
        self.data.data["monthly_salary"] = float("nan")
        self.assertFalse(self.data.save())
        self.assertEqual(self.path.read_bytes(), before)


class AppTests(DataTestCase):
    def setUp(self):
        super().setUp()
        self.app = DesktopPetApp.__new__(DesktopPetApp)
        self.app.data = self.data
        self.app.root = Mock()
        self.app.show_bubble = Mock()
        self.app._save_data = Mock(return_value=True)
        self.app.working = False
        self.app.base_minutes = 0
        self.app._manual_pause = False
        self.app._last_in_win = None
        self.app._closing = False

    def test_automatic_segment_end_is_not_manual_pause(self):
        self.app.working = True
        with patch.object(self.data, "in_work_window", return_value=False):
            self.app._auto_schedule_update()
        self.assertFalse(self.app.working)
        self.assertFalse(self.data.day_record().get("paused", False))
        with patch.object(self.data, "in_work_window", return_value=True):
            self.app._auto_schedule_update()
        self.assertTrue(self.app.working)

    def test_manual_pause_respected_until_resume(self):
        self.data.day_record()["paused"] = True
        with patch.object(self.data, "in_work_window", return_value=True):
            self.app._auto_schedule_update()
            self.assertFalse(self.app.working)
            self.app._start_work()
        self.assertTrue(self.app.working)
        self.assertNotIn("paused", self.data.day_record())
        self.assertIn("excluded_minutes", self.data.day_record())
        self.app._save_data.assert_called()

    def test_hotkey_change_applies_without_restarting(self):
        self.app._hotkey_down = False
        self.app._toggle_hidden = Mock()
        with patch("desktop_pet.ctypes.windll") as windll:
            for combo in (HOTKEYS["Ctrl+Q"], HOTKEYS["Ctrl+Alt+H"]):
                self.app._hotkey_combo = combo
                keys = set(combo[0] + [combo[1]])
                windll.user32.GetAsyncKeyState.side_effect = lambda key: 0x8000 if key in keys else 0
                self.app._poll_hotkey()
                self.app._hotkey_down = False
        self.assertEqual(self.app._toggle_hidden.call_count, 2)
        self.app._closing = True
        self.app.root.reset_mock()
        self.app._poll_hotkey()
        self.app.root.after.assert_not_called()

    def test_static_and_hidden_ticks_are_throttled(self):
        self.app.hidden = True
        self.app.mini = False
        self.app._action = "spout"
        self.app.blink_until = self.app.hop_until = 0
        self.assertEqual(self.app._tick_delay(1), 1000)
        self.app.hidden = False
        self.app._action = None
        self.assertEqual(self.app._tick_delay(1), 1000)
        self.data.data["animate"] = True
        self.assertEqual(self.app._tick_delay(1), 100)

    def test_working_whale_can_blink_and_tail_returns_through_neutral(self):
        self.data.data["animate"] = True
        self.app.working = True
        self.app.hover = False
        self.app._action = None
        self.app.blink_until = 12
        self.assertEqual(self.app._whale_key(11.9), "blink")
        self.app.blink_until = 0
        self.assertEqual([self.app._whale_key(now) for now in (12.9, 13.3, 13.7, 14.1)],
                         ["tail0", "tail1", "tail2", "tail1"])

    def test_resting_whale_does_not_schedule_sudden_spout(self):
        self.data.data["animate"] = True
        self.app.hidden = self.app.mini = False
        self.app._action = None
        self.app._next_spout = self.app._next_tail = 0
        with patch.object(self.app, "_mood", return_value="off"):
            self.app._update_actions(10)
        self.assertIsNone(self.app._action)
        with patch.object(self.app, "_mood", return_value="idle"):
            self.app._update_actions(10)
        self.assertEqual(self.app._action, "spout")

    def make_settings_dialog(self):
        dialog = _SettingsDialog.__new__(_SettingsDialog)
        dialog.app = self.app
        dialog._salary = Mock(get=Mock(return_value="7000"))
        dialog._start = Mock(get=Mock(return_value="2026-10-15"))
        dialog._rest = Mock(current=Mock(return_value=0))
        dialog._basis = Mock(current=Mock(return_value=0))
        dialog._size = Mock(current=Mock(return_value=2))
        dialog._hotkey = Mock(get=Mock(return_value="Ctrl+Alt+H"))
        dialog._seg_s = [Mock(get=Mock(return_value="08:30"))]
        dialog._seg_e = [Mock(get=Mock(return_value="19:30"))]
        for field in ("mini", "amt", "plaque", "anim", "auto", "hide"):
            setattr(dialog, "_v_" + field, Mock(get=Mock(return_value=field == "auto")))
        dialog.destroy = Mock()
        dialog.saved = False
        self.app._accrue = Mock()
        return dialog

    def test_settings_save_uses_shared_size_options(self):
        dialog = self.make_settings_dialog()
        dialog._save()
        self.assertTrue(dialog.saved)
        self.assertEqual(self.data.data["pet_size"], "l")
        self.assertEqual(self.data.data["hotkey"], "Ctrl+Alt+H")
        dialog.destroy.assert_called_once()

    def test_failed_settings_save_restores_records_and_settings(self):
        self.data.set_timed_minutes(600)
        self.app.base_minutes = 600
        before = deepcopy(self.data.data)
        dialog = self.make_settings_dialog()
        dialog._seg_s[0].get.return_value = "09:00"
        dialog._seg_e[0].get.return_value = "10:00"
        self.data.last_error = "模拟目录只读"
        with patch.object(self.data, "save", return_value=False), patch("desktop_pet.messagebox.showwarning") as warning:
            dialog._save()
        self.assertEqual(self.data.data, before)
        self.assertFalse(dialog.saved)
        dialog.destroy.assert_not_called()
        warning.assert_called_once()


if __name__ == "__main__":
    unittest.main()
