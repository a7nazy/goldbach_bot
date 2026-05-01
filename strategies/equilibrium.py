import logging

logger = logging.getLogger("strategy.equilibrium")

STRATEGY_NAME = "Equilibrium"


def scan(context):
    """Scan for Equilibrium strategy setup.

    Logic: Price reaches the 50% level (equilibrium) of the current Dealing Range.
    Look for a clear reaction (rejection candle) at that level.
    Trade in the direction of the reaction, confirmed by Bias.
    """
    h1 = context.get("h1_candles", [])
    m15 = context.get("m15_candles", [])
    dr = context.get("dealing_range")
    bias = context.get("bias", "NEUTRAL")
    current_price = context.get("current_price", 0)
    symbol = context.get("symbol", "")

    if not dr or not m15 or len(m15) < 10:
        return None

    eq_level = dr["mid"]
    eq_zone_size = dr["range"] * 0.03  # 3% zone around equilibrium

    # Check if price is near equilibrium
    if abs(current_price - eq_level) > eq_zone_size:
        return None

    # Look for rejection candle at equilibrium on M15
    rejection = _find_rejection(m15[-5:], eq_level, bias)
    if not rejection:
        return None

    # Build signal
    candle_range = dr["range"]
    if bias == "BULLISH":
        direction = "LONG"
        entry = current_price
        sl = eq_level - candle_range * 0.05
        tp = eq_level + candle_range * 0.15
    elif bias == "BEARISH":
        direction = "SHORT"
        entry = current_price
        sl = eq_level + candle_range * 0.05
        tp = eq_level - candle_range * 0.15
    else:
        return None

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

    logger.info("Equilibrium signal: %s %s entry=%.4f rr=%.2f", symbol, direction, entry, rr)
    return signal


def _find_rejection(candles, eq_level, bias):
    """Look for a rejection candle pattern near equilibrium."""
    for candle in reversed(candles):
        body = abs(candle["close"] - candle["open"])
        upper_wick = candle["high"] - max(candle["open"], candle["close"])
        lower_wick = min(candle["open"], candle["close"]) - candle["low"]
        total_range = candle["high"] - candle["low"]

        if total_range <= 0:
            continue

        if bias == "BULLISH":
            # Long lower wick touching equilibrium = bullish rejection
            if lower_wick > body * 1.5 and candle["low"] <= eq_level:
                return candle
        elif bias == "BEARISH":
            # Long upper wick touching equilibrium = bearish rejection
            if upper_wick > body * 1.5 and candle["high"] >= eq_level:
                return candle

    return None
