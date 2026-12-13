// C:\ProjectsCaronia\MissFortune\java_execution\src\Config.java

package com.example.tradingbot;

import java.util.Map;

public class Config {
        // ── Futures URLs ─────────────────────────────
    // For testnet USDT-M futures:
    public static final String FUTURES_BASE = "https://testnet.binancefuture.com";

    // For mainnet USDT-M futures:
    // public static final String FUTURES_BASE = "https://fapi.binance.com";

    // ── spot base (you can leave this for any remaining spot calls) ──
    public static final String SPOT_BASE    = "https://api.binance.com";
    public static final String API_KEY = System.getenv("BINANCE_API_KEY");
    public static final String SECRET_KEY = System.getenv("BINANCE_API_SECRET");
    public static final String SIGNAL_API_URL = "http://localhost:8000/predict";

    // public static final String SIGNAL_API_URL = "http://localhost:8000/signal";
    public static final int HTTP_SERVER_PORT = 8081;
    public static final int WEBSOCKET_SERVER_PORT = 8082;

    public static final boolean TRY_MAKER_FIRST   = true;
    public static final double  MAKER_OFFSET_PCT  = 0.00003;   // 0.005 %
    public static final long    MAKER_TIMEOUT_MS  = 30000;       // cancel → market after 30 s

    // position‐sizing modes
    public enum Sizing { FIXED, KELLY, VOL_SCALING }
    public static final Sizing SIZING_MODE          = Sizing.FIXED;

    // Fixed-size mode: always trade this much USDT
    public static final double FIXED_USDT_SIZE = 3000.0; 

    public static final double TAKE_PROFIT_PCT = 0.007;     // 3 %
    public static final double STOP_LOSS_PCT   = 0.0035;    // 0.5 %

    // ── Kelly controls ─────────────────────────────────────────────
    // Kelly sizing
    public static final double KELLY_DAMP      = 0.05;     // ← best ‘damp’ from search
    public static final double KELLY_FMAX      = 0.02;     // ← cap f to 2 % (0.02) of equity
    public static final double EDGE_FLOOR      = 0.001;    // ← same as back-test
    public static final double MIN_EDGE_PROB   = 0.50;     // ← confidence gate

    // Kelly buckets: how many USDT to trade for different confidence ranges
    public static final double KELLY_THRESH_1   = 0.80;  // up to 80%
    public static final double KELLY_THRESH_2   = 0.97;  // up to 97%
    public static final double KELLY_USDT_1     = 120.0;  // [65%,80%)
    public static final double KELLY_USDT_2     = 200.0;  // [80%,97)
    public static final double KELLY_USDT_3     = 300.0; // [97,100]

    // Vol-scaling mode – 1% of your USDT balance per trade
    public static final double ACCOUNT_RISK_PCT = 100.0; // 0.2

    // Per-symbol hard caps (in base-asset units) after sizing
    public static final Map<String,Double> MAX_POSITION_SIZE = Map.of(
    "BTCUSDT", 0.5,   //0.1
    "ETHUSDT", 1.0,
    "BNBUSDT", 5.0
    );
    
    // Signal thresholds & OCO settings
    public static final double CONFIDENCE_THRESHOLD = 0.40;
    public static final double DAILY_LOSS_LIMIT = -20000.0;
    public static final boolean ENABLE_SELL = true;
}