import logging
import time

logger = logging.getLogger("trade_executor")


class TradeExecutor:
    """Executes trades on Binance Futures. Falls back to monitor mode if unavailable."""

    def __init__(self, live_settings):
        self.monitor_mode = True
        self.client = None
        self.leverage = live_settings.get("default_leverage", 10)
        self.retry_max = live_settings.get("retry_max_attempts", 3)
        self.retry_delay = live_settings.get("retry_delay_seconds", 5)
        self._init_client()

    def _init_client(self):
        # Attempt to import binance_config and create client
        try:
            import binance_config as bc
            key = bc.BINANCE_API_KEY
            secret = bc.BINANCE_API_SECRET

            if "REPLACE" in key or "REPLACE" in secret:
                logger.warning("Binance credentials are placeholders - MONITOR MODE active")
                self.monitor_mode = True
                return

            from binance.client import Client
            self.client = Client(key, secret)
            # Quick connectivity test
            self.client.futures_ping()
            self.monitor_mode = False
            logger.info("Binance Futures connected successfully")

        except ImportError:
            logger.warning("binance_config.py not found - MONITOR MODE active")
            self.monitor_mode = True
        except Exception as e:
            logger.error("Binance connection failed: %s - MONITOR MODE active", str(e))
            self.monitor_mode = True

    def get_balance(self):
        """Get available USDT balance from Binance Futures account."""
        if self.monitor_mode:
            logger.info("Monitor mode: returning simulated balance of 100.00")
            return 100.0

        for attempt in range(self.retry_max):
            try:
                account = self.client.futures_account()
                for asset in account.get("assets", []):
                    if asset["asset"] == "USDT":
                        balance = float(asset["availableBalance"])
                        logger.info("Binance balance: %.2f USDT", balance)
                        return balance
                return 0.0
            except Exception as e:
                logger.error("Balance fetch attempt %d failed: %s", attempt + 1, str(e))
                if attempt < self.retry_max - 1:
                    time.sleep(self.retry_delay)
        return 0.0

    def get_open_positions(self):
        """Get all currently open positions from Binance Futures."""
        if self.monitor_mode:
            return []

        for attempt in range(self.retry_max):
            try:
                positions = self.client.futures_position_information()
                open_pos = []
                for pos in positions:
                    amt = float(pos.get("positionAmt", 0))
                    if amt != 0:
                        open_pos.append({
                            "symbol": pos["symbol"],
                            "direction": "LONG" if amt > 0 else "SHORT",
                            "quantity": abs(amt),
                            "entry_price": float(pos.get("entryPrice", 0)),
                            "unrealized_pnl": float(pos.get("unRealizedProfit", 0)),
                            "leverage": int(pos.get("leverage", 1))
                        })
                return open_pos
            except Exception as e:
                logger.error("Position fetch attempt %d failed: %s", attempt + 1, str(e))
                if attempt < self.retry_max - 1:
                    time.sleep(self.retry_delay)
        return []

    def set_leverage(self, symbol, leverage):
        """Set leverage for a specific symbol."""
        if self.monitor_mode:
            return True

        try:
            self.client.futures_change_leverage(symbol=symbol, leverage=leverage)
            logger.info("Leverage set to %dx for %s", leverage, symbol)
            return True
        except Exception as e:
            logger.error("Failed to set leverage for %s: %s", symbol, str(e))
            return False

    def open_trade(self, setup):
        """Open a trade on Binance Futures based on a validated setup.

        Places a market order for entry, then sets SL and TP as separate orders.
        Returns order info dict or None on failure.
        """
        if self.monitor_mode:
            logger.info("Monitor mode: trade NOT executed for %s %s",
                         setup["symbol"], setup["direction"])
            return None

        symbol = setup["symbol"]
        direction = setup["direction"]
        quantity = setup["quantity"]
        sl_price = setup["sl"]
        tp_price = setup["tp"]

        # Set leverage first
        self.set_leverage(symbol, setup.get("leverage", self.leverage))

        side = "BUY" if direction == "LONG" else "SELL"
        close_side = "SELL" if direction == "LONG" else "BUY"

        for attempt in range(self.retry_max):
            try:
                # Round quantity to exchange precision
                quantity_str = self._format_quantity(symbol, quantity)

                # Market order for entry
                entry_order = self.client.futures_create_order(
                    symbol=symbol,
                    side=side,
                    type="MARKET",
                    quantity=quantity_str
                )
                logger.info("Entry order placed: %s %s %s qty=%s",
                             symbol, side, "MARKET", quantity_str)

                # Stop Loss order
                sl_order = self.client.futures_create_order(
                    symbol=symbol,
                    side=close_side,
                    type="STOP_MARKET",
                    stopPrice=self._format_price(symbol, sl_price),
                    closePosition="true"
                )
                logger.info("SL order placed at %s", sl_price)

                # Take Profit order
                tp_order = self.client.futures_create_order(
                    symbol=symbol,
                    side=close_side,
                    type="TAKE_PROFIT_MARKET",
                    stopPrice=self._format_price(symbol, tp_price),
                    closePosition="true"
                )
                logger.info("TP order placed at %s", tp_price)

                return {
                    "entry_order_id": entry_order.get("orderId"),
                    "sl_order_id": sl_order.get("orderId"),
                    "tp_order_id": tp_order.get("orderId"),
                    "symbol": symbol,
                    "direction": direction,
                    "quantity": quantity_str,
                    "status": "OPEN"
                }

            except Exception as e:
                logger.error("Trade execution attempt %d failed for %s: %s",
                             attempt + 1, symbol, str(e))
                if attempt < self.retry_max - 1:
                    time.sleep(self.retry_delay)

        logger.error("All trade execution attempts failed for %s", symbol)
        return None

    def _format_quantity(self, symbol, quantity):
        # Format quantity to appropriate decimal places for the symbol
        # For most USDT pairs, 3 decimal places is standard
        if "BTC" in symbol:
            return f"{quantity:.3f}"
        elif "ETH" in symbol:
            return f"{quantity:.3f}"
        else:
            return f"{quantity:.1f}"

    def _format_price(self, symbol, price):
        # Format price to appropriate decimal places
        if price >= 1000:
            return f"{price:.1f}"
        elif price >= 1:
            return f"{price:.2f}"
        else:
            return f"{price:.4f}"

    def get_current_price(self, symbol):
        """Get the latest price for a symbol."""
        if self.monitor_mode:
            return 0.0

        try:
            ticker = self.client.futures_symbol_ticker(symbol=symbol)
            return float(ticker["price"])
        except Exception as e:
            logger.error("Price fetch failed for %s: %s", symbol, str(e))
            return 0.0
