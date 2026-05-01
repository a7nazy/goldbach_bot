import requests
import logging
from datetime import datetime, timezone

logger = logging.getLogger("telegram_bot")


class TelegramBot:
    """Sends trading notifications via Telegram Bot API using C-001 format."""

    def __init__(self, token, chat_id):
        self.token = token
        self.chat_id = chat_id
        self.base_url = f"https://api.telegram.org/bot{token}"
        self.enabled = self._validate()

    def _validate(self):
        # Check if credentials look like real values
        if not self.token or "REPLACE" in self.token:
            logger.warning("Telegram token is placeholder - notifications disabled")
            return False
        if not self.chat_id or "REPLACE" in str(self.chat_id):
            logger.warning("Telegram chat_id is placeholder - notifications disabled")
            return False
        return True

    def send_message(self, text):
        # Send a text message to the configured chat
        if not self.enabled:
            logger.info("Telegram disabled - message not sent: %s", text[:80])
            return False
        try:
            url = f"{self.base_url}/sendMessage"
            payload = {
                "chat_id": self.chat_id,
                "text": text,
                "parse_mode": "HTML"
            }
            response = requests.post(url, json=payload, timeout=10)
            if response.status_code == 200:
                logger.info("Telegram message sent successfully")
                return True
            else:
                logger.error("Telegram send failed: %s %s", response.status_code, response.text)
                return False
        except requests.RequestException as e:
            logger.error("Telegram network error: %s", str(e))
            return False

    def send_signal(self, signal):
        # Format and send entry signal notification - C-001 format
        timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        sl_pct = abs(signal["sl_distance_pct"])
        tp_pct = abs(signal["tp_distance_pct"])

        text = (
            f"\U0001F514 SIGNAL | {signal['symbol']} {signal['direction']}\n"
            f"Entry: {signal['entry']}\n"
            f"Stop Loss: {signal['sl']} ({sl_pct:.2f}%)\n"
            f"Target: {signal['tp']} ({tp_pct:.2f}%)\n"
            f"RR Ratio: {signal['rr']:.1f}\n"
            f"Strategy: {signal['strategy']}\n"
            f"Time: {timestamp}"
        )
        return self.send_message(text)

    def send_trade_opened(self, signal, position_size):
        # Notify that a trade was actually executed on Binance
        timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        text = (
            f"\u2705 TRADE OPENED | {signal['symbol']} {signal['direction']}\n"
            f"Entry: {signal['entry']}\n"
            f"Size: {position_size:.4f}\n"
            f"Stop Loss: {signal['sl']}\n"
            f"Target: {signal['tp']}\n"
            f"Strategy: {signal['strategy']}\n"
            f"Time: {timestamp}"
        )
        return self.send_message(text)

    def send_trade_closed(self, trade_result):
        # Send trade closed notification - C-001 format
        timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        result_label = "PROFIT" if trade_result["pnl"] >= 0 else "LOSS"
        emoji = "\u2705" if trade_result["pnl"] >= 0 else "\u274C"

        text = (
            f"{emoji} CLOSED | {trade_result['symbol']}\n"
            f"Result: {result_label} {trade_result['pnl']:.2f} ({trade_result['pnl_pct']:.2f}%)\n"
            f"Reason: {trade_result['reason']}\n"
            f"Duration: {trade_result['duration']}\n"
            f"Time: {timestamp}"
        )
        return self.send_message(text)

    def send_monitor_mode(self):
        # Send monitor mode warning - C-001 format
        text = (
            "\u26A0\uFE0F MONITOR MODE | Binance config missing\n"
            "Signals active. Auto-trading disabled."
        )
        return self.send_message(text)

    def send_signal_rejected(self, symbol, strategy, reason):
        # Notify when a signal exists but auto-trade is blocked
        timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        text = (
            f"\U0001F6AB REJECTED | {symbol} ({strategy})\n"
            f"Reason: {reason}\n"
            f"Time: {timestamp}"
        )
        return self.send_message(text)

    def send_bot_status(self, message):
        # General bot status message (startup, shutdown, errors)
        timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        text = f"\U0001F916 BOT STATUS\n{message}\nTime: {timestamp}"
        return self.send_message(text)
