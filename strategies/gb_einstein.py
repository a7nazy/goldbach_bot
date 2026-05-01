import logging
from datetime import datetime, timezone

logger = logging.getLogger("strategy.gb_einstein")

STRATEGY_NAME = "GB-Einstein"

# Golden Minutes: specific minute offsets within Kill Zone hours
# where high-energy moves are historically concentrated
GOLDEN_MINUTE_RANGES = [
    (0, 5),    # First 5 minutes of the hour
    (15, 20),  # Quarter-hour mark
    (30, 35),  # Half-hour mark
    (45, 50),  # Three-quarter mark
]


def scan(context):
    """Scan for GB-Einstein strategy setup.

    Logic: Detect energy clustering in Golden Minutes within active Kill Zones.
    These are narrow time windows where price makes decisive moves.
    Requires fast-timeframe confirmation (M5) and above-average volume spike.
    Tighter RR range but very short hold duration.
    """
    m5 = context.get("m5_candles", [])
    h1 = context.get("h1_candles", [])
    dr = context.get("dealing_range")
    bias = context.get("bias", "NEUTRAL")
    current_price = context.get("current_price", 0)
    symbol = context.get("symbol", "")

    if not m5 or len(m5) < 15 or not dr or bias == "NEUTRAL":
        return None

    # Step 1: Check if we are in a Golden Minute window
    now = datetime.now(timezone.utc)
    current_minute = now.minute
    in_golden = False
    for start, end in GOLDEN_MINUTE_RANGES:
        if start <= current_minute <= end:
            in_golden = True
            break

    if not in_golden:
        return None

    # Step 2: Look for energy spike on M5 (volume + body size)
    spike = _find_energy_spike(m5)
    if not spike:
        return None

    # Step 3: Determine direction from spike and bias alignment
    spike_direction = "LONG" if spike["close"] > spike["open"] else "SHORT"

    # Spike must align with overall bias
    if bias == "BULLISH" and spike_direction != "LONG":
        return None
    if bias == "BEARISH" and spike_direction != "SHORT":
        return None

    direction = spike_direction

    # Step 4: Build tight signal for short-duration trade
    spike_body = abs(spike["close"] - spike["open"])
    spike_range = spike["high"] - spike["low"]

    if spike_body <= 0 or spike_range <= 0:
        return None

    if direction == "LONG":
        entry = spike["close"]
        sl = spike["low"] - spike_range * 0.1
        tp = entry + spike_body * 1.5
    else:
        entry = spike["close"]
        sl = spike["high"] + spike_range * 0.1
        tp = entry - spike_body * 1.5

    risk = abs(entry - sl)
    reward = abs(tp - entry)
    if risk <= 0:
        return None
    rr = reward / risk

    # Einstein accepts lower RR due to high win rate in golden minutes
    if rr < 0.5:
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

    logger.info("GB-Einstein signal: %s %s entry=%.4f rr=%.2f (minute=%d)",
                symbol, direction, entry, rr, current_minute)
    return signal


def _find_energy_spike(m5_candles):
    """Detect a high-energy M5 candle (volume + body size spike)."""
    if len(m5_candles) < 10:
        return None

    avg_vol = sum(c["volume"] for c in m5_candles[-10:]) / 10
    avg_body = sum(abs(c["close"] - c["open"]) for c in m5_candles[-10:]) / 10

    # Check last 3 candles for spike
    for candle in reversed(m5_candles[-3:]):
        body = abs(candle["close"] - candle["open"])
        vol = candle["volume"]

        # Both volume and body must be significantly above average
        if vol > avg_vol * 1.5 and body > avg_body * 1.5:
            return candle

    return None
