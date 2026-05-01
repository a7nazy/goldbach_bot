import sqlite3
import csv
import os
import logging
from datetime import datetime, timezone

logger = logging.getLogger("data_logger")

# Base directory is resolved relative to this file location
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.path.join(BASE_DIR, "data", "trades_log.db")
LOGS_DIR = os.path.join(BASE_DIR, "logs")


class DataLogger:
    """Handles all persistent logging: SQLite database and CSV files."""

    def __init__(self):
        os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
        os.makedirs(LOGS_DIR, exist_ok=True)
        self.db_path = DB_PATH
        self._init_db()

    def _init_db(self):
        # Create tables if they do not exist
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS signals (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT NOT NULL,
                symbol TEXT NOT NULL,
                strategy TEXT NOT NULL,
                direction TEXT NOT NULL,
                entry REAL NOT NULL,
                sl REAL NOT NULL,
                tp REAL NOT NULL,
                rr REAL NOT NULL,
                sl_distance_pct REAL,
                tp_distance_pct REAL,
                kill_zone TEXT,
                bias TEXT,
                was_executed INTEGER DEFAULT 0,
                rejection_reason TEXT
            )
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS trades (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                signal_id INTEGER,
                open_time TEXT NOT NULL,
                close_time TEXT,
                symbol TEXT NOT NULL,
                strategy TEXT NOT NULL,
                direction TEXT NOT NULL,
                entry_price REAL NOT NULL,
                exit_price REAL,
                sl REAL NOT NULL,
                tp REAL NOT NULL,
                position_size REAL,
                leverage INTEGER,
                pnl REAL,
                pnl_pct REAL,
                close_reason TEXT,
                duration TEXT,
                status TEXT DEFAULT 'OPEN',
                FOREIGN KEY (signal_id) REFERENCES signals(id)
            )
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS errors (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT NOT NULL,
                module TEXT,
                error_type TEXT,
                message TEXT,
                details TEXT
            )
        """)

        conn.commit()
        conn.close()
        logger.info("Database initialized at %s", self.db_path)

    def log_signal(self, signal):
        # Record a detected signal to database and CSV
        timestamp = datetime.now(timezone.utc).isoformat()
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        cursor.execute("""
            INSERT INTO signals (timestamp, symbol, strategy, direction, entry, sl, tp, rr,
                                 sl_distance_pct, tp_distance_pct, kill_zone, bias,
                                 was_executed, rejection_reason)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            timestamp,
            signal.get("symbol", ""),
            signal.get("strategy", ""),
            signal.get("direction", ""),
            signal.get("entry", 0),
            signal.get("sl", 0),
            signal.get("tp", 0),
            signal.get("rr", 0),
            signal.get("sl_distance_pct", 0),
            signal.get("tp_distance_pct", 0),
            signal.get("kill_zone", ""),
            signal.get("bias", ""),
            1 if signal.get("was_executed") else 0,
            signal.get("rejection_reason", "")
        ))

        signal_id = cursor.lastrowid
        conn.commit()
        conn.close()

        # Append to CSV
        self._append_csv("signals_log.csv", {
            "timestamp": timestamp,
            "symbol": signal.get("symbol", ""),
            "strategy": signal.get("strategy", ""),
            "direction": signal.get("direction", ""),
            "entry": signal.get("entry", 0),
            "sl": signal.get("sl", 0),
            "tp": signal.get("tp", 0),
            "rr": signal.get("rr", 0),
            "kill_zone": signal.get("kill_zone", ""),
            "executed": signal.get("was_executed", False),
            "rejection_reason": signal.get("rejection_reason", "")
        })

        logger.info("Signal logged: %s %s %s (ID: %d)",
                     signal.get("symbol"), signal.get("strategy"),
                     signal.get("direction"), signal_id)
        return signal_id

    def log_trade_open(self, signal_id, trade_data):
        # Record a newly opened trade
        timestamp = datetime.now(timezone.utc).isoformat()
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        cursor.execute("""
            INSERT INTO trades (signal_id, open_time, symbol, strategy, direction,
                                entry_price, sl, tp, position_size, leverage, status)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'OPEN')
        """, (
            signal_id,
            timestamp,
            trade_data.get("symbol", ""),
            trade_data.get("strategy", ""),
            trade_data.get("direction", ""),
            trade_data.get("entry", 0),
            trade_data.get("sl", 0),
            trade_data.get("tp", 0),
            trade_data.get("position_size", 0),
            trade_data.get("leverage", 0)
        ))

        trade_id = cursor.lastrowid
        conn.commit()
        conn.close()

        logger.info("Trade opened: %s %s (Trade ID: %d)",
                     trade_data.get("symbol"), trade_data.get("direction"), trade_id)
        return trade_id

    def log_trade_close(self, trade_id, close_data):
        # Update a trade record when it is closed
        timestamp = datetime.now(timezone.utc).isoformat()
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        cursor.execute("""
            UPDATE trades SET
                close_time = ?,
                exit_price = ?,
                pnl = ?,
                pnl_pct = ?,
                close_reason = ?,
                duration = ?,
                status = 'CLOSED'
            WHERE id = ?
        """, (
            timestamp,
            close_data.get("exit_price", 0),
            close_data.get("pnl", 0),
            close_data.get("pnl_pct", 0),
            close_data.get("reason", ""),
            close_data.get("duration", ""),
            trade_id
        ))

        conn.commit()
        conn.close()

        # Append to trades CSV
        self._append_csv("trades_log.csv", {
            "trade_id": trade_id,
            "close_time": timestamp,
            "symbol": close_data.get("symbol", ""),
            "direction": close_data.get("direction", ""),
            "pnl": close_data.get("pnl", 0),
            "pnl_pct": close_data.get("pnl_pct", 0),
            "reason": close_data.get("reason", "")
        })

        logger.info("Trade closed: ID %d, PnL: %.2f", trade_id, close_data.get("pnl", 0))

    def log_error(self, module, error_type, message, details=""):
        # Record an error event
        timestamp = datetime.now(timezone.utc).isoformat()
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        cursor.execute("""
            INSERT INTO errors (timestamp, module, error_type, message, details)
            VALUES (?, ?, ?, ?, ?)
        """, (timestamp, module, error_type, message, details))

        conn.commit()
        conn.close()

        # Append to errors CSV
        self._append_csv("errors_log.csv", {
            "timestamp": timestamp,
            "module": module,
            "error_type": error_type,
            "message": message
        })

        logger.error("Error logged: [%s] %s - %s", module, error_type, message)

    def get_open_trades(self):
        # Return all currently open trades from database
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()

        cursor.execute("SELECT * FROM trades WHERE status = 'OPEN'")
        rows = [dict(row) for row in cursor.fetchall()]
        conn.close()
        return rows

    def get_open_trade_symbols(self):
        # Return set of symbols that have open trades
        trades = self.get_open_trades()
        return {t["symbol"] for t in trades}

    def get_open_trade_count(self):
        # Return number of currently open trades
        return len(self.get_open_trades())

    def _append_csv(self, filename, row_dict):
        # Append a row to a CSV file, creating header if file is new
        filepath = os.path.join(LOGS_DIR, filename)
        file_exists = os.path.isfile(filepath)
        try:
            with open(filepath, "a", newline="", encoding="utf-8") as f:
                writer = csv.DictWriter(f, fieldnames=row_dict.keys())
                if not file_exists:
                    writer.writeheader()
                writer.writerow(row_dict)
        except OSError as e:
            logger.error("Failed to write CSV %s: %s", filename, str(e))
