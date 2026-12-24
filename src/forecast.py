"""Fill-date estimate. Pure functions, no I/O."""
from __future__ import annotations

import math
import statistics
import time

DAY = 86400
MIN_SPAN_DAYS = 14
MIN_SAMPLES = 10
WINDOW_DAYS = 90
RECENT_DAYS = 14
MIN_POINTS = 5              # samples needed to judge the pace of a part of the window
PACE_CHANGE = 3             # times faster or slower: more than ordinary ups and downs
STALE_DAYS = 3              # no estimate from readings older than this
HORIZON_DAYS = 730
MIN_SPREAD = 0.1
CAPACITY_CHANGE = 0.005     # a volume that changed size by more than 0.5 % starts over


def daily(samples: list) -> list:
    """Last sample of each local calendar day, oldest first."""
    days = {}
    for sample in sorted(samples, key=lambda s: s["ts"]):
        days[time.localtime(sample["ts"])[:3]] = sample
    return list(days.values())


def slopes(points: list) -> tuple:
    """Theil-Sen slope with Sen's 95 % interval: (low, median, high) per second."""
    pairs = sorted((y2 - y1) / (x2 - x1) for i, (x1, y1) in enumerate(points)
                   for x2, y2 in points[i + 1:] if x2 > x1)
    n = len(points)
    spread = 1.96 * math.sqrt(n * (n - 1) * (2 * n + 5) / 18)
    low = max(0, math.floor((len(pairs) - spread) / 2))
    high = min(len(pairs) - 1, math.ceil((len(pairs) + spread) / 2))
    return pairs[low], statistics.median(pairs), pairs[high]


def one_capacity(series: list) -> tuple:
    """(samples since the volume last changed size, whether it did). One odd reading
    between two equal ones is an error, not a change of size, and is left out."""
    def same(a, b):
        return abs(a["total"] - b["total"]) <= CAPACITY_CHANGE * b["total"]

    series = [s for i, s in enumerate(series) if not 0 < i < len(series) - 1
              or same(s, series[i - 1]) or not same(series[i - 1], series[i + 1])]
    start = len(series)
    while start and same(series[start - 1], series[-1]):
        start -= 1
    return series[start:], start > 0


def current_pace(points: list, avail: float) -> tuple:
    """(pace now, pace before the last two weeks or None if it did not change much).

    The pace now is the middle one of the medians over the whole period, the last two
    weeks and the last week. One big copy or clean-up rarely moves two of the three;
    a lasting change does after about a week.
    """
    def since(days):        # an hour of slack, as below
        return [p for p in points if p[0] >= points[-1][0] - days - 1 / 24]

    recent, week = since(RECENT_DAYS), since(RECENT_DAYS / 2)
    older = points[:len(points) - len(recent) + 1]
    whole = slopes(points)[1]
    if min(len(recent), len(week), len(older)) < MIN_POINTS:
        return whole, None
    pace, before = statistics.median((whole, slopes(recent)[1], slopes(week)[1])), slopes(older)[1]
    slow, fast = sorted((pace, before))
    # Changed: clearly, and enough to matter for this volume.
    changed = fast > 0 and slow < fast / PACE_CHANGE and (fast - slow) * HORIZON_DAYS >= avail
    return pace, before if changed else None


def forecast(samples: list, now: float | None = None) -> dict:
    """Estimate when a volume fills up.

    status: insufficient | stale | full | not_filling | unclear | beyond | estimate
    Rates are bytes per day; days are counted from `now` (default: the last sample).
    recent_days: days left at the pace of now, whatever the status; None if not growing.
    before: the earlier pace if it changed; the estimate then rests on the last two weeks.
    """
    series, capacity_changed = one_capacity(daily(samples))
    series = [s for s in series if series[-1]["ts"] - s["ts"] <= WINDOW_DAYS * DAY]
    span = (series[-1]["ts"] - series[0]["ts"]) / DAY if series else 0
    age = max(0, now - series[-1]["ts"]) / DAY if series and now else 0
    result = {"samples": len(series), "span_days": round(span, 1), "age_days": round(age, 1),
              "need_samples": MIN_SAMPLES, "need_days": MIN_SPAN_DAYS,
              "capacity_changed": capacity_changed, "recent_days": None, "before": None}
    if series and series[-1]["avail"] <= 0:
        return {**result, "status": "full", "days": 0}
    # An hour of slack: 14 daily scans rarely start at exactly the same second.
    if span < MIN_SPAN_DAYS - 1 / 24 or len(series) < MIN_SAMPLES:
        return {**result, "status": "insufficient"}

    avail = series[-1]["avail"]
    points = [(s["ts"] / DAY, s["used"]) for s in series]
    pace, before = current_pace(points, avail)
    if before is not None:
        points = [p for p in points if p[0] >= points[-1][0] - RECENT_DAYS - 1 / 24]
        span = points[-1][0] - points[0][0]
        result.update(before=before, samples=len(points), span_days=round(span, 1))
    low, rate, high = slopes(points)
    if before is not None:
        rate = pace
    # Storage grows in bursts, so Sen's interval alone is far too narrow. Widen it
    # with the pace of the earlier and of the later half, with the plain average and
    # its error (which count one-off jumps), and never claim better than +-10 %.
    middle = len(points) // 2
    average = (points[-1][1] - points[0][1]) / span
    steps = [(y2 - y1) - average * (x2 - x1) for (x1, y1), (x2, y2) in zip(points, points[1:])]
    error = 1.96 * math.sqrt(sum(step * step for step in steps)) / span
    paces = [slopes(points[:middle + 1])[1], slopes(points[middle:])[1], pace,
             average - error, average + error,
             rate - MIN_SPREAD * abs(rate), rate + MIN_SPREAD * abs(rate)]
    low, high = min(low, *paces), max(high, *paces)

    def left(speed):
        """Days from now until the volume is full at this speed."""
        return max(0, avail / speed - age)

    result.update(rate=rate, rate_low=low, rate_high=high,
                  recent_days=left(pace) if pace > 0 else None)
    if age > STALE_DAYS:
        return {**result, "status": "stale"}
    result["earliest"] = left(high) if high * HORIZON_DAYS >= avail else None
    if rate <= 0:
        return {**result, "status": "not_filling"}
    if low <= 0:
        return {**result, "status": "unclear"}

    days, latest = left(rate), left(low)
    return {**result, "status": "beyond" if days > HORIZON_DAYS else "estimate",
            "days": days,
            "latest": latest if latest <= HORIZON_DAYS else None,
            "date": series[-1]["ts"] + avail / rate * DAY if days <= HORIZON_DAYS else None}
