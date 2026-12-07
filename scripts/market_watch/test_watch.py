import datetime as dt
import unittest
import json
import multiprocessing
from pathlib import Path
import subprocess
import tempfile
import time
from unittest.mock import patch
import watch
from watch import above, evaluate, phase, without_job


class WatchTests(unittest.TestCase):
    def test_shared_cleanup_serializes_read_modify_write(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            table = root / 'table'
            table.write_text('other\njob # maple-market-first\njob # maple-market-second\n')
            context = multiprocessing.get_context('fork')
            ready = context.Barrier(2)

            def worker(marker):
                def command(args, **kwargs):
                    if args == ['crontab', '-l']:
                        snapshot = table.read_text()
                        time.sleep(0.1)
                        return subprocess.CompletedProcess(args, 0, stdout=snapshot)
                    table.write_text(kwargs['input'])
                    return subprocess.CompletedProcess(args, 0)
                with patch.object(watch, 'CRONTAB_LOCK', root / 'shared.lock'), patch.object(watch.subprocess, 'run', side_effect=command):
                    ready.wait(timeout=5)
                    watch.remove(dict(cron_marker=marker))

            processes = [context.Process(target=worker, args=(marker,)) for marker in
                         ('# maple-market-first', '# maple-market-second')]
            for process in processes:
                process.start()
            for process in processes:
                process.join(timeout=5)
                self.assertEqual(process.exitcode, 0)
            self.assertEqual(table.read_text(), 'other\n')

    def test_post_fetch_freshness_and_metadata(self):
        before = dt.datetime(2030, 1, 1, tzinfo=dt.timezone.utc)
        after = before + dt.timedelta(seconds=20)
        payload = dict(chart=dict(result=[dict(meta=dict(symbol='MSFT', currency='USD',
                       regularMarketTime=before.timestamp(), regularMarketPrice=100))]))
        for maximum_age, expected_level in [(10, 'ERROR'), (30, 'WARNING')]:
            with self.subTest(maximum_age=maximum_age), tempfile.TemporaryDirectory() as directory:
                config = dict(mode='demo', start_epoch=0, expiry_epoch=float('inf'),
                              max_age_seconds=maximum_age, thresholds=[50, 150])
                response = subprocess.CompletedProcess([], 0, stdout=json.dumps(payload))
                with patch.object(watch, 'utc_now', side_effect=[before, after]), patch.object(watch.subprocess, 'run', return_value=response), patch.object(watch, 'emit') as emitted, patch.object(watch, 'remove') as removed:
                    watch.run(config, Path(directory))
                self.assertEqual(emitted.call_args_list[0].args[1], expected_level)
                if maximum_age == 30:
                    self.assertEqual(emitted.call_args_list[0].args[2]['retrieved_at_utc'], after.isoformat())
                    self.assertEqual(emitted.call_args_list[1].args[1], 'INFO')
                removed.assert_called_once_with(config)

    def test_strict_above(self):
        self.assertTrue(above(100, 50))
        self.assertFalse(above(100, 150))
        self.assertFalse(above(100, 100))
        with self.assertRaises(ValueError):
            above(float('nan'), 50)

    def test_expiry(self):
        config = dict(start_epoch=100, expiry_epoch=400)
        self.assertEqual(phase(config, 99), 'wait')
        self.assertEqual(phase(config, 100), 'run')
        self.assertEqual(phase(config, 400), 'expired')

    def test_preserve_unrelated_cron(self):
        text = '0 * * * * other\n* * * * * demo # maple-market-demo\n'
        self.assertEqual(without_job(text, '# maple-market-demo'), '0 * * * * other\n')
        with self.assertRaises(ValueError):
            without_job(text, '')

    def test_stale_and_identity(self):
        now = dt.datetime(2030, 1, 1, tzinfo=dt.timezone.utc)
        meta = dict(symbol='MSFT', currency='USD', regularMarketTime=now.timestamp()-100,
                    regularMarketPrice=100)
        payload = dict(chart=dict(result=[dict(meta=meta)]))
        config = dict(mode='demo', max_age_seconds=200, thresholds=[50, 150])
        results = evaluate(payload, now, config)
        self.assertEqual([entry['matched'] for entry in results], [True, False])
        config['max_age_seconds'] = 10
        with self.assertRaises(ValueError):
            evaluate(payload, now, config)
        meta['symbol'] = 'OTHER'
        with self.assertRaises(ValueError):
            evaluate(payload, now, config)


if __name__ == '__main__':
    unittest.main()
