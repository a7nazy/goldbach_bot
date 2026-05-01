import logging

logger = logging.getLogger("strategy.gb_ob")

STRATEGY_NAME = "GB-OB"


def scan(context):
    """Scan for GB-OB strategy setup.

    Logic: Find an Order Block on H1 whose size or position aligns with a
    Goldbach number from the current Dealing Range. Weaker RR than My Personal
    but higher frequency near end-of-week structure.
    """
    h1 = context.get("h1_candles", [])
    dr = context.get("dealing_range")
    bias = context.get("bias", "NEUTRAL")
    gb_num = context.get("goldbach_number", 0)
    current_price = context.get("current_price", 0)
    symbol = context.get("symbol", "")

    if not h1 or len(h1) < 15 or not dr or bias == "NEUTRAL" or gb_num == 0:
        return None

    # Find OB aligned with Goldbach number
    ob = _find_gb_aligned_ob(h1, dr, gb_num, bias)
    if not ob:
        return None

    # Check proximity to OB
    ob_range = ob["high"] - ob["low"]
    if ob_range <= 0:
        return None

    distance_to_ob = abs(current_price - ob["mid"]) / ob_range
    if distance_to_ob > 2.0:
        return None

    # Build signal
    if bias == "BULLISH":
        direction = "LONG"
        entry = ob["high"]
        sl = ob["low"] - ob_range * 0.15
        tp = entry + ob_range * 1.5
    else:
        direction = "SHORT"
        entry = ob["low"]
        sl = ob["high"] + ob_range * 0.15
        tp = entry - ob_range * 1.5

    risk = abs(entry - sl)
    reward = abs(tp - entry)
    if risk <= 0:
        return None
    rr = reward / risk

    if rr < 0.7:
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

    logger.info("GB-OB signal: %s %s entry=%.4f rr=%.2f", symbol, direction, entry, rr)
    return signal


def _find_gb_aligned_ob(candles, dr, gb_num, bias):
    """Find an OB whose position aligns with Goldbach divisions of the range."""
    gb_levels = []
    for i in range(1, gb_num + 1):
        level = dr["low"] + (dr["range"] * i / gb_num)
        gb_levels.append(level)

    recent = candles[-12:]
    for i in range(len(recent) - 2, 0, -1):
        c = recent[i]
        body = abs(c["close"] - c["open"])
        if body <= 0:
            continue

        ob_mid = (c["high"] + c["low"]) / 2

        # Check if OB midpoint is near any Goldbach level
        for gl in gb_levels:
            tolerance = dr["range"] * 0.02
            if abs(ob_mid - gl) <= tolerance:
                # Found aligned OB
                if bias == "BULLISH" and c["close"] < c["open"]:
                    return {"high": c["open"], "low": c["low"],
                            "mid": ob_mid, "gb_level": gl}
                elif bias == "BEARISH" and c["close"] > c["open"]:
                    return {"high": c["high"], "low": c["open"],
                            "mid": ob_mid, "gb_level": gl}

    return None
