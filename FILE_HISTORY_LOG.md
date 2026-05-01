# FILE HISTORY LOG
# Trading Bot Architect Space
# Complete modification history for every code file

---

## FORMAT

FILE: [filename]
CREATED: [YYYY-MM-DD]
REASON: [why this file was created]
MODIFICATIONS:
  - [YYYY-MM-DD] | CHANGED: [what changed] | REASON: [why] | APPROVED BY: user

---

## ACTIVE FILES

FILE: bot.py
CREATED: 2026-04-13
REASON: Main supervisor — entry point, Kill Zone loop, strategy orchestration, lock file management
MODIFICATIONS:
  - (none yet)

FILE: binance_config.py
CREATED: 2026-04-13
REASON: Binance Futures API credentials (separate file, never hardcoded in bot.py)
MODIFICATIONS:
  - (none yet)

FILE: backtest.py
CREATED: 2026-04-13
REASON: Root-level backtest entry point — placeholder only, implementation deferred
MODIFICATIONS:
  - (none yet)

FILE: scheduler.xml
CREATED: 2026-04-13
REASON: Windows Task Scheduler XML for waking bot before each Kill Zone (Asian/London/New York)
MODIFICATIONS:
  - (none yet)

FILE: config/live_settings.json
CREATED: 2026-04-13
REASON: Live execution settings — risk%, leverage, max trades, Telegram creds, lock file path
MODIFICATIONS:
  - (none yet)

FILE: config/strategies_settings.json
CREATED: 2026-04-13
REASON: Per-strategy switches — detect, alert_telegram, log, trade_auto for all 9 strategies
MODIFICATIONS:
  - (none yet)

FILE: config/kill_zones.json
CREATED: 2026-04-13
REASON: Kill Zone UTC times, strategy-to-session mapping, scan interval, wake timing
MODIFICATIONS:
  - (none yet)

FILE: config/symbols.json
CREATED: 2026-04-13
REASON: Monitored symbols list and timeframes for context/signal/precision analysis
MODIFICATIONS:
  - (none yet)

FILE: core/telegram_bot.py
CREATED: 2026-04-13
REASON: Telegram notification module — sends signals, trades, rejections, status in C-001 format
MODIFICATIONS:
  - (none yet)

FILE: core/data_logger.py
CREATED: 2026-04-13
REASON: SQLite + CSV logging for signals, trades, and errors
MODIFICATIONS:
  - (none yet)

FILE: core/setup_builder.py
CREATED: 2026-04-13
REASON: Position size calculation, trade validation (max trades, duplicate symbol, margin check)
MODIFICATIONS:
  - (none yet)

FILE: core/trade_executor.py
CREATED: 2026-04-13
REASON: Binance Futures order execution — market entry + SL/TP orders, monitor mode fallback
MODIFICATIONS:
  - (none yet)

FILE: strategies/context_analyzer.py
CREATED: 2026-04-13
REASON: Market context builder — Dealing Range, Bias, AMD phase, Price Area, Goldbach number, OHLCV cache
MODIFICATIONS:
  - (none yet)

FILE: strategies/my_personal.py
CREATED: 2026-04-13
REASON: My Personal strategy — H1 OB retest with bias confirmation
MODIFICATIONS:
  - (none yet)

FILE: strategies/equilibrium.py
CREATED: 2026-04-13
REASON: Equilibrium strategy — 50% Dealing Range level with M15 rejection candle
MODIFICATIONS:
  - (none yet)

FILE: strategies/hippo.py
CREATED: 2026-04-13
REASON: HIPPO strategy — liquidity sweep + structure shift on M15/M5
MODIFICATIONS:
  - (none yet)

FILE: strategies/gb_ob.py
CREATED: 2026-04-13
REASON: GB-OB strategy — Order Block aligned with Goldbach prime divisions
MODIFICATIONS:
  - (none yet)

FILE: strategies/gb_breaker.py
CREATED: 2026-04-13
REASON: GB-Breaker strategy — broken OB retested as Breaker Block
MODIFICATIONS:
  - (none yet)

FILE: strategies/gb_fvg.py
CREATED: 2026-04-13
REASON: GB-FVG strategy — Fair Value Gap with volume confirmation in Goldbach zone
MODIFICATIONS:
  - (none yet)

FILE: strategies/osok.py
CREATED: 2026-04-13
REASON: OSOK strategy — weekly swing structure with daily confirmation, H1 precision entry
MODIFICATIONS:
  - (none yet)

FILE: strategies/look_back.py
CREATED: 2026-04-13
REASON: Look Back strategy — monthly pattern on Goldbach prime days with ATR-based SL/TP
MODIFICATIONS:
  - (none yet)

FILE: strategies/gb_einstein.py
CREATED: 2026-04-13
REASON: GB-Einstein strategy — energy spike detection in Golden Minutes within Kill Zones
MODIFICATIONS:
  - (none yet)

FILE: SETUP_GUIDE.md
CREATED: 2026-04-13
REASON: User-facing installation, configuration, and troubleshooting documentation
MODIFICATIONS:
  - (none yet)

FILE: STRATEGY_REFERENCE.docx
CREATED: 2026-04-13
REASON: Word document explaining all 9 strategies in plain trading language
MODIFICATIONS:
  - (none yet)

FILE: backtests/live_simulation.py
CREATED: 2026-04-13
REASON: Placeholder — live simulation backtest (deferred)
MODIFICATIONS:
  - (none yet)

FILE: backtests/research_backtest.py
CREATED: 2026-04-13
REASON: Placeholder — research backtest (deferred)
MODIFICATIONS:
  - (none yet)

---

## HOW THIS LOG WORKS

Every time a code file is created or modified:
1. Model reads this log aloud before making any change
2. After change: model updates this log with new entry
3. User can ask "what changed in bot.py on date X" and get exact answer
4. If a file is deleted: entry is marked DELETED with reason, never removed from log
