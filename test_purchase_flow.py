"""使用模拟截图和点击测试购买流程，不操作鼠标或游戏。"""
import unittest
from unittest.mock import Mock, patch

import main


class PurchaseFlowTests(unittest.TestCase):
    def test_duration_is_not_seconds(self):
        ocr = main.OCRHandler.__new__(main.OCRHandler)
        for raw in ('2天3小时', '2天0小时', '1天12小时', '剩余 2 天 3 小时', '三天十二小时', '12小时'):
            with self.subTest(raw=raw):
                self.assertTrue(ocr.is_listing_duration(raw))
                self.assertIsNone(ocr.extract_countdown(raw))
        for raw, seconds in (('3秒', 3), ('00:00', 0), ('01:23', 83), ('', None), ('购买', None)):
            with self.subTest(raw=raw):
                self.assertFalse(ocr.is_listing_duration(raw))
                self.assertEqual(ocr.extract_countdown(raw), seconds)

    def run_frames(self, frames, state='idle', stop_on_sleep=None):
        ocr = main.OCRHandler.__new__(main.OCRHandler)
        ocr.get_last_duration_ms = Mock(return_value=20)
        logs = []
        pending = iter(frames)
        with patch.object(main, 'ScreenCapture') as capture_type, \
             patch.object(main, 'mouse_click') as click, \
             patch.object(main.time, 'sleep') as sleep:
            capture = capture_type.return_value
            capture.capture_to_numpy.side_effect = lambda region: region
            runner = main.GrabRunner(ocr, Mock(), logs.append)
            runner.state = state

            def recognize(region):
                try:
                    expected_region, raw = next(pending)
                except StopIteration:
                    runner.stop()
                    return None, ''
                if region != expected_region:
                    runner.stop()
                    raise AssertionError(f'Unexpected capture region: {region}')
                return ocr.extract_countdown(raw), raw

            ocr.recognize_countdown = Mock(side_effect=recognize)
            runner._init_result_log = Mock()
            runner._check_result = Mock(side_effect=runner.stop)
            if stop_on_sleep is not None:
                def stop_during_wait(seconds):
                    if seconds == stop_on_sleep:
                        runner.stop()
                sleep.side_effect = stop_during_wait
            runner.run()
            self.assertFalse(any('异常:' in log for log in logs), logs)
            capture.close.assert_called_once()
            return [call.args for call in click.call_args_list], [call.args[0] for call in sleep.call_args_list]

    def test_expired_main_direct_purchase_even_when_confirm_is_blank(self):
        for state in ('idle', 'countdown'):
            for raw in ('2天3小时', '2天0小时', '1天12小时'):
                with self.subTest(state=state, raw=raw):
                    clicks, waits = self.run_frames([
                        (main.MAIN_ZONE_REGION, raw), (main.CONFIRM_ZONE_REGION, '')], state)
                    self.assertEqual(clicks, [main.ENTER_POS, main.CONFIRM_POS])
                    self.assertGreaterEqual(waits.count(0.5), 2)
                    self.assertNotIn(max(0, main.DELAY_MS - 20) / 1000, waits)

    def test_duration_in_confirmation_direct_purchase(self):
        clicks, _ = self.run_frames([(main.CONFIRM_ZONE_REGION, '2天0小时')], 'entering')
        self.assertEqual(clicks, [main.CONFIRM_POS])

    def test_positive_confirmation_countdown_still_waits_for_zero(self):
        frames = [(main.MAIN_ZONE_REGION, '2天3小时'),
                  (main.CONFIRM_ZONE_REGION, '3秒'), (main.CONFIRM_ZONE_REGION, '')]
        clicks, _ = self.run_frames(frames)
        self.assertEqual(clicks, [main.ENTER_POS])
        clicks, waits = self.run_frames(frames + [(main.CONFIRM_ZONE_REGION, '0秒')])
        self.assertEqual(clicks, [main.ENTER_POS, main.CONFIRM_POS])
        self.assertIn(max(0, main.DELAY_MS - 20) / 1000, waits)

    def test_normal_countdown_and_empty_ocr(self):
        clicks, _ = self.run_frames([(main.MAIN_ZONE_REGION, '')] * 3)
        self.assertEqual(clicks, [])
        clicks, _ = self.run_frames([(main.MAIN_ZONE_REGION, '3秒')] * 3 + [
            (main.CONFIRM_ZONE_REGION, '2秒'), (main.CONFIRM_ZONE_REGION, '1秒'),
            (main.CONFIRM_ZONE_REGION, '0秒')])
        self.assertEqual(clicks, [main.REFRESH_POS_T, main.ENTER_POS, main.CONFIRM_POS])

    def test_stop_during_loading_prevents_payment(self):
        clicks, _ = self.run_frames([(main.MAIN_ZONE_REGION, '2天3小时')], stop_on_sleep=0.5)
        self.assertEqual(clicks, [main.ENTER_POS])


if __name__ == '__main__':
    unittest.main()
