import random
import unittest

from helpers import DAY, MB, START
from forecast import daily, forecast

GB = 1024 * MB


def series(used, total=1000 * GB, days=None):
    """One sample per day; used is a list of byte counts."""
    days = days or range(len(used))
    return [{"ts": START + d * DAY, "total": total, "used": u, "avail": total - u}
            for d, u in zip(days, used)]


class ForecastTest(unittest.TestCase):
    def test_too_little_data(self):
        self.assertEqual(forecast([])["status"], "insufficient")
        self.assertEqual(forecast(series([n * GB for n in range(14)]))["status"], "insufficient")
        sparse = series([n * GB for n in range(9)], days=range(0, 36, 4))
        result = forecast(sparse)       # 32 days, but only 9 scans
        self.assertEqual((result["status"], result["samples"]), ("insufficient", 9))
        self.assertNotIn("days", result)
        self.assertEqual(forecast(series([10 * n * GB for n in range(15)]))["status"], "estimate")

    def test_steady_growth(self):
        result = forecast(series([500 * GB + n * 10 * GB for n in range(31)]))
        self.assertAlmostEqual(result["rate"], 10 * GB, delta=1)
        self.assertAlmostEqual(result["days"], 20, places=3)        # 200 GB left
        self.assertAlmostEqual(result["date"], START + 50 * DAY, delta=60)
        # Even perfect history is not presented as a certain date.
        self.assertAlmostEqual(result["earliest"], 20 / 1.1, places=3)
        self.assertAlmostEqual(result["latest"], 20 / 0.9, places=3)

    def test_the_range_contains_the_truth_for_noisy_growth(self):
        random.seed(1)
        hits = 0
        for _ in range(200):
            used, values = 300 * GB, []
            for _ in range(60):
                used += random.choice((0, 0, 1, 2, 5, 12)) * GB      # 3.33 GB a day on average
                values.append(used)
            result = forecast(series(values))
            truth = (1000 * GB - used) / (20 / 6 * GB)
            hits += result["earliest"] <= truth <= (result["latest"] or 1e9)
        self.assertGreater(hits / 200, 0.8)

    def test_one_big_copy_is_not_a_trend(self):
        middle = forecast(series([100 * GB] * 20 + [600 * GB] * 20))
        self.assertEqual(middle["status"], "unclear")
        result = forecast(series([100 * GB] * 28 + [600 * GB] * 12))
        self.assertEqual(result["status"], "not_filling")
        self.assertLessEqual(result["rate_low"], 0)
        self.assertNotIn("days", result)
        self.assertLess(result["earliest"], 400 / (500 / 39))   # the jump counts in the range

    def test_large_swings_are_called_unclear(self):
        rotating = [(300 + 2 * n + (80 if n % 7 < 4 else 0)) * GB for n in range(40)]
        result = forecast(series(rotating))
        self.assertGreater(result["rate"], 0)
        self.assertEqual(result["status"], "unclear")
        self.assertNotIn("days", result)

    def test_flat_and_shrinking(self):
        self.assertEqual(forecast(series([100 * GB] * 30))["status"], "not_filling")
        shrinking = forecast(series([(500 - n) * GB for n in range(30)]))
        self.assertEqual(shrinking["status"], "not_filling")
        self.assertNotIn("days", shrinking)

    def test_far_away_and_open_ended(self):
        far = forecast(series([n * MB for n in range(30)]))
        self.assertEqual((far["status"], far["date"]), ("beyond", None))
        slow = [100 * GB + n * GB // 2 for n in range(15)]
        mixed = forecast(series(slow + [slow[-1] + n * 5 * GB for n in range(1, 16)]))
        self.assertEqual(mixed["status"], "estimate")
        self.assertAlmostEqual(mixed["rate"], 5 * GB, delta=1)
        slower = forecast(series(slow + [slow[-1] + n * GB for n in range(1, 16)]))
        self.assertIsNone(slower["before"])     # twice as fast is not yet a change of pace
        self.assertIsNone(slower["latest"])     # the slower half would take over two years

    def test_a_change_of_pace_decides_the_estimate(self):
        def grown(*parts, free):
            used = [5000 * GB]
            for count, pace in parts:
                used += [used[-1] + (n + 1) * pace * GB for n in range(count)]
            return forecast(series(used, total=used[-1] + free * GB))

        for slow, long, fast, short, free, days in ((1, 70, 20, 20, 60, 3), (0, 65, 20, 25, 60, 3),
                                                    (0.1, 76, 50, 14, 100, 2)):
            with self.subTest(slow=slow):
                result = grown((long, slow), (short, fast), free=free)
                self.assertEqual(result["status"], "estimate")
                self.assertAlmostEqual(result["days"], days, places=2)
                self.assertAlmostEqual(result["before"], slow * GB, delta=GB / 5)
        stopped = grown((70, 20), (20, 0), free=200)
        self.assertEqual((stopped["status"], stopped["recent_days"]), ("not_filling", None))
        self.assertAlmostEqual(stopped["before"], 20 * GB, delta=1)
        # A clean-up is not a change of pace: growth goes on, 10 days are left.
        cleaned = grown((60, 10), (1, -300), (8, 10), free=100)
        self.assertIsNone(cleaned["before"])
        self.assertAlmostEqual(cleaned["recent_days"], 10, places=2)

    def test_days_are_counted_from_now_and_old_readings_give_no_estimate(self):
        samples = series([500 * GB + n * 10 * GB for n in range(31)])
        later = forecast(samples, START + 32 * DAY)
        self.assertAlmostEqual(later["days"], 18, places=3)
        self.assertAlmostEqual(later["date"], START + 50 * DAY, delta=60)
        stale = forecast(samples, START + 55 * DAY)
        self.assertEqual((stale["status"], stale["age_days"]), ("stale", 25))
        self.assertNotIn("days", stale)
        self.assertEqual(stale["recent_days"], 0)

    def test_changed_capacity_starts_again(self):
        old = series([n * GB for n in range(30)], total=500 * GB)
        new = series([n * GB for n in range(30, 40)], total=1000 * GB, days=range(30, 40))
        result = forecast(old + new)
        self.assertEqual((result["status"], result["samples"], result["capacity_changed"]),
                         ("insufficient", 10, True))

    def test_one_odd_capacity_reading_is_ignored(self):
        samples = series([n * GB for n in range(60)])
        samples[50].update(total=8 * GB, used=2 * GB, avail=6 * GB)
        result = forecast(samples)
        self.assertEqual((result["samples"], result["capacity_changed"]), (59, False))
        self.assertAlmostEqual(result["rate"], GB, delta=1)
        samples[51].update(total=8 * GB, used=2 * GB, avail=6 * GB)
        self.assertTrue(forecast(samples)["capacity_changed"])

    def test_full(self):
        self.assertEqual(forecast(series([1000 * GB]))["status"], "full")

    def test_several_scans_on_one_day_count_once(self):
        samples = series([GB, 2 * GB])
        again = {**samples[1], "ts": samples[1]["ts"] + 60, "used": 3 * GB}
        self.assertEqual([s["used"] for s in daily(samples + [again])], [GB, 3 * GB])


if __name__ == "__main__":
    unittest.main()
