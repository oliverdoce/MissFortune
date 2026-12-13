# C:\ProjectsCaronia\MissFortune\python_signals\config.py
from binance.client import Client


# ───────── misc ────────────────
PRIMARY_TF = "1h"   # smallest bar we collect


BINANCE_INT = {
#    "15m": Client.KLINE_INTERVAL_15MINUTE,
#    "30m": Client.KLINE_INTERVAL_30MINUTE,
    "1h" : Client.KLINE_INTERVAL_1HOUR,
    "4h" : Client.KLINE_INTERVAL_4HOUR,
    "1d" : Client.KLINE_INTERVAL_1DAY,
    "1w": Client.KLINE_INTERVAL_1WEEK,
    "1M": Client.KLINE_INTERVAL_1MONTH,
}

TF_CFG = {
    "1h": {
        "rsi": 14, "ema_fast": 12, "ema_slow": 26, "vol_ma": 20,
        "shift": 1,    # 1 hour ahead
        "thresh": 0.05
    },
    "4h": {
        "rsi": 14, "ema_fast": 12, "ema_slow": 26, "vol_ma": 20,
        "shift": 1,    # 4 hours ahead
        "thresh": 0.10
    },
    "1d": {
        "rsi": 14, "ema_fast": 12, "ema_slow": 26, "vol_ma": 20,
        "shift": 1,    # 1 day ahead
        "thresh": 0.20
    },
    "1w": {
        "rsi": 14, "ema_fast": 12, "ema_slow": 26, "vol_ma": 20,
        "shift": 1,    # 1 week ahead
        "thresh": 0.40
    },
    "1M": {
        "rsi": 14, "ema_fast": 12, "ema_slow": 26, "vol_ma": 20,
        "shift": 1,    # 1 month ahead
        "thresh": 0.50
    },
}

SYMBOL  = "BTCUSDT"
DB_PATH = "sqlite:///data/trading_data.db"

def tf_to_pandas_rule(tf: str) -> str:
    return {
    #    "15m": "15min",
    #    "30m": "30min",
        "1h" : "1h",      # was "1H"
        "4h" : "4h",      # was "4H"
        "1d" : "1D",
        "1w" : "1W",
        "1M" : "1M",
    }[tf]


