# C:\ProjectsCaronia\MissFortune\python_signals\binance_client.py
from binance.client import Client
import os

# Binance REST client
API_KEY    = os.getenv("BINANCE_API_KEY")
API_SECRET = os.getenv("BINANCE_API_SECRET")

# ── futures testnet ──────────────────────────────────────────────
client = Client(API_KEY, API_SECRET, testnet=True)
client.FUTURES_URL = "https://testnet.binancefuture.com"

# ── for mainnet just comment the above two lines and uncomment:
# client = Client(API_KEY, API_SECRET)
# client.FUTURES_URL = "https://fapi.binance.com"

def place_order(symbol: str, side: str, quantity: float, reduce_only: bool = False):
    try:
        order = client.futures_create_order(
            symbol=symbol,
            side=side,
            type='MARKET',
            quantity=quantity,
            reduceOnly=reduce_only
        )
        print(f"Order placed: {side} {quantity} {symbol}")
        return order
    except Exception as e:
        print("Order error:", e)
        return None