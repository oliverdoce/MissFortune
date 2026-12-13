# C:\ProjectsCaronia\MissFortune\python_signals\features.py
import pandas as pd



def add_indicators(df: pd.DataFrame,
                   rsi:       int,
                   ema_fast:  int,
                   ema_slow:  int,
                   vol_ma:    int) -> pd.DataFrame:
    
    df = df.copy()

    # price & volume
    df['price'] = df['close'].astype(float)
    df['price_change'] = df['price'].diff()
    df['volume'] = df['volume'].astype(float)

    # RSI using dynamic window
    delta = df["close"].diff()
    gain  = delta.clip(lower=0).rolling(rsi).mean()
    loss  = (-delta.clip(upper=0)).rolling(rsi).mean()
    rs  = gain / loss

    df["rsi"] = 100 - (100 / (1 + rs))
    df["rsi"] = df["rsi"].fillna(50)        # flat ≈ neutral

    df["ema_fast"] = df["close"].ewm(span=ema_fast, adjust=False).mean()
    df["ema_slow"] = df["close"].ewm(span=ema_slow, adjust=False).mean()
    df["volume_ma"] = df["volume"].rolling(vol_ma).mean()

    # VWAP
    df['pv']      = df['price'] * df['volume']
    df['cum_pv']  = df['pv'].cumsum()
    df['cum_vol'] = df['volume'].cumsum()
    df['vwap']    = df['cum_pv'] / df['cum_vol']
    df.drop(columns=['pv','cum_pv','cum_vol'], inplace=True)

    # 5-bar return & vol
    df['ret_5'] = df['price'].pct_change(5)
    df['vol_5'] = df['price'].pct_change().rolling(window=5).std()


    return df
