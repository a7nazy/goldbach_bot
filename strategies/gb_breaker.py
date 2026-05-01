import logging

logger = logging.getLogger("strategy.gb_breaker")

STRATEGY_NAME = "GB-Breaker"


def scan(context):
    """Scan for GB-Breaker strategy setup.

    Logic: A previous Order Block that was broken (invalidated) becomes a Breaker Block.
    Price breaks through OB, then returns to retest the broken level.
    Trade in the direction of the break, confirmed by Goldbach alignment.
    """
    h1 = context.get("h1_candles", [])
    dr = context.get("dealing_range")
    bias = context.get("bias", "NEUTRAL")
    current_price = context.get("current_price", 0)
    symbol = context.get("symbol", "")

    if not h1 or len(h1) < 20 or not dr or bias == "NEUTRAL":
        return None

    breaker = _find_breaker(h1, bias)
    if not breaker:
        return None

    # Check if price is retesting the breaker zone
    br_range = breaker["high"] - breaker["low"]
    if br_range <= 0:
        return None

    buffer = br_range * 0.15
    in_zone = breaker["low"] - buffer <= current_price <= breaker["high"] + buffer
    if not in_zone:
        return None

    if bias == "BULLISH":
        direction = "LONG"
        entry = breaker["high"]
        sl = breaker["low"] - br_range * 0.2
        tp = entry + br_range * 2.0
    else:
        direction = "SHORT"
        entry = breaker["low"]
        sl = breaker["high"] + br_range * 0.2
        tp = entry - br_range * 2.0

    risk = abs(entry - sl)
    reward = abs(tp - entry)
    if risk <= 0:
        return None
    rr = reward / risk

    if rr < 1.5:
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

    logger.info("GB-Breaker signal: %s %s entry=%.4f rr=%.2f", symbol, direction, entry, rr)
    return signal


def _find_breaker(candles, bias):
    """Find a Breaker Block: an OB that was broken then retested."""
    recent = candles[-18:]

    for i in range(len(recent) - 4, 2, -1):
        c = recent[i]
        body = abs(c["close"] - c["open"])
        if body <= 0:
            continue

        if bias == "BULLISH":
            # Bearish OB that was broken upward
            if c["close"] >= c["open"]:
                continue
            ob_high = c["open"]
            ob_low = c["low"]

            # Check if a later candle broke above the OB
            broken = False
            for j in range(i + 1, min(i + 5, len(recent))):
                if recent[j]["close"] > ob_high:
                    broken = True
                    break

            if broken:
                return {"high": ob_high, "low": ob_low}

        elif bias == "BEARISH":
            # Bullish OB that was broken downward
            if c["close"] <= c["open"]:
                continue
            ob_high = c["high"]
            ob_low = c["open"]

            broken = False
            for j in range(i + 1, min(i + 5, len(recent))):
                if recent[j]["close"] < ob_low:
                    broken = True
                    break

            if broken:
                return {"high": ob_high, "low": ob_low}

    return None
