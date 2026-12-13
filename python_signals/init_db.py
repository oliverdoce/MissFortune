# C:\ProjectsCaronia\MissFortune\python_signals\init_db.py
import os
import sqlite3

# 1. Ensure the data folder exists
os.makedirs('data', exist_ok=True)

# 2. Connect (this will create the file if it doesn't exist)
db_path = 'data/trading_data.db'
conn = sqlite3.connect(db_path)
c = conn.cursor()

# 3. Create the tables you’ll need
#    (Match these schemas to what your collectors and train_model.py expect.)
c.execute("""
CREATE TABLE IF NOT EXISTS trade_features (
    timestamp    TEXT,
    price        REAL,
    price_change REAL,
    rsi          REAL,
    ema_slow     REAL,
    ema_fast     REAL,
    volume_ma    REAL,
    imbalance    REAL,
    vwap         REAL,      
    vol_5        REAL,
    signal       INTEGER,            
    symbol       TEXT,
    tf           TEXT       
)
""")

# ── Raw OHLCV bars for feature‐engineering/grid─search ─────────────
c.execute("""
CREATE TABLE IF NOT EXISTS ohlcv (
    timestamp TEXT,
    open      REAL,
    high      REAL,
    low       REAL,
    close     REAL,
    volume    REAL
)
""")

# (Optionally) also create the raw trades table so websocket_collector.py can write to it:
c.execute("""
CREATE TABLE IF NOT EXISTS live_trades (
    timestamp TEXT,
    price     REAL,
    quantity  REAL,
    symbol    TEXT
)
""")

# New: raw orderbook snapshots
c.execute("""
CREATE TABLE IF NOT EXISTS orderbook_data (
    timestamp   TEXT,
    symbol      TEXT,
    bid_volume  REAL,
    ask_volume  REAL,
    imbalance   REAL
)
""")

conn.commit()
conn.close()

print(f"Initialized database at {db_path}")

