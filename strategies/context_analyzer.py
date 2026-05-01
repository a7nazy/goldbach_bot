import logging
import time
import os
import json
from datetime import datetime, timezone

logger = logging.getLogger("context_analyzer")

# Goldbach prime sequence used for Dealing Range calculations
GOLDBACH_PRIMES = [2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37, 41, 43, 47]

CACHE_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                         "data", "ohlcv_cache")


class ContextAnalyzer:
    """Builds market context from OHLCV data: Dealing Range, Bias, AMD, Price Area."""

    def __init__(self, trade_executor, api_delay_ms=200):
        self.executor = trade_executor
        self.api_delay = api_delay_ms / 1000.0
        os.makedirs(CACHE_DIR, exist_ok=True)

    def fetch_ohlcv(self, symbol, timeframe, limit=100):
        """Fetch candlestick data from Binance or local cache.

        Returns list of dicts with: open_time, open, high, low, close, volume.
        """
        # Check cache first
        cached = self._read_cache(symbol, timeframe)
        if cached and len(cached) >= limit:
            logger.debug("Using cached data for %s %s", symbol, timeframe)
            return cached[-limit:]

        # Fetch from Binance
        if self.executor.monitor_mode or self.executor.client is None:
            logger.warning("No Binance connection - cannot fetch OHLCV for %s", symbol)
            if cached:
                return cached[-limit:]
            return []

        try:
            time.sleep(self.api_delay)
            klines = self.executor.client.futures_klines(
                symbol=symbol,
                interval=timeframe,
                limit=limit
            )

            candles = []
            for k in klines:
                candles.append({
                    "open_time": int(k[0]),
                    "open": float(k[1]),
                    "high": float(k[2]),
                    "low": float(k[3]),
                    "close": float(k[4]),
                    "volume": float(k[5]),
                    "close_time": int(k[6])
                })

            # Save to cache
            self._write_cache(symbol, timeframe, candles)
            logger.info("Fetched %d candles for %s %s", len(candles), symbol, timeframe)
            return candles

        except Exception as e:
            logger.error("OHLCV fetch failed for %s %s: %s", symbol, timeframe, str(e))
            if cached:
                return cached[-limit:]
            return []

    def build_context(self, symbol, candles_by_tf):
        """Build complete market context for a symbol.

        Args:
            symbol: Trading pair string
            candles_by_tf: dict mapping timeframe strings to candle lists

        Returns a context dict used by all strategies.
        """
        context = {
            "symbol": symbol,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "dealing_range": None,
            "bias": "NEUTRAL",
            "amd_phase": "UNKNOWN",
            "price_area": "UNKNOWN",
            "current_price": 0,
            "goldbach_number": 0,
            "weekly_candles": candles_by_tf.get("1w", []),
            "daily_candles": candles_by_tf.get("1d", []),
            "h1_candles": candles_by_tf.get("1h", []),
            "m15_candles": candles_by_tf.get("15m", []),
            "m5_candles": candles_by_tf.get("5m", [])
        }

        # Need at least daily and H1 data to build context
        daily = candles_by_tf.get("1d", [])
        h1 = candles_by_tf.get("1h", [])

        if not daily or not h1:
            logger.warning("Insufficient data for %s context", symbol)
            return context

        # Current price from latest candle
        if h1:
            context["current_price"] = h1[-1]["close"]

        # Step 1: Calculate Dealing Range from higher timeframe
        context["dealing_range"] = self._calc_dealing_range(daily)

        # Step 2: Determine Bias
        if context["dealing_range"]:
            context["bias"] = self._determine_bias(
                context["current_price"], context["dealing_range"]
            )

        # Step 3: Determine AMD phase
        context["amd_phase"] = self._determine_amd(h1, context["dealing_range"])

        # Step 4: Determine Price Area
        if context["dealing_range"]:
            context["price_area"] = self._determine_price_area(
                context["current_price"], context["dealing_range"]
            )

        # Step 5: Calculate nearest Goldbach number
        if context["dealing_range"]:
            dr = context["dealing_range"]
            range_size = dr["high"] - dr["low"]
            context["goldbach_number"] = self._nearest_goldbach(range_size)

        logger.info(
            "Context built for %s: bias=%s amd=%s area=%s gb=%s",
            symbol, context["bias"], context["amd_phase"],
            context["price_area"], context["goldbach_number"]
        )
        return context

    def _calc_dealing_range(self, daily_candles, lookback=20):
        # Identify the current PO3 Dealing Range from recent daily candles
        if len(daily_candles) < lookback:
            lookback = len(daily_candles)

        recent = daily_candles[-lookback:]
        high = max(c["high"] for c in recent)
        low = min(c["low"] for c in recent)
        mid = (high + low) / 2

        # Premium zone: upper half / Discount zone: lower half
        premium_start = mid
        discount_end = mid

        return {
            "high": high,
            "low": low,
            "mid": mid,
            "range": high - low,
            "premium_start": premium_start,
            "discount_end": discount_end
        }

    def _determine_bias(self, current_price, dr):
        # Bias based on where price sits within the Dealing Range
        if current_price > dr["mid"]:
            return "BEARISH"  # Price in premium = expecting move down
        elif current_price < dr["mid"]:
            return "BULLISH"  # Price in discount = expecting move up
        else:
            return "NEUTRAL"

    def _determine_amd(self, h1_candles, dr):
        # Simplified AMD detection from recent H1 candle behavior
        if not h1_candles or len(h1_candles) < 10 or not dr:
            return "UNKNOWN"

        recent = h1_candles[-10:]
        avg_volume = sum(c["volume"] for c in h1_candles[-20:]) / min(len(h1_candles), 20)
        last_volume = recent[-1]["volume"]
        price_move = abs(recent[-1]["close"] - recent[0]["open"])
        range_pct = price_move / dr["range"] if dr["range"] > 0 else 0

        # High volume with small movement = Accumulation
        if last_volume > avg_volume * 1.2 and range_pct < 0.1:
            return "ACCUMULATION"
        # High volume with large movement toward extremes = Manipulation
        elif last_volume > avg_volume * 1.5 and range_pct > 0.15:
            return "MANIPULATION"
        # Steady movement with moderate volume = Distribution
        elif range_pct > 0.1:
            return "DISTRIBUTION"
        else:
            return "ACCUMULATION"

    def _determine_price_area(self, current_price, dr):
        # Where exactly price is within the dealing range
        if dr["range"] == 0:
            return "UNKNOWN"

        position = (current_price - dr["low"]) / dr["range"]

        if position > 0.75:
            return "EXTREME_PREMIUM"
        elif position > 0.5:
            return "PREMIUM"
        elif position > 0.25:
            return "DISCOUNT"
        else:
            return "EXTREME_DISCOUNT"

    def _nearest_goldbach(self, range_size):
        # Find the nearest Goldbach prime that relates to the range size
        if range_size <= 0:
            return 0

        # Normalize range and find closest Goldbach prime
        for prime in GOLDBACH_PRIMES:
            if prime >= range_size * 0.01:
                return prime
        return GOLDBACH_PRIMES[-1]

    def _cache_key(self, symbol, timeframe):
        return f"{symbol}_{timeframe}.json"

    def _read_cache(self, symbol, timeframe):
        filepath = os.path.join(CACHE_DIR, self._cache_key(symbol, timeframe))
        if not os.path.isfile(filepath):
            return None
        try:
            with open(filepath, "r") as f:
                return json.load(f)
        except (json.JSONDecodeError, OSError):
            return None

    def _write_cache(self, symbol, timeframe, candles):
        filepath = os.path.join(CACHE_DIR, self._cache_key(symbol, timeframe))
        try:
            with open(filepath, "w") as f:
                json.dump(candles, f)
        except OSError as e:
            logger.error("Cache write failed for %s: %s", filepath, str(e))
