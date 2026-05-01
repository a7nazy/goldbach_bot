import logging

logger = logging.getLogger("strategy.hippo")

STRATEGY_NAME = "HIPPO"


def scan(context):
    """Scan for HIPPO strategy setup.

    Logic: Identify a specific structure formation on M15/M5 within active Kill Zone.
    HIPPO looks for High/Low sweeps followed by internal structure shift,
    then entry on the pullback to a key level.
    """
    m15 = context.get("m15_candles", [])
    m5 = context.get("m5_candles", [])
    dr = context.get("dealing_range")
    bias = context.get("bias", "NEUTRAL")
    current_price = context.get("current_price", 0)
    symbol = context.get("symbol", "")

    if not m15 or len(m15) < 20 or not dr or bias == "NEUTRAL":
        return None

    candles = m5 if m5 and len(m5) >= 20 else m15

    # Step 1: Find liquidity sweep (high/low taken then reversed)
    sweep = _find_liquidity_sweep(candles, bias)
    if not sweep:
        return None

    # Step 2: Confirm internal structure shift after sweep
    shift = _confirm_structure_shift(candles, sweep["index"], bias)
    if not shift:
        return None

    # Step 3: Find entry on pullback
    if bias == "BULLISH":
        direction = "LONG"
        entry = sweep["reaction_low"] + (sweep["sweep_high"] - sweep["reaction_low"]) * 0.5
        sl = sweep["reaction_low"] - (sweep["sweep_high"] - sweep["reaction_low"]) * 0.2
        tp = sweep["sweep_high"] + (sweep["sweep_high"] - sweep["reaction_low"]) * 1.0
    else:
        direction = "SHORT"
        entry = sweep["reaction_high"] - (sweep["reaction_high"] - sweep["sweep_low"]) * 0.5
        sl = sweep["reaction_high"] + (sweep["reaction_high"] - sweep["sweep_low"]) * 0.2
        tp = sweep["sweep_low"] - (sweep["reaction_high"] - sweep["sweep_low"]) * 1.0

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

    logger.info("HIPPO signal: %s %s entry=%.4f rr=%.2f", symbol, direction, entry, rr)
    return signal


def _find_liquidity_sweep(candles, bias):
    """Detect a liquidity sweep pattern in recent candles."""
    recent = candles[-15:]

    for i in range(len(recent) - 3, 2, -1):
        prev_high = max(c["high"] for c in recent[max(0, i - 5):i])
        prev_low = min(c["low"] for c in recent[max(0, i - 5):i])

        sweep_candle = recent[i]
        reaction_candle = recent[i + 1] if i + 1 < len(recent) else None
        if not reaction_candle:
            continue

        if bias == "BULLISH":
            # Price sweeps below previous low then rejects upward
            swept_low = sweep_candle["low"] < prev_low
            rejected = reaction_candle["close"] > sweep_candle["close"]
            strong_body = abs(reaction_candle["close"] - reaction_candle["open"]) > \
                         abs(sweep_candle["close"] - sweep_candle["open"]) * 0.8

            if swept_low and rejected and strong_body:
                return {
                    "sweep_high": prev_high,
                    "sweep_low": sweep_candle["low"],
                    "reaction_low": sweep_candle["low"],
                    "reaction_high": reaction_candle["high"],
                    "index": i
                }

        elif bias == "BEARISH":
            # Price sweeps above previous high then rejects downward
            swept_high = sweep_candle["high"] > prev_high
            rejected = reaction_candle["close"] < sweep_candle["close"]
            strong_body = abs(reaction_candle["close"] - reaction_candle["open"]) > \
                         abs(sweep_candle["close"] - sweep_candle["open"]) * 0.8

            if swept_high and rejected and strong_body:
                return {
                    "sweep_high": sweep_candle["high"],
                    "sweep_low": prev_low,
                    "reaction_low": reaction_candle["low"],
                    "reaction_high": sweep_candle["high"],
                    "index": i
                }

    return None


def _confirm_structure_shift(candles, sweep_idx, bias):
    """Verify internal structure shift after a liquidity sweep."""
    if sweep_idx + 3 >= len(candles):
        return False

    after_sweep = candles[sweep_idx + 1:sweep_idx + 4]

    if bias == "BULLISH":
        # Higher highs and higher lows after sweep
        highs_rising = all(after_sweep[j]["high"] >= after_sweep[j - 1]["high"]
                          for j in range(1, len(after_sweep)))
        return highs_rising

    elif bias == "BEARISH":
        # Lower highs and lower lows after sweep
        lows_falling = all(after_sweep[j]["low"] <= after_sweep[j - 1]["low"]
                          for j in range(1, len(after_sweep)))
        return lows_falling

    return False
