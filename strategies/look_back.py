import logging

logger = logging.getLogger("strategy.look_back")

STRATEGY_NAME = "Look Back"

# Goldbach-significant day numbers within a month
GOLDBACH_DAYS = [2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31]


def scan(context):
    """Scan for Look Back strategy setup.

    Logic: Monthly-level pattern that recurs on Goldbach Time days.
    Looks at monthly/weekly structure for a clear directional bias,
    then checks if the current day is a Goldbach day (prime-numbered day).
    Entry on daily close confirmation with wide SL/TP for multi-day hold.
    """
    daily = context.get("daily_candles", [])
    weekly = context.get("weekly_candles", [])
    dr = context.get("dealing_range")
    bias = context.get("bias", "NEUTRAL")
    current_price = context.get("current_price", 0)
    symbol = context.get("symbol", "")

    if not daily or len(daily) < 20 or not weekly or len(weekly) < 4:
        return None
    if not dr or bias == "NEUTRAL":
        return None

    # Step 1: Check if today is a Goldbach day
    last_candle_time = daily[-1].get("open_time", 0)
    if last_candle_time > 0:
        from datetime import datetime, timezone
        dt = datetime.fromtimestamp(last_candle_time / 1000, tz=timezone.utc)
        day_of_month = dt.day
    else:
        return None

    if day_of_month not in GOLDBACH_DAYS:
        return None

    # Step 2: Monthly structure — clear trend over last 20 daily candles
    trend = _assess_monthly_trend(daily[-20:])
    if trend == "NONE":
        return None

    # Step 3: Weekly confirmation
    if not _weekly_confirms(weekly, trend):
        return None

    # Step 4: Build wide signal for multi-day hold
    daily_atr = _calc_atr(daily[-14:])
    if daily_atr <= 0:
        return None

    if trend == "UP" and bias == "BULLISH":
        direction = "LONG"
        entry = current_price
        sl = entry - daily_atr * 2.0
        tp = entry + daily_atr * 4.0
    elif trend == "DOWN" and bias == "BEARISH":
        direction = "SHORT"
        entry = current_price
        sl = entry + daily_atr * 2.0
        tp = entry - daily_atr * 4.0
    else:
        return None

    risk = abs(entry - sl)
    reward = abs(tp - entry)
    if risk <= 0:
        return None
    rr = reward / risk

    if rr < 1.0:
        return None

    signal = {
        "symbol": symbol,
        "strategy": STRATEGY_NAME,
        "direction": direction,
        "entry": round(entry, 8),
        "sl": round(sl, 8),
        "tp": round(tp, 8),
        "rr": round(rr, 2),
        "sl_distance_pct": round(risk / entry * 100, 2),
        "tp_distance_pct": round(reward / entry * 100, 2),
        "bias": bias,
        "kill_zone": ""
    }

    logger.info("Look Back signal: %s %s entry=%.4f rr=%.2f (day %d)",
                symbol, direction, entry, rr, day_of_month)
    return signal


def _assess_monthly_trend(daily_candles):
    """Determine if there is a clear monthly trend from daily data."""
    if len(daily_candles) < 10:
        return "NONE"

    first_half = daily_candles[:len(daily_candles) // 2]
    second_half = daily_candles[len(daily_candles) // 2:]

    avg_first = sum(c["close"] for c in first_half) / len(first_half)
    avg_second = sum(c["close"] for c in second_half) / len(second_half)

    change_pct = (avg_second - avg_first) / avg_first * 100

    if change_pct > 2.0:
        return "UP"
    elif change_pct < -2.0:
        return "DOWN"
    return "NONE"


def _weekly_confirms(weekly, trend):
    """Check if weekly candles confirm the monthly trend direction."""
    if len(weekly) < 2:
        return False

    last_two = weekly[-2:]
    if trend == "UP":
        return last_two[-1]["close"] > last_two[-2]["close"]
    elif trend == "DOWN":
        return last_two[-1]["close"] < last_two[-2]["close"]
    return False


def _calc_atr(candles):
    """Calculate Average True Range from daily candles."""
    if len(candles) < 2:
        return 0

    trs = []
    for i in range(1, len(candles)):
        high = candles[i]["high"]
        low = candles[i]["low"]
        prev_close = candles[i - 1]["close"]
        tr = max(high - low, abs(high - prev_close), abs(low - prev_close))
        trs.append(tr)

    return sum(trs) / len(trs) if trs else 0
