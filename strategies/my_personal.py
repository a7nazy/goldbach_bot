import logging

logger = logging.getLogger("strategy.my_personal")

STRATEGY_NAME = "My Personal"


def scan(context):
    """Scan for My Personal strategy setup.

    Logic: Look for Order Block on H1 that was broken then price returned to it,
    confirmed by the current Bias from the Dealing Range.
    Entry on the retest of the OB, SL beyond OB, TP at next structure level.
    """
    h1 = context.get("h1_candles", [])
    bias = context.get("bias", "NEUTRAL")
    dr = context.get("dealing_range")
    current_price = context.get("current_price", 0)
    symbol = context.get("symbol", "")

    if not h1 or len(h1) < 20 or not dr or bias == "NEUTRAL":
        return None

    # Identify potential Order Block: last bearish candle before a bullish move (for LONG)
    # or last bullish candle before a bearish move (for SHORT)
    ob = _find_ob(h1, bias)
    if not ob:
        return None

    # Check if price has returned to the OB zone (retest)
    if not _is_retesting_ob(current_price, ob, bias):
        return None

    # Build signal
    if bias == "BULLISH":
        entry = ob["high"]
        sl = ob["low"] - (ob["high"] - ob["low"]) * 0.15
        tp = dr["mid"] + (dr["mid"] - ob["low"]) * 0.5
        direction = "LONG"
    else:
        entry = ob["low"]
        sl = ob["high"] + (ob["high"] - ob["low"]) * 0.15
        tp = dr["mid"] - (ob["high"] - dr["mid"]) * 0.5
        direction = "SHORT"

    # Calculate RR
    risk = abs(entry - sl)
    reward = abs(tp - entry)
    if risk <= 0:
        return None
    rr = reward / risk

    # Minimum RR filter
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
        "sl_distance_pct": round(abs(entry - sl) / entry * 100, 2),
        "tp_distance_pct": round(abs(tp - entry) / entry * 100, 2),
        "bias": bias,
        "kill_zone": ""
    }

    logger.info("My Personal signal found: %s %s entry=%.4f rr=%.2f",
                symbol, direction, entry, rr)
    return signal


def _find_ob(candles, bias):
    """Find the most recent Order Block matching the bias."""
    # Look at the last 15 candles for OB pattern
    search_range = candles[-15:]

    for i in range(len(search_range) - 2, 0, -1):
        candle = search_range[i]
        next_candle = search_range[i + 1] if i + 1 < len(search_range) else None

        if not next_candle:
            continue

        body = abs(candle["close"] - candle["open"])
        next_body = abs(next_candle["close"] - next_candle["open"])

        if body <= 0 or next_body <= 0:
            continue

        if bias == "BULLISH":
            # Bearish candle followed by strong bullish candle (engulfing)
            is_bearish = candle["close"] < candle["open"]
            is_bullish_next = next_candle["close"] > next_candle["open"]
            is_strong = next_body > body * 1.2

            if is_bearish and is_bullish_next and is_strong:
                return {
                    "high": candle["open"],
                    "low": candle["low"],
                    "index": i
                }

        elif bias == "BEARISH":
            # Bullish candle followed by strong bearish candle
            is_bullish = candle["close"] > candle["open"]
            is_bearish_next = next_candle["close"] < next_candle["open"]
            is_strong = next_body > body * 1.2

            if is_bullish and is_bearish_next and is_strong:
                return {
                    "high": candle["high"],
                    "low": candle["open"],
                    "index": i
                }

    return None


def _is_retesting_ob(price, ob, bias):
    """Check if current price is within the OB zone (retest)."""
    ob_range = ob["high"] - ob["low"]
    buffer = ob_range * 0.1  # 10% buffer around OB

    if bias == "BULLISH":
        return ob["low"] - buffer <= price <= ob["high"] + buffer
    else:
        return ob["low"] - buffer <= price <= ob["high"] + buffer
