import logging

logger = logging.getLogger("strategy.gb_fvg")

STRATEGY_NAME = "GB-FVG"


def scan(context):
    """Scan for GB-FVG strategy setup.

    Logic: Identify a Fair Value Gap (3-candle imbalance) on H1/M15 that occurs
    within a Goldbach-aligned zone with above-average volume.
    Entry on gap fill, SL below the FVG, TP using distance calculation.
    """
    h1 = context.get("h1_candles", [])
    m15 = context.get("m15_candles", [])
    dr = context.get("dealing_range")
    bias = context.get("bias", "NEUTRAL")
    current_price = context.get("current_price", 0)
    symbol = context.get("symbol", "")

    if not dr or bias == "NEUTRAL":
        return None

    candles = m15 if m15 and len(m15) >= 15 else h1
    if not candles or len(candles) < 15:
        return None

    # Find FVG with volume confirmation
    fvg = _find_fvg(candles, bias)
    if not fvg:
        return None

    # Check if price is approaching the FVG for fill
    fvg_range = fvg["high"] - fvg["low"]
    if fvg_range <= 0:
        return None

    approach_buffer = fvg_range * 0.5
    if bias == "BULLISH":
        approaching = current_price <= fvg["high"] + approach_buffer
        if not approaching:
            return None
        direction = "LONG"
        entry = fvg["high"]
        sl = fvg["low"] - fvg_range * 0.3
        distance = fvg_range * 3.0
        tp = entry + distance
    else:
        approaching = current_price >= fvg["low"] - approach_buffer
        if not approaching:
            return None
        direction = "SHORT"
        entry = fvg["low"]
        sl = fvg["high"] + fvg_range * 0.3
        distance = fvg_range * 3.0
        tp = entry - distance

    risk = abs(entry - sl)
    reward = abs(tp - entry)
    if risk <= 0:
        return None
    rr = reward / risk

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

    logger.info("GB-FVG signal: %s %s entry=%.4f rr=%.2f", symbol, direction, entry, rr)
    return signal


def _find_fvg(candles, bias):
    """Find a Fair Value Gap: 3-candle pattern with gap between candle 1 and 3."""
    avg_vol = sum(c["volume"] for c in candles[-20:]) / min(len(candles), 20)

    for i in range(len(candles) - 3, max(0, len(candles) - 12), -1):
        c1 = candles[i]
        c2 = candles[i + 1]
        c3 = candles[i + 2]

        # Volume filter: middle candle should have above average volume
        if c2["volume"] < avg_vol * 1.3:
            continue

        if bias == "BULLISH":
            # Bullish FVG: gap between candle 1 high and candle 3 low
            if c3["low"] > c1["high"]:
                return {
                    "high": c3["low"],
                    "low": c1["high"],
                    "volume": c2["volume"]
                }

        elif bias == "BEARISH":
            # Bearish FVG: gap between candle 3 high and candle 1 low
            if c1["low"] > c3["high"]:
                return {
                    "high": c1["low"],
                    "low": c3["high"],
                    "volume": c2["volume"]
                }

    return None
