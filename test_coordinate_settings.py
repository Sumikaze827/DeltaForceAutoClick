"""运行：venv/Scripts/python.exe -m unittest test_coordinate_settings -v。"""
import copy
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import main
from coordinate_settings import CoordinateSettings, ScreenSelector, normalize_selection


class CoordinateTests(unittest.TestCase):
    def test_legacy_coordinate_names_are_migrated_on_disk(self):
        original = {
            'delay': 863, 'batch_mode': True,
            '1920x1080': {'ZONE1': [1, 2, 30, 40], 'ZONE4': [5, 6, 70, 80],
                         'MAIN_ZONE': [9, 10, 90, 100], 'BACK_POS': [11, 12]},
        }
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory, 'config.json')
            path.write_text(json.dumps(original), encoding='utf-8')
            with patch.object(main, '__file__', str(Path(directory, 'main.py'))):
                migrated = main.load_config()
                self.assertEqual(json.loads(path.read_text(encoding='utf-8')), migrated)
                screen = migrated['1920x1080']
                self.assertNotIn('ZONE1', screen)
                self.assertNotIn('ZONE4', screen)
                self.assertEqual(screen['CONFIRM_ZONE'], [1, 2, 30, 40])
                self.assertEqual(screen['MAIN_ZONE'], [9, 10, 90, 100])
                self.assertEqual(screen['BACK_POS'], [11, 12])
                self.assertEqual(migrated['delay'], 863)
                self.assertTrue(migrated['batch_mode'])
                with patch.object(main, 'save_config') as save:
                    self.assertEqual(main.load_config(), migrated)
                    save.assert_not_called()

    def test_reverse_drag_and_negative_monitor_coordinates(self):
        self.assertEqual(normalize_selection((10, 40), (-100, -20), True),
                         [-100, -20, 10, 40])
        self.assertEqual(normalize_selection((0, 0), (-100, 30), False), [-100, 30])
        with self.assertRaises(ValueError):
            normalize_selection((10, 20), (10, 50), True)

    def test_settings_save_updates_runtime_and_survives_reload(self):
        import tkinter as tk
        original = copy.deepcopy(main.CONFIG)

        def exercise(root):
            buttons = []

            def collect(widget):
                for child in widget.winfo_children():
                    if isinstance(child, tk.Button):
                        buttons.append(child)
                    collect(child)

            collect(root)
            settings_button = next(b for b in buttons if b.cget('text') == '坐标设置')
            start_button = next(b for b in buttons if b.cget('text') == '启动')
            settings_button.invoke()
            dialog = next(w for w in root.winfo_children() if isinstance(w, CoordinateSettings))
            self.assertEqual(str(start_button.cget('state')), 'disabled')
            self.assertEqual(len(dialog.table.get_children()), 7)
            # 走完整遮罩入口：隐藏窗口、取消、恢复，取消不修改坐标。
            with patch.object(dialog, 'after', side_effect=lambda _delay, callback: callback()):
                dialog.select_on_screen()
            self.assertEqual(root.state(), 'withdrawn')
            overlay = next(w for w in dialog.winfo_children() if isinstance(w, ScreenSelector))
            overlay.finish(None)
            self.assertEqual(root.state(), 'normal')
            self.assertEqual(main.CONFIG, original)
            # Enter 通过实际窗口回调保存选区。
            with patch.object(dialog, 'after', side_effect=lambda _delay, callback: callback()):
                dialog.select_on_screen()
            overlay = next(w for w in dialog.winfo_children() if isinstance(w, ScreenSelector))
            overlay.begin(SimpleNamespace(x=250, y=120))
            overlay.release(SimpleNamespace(x=100, y=80))
            expected_region = (overlay.left + 100, overlay.top + 80, 150, 40)
            overlay.confirm()
            self.assertEqual(main.MAIN_ZONE_REGION, expected_region)
            self.assertEqual(root.state(), 'normal')
            changes = {
                'MAIN_ZONE': [-200, 10, -100, 50],
                'CONFIRM_ZONE': [100, 200, 180, 230],
                'RESULT_ZONE': [20, 30, 120, 90],
                'MOVE1_POS': [-50, 90], 'MOVE2_POS': [400, 500],
                'REFRESH_POS': [700, 200], 'BACK_POS': [300, 800],
            }
            for key, value in changes.items():
                dialog.save_value(key, value)
            self.assertEqual(main.MAIN_ZONE_REGION, (-200, 10, 100, 40))
            self.assertEqual(main.CONFIRM_ZONE_REGION, (100, 200, 80, 30))
            self.assertEqual(main.RESULT_REGION, (20, 30, 100, 60))
            self.assertEqual(main.ENTER_POS, (-50, 90))
            self.assertEqual(main.CONFIRM_POS, (400, 500))
            self.assertEqual(main.REFRESH_POS_T, (700, 200))
            self.assertEqual(main.BACK_POS_T, (300, 800))
            saved = main.load_config()
            for key, value in changes.items():
                self.assertEqual(saved['1920x1080'][key], value)
            self.assertEqual(saved['delay'], original['delay'])
            with patch.object(main, 'save_config', side_effect=OSError('disk full')):
                with self.assertRaises(OSError):
                    dialog.save_value('MOVE1_POS', [1, 2])
            self.assertEqual(main.ENTER_POS, (-50, 90))
            dialog.close()
            self.assertEqual(str(start_button.cget('state')), 'normal')
            root.destroy()

        try:
            with tempfile.TemporaryDirectory() as directory:
                Path(directory, 'config.json').write_text(json.dumps(original), encoding='utf-8')
                with patch.object(main, '__file__', str(Path(directory, 'main.py'))), \
                     patch.object(main, 'init_kms'), patch.object(tk.Tk, 'mainloop', exercise):
                    main.start_gui()
        finally:
            main.CONFIG.clear()
            main.CONFIG.update(original)
            main.apply_coordinate_config(original)

    def test_selector_confirm_cancel_and_empty_selection(self):
        import tkinter as tk
        root = tk.Tk()
        root.withdraw()
        results = []
        try:
            selector = ScreenSelector(root, '测试区域', True, results.append)
            selector.confirm()
            self.assertEqual(results, [])
            selector.begin(SimpleNamespace(x=200, y=150))
            selector.release(SimpleNamespace(x=50, y=30))
            expected = [selector.left + 50, selector.top + 30,
                        selector.left + 200, selector.top + 150]
            selector.confirm()
            self.assertEqual(results, [expected])
            selector = ScreenSelector(root, '测试按钮', False, results.append)
            selector.begin(SimpleNamespace(x=75, y=85))
            selector.release(SimpleNamespace(x=75, y=85))
            expected_point = [selector.left + 75, selector.top + 85]
            selector.confirm()
            self.assertEqual(results[-1], expected_point)
            selector = ScreenSelector(root, '取消测试', True, results.append)
            selector.finish(None)
            self.assertIsNone(results[-1])
        finally:
            root.destroy()


if __name__ == '__main__':
    unittest.main()
