"""
Goldbach Trading Bot - Main Supervisor
=======================================
Entry point for the live trading system.
Orchestrates: Kill Zone timing, context analysis, strategy scanning,
signal processing, trade execution, and Telegram notifications.

Usage:
    python bot.py

The bot reads all settings from config/ folder and operates accordingly.
If Binance credentials are missing or invalid, it runs in MONITOR MODE
(signals + alerts + logging, no auto-trading).
"""

import os
import sys
import json
import time
import logging
import signal as os_signal
from datetime import datetime, timezone

# ---------------------------------------------------------------------------
# Path setup — ensure imports work regardless of working directory
# ---------------------------------------------------------------------------
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE_DIR)

# ---------------------------------------------------------------------------
# Logging configuration
# ---------------------------------------------------------------------------
LOG_FORMAT = "%(asctime)s [%(name)s] %(levelname)s: %(message)s"
logging.basicConfig(
    level=logging.INFO,
    format=LOG_FORMAT,
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler(os.path.join(BASE_DIR, "logs", "bot.log"), encoding="utf-8")
    ]
)
logger = logging.getLogger("supervisor")

# ---------------------------------------------------------------------------
# Strategy config — exported for backtest.py to import
# ---------------------------------------------------------------------------
STRATEGY_CONFIG = None  # Populated at runtime from strategies_settings.json

# ---------------------------------------------------------------------------
# Import core modules
# ---------------------------------------------------------------------------
from core.telegram_bot import TelegramBot
from core.data_logger import DataLogger
from core.setup_builder import SetupBuilder
from core.trade_executor import TradeExecutor
from strategies.context_analyzer import ContextAnalyzer

# Import all strategy scan functions
from strategies import my_personal
from strategies import equilibrium
from strategies import hippo
from strategies import gb_ob
from strategies import gb_breaker
from strategies import gb_fvg
from strategies import osok
from strategies import look_back
from strategies import gb_einstein

# Map strategy keys to their scan modules
STRATEGY_MODULES = {
    "my_personal":  my_personal,
    "equilibrium":  equilibrium,
    "hippo":        hippo,
    "gb_ob":        gb_ob,
    "gb_breaker":   gb_breaker,
    "gb_fvg":       gb_fvg,
    "osok":         osok,
    "look_back":    look_back,
    "gb_einstein":  gb_einstein,
}


# =========================================================================
# Configuration loaders
# =========================================================================

