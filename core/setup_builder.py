import logging

logger = logging.getLogger("setup_builder")


class SetupBuilder:
    """Calculates position size, validates trade conditions, builds complete setup."""

    def __init__(self, live_settings, data_logger):
        self.risk_pct = live_settings.get("capital_risk_percent", 2)
        self.leverage = live_settings.get("default_leverage", 10)
        self.max_open = live_settings.get("max_open_trades", 3)
        self.prevent_dup = live_settings.get("prevent_duplicate_symbol", True)
        self.data_logger = data_logger

    def validate_trade(self, signal, balance, open_trades_count, open_symbols):
        """Check all conditions before allowing a trade.

        Returns (is_valid, rejection_reason).
        """
        # Check max open trades
        if open_trades_count >= self.max_open:
            reason = f"Max open trades reached ({self.max_open})"
            logger.info("Trade rejected for %s: %s", signal["symbol"], reason)
            return False, reason

        # Check duplicate symbol
        if self.prevent_dup and signal["symbol"] in open_symbols:
            reason = f"Duplicate symbol - {signal['symbol']} already has open trade"
            logger.info("Trade rejected for %s: %s", signal["symbol"], reason)
            return False, reason

        # Check minimum balance
        risk_amount = balance * (self.risk_pct / 100.0)
        if risk_amount < 0.50:
            reason = f"Balance too low ({balance:.2f}) - risk amount {risk_amount:.2f} below minimum"
            logger.info("Trade rejected for %s: %s", signal["symbol"], reason)
            return False, reason

        return True, ""

    def calculate_position_size(self, signal, balance):
        """Calculate position size based on risk percentage and leverage.

        The position size is calculated so that:
        - The dollar risk (distance from entry to SL * quantity) equals risk_pct of balance.
        - Leverage amplifies position but the risk stays at risk_pct.
        """
        entry = signal["entry"]
        sl = signal["sl"]

        # Distance from entry to SL as a fraction
        sl_distance = abs(entry - sl) / entry

        if sl_distance <= 0:
            logger.error("Invalid SL distance for %s: entry=%s sl=%s", signal["symbol"], entry, sl)
            return 0, 0

        # Dollar amount at risk
        risk_amount = balance * (self.risk_pct / 100.0)

        # Position size in quote currency (USDT)
        # risk_amount = position_notional * sl_distance
        # position_notional = risk_amount / sl_distance
        position_notional = risk_amount / sl_distance

        # Quantity in base currency
        quantity = position_notional / entry

        # Margin required
        margin_required = position_notional / self.leverage

        logger.info(
            "Position calc for %s: balance=%.2f risk=%.2f notional=%.2f qty=%.6f margin=%.2f",
            signal["symbol"], balance, risk_amount, position_notional, quantity, margin_required
        )

        return quantity, margin_required

    def build_setup(self, signal, balance, open_trades_count, open_symbols):
        """Build a complete trade setup with validation and sizing.

        Returns a setup dict or None if trade should not execute.
        """
        # Validate conditions
        is_valid, reason = self.validate_trade(signal, balance, open_trades_count, open_symbols)

        if not is_valid:
            signal["was_executed"] = False
            signal["rejection_reason"] = reason
            return None

        # Calculate position size
        quantity, margin_required = self.calculate_position_size(signal, balance)

        if quantity <= 0:
            signal["was_executed"] = False
            signal["rejection_reason"] = "Position size calculation failed"
            return None

        # Check if margin is available
        if margin_required > balance:
            reason = f"Insufficient margin: need {margin_required:.2f} but have {balance:.2f}"
            signal["was_executed"] = False
            signal["rejection_reason"] = reason
            return None

        setup = {
            "symbol": signal["symbol"],
            "direction": signal["direction"],
            "strategy": signal["strategy"],
            "entry": signal["entry"],
            "sl": signal["sl"],
            "tp": signal["tp"],
            "rr": signal["rr"],
            "quantity": quantity,
            "leverage": self.leverage,
            "margin_required": margin_required,
            "risk_amount": balance * (self.risk_pct / 100.0),
            "position_size": quantity
        }

        logger.info("Setup built for %s %s: qty=%.6f leverage=%dx",
                     signal["symbol"], signal["direction"], quantity, self.leverage)

        return setup
