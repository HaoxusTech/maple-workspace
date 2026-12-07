import datetime as dt
import unittest
from watch import above, evaluate, phase, without_job


class WatchTests(unittest.TestCase):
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