def load_json(filename):
    """Load a JSON file from the config directory."""
    filepath = os.path.join(BASE_DIR, "config", filename)
    try:
        with open(filepath, "r", encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        logger.error("Config file not found: %s", filepath)
        sys.exit(1)
    except json.JSONDecodeError as e:
        logger.error("Invalid JSON in %s: %s", filepath, str(e))
        sys.exit(1)


def load_all_config():
    """Load all configuration files and return them as a dict."""
    live = load_json("live_settings.json")
    strategies = load_json("strategies_settings.json")
    kill_zones = load_json("kill_zones.json")
    symbols = load_json("symbols.json")

    global STRATEGY_CONFIG
    STRATEGY_CONFIG = strategies

    return {
        "live": live,
        "strategies": strategies,
        "kill_zones": kill_zones,
        "symbols": symbols
    }


# =========================================================================
# Lock file management — prevents duplicate bot instances
# =========================================================================

def acquire_lock(lock_path):
    """Create a lock file to prevent multiple bot instances."""
    full_path = os.path.join(BASE_DIR, lock_path)
    if os.path.isfile(full_path):
        # Check if the existing lock is stale (older than 1 hour)
        try:
            age = time.time() - os.path.getmtime(full_path)
            if age > 3600:
                logger.warning("Stale lock file found (age: %ds) — removing", int(age))
                os.remove(full_path)
            else:
                logger.error("Bot is already running (lock file exists: %s)", full_path)
                return False
        except OSError:
            pass

    try:
        with open(full_path, "w") as f:
            f.write(str(os.getpid()))
        logger.info("Lock acquired: %s (PID: %d)", full_path, os.getpid())
        return True
    except OSError as e:
        logger.error("Failed to create lock file: %s", str(e))
        return False


def release_lock(lock_path):
    """Remove the lock file on shutdown."""
    full_path = os.path.join(BASE_DIR, lock_path)
    try:
        if os.path.isfile(full_path):
            os.remove(full_path)
            logger.info("Lock released: %s", full_path)
    except OSError:
        pass


# =========================================================================
# Kill Zone timing
# =========================================================================

def parse_time(time_str):
    """Parse 'HH:MM' string to (hour, minute) tuple."""
    parts = time_str.split(":")
    return int(parts[0]), int(parts[1])


def get_active_kill_zone(kz_config):
    """Determine which Kill Zone is currently active, if any.

    Returns the name of the active KZ (e.g. 'london') or None.
    """
    now = datetime.now(timezone.utc)
    current_minutes = now.hour * 60 + now.minute

    for kz_name, kz_times in kz_config.get("kill_zones", {}).items():
        start_h, start_m = parse_time(kz_times["start_utc"])
        end_h, end_m = parse_time(kz_times["end_utc"])
        start_total = start_h * 60 + start_m
        end_total = end_h * 60 + end_m

        if start_total <= current_minutes < end_total:
            return kz_name

    return None


def is_strategy_allowed_in_session(strategy_key, active_kz, kz_config):
    """Check if a strategy is allowed to auto-trade in the current Kill Zone."""
    if not active_kz:
        return False

    allowed_sessions = kz_config.get("strategy_sessions", {}).get(strategy_key, [])
    return active_kz in allowed_sessions


def seconds_until_next_kz(kz_config):
    """Calculate seconds until the next Kill Zone starts."""
    now = datetime.now(timezone.utc)
    current_minutes = now.hour * 60 + now.minute

    next_start = None
    for kz_times in kz_config.get("kill_zones", {}).values():
        start_h, start_m = parse_time(kz_times["start_utc"])
        start_total = start_h * 60 + start_m

        if start_total > current_minutes:
            if next_start is None or start_total < next_start:
                next_start = start_total

    if next_start is None:
        # All KZs have passed today — next is tomorrow's earliest
        earliest = None
        for kz_times in kz_config.get("kill_zones", {}).values():
            start_h, start_m = parse_time(kz_times["start_utc"])
            start_total = start_h * 60 + start_m
            if earliest is None or start_total < earliest:
                earliest = start_total
        if earliest is not None:
            return (1440 - current_minutes + earliest) * 60
        return 3600  # Default: check again in 1 hour

    return (next_start - current_minutes) * 60


# =========================================================================
# Main scan cycle
# =========================================================================

def run_scan_cycle(config, executor, analyzer, builder, telegram, data_logger):
    """Execute one complete scan cycle across all symbols and strategies."""
    symbols_config = config["symbols"]
    strategies_config = config["strategies"]
    kz_config = config["kill_zones"]
    symbols = symbols_config.get("symbols", [])
    timeframes = symbols_config.get("timeframes", {})

    active_kz = get_active_kill_zone(kz_config)
    if not active_kz:
        return  # Should not happen if caller checked, but safe guard

    logger.info("=== Scan cycle started | Kill Zone: %s ===", active_kz)

    # Get current account state
    open_trades_count = data_logger.get_open_trade_count()
    open_symbols = data_logger.get_open_trade_symbols()

    # Also check Binance for actual open positions (reconciliation on wake)
    binance_positions = executor.get_open_positions()
    for pos in binance_positions:
        open_symbols.add(pos["symbol"])

    balance = executor.get_balance()
    logger.info("Balance: %.2f USDT | Open trades: %d | Open symbols: %s",
                balance, open_trades_count, open_symbols)

    # Scan each symbol
    for symbol in symbols:
        logger.info("--- Scanning %s ---", symbol)

        # Fetch OHLCV data for all required timeframes
        candles_by_tf = {}
        all_tfs = []
        for tf_list in timeframes.values():
            all_tfs.extend(tf_list)
        all_tfs = list(set(all_tfs))

        for tf in all_tfs:
            candles_by_tf[tf] = analyzer.fetch_ohlcv(symbol, tf, limit=100)

        # Build context
        context = analyzer.build_context(symbol, candles_by_tf)
        if context["current_price"] == 0:
            logger.warning("No price data for %s — skipping", symbol)
            continue

        # Run each strategy
        for strat_key, strat_module in STRATEGY_MODULES.items():
            strat_settings = strategies_config.get(strat_key, {})

            # Skip if detection is disabled
            if not strat_settings.get("detect", False):
                continue

            try:
                signal = strat_module.scan(context)
            except Exception as e:
                logger.error("Strategy %s error on %s: %s", strat_key, symbol, str(e))
                data_logger.log_error(strat_key, "ScanError", str(e), symbol)
                continue

            if signal is None:
                continue

            # Signal found — add kill zone info
            signal["kill_zone"] = active_kz

            logger.info("SIGNAL FOUND: %s %s %s (strategy: %s, rr: %.2f)",
                        signal["symbol"], signal["direction"],
                        signal["entry"], signal["strategy"], signal["rr"])

            # Step A: Send Telegram alert if enabled
            if strat_settings.get("alert_telegram", False):
                telegram.send_signal(signal)

            # Step B: Determine if auto-trade is allowed
            should_trade = (
                strat_settings.get("trade_auto", False)
                and not executor.monitor_mode
                and is_strategy_allowed_in_session(strat_key, active_kz, kz_config)
            )

            if should_trade:
                # Build setup and validate conditions
                setup = builder.build_setup(signal, balance, open_trades_count, open_symbols)

                if setup is not None:
                    # Execute trade
                    order_result = executor.open_trade(setup)

                    if order_result is not None:
                        signal["was_executed"] = True
                        signal_id = data_logger.log_signal(signal)
                        data_logger.log_trade_open(signal_id, setup)
                        telegram.send_trade_opened(signal, setup["position_size"])

                        # Update local state
                        open_trades_count += 1
                        open_symbols.add(symbol)
                        balance -= setup["margin_required"]

                        logger.info("TRADE EXECUTED: %s %s qty=%.6f",
                                    symbol, signal["direction"], setup["quantity"])
                    else:
                        signal["was_executed"] = False
                        signal["rejection_reason"] = "Order execution failed"
                        data_logger.log_signal(signal)
                        telegram.send_signal_rejected(symbol, signal["strategy"],
                                                      "Order execution failed on Binance")
                else:
                    # Setup validation failed — reason already set in signal
                    data_logger.log_signal(signal)
                    reason = signal.get("rejection_reason", "Validation failed")
                    telegram.send_signal_rejected(symbol, signal["strategy"], reason)
            else:
                # Not auto-trading — log as signal only
                signal["was_executed"] = False
                if executor.monitor_mode:
                    signal["rejection_reason"] = "Monitor mode active"
                elif not strat_settings.get("trade_auto", False):
                    signal["rejection_reason"] = "Auto-trade disabled for this strategy"
                elif not is_strategy_allowed_in_session(strat_key, active_kz, kz_config):
                    signal["rejection_reason"] = f"Strategy not allowed in {active_kz} session"
                else:
                    signal["rejection_reason"] = "Unknown"

                # Log if logging is enabled
                if strat_settings.get("log", False):
                    data_logger.log_signal(signal)

    logger.info("=== Scan cycle completed ===")


# =========================================================================
# Main supervisor loop
# =========================================================================

def main():
    """Main entry point — supervisor loop."""
    logger.info("=" * 60)
    logger.info("Goldbach Trading Bot starting...")
    logger.info("=" * 60)

    # Ensure logs directory exists
    os.makedirs(os.path.join(BASE_DIR, "logs"), exist_ok=True)
    os.makedirs(os.path.join(BASE_DIR, "data", "ohlcv_cache"), exist_ok=True)

    # Load configuration
    config = load_all_config()
    live = config["live"]

    # Acquire lock
    lock_path = live.get("lock_file_path", "bot.lock")
    if not acquire_lock(lock_path):
        logger.error("Could not acquire lock — exiting")
        sys.exit(1)

    # Graceful shutdown handler
    running = [True]

    def shutdown_handler(signum, frame):
        logger.info("Shutdown signal received — cleaning up...")
        running[0] = False

    os_signal.signal(os_signal.SIGINT, shutdown_handler)
    os_signal.signal(os_signal.SIGTERM, shutdown_handler)

    # Initialize components
    data_logger = DataLogger()
    executor = TradeExecutor(live)
    analyzer = ContextAnalyzer(executor, api_delay_ms=live.get("api_request_delay_ms", 200))

    telegram = TelegramBot(
        token=live.get("telegram_token", ""),
        chat_id=live.get("telegram_chat_id", "")
    )

    builder = SetupBuilder(live, data_logger)

    # Report mode
    if executor.monitor_mode:
        logger.warning("MONITOR MODE ACTIVE — signals and alerts only, no auto-trading")
        telegram.send_monitor_mode()
    else:
        logger.info("LIVE MODE — auto-trading enabled for approved strategies")

    telegram.send_bot_status("Bot started successfully")

    # Reconcile open positions from Binance on wake
    if not executor.monitor_mode:
        positions = executor.get_open_positions()
        if positions:
            logger.info("Found %d open positions on Binance at startup", len(positions))
            for pos in positions:
                logger.info("  %s %s qty=%.4f entry=%.4f pnl=%.4f",
                           pos["symbol"], pos["direction"],
                           pos["quantity"], pos["entry_price"],
                           pos["unrealized_pnl"])

    # Main loop
    scan_interval = config["kill_zones"].get("scan_interval_seconds", 300)
    logger.info("Scan interval: %d seconds", scan_interval)

    try:
        while running[0]:
            active_kz = get_active_kill_zone(config["kill_zones"])

            if active_kz:
                logger.info("Inside Kill Zone: %s", active_kz)

                try:
                    run_scan_cycle(config, executor, analyzer, builder, telegram, data_logger)
                except Exception as e:
                    logger.error("Scan cycle error: %s", str(e), exc_info=True)
                    data_logger.log_error("supervisor", "ScanCycleError", str(e))
                    telegram.send_bot_status(f"Scan cycle error: {str(e)[:100]}")

                # Wait for next scan
                logger.info("Sleeping %d seconds until next scan...", scan_interval)
                for _ in range(scan_interval):
                    if not running[0]:
                        break
                    time.sleep(1)

            else:
                # Outside all Kill Zones — sleep until next one
                wait_seconds = seconds_until_next_kz(config["kill_zones"])
                wait_minutes = wait_seconds // 60
                logger.info("Outside Kill Zones — sleeping %d minutes until next KZ",
                           wait_minutes)

                # Sleep in 60-second chunks so we can catch shutdown signals
                slept = 0
                while slept < wait_seconds and running[0]:
                    time.sleep(min(60, wait_seconds - slept))
                    slept += 60

    except KeyboardInterrupt:
        logger.info("KeyboardInterrupt — shutting down")

    finally:
        telegram.send_bot_status("Bot shutting down")
        release_lock(lock_path)
        logger.info("Goldbach Trading Bot stopped.")


if __name__ == "__main__":
    main()
