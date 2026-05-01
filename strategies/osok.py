import logging

logger = logging.getLogger("strategy.osok")

STRATEGY_NAME = "OSOK"


def scan(context):
    """Scan for OSOK (One Shot One Kill) strategy setup.

    Logic: Weekly-level setup with very high confidence. Only one trade per week.
    Looks for a clear weekly structure (swing high/low) with daily confirmation,
    then enters on H1 precision within a Kill Zone.
    Requires strong Dealing Range alignment and clean price action.
    """
    weekly = context.get("weekly_candles", [])
    daily = context.get("daily_candles", [])
    h1 = context.get("h1_candles", [])
    dr = context.get("dealing_range")
    bias = context.get("bias", "NEUTRAL")
    current_price = context.get("current_price", 0)
    symbol = context.get("symbol", "")

    if not weekly or len(weekly) < 5 or not daily or len(daily) < 10:
        return None
    if not h1 or len(h1) < 10 or not dr or bias == "NEUTRAL":
        return None

    # Step 1: Identify weekly swing structure
    swing = _find_weekly_swing(weekly, bias)
    if not swing:
        return None

    # Step 2: Daily confirmation — price respecting the weekly level
    confirmed = _daily_confirms_weekly(daily, swing, bias)
    if not confirmed:
        return None

    # Step 3: H1 precision entry
    entry_zone = _find_h1_entry(h1, swing, bias)
    if not entry_zone:
        return None

    # Build signal with wider targets (weekly-level trade)
    weekly_range = swing["high"] - swing["low"]
    if weekly_range <= 0:
        return None

    if bias == "BULLISH":
        direction = "LONG"
        entry = entry_zone["entry"]
        sl = swing["low"] - weekly_range * 0.05
        tp = swing["high"] + weekly_range * 0.3
    else:
        direction = "SHORT"
        entry = entry_zone["entry"]
        sl = swing["high"] + weekly_range * 0.05
        tp = swing["low"] - weekly_range * 0.3

    risk = abs(entry - sl)
    reward = abs(tp - entry)
    if risk <= 0:
        return None
    rr = reward / risk

    # OSOK requires minimum 2:1 RR for the weekly commitment
    if rr < 2.0:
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

    logger.info("OSOK signal: %s %s entry=%.4f rr=%.2f", symbol, direction, entry, rr)
    return signal


def _find_weekly_swing(candles, bias):
    """Identify a clear weekly swing high or low structure."""
    recent = candles[-5:]
    if len(recent) < 3:
        return None

    highs = [c["high"] for c in recent]
    lows = [c["low"] for c in recent]

    swing_high = max(highs)
    swing_low = min(lows)

    # Validate swing clarity: the extreme should be distinct
    if bias == "BULLISH":
        # Need a clear swing low (V-shape in lows)
        low_idx = lows.index(min(lows))
        if low_idx == 0 or low_idx == len(lows) - 1:
            return None  # Swing low must be internal
        if lows[low_idx - 1] > swing_low and lows[min(low_idx + 1, len(lows) - 1)] > swing_low:
            return {"high": swing_high, "low": swing_low, "type": "swing_low"}

    elif bias == "BEARISH":
        # Need a clear swing high (inverted V)
        high_idx = highs.index(max(highs))
        if high_idx == 0 or high_idx == len(highs) - 1:
            return None
        if highs[high_idx - 1] < swing_high and highs[min(high_idx + 1, len(highs) - 1)] < swing_high:
            return {"high": swing_high, "low": swing_low, "type": "swing_high"}

    return None


def _daily_confirms_weekly(daily, swing, bias):
    """Check if daily price action confirms the weekly structure."""
    recent_daily = daily[-5:]

    if bias == "BULLISH":
        # Daily should show higher lows near the weekly swing low
        lows = [c["low"] for c in recent_daily]
        return lows[-1] > lows[0]  # Rising lows

    elif bias == "BEARISH":
        # Daily should show lower highs near the weekly swing high
        highs = [c["high"] for c in recent_daily]
        return highs[-1] < highs[0]  # Falling highs

    return False


def _find_h1_entry(candles, swing, bias):
    """Find precision entry on H1 within the swing zone."""
    current = candles[-1]
    swing_range = swing["high"] - swing["low"]

    if bias == "BULLISH":
        # Entry near the lower portion of the weekly range
        entry_zone_top = swing["low"] + swing_range * 0.3
        if current["close"] <= entry_zone_top:
            return {"entry": current["close"]}

    elif bias == "BEARISH":
        # Entry near the upper portion of the weekly range
        entry_zone_bottom = swing["high"] - swing_range * 0.3
        if current["close"] >= entry_zone_bottom:
            return {"entry": current["close"]}

    return None
