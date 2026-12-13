/* C:\ProjectsCaronia\MissFortune\java_execution\src\OrderExecutor.java */

package com.example.tradingbot;

import com.google.gson.JsonElement;
import com.google.gson.JsonParser;
import com.google.gson.Gson;
import com.google.gson.reflect.TypeToken;
import com.google.gson.JsonObject;
import com.google.gson.JsonArray;
import javax.crypto.Mac;
import javax.crypto.spec.SecretKeySpec;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpRequest.BodyPublishers;
import java.net.http.HttpResponse;
import java.net.http.HttpResponse.BodyHandlers;
import java.net.URI;
import java.net.URLEncoder;
import java.nio.charset.StandardCharsets;
import java.security.InvalidKeyException;
import java.security.NoSuchAlgorithmException;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import java.util.Map;

import java.util.concurrent.*;
import java.io.IOException;
import java.math.BigDecimal;
import java.math.RoundingMode;

import com.example.tradingbot.Config;

import java.util.stream.Collectors;
import java.util.Collections;
import java.util.HashMap;




public class OrderExecutor {   
    private static final HttpClient client = HttpClient.newHttpClient();
    private static final Gson gson = new Gson();
    public static List<Trade> tradeHistory = new java.util.ArrayList<>();
    public static double dailyPnL = 0.0;
    public static boolean stopTrading = false;
    public static volatile double lastPrice = Double.NaN;

    public static final ConcurrentMap<Long, Bracket> legMap = new ConcurrentHashMap<>();

    private static class PendingEntry {
        final String symbol, side;
        final double qty;
        PendingEntry(String symbol, String side, double qty) {
            this.symbol = symbol;
            this.side   = side;
            this.qty    = qty;
        }
    }
    private static final ConcurrentMap<Long, PendingEntry> pendingEntries = new ConcurrentHashMap<>();

    private static final ScheduledExecutorService fallbackScheduler =
        Executors.newSingleThreadScheduledExecutor();

    /** 
     * Compute BTC‐size from:
     *  - prob=ML confidence
     *  - price=current BTC price
     *  - vol5=5‐bar st.dev (returned by /predict)
     *  
     * Always caps final result at MAX_POSITION_SIZE_BTC.
     */
    public static double computeQty(String symbol, 
                                    double prob,    
                                    double price, 
                                    double vol5) {

        double usdtBal = SignalListener.cachedBalances.getOrDefault("USDT", 0.0);

        double rawQty;
        switch (Config.SIZING_MODE) {
        case FIXED:
        rawQty = Config.FIXED_USDT_SIZE / price;
            break;

        case KELLY: 
            /* ❶ confidence gate – same as back-test                              */
            if (prob < Config.MIN_EDGE_PROB) return 0;

            /* ❷ edge = p·R – (1–p) ;  skip trade if it’s below the floor         */
            double R    = Config.TAKE_PROFIT_PCT / Config.STOP_LOSS_PCT;   // reward : risk
            double edge = prob * R - (1 - prob);
            if (edge < Config.EDGE_FLOOR) return 0;

            /* ❸ fractional-Kelly, damped and capped                              */
            double f = edge / R;                         // full Kelly fraction
            f        = f * Config.KELLY_DAMP;            // damp (0.05  ⇒  5-Kelly)
            f        = Math.min(f, Config.KELLY_FMAX);   // cap at 2 %

            /* ❹ dollar risk *per trade* and resulting quantity                   */
            double riskUsd = usdtBal * f;
            if (riskUsd < 1) return 0;                  // don’t bother below 1 USDT

            //rawQty = riskUsd / (price * Config.STOP_LOSS_PCT);
            rawQty = riskUsd / price;
            break;

        case VOL_SCALING:
            double usdRisk2     = usdtBal * Config.ACCOUNT_RISK_PCT;
            double positionUsd= (vol5 > 0) ? (usdRisk2 / (vol5 * 3)) : 0;
            rawQty = positionUsd / price;
            break;
        default:
            rawQty = 0;
        }
        double maxPos = Config.MAX_POSITION_SIZE.getOrDefault(symbol, Double.MAX_VALUE);
        return Math.min(rawQty, maxPos);
    }

    /* ─────────────────────────────────────────────────────────────────────────
   Maker-first entry:
   1. Post LIMIT & timeInForce = GTX one tick inside the spread.
   2. If not filled within MAKER_TIMEOUT_MS → cancel & fall back to MARKET.
   ------------------------------------------------------------------------ */
    public static void enterPosition(String side, double qty, String symbol) throws Exception {

        // 0) Fallback to the old MARKET path if maker-first is disabled
        if (!Config.TRY_MAKER_FIRST) {
            placeOrder(side, qty, symbol, /*ignoreAlgoLimit=*/false);
            return;
        }

        /* 1) One-tick-inside maker price, rounded to tick-size */
        double[] ba      = bestBidAsk(symbol);          // { bid , ask }
        int      pScale  = priceScale(symbol);          // helper below
        double   pxRaw   = "BUY".equals(side)
                         ? ba[0] * (1 - Config.MAKER_OFFSET_PCT)
                         : ba[1] * (1 + Config.MAKER_OFFSET_PCT);

        BigDecimal pxBd  = BigDecimal.valueOf(pxRaw)
                                     .setScale(pScale, RoundingMode.DOWN);
        double px        = pxBd.doubleValue();

        // 2a) Fetch LOT_SIZE so we know how many decimals to keep for qty
        HttpResponse<String> infoRes = client.send(
            HttpRequest.newBuilder()
                .uri(URI.create(BASE + "/fapi/v1/exchangeInfo?symbol=" + symbol))
                .GET()
                .build(),
            BodyHandlers.ofString()
        );
        JsonArray filters = JsonParser.parseString(infoRes.body())
                            .getAsJsonObject()
                            .getAsJsonArray("symbols")
                            .get(0).getAsJsonObject()
                            .getAsJsonArray("filters");

        BigDecimal stepSize = null;
        for (JsonElement e : filters) {
            JsonObject f = e.getAsJsonObject();
            if ("LOT_SIZE".equals(f.get("filterType").getAsString())) {
                stepSize = new BigDecimal(f.get("stepSize").getAsString())
                            .stripTrailingZeros();
                break;
            }
        }
        if (stepSize == null) {
            throw new IllegalStateException("LOT_SIZE filter missing for " + symbol);
        }
        int qtyScale = stepSize.scale();
        BigDecimal qtyBd = BigDecimal.valueOf(qty)
                                    .setScale(qtyScale, RoundingMode.UP);
        double roundedQty = qtyBd.doubleValue();

        // 2b) Now construct the GTX LIMIT request using roundedQty
        long ts = now();
        String q = String.format(Locale.US,
            "symbol=%s&side=%s&type=LIMIT&timeInForce=GTX" +
            "&price=%." + pScale + "f&quantity=%." + qtyScale + "f" +
            "&recvWindow=%d&timestamp=%d",
            symbol, side, px, roundedQty, RECV_WINDOW, ts);

        /* 2) Post-only LIMIT + GTX  */
        String sig = hmacSHA256(q, Config.SECRET_KEY);
        HttpRequest req = HttpRequest.newBuilder()
                .uri(URI.create(BASE + "/fapi/v1/order?" + q + "&signature=" + sig))
                .header("X-MBX-APIKEY", Config.API_KEY)
                .POST(BodyPublishers.noBody())
                .build();

        HttpResponse<String> res = client.send(req, BodyHandlers.ofString());

        String fmt = "⌛ Sent GTX LIMIT %s %s @ %." + pScale + "f; got HTTP %d → %s%n";
        System.out.printf(Locale.US,
            fmt,
            symbol,
            side,
            px,
            res.statusCode(),
            res.body()
        );

        if (res.statusCode() != 200) {              // rejected immediately
            System.err.println("⚠️ maker order rejected – fallback to market: " + res.body());
            placeOrder(side, qty, symbol, /*ignoreAlgoLimit=*/false);
            return;
        }

        long orderId = JsonParser.parseString(res.body())
                                 .getAsJsonObject()
                                 .get("orderId").getAsLong();

        pendingEntries.put(orderId, new PendingEntry(symbol, side, roundedQty));                         

        /* 3) After timeout, re–poll the order. If it *did* fill, drive bracket logic;
        otherwise cancel & fall back to a MARKET entry. */
        fallbackScheduler.schedule(() -> {
            try {
                JsonObject o      = fetchOrder(symbol, orderId);
                String     status = o.get("status").getAsString();
                if ("FILLED".equals(status)) {
                    // only drive bracket logic if WS hasn't already done it:
                    PendingEntry pe = pendingEntries.remove(orderId);
                    if (pe != null) {
                        double executedQty  = Double.parseDouble(o.get("executedQty").getAsString());
                        double cumQuote     = Double.parseDouble(o.get("cumQuote").getAsString());
                        double fillPrice    = cumQuote / executedQty;
                        long   transactTime = o.get("updateTime").getAsLong();
                        handleEntryFill(pe.symbol, pe.side, fillPrice, executedQty, transactTime);
                    }
                } else {
                    // still unfilled ➞ cancel maker and go market
                    cancelOrder(symbol, orderId);
                    placeOrder(side, qty, symbol, /* ignoreAlgoLimit= */ true);
                }
            } catch (Exception ignored) {}
        }, Config.MAKER_TIMEOUT_MS, TimeUnit.MILLISECONDS);
    }


    // ← change this to the correct base URL for your key:
    //    mainnet:   https://api.binance.com
    //    US:        https://api.binance.us
    //    testnet:   https://testnet.binance.vision
    // public static final String BASE = "https://testnet.binance.vision";

    // USDT-M futures endpoint:
    public static final String BASE = Config.FUTURES_BASE;

    private static final int MAX_OCO = 5;

    private static final long RECV_WINDOW = 10_000L;
    private static volatile long offsetMs = 0;          // local – server
    
    private static long now() {
        return System.currentTimeMillis() - offsetMs;
    }

    /** hit /fapi/v1/time, compensate RTT/2, refresh offsetMs */
    private static void syncTime() throws Exception {
        HttpRequest req = HttpRequest.newBuilder()
                .uri(URI.create(BASE + "/fapi/v1/time"))
                .version(HttpClient.Version.HTTP_1_1)
                .GET()
                .build();

        long t0 = System.currentTimeMillis();
        HttpResponse<String> res = client.send(req, BodyHandlers.ofString());
        long t1 = System.currentTimeMillis();

        long server = JsonParser.parseString(res.body())
                                .getAsJsonObject()
                                .get("serverTime").getAsLong();

        long rtt2 = (t1 - t0) / 2L;           // half the round‑trip
        offsetMs  = (t0 + rtt2) - server;     //  +ve ⇒ we are ahead
        System.out.printf("⏱  Binance time offset = %+d ms%n", offsetMs);
    }

    /* one‑shot on start‑up + auto‑refresh every 30 min */
    static {
        try { syncTime(); } catch (Exception e) {
            System.err.println("⚠️  Failed initial time‑sync: " + e.getMessage());
        }
        Executors.newSingleThreadScheduledExecutor()
                .scheduleAtFixedRate(() -> {
                    try { syncTime(); } catch (Exception ignore) {}
                }, 30, 30, TimeUnit.MINUTES);
    }

    /* ───  L1 order-book snapshot (REST, not streamed)  ───────────────────── */
    private static double[] bestBidAsk(String symbol) throws Exception {
        HttpResponse<String> res = client.send(
            HttpRequest.newBuilder()
                .uri(URI.create(BASE + "/fapi/v1/depth?limit=5&symbol=" + symbol))
                .GET()
                .build(),
            BodyHandlers.ofString());

        JsonObject j = JsonParser.parseString(res.body()).getAsJsonObject();
        double bestBid = Double.parseDouble(
                j.getAsJsonArray("bids")
                 .get(0).getAsJsonArray().get(0).getAsString());
        double bestAsk = Double.parseDouble(
                j.getAsJsonArray("asks")
                 .get(0).getAsJsonArray().get(0).getAsString());
        return new double[]{ bestBid, bestAsk };
    }

    /** Returns how many decimal places the symbol’s tick-size has */
    private static int priceScale(String symbol) throws Exception {
        HttpResponse<String> r = client.send(
            HttpRequest.newBuilder()
                       .uri(URI.create(BASE + "/fapi/v1/exchangeInfo?symbol=" + symbol))
                       .GET().build(),
            BodyHandlers.ofString());

        JsonArray filters = JsonParser.parseString(r.body())
                                      .getAsJsonObject()
                                      .getAsJsonArray("symbols")
                                      .get(0).getAsJsonObject()
                                      .getAsJsonArray("filters");

        for (JsonElement e : filters) {
            JsonObject f = e.getAsJsonObject();
            if ("PRICE_FILTER".equals(f.get("filterType").getAsString())) {
                return new BigDecimal(f.get("tickSize").getAsString())
                        .stripTrailingZeros().scale();
            }
        }
        throw new IllegalStateException("PRICE_FILTER missing for " + symbol);
    }

    // a little struct to remember our bracket
    public static class Bracket {
        public final String symbol;
        public final double qty;
        public final double entryPrice;
        public final long   openTs;
        public final long   tpOrderId;
        public final long   slOrderId;
        public final String side; 
        public final double  tpPrice;
        public final double  slPrice;
      
        public Bracket(String symbol,
                       double qty,
                       double entryPrice,
                       long openTs,
                       long tpOrderId,
                       long slOrderId,
                       String side,
                       double tpPrice,
                       double slPrice
                       ) {
          this.symbol     = symbol;
          this.qty        = qty;
          this.entryPrice = entryPrice;
          this.openTs     = openTs;
          this.tpOrderId  = tpOrderId;
          this.slOrderId  = slOrderId;
          this.side  = side;
          this.tpPrice    = tpPrice;
          this.slPrice    = slPrice;
        }
    }
    public static List<Bracket> brackets = new ArrayList<>();

    public static class BracketView {
        public final String  symbol;
        public final String  side;          
        public final double  entry;
        public final double  tp;
        public final double  sl;
        public final double  qty;
        public final double  market;        // latest midPrice
        public final double  pnl;           // unrealised
        public final long    opened;
    
        BracketView(Bracket b, double mkt) {
            symbol = b.symbol;
            side   = b.side; 
            entry  = b.entryPrice;
            tp     = b.tpPrice;         
            sl     = b.slPrice;
            qty    = b.qty;
            market = mkt;
            opened = b.openTs;
            pnl    = "LONG".equals(side)
                   ? (mkt - entry) * qty
                   : (entry - mkt) * qty;
        }
    }

    // cancel a single order
    public static void cancelOrder(String symbol, long orderId) throws Exception {
      long ts = now();
      String q = String.format("symbol=%s&orderId=%d&recvWindow=%d&timestamp=%d", symbol, orderId, RECV_WINDOW, ts);
      String sig = hmacSHA256(q, Config.SECRET_KEY);
      String url = BASE + "/fapi/v1/order?" + q + "&signature=" + sig;
      HttpRequest r = HttpRequest.newBuilder()
        .uri(URI.create(url))
        .header("X-MBX-APIKEY", Config.API_KEY)
        .DELETE()
        .build();
      client.send(r, BodyHandlers.discarding());
    }

    private static void marketExit(String side, double qty, String symbol) throws Exception {
        long ts = now();
        String q = String.format(Locale.US,
            "symbol=%s&side=%s&type=MARKET&quantity=%.8f&recvWindow=%d&timestamp=%d",
            symbol, side, qty, RECV_WINDOW, ts);
        String sig = hmacSHA256(q, Config.SECRET_KEY);
        HttpRequest req = HttpRequest.newBuilder()
            .uri(URI.create(BASE + "/fapi/v1/order?" + q + "&signature=" + sig))
            .version(HttpClient.Version.HTTP_1_1)
            .header("X-MBX-APIKEY", Config.API_KEY)
            .POST(BodyPublishers.noBody())
            .build();
        HttpResponse<String> res = client.send(req, BodyHandlers.ofString());
        if (res.statusCode() != 200)
            System.err.println("❌ flatten market order failed: " + res.body());
    }

    /*────────────────  POSITION QUERIES  ────────────────*/

    /** True if we have an open bracket (long *or* short) for this symbol. */
    public static boolean hasOpenBracket(String symbol) {
        return brackets.stream().anyMatch(b -> b.symbol.equals(symbol));
    }

    /** “Side” of current exposure: +1 long, -1 short, 0 flat. */
    public static int exposureSide(String symbol) {
        return brackets.stream()
                    .filter(b -> b.symbol.equals(symbol))
                    .findFirst()
                    .map(b -> "LONG".equals(b.side) ? +1 : -1)
                    .orElse(0);
    }

    /** Market-flatten **one** symbol (cancels brackets first). */
    public static void flattenSymbol(String symbol) {
        // 1) Grab “toBeFlattened” out of the main list, so we won't modify `brackets` while streaming it.
        List<Bracket> toBeFlattened = brackets.stream()
            .filter(b -> b.symbol.equals(symbol))
            .collect(Collectors.toList());

        // 2) Now it’s safe to cancel and send market exits on that separate list
        for (Bracket b : toBeFlattened) {
            try {
                cancelOrder(symbol, b.tpOrderId);
                cancelOrder(symbol, b.slOrderId);

                String exitSide = b.side.equals("LONG") ? "SELL" : "BUY";
                marketExit(exitSide, b.qty, symbol);
            } catch (Exception e) {
                e.printStackTrace();
            }
        }

        // 3) Finally, remove those brackets from the main list if needed
        //    (or you could have removed them inside step #2, but do it after the loop)
        brackets.removeAll(toBeFlattened);
    }

    public static void closeAllBrackets() {
        // ❶ If our in-memory list is empty, rebuild it from Binance
        if (brackets.isEmpty()) {
            rebuildBracketsFromExchange();
            if (brackets.isEmpty()) {
                System.out.println("⚠️ No brackets tracked – nothing to close.");
                return;
            }
        }
    
        List<Bracket> snapshot = new ArrayList<>(brackets);
    
        snapshot.forEach(b -> {
            try {
                cancelOrder(b.symbol, b.tpOrderId);
                cancelOrder(b.symbol, b.slOrderId);
    
                String exitSide = "LONG".equals(b.side) ? "SELL" : "BUY";
                marketExit(exitSide, b.qty, b.symbol);
    
                legMap.remove(b.tpOrderId);
                legMap.remove(b.slOrderId);
                brackets.remove(b);
            } catch (Exception e) { e.printStackTrace(); }
        });
    }

    public static void rebuildBracketsFromExchange() {
        try {
            List<Map<String,Object>> oos = getOpenOrders();
            
            Map<Long, List<Map<String,Object>>> byList =
            oos.stream()
               // skip any entries without a positive orderListId
               .filter(o -> {
                 Object raw = o.get("orderListId");
                 return (raw instanceof Number) && ((Number)raw).longValue() > 0;
               })
               .collect(Collectors.groupingBy(
                   o -> ((Number)o.get("orderListId")).longValue()));
    
            for (var entry : byList.entrySet()) {
                List<Map<String,Object>> legs = entry.getValue();
                if (legs.size() < 2) continue;          // incomplete – ignore
    
                Map<String,Object> tp  = legs.stream().filter(l -> "LIMIT".equals(l.get("type"))).findFirst().orElse(null);
                Map<String,Object> sl  = legs.stream().filter(l -> "STOP_LOSS_LIMIT".equals(l.get("type"))).findFirst().orElse(null);
    
                if (tp==null || sl==null) continue;     // weird – skip
    
                String symbol = (String) tp.get("symbol");
                double qty    = Double.parseDouble((String)tp.get("origQty"));
    
                double entryPrice = 0;                  // unknown – cosmetic only
                String side = "BUY".equals(tp.get("side")) ? "LONG"  : "SHORT";
    
                Bracket b = new Bracket(
                        symbol, qty, entryPrice,
                        System.currentTimeMillis(),
                        ((Number)tp.get("orderId")).longValue(),
                        ((Number)sl.get("orderId")).longValue(),
                        side,
                        Double.parseDouble((String)tp.get("price")),
                        Double.parseDouble((String)sl.get("stopPrice"))
                );
                brackets.add(b);
                legMap.put(b.tpOrderId, b);
                legMap.put(b.slOrderId, b);
            }
        } catch (Exception e) { e.printStackTrace(); }
    }

    public static void dumpAllowedSymbols() throws Exception {
        HttpRequest req = HttpRequest.newBuilder()
          .uri(URI.create(BASE + "/fapi/v1/exchangeInfo"))
          .version(HttpClient.Version.HTTP_1_1) 
          .GET()
          .build();
        HttpResponse<String> res = client.send(req, HttpResponse.BodyHandlers.ofString());
        if (res.statusCode() == 200) {
          Map<String,Object> info = gson.fromJson(
            res.body(),
            new TypeToken<Map<String,Object>>(){}.getType()
          );
          @SuppressWarnings("unchecked")
          List<Map<String,String>> syms = (List<Map<String,String>>) info.get("symbols");
          System.out.println("🔍 Allowed symbols for this account:");
          syms.stream()
              .map(m -> m.get("symbol"))
              .forEach(System.out::println);
        } else {
          System.err.println("Failed exchangeInfo: " + res.body());
        }
    }

    public static void dumpBalances() throws Exception {
        long timestamp = now();
        String query = String.format(Locale.US,"recvWindow=%d&timestamp=%d", RECV_WINDOW, timestamp);
        String signature = hmacSHA256(query, Config.SECRET_KEY);

        String url = BASE + "/fapi/v2/account?" + query + "&signature=" + signature;

        HttpRequest req = HttpRequest.newBuilder()
            .uri(URI.create(url))
            .version(HttpClient.Version.HTTP_1_1)
            .header("X-MBX-APIKEY", Config.API_KEY)
            .GET()
            .build();

        HttpResponse<String> res = client.send(req, HttpResponse.BodyHandlers.ofString());
        if (res.statusCode() == 200) {
            // parse out free balances & print
            Map<String,Object> json = gson.fromJson(res.body(), new TypeToken<Map<String, Object>>(){}.getType());
            List<Map<String,String>> balances = (List<Map<String,String>>)json.get("balances");
            String out = balances.stream()
              .filter(b -> Double.parseDouble(b.get("free")) > 0)
              .map(b -> b.get("asset") + ": " + b.get("free"))
              .collect(Collectors.joining(", "));
            System.out.println("🔎 Balances: " + out);
        } else {
            System.err.println("Failed to fetch account info: " + res.body());
        }
    }

    @SuppressWarnings("unchecked")
    public static void dumpSymbolFilters(String symbol) throws Exception {
        HttpRequest infoReq = HttpRequest.newBuilder()
            .uri(URI.create(BASE + "/fapi/v1/exchangeInfo?symbol=" + symbol))
            .GET()
            .build();
        HttpResponse<String> infoRes = client.send(infoReq, HttpResponse.BodyHandlers.ofString());

        if (infoRes.statusCode() != 200) {
            System.err.println("Failed to fetch exchangeInfo: " + infoRes.body());
            return;
        }

        Map<String, Object> info = gson.fromJson(
            infoRes.body(),
            new TypeToken<Map<String,Object>>(){}.getType()
        );
        List<Map<String,Object>> symbols = (List<Map<String,Object>>) info.get("symbols");
        List<Map<String,Object>> filters = (List<Map<String,Object>>) symbols.get(0).get("filters");

        System.out.println("🔧 All filters for " + symbol + ":");
        for (Map<String,Object> f : filters) {
            System.out.println("  ● " + f.get("filterType"));
            for (Map.Entry<String,Object> entry : f.entrySet()) {
                System.out.printf("      %s = %s%n", entry.getKey(), entry.getValue());
            }
        }
    }

    public static void refreshPrice(String symbol) {
        try {
            HttpRequest req = HttpRequest.newBuilder()
                .uri(URI.create(BASE + "/fapi/v1/ticker/price?symbol=" + symbol))
                .version(HttpClient.Version.HTTP_1_1)
                .GET().build();
            HttpResponse<String> res = client.send(req, BodyHandlers.ofString());
            if (res.statusCode() == 200) {
                lastPrice = JsonParser.parseString(res.body())
                                       .getAsJsonObject()
                                       .get("price").getAsDouble();
            }
        } catch (IOException | InterruptedException e) {
        // server sent GOAWAY or network hiccup: ignore and let the next tick retry
        System.err.println("⚠️ price refresh failed: " + e.getMessage());
        }
    }

    public static void placeOrder(String side,
                              double quantity,
                              String symbol,
                              boolean ignoreAlgoLimit) throws Exception {

        if (quantity <= 0) {
        System.err.println("❌ Computed trade size is zero or negative; skipping");
        return;
        }

        //dumpBalances();
        dumpSymbolFilters(symbol);
        //dumpAllowedSymbols();

        final int maxAlgoOrders = 5;  // test-net BTCUSDT limit

        long openAlgo = getOpenOrders().stream()
            .filter(o -> o.get("orderListId") != null)
            .map(o -> ((Number) o.get("orderListId")).longValue())
            .filter(id -> id > 0)
            .distinct()
            .count();

        if (!ignoreAlgoLimit && openAlgo >= MAX_OCO) {
            System.out.printf("🚫 Reached max algo orders (%d/%d); skipping%n",
                            openAlgo, MAX_OCO);
            return;
        }

        if ("SELL".equals(side) && !Config.ENABLE_SELL) {
            System.out.println("⚠️  Sell orders are disabled by configuration. Skipping.");
            return;
        }

        /* ========== 0) enforce LOT_SIZE filter ========== */
        // fetch the same exchangeInfo you printed above
        HttpResponse<String> infoRes = client.send(
            HttpRequest.newBuilder()
                    .uri(URI.create(BASE + "/fapi/v1/exchangeInfo?symbol=" + symbol))
                    .GET()
                    .build(),
            BodyHandlers.ofString()
        );
        JsonObject symbolInfo = JsonParser.parseString(infoRes.body())
                                        .getAsJsonObject()
                                        .getAsJsonArray("symbols")
                                        .get(0).getAsJsonObject();

        JsonArray filters = symbolInfo.getAsJsonArray("filters");

        // 1. LOT_SIZE
        JsonObject lotF = null;
        // 2. MARKET_LOT_SIZE
        JsonObject mktLotF = null;

        for (JsonElement e : filters) {
            JsonObject f = e.getAsJsonObject();
            String t = f.get("filterType").getAsString();
            if (t.equals("LOT_SIZE"))       lotF    = f;
            else if (t.equals("MARKET_LOT_SIZE")) mktLotF = f;
        }

        if (lotF == null || mktLotF == null) {
            throw new IllegalStateException("Missing LOT_SIZE or MARKET_LOT_SIZE filter");
        }

        // parse both
        BigDecimal stepSize = new BigDecimal(lotF.get("stepSize").getAsString());
        // strip trailing zeros so 0.00001000 -> 0.00001
        stepSize = stepSize.stripTrailingZeros();
        int       qtyScale = stepSize.scale();
        BigDecimal minQty  = new BigDecimal(lotF.get("minQty").getAsString());

        BigDecimal mktMinQty = new BigDecimal(mktLotF.get("minQty").getAsString());
        BigDecimal mktMaxQty = new BigDecimal(mktLotF.get("maxQty").getAsString());

        // round UP to the nearest stepSize increment
        BigDecimal qtyBd = BigDecimal.valueOf(quantity)
                                    .setScale(qtyScale, RoundingMode.UP);

        // enforce both minima
        if (qtyBd.compareTo(minQty) < 0 || qtyBd.compareTo(mktMinQty) < 0) {
            System.err.printf(
            "❌ Computed qty %s is below minLot (%.8f) or minMarketLot (%.8f); skipping%n",
            qtyBd.toPlainString(),
            minQty,
            mktMinQty
            );
            return;
        }

        // enforce the MARKET_LOT_SIZE max
        if (qtyBd.compareTo(mktMaxQty) > 0) {
            System.err.printf(
            "❌ Computed qty %s exceeds maxMarketLot %s; skipping%n",
            qtyBd.toPlainString(),
            mktMaxQty
            );
            return;
        }

        double finalQty = qtyBd.doubleValue();


        System.out.printf(Locale.US, 
            "🚀 Placing MARKET %s order for %s: quantity=%.8f%n",
            side, symbol, quantity
        );

        /* ========== 1) MARKET ENTRY ========== */
        long ts0 = now();

        String marketQuery = String.format(Locale.US,
            "symbol=%s&side=%s&type=MARKET&quantity=%.8f" +
            "&newOrderRespType=RESULT" +
            "&recvWindow=%d&timestamp=%d",
            symbol, side, finalQty, RECV_WINDOW, ts0
        );

        String marketSig = hmacSHA256(marketQuery, Config.SECRET_KEY);
        HttpRequest marketReq = HttpRequest.newBuilder()
        .uri(URI.create(BASE + "/fapi/v1/order?" + marketQuery + "&signature=" + marketSig))
        .header("X-MBX-APIKEY", Config.API_KEY)
        .POST(BodyPublishers.noBody())
        .build();
        HttpResponse<String> marketRes = client.send(marketReq, BodyHandlers.ofString());
        if (marketRes.statusCode() != 200) {
        System.err.println("❌ Market order failed: " + marketRes.body());
        return;
        }

        // parse the fill:
        JsonObject marketJson = JsonParser
        .parseString(marketRes.body())
        .getAsJsonObject();

        // how many base‐asset units you filled:
        double fillQty = Double.parseDouble(
            marketJson.get("executedQty").getAsString()
        );

        if (fillQty <= 0) {
            System.err.println("❌ Market order executed 0 qty; skipping bracket");
            return;
        }

        // how much quote‐asset you spent (for USDT‐M futures this key is "cumQuote"):
        double quoteQty = Double.parseDouble(
            marketJson.get("cumQuote").getAsString()
        );

        // compute your average price:
        double fillPrice = quoteQty / fillQty;

        // and grab the execution timestamp:
        long fillTs = marketJson.has("transactTime")
            ? marketJson.get("transactTime").getAsLong()
            : marketJson.get("updateTime").getAsLong();

        // record & broadcast…
        //Trade t = new Trade(side, fillPrice, fillQty, fillTs);
        //tradeHistory.add(t);
        //WsServer.broadcast(new WsServer.TradeUpdate(t));

        dailyPnL += side.equals("SELL")
                ?  fillPrice * fillQty
                : -fillPrice * fillQty;
        Map<String,Object> snap = Map.of(
        "timestamp", System.currentTimeMillis(),
        "pnl",       dailyPnL
        );
        PnLServer.pnlHistory.add(snap);
        WsServer.broadcast(new WsServer.PnLUpdate(dailyPnL));

        handleEntryFill(symbol, side, fillPrice, fillQty, fillTs);

    }

    private static void placeBracketOrders(
            String symbol,
            boolean wasBuy,
            double qty,
            double takeProfitPrice,
            double stopPrice,
            double fillPrice
        ) throws Exception {


        String side = wasBuy ? "SELL" : "BUY";

        boolean longPosition = wasBuy;  // you just bought, so you’re long
        if (wasBuy && !"SELL".equals(side)  // side computed for bracket
            || !wasBuy && !"BUY".equals(side)) {
            System.err.printf("❌ Bracket side %s doesn’t match open position (wasBuy=%b); skipping%n",
                side, wasBuy);
            return;
        }

        // ─── 1) fetch current mark‐price and tickSize ─────────────────────
        double mark = fetchMarkPrice(symbol);
        JsonArray filters = JsonParser.parseString(
            client.send(HttpRequest.newBuilder()
                .uri(URI.create(BASE + "/fapi/v1/exchangeInfo?symbol=" + symbol))
                .GET().build(),
            BodyHandlers.ofString()).body())
          .getAsJsonObject()
          .getAsJsonArray("symbols")
          .get(0).getAsJsonObject()
          .getAsJsonArray("filters");

        BigDecimal tickBd = null;
        for (JsonElement e : filters) {
          JsonObject f = e.getAsJsonObject();
          if ("PRICE_FILTER".equals(f.get("filterType").getAsString())) {
            tickBd = new BigDecimal(f.get("tickSize").getAsString()).stripTrailingZeros();
            break;
          }
        }
        if (tickBd == null) throw new IllegalStateException("Missing PRICE_FILTER");
        int priceScale = tickBd.scale();
        double tick    = tickBd.doubleValue();

        // ─── 2) recompute and “nudge” raw TP/SL off fresh mark ─────────────
        double rawTp = wasBuy
            ? fillPrice * (1 + Config.TAKE_PROFIT_PCT)
            : fillPrice * (1 - Config.TAKE_PROFIT_PCT);
        double rawSl = wasBuy
            ? fillPrice * (1 - Config.STOP_LOSS_PCT)
            : fillPrice * (1 + Config.STOP_LOSS_PCT);

        if (wasBuy) {
          if (rawTp <= mark) rawTp = mark + tick;
          if (rawSl >= mark) rawSl = mark - tick;
        } else {
          if (rawTp >= mark) rawTp = mark - tick;
          if (rawSl <= mark) rawSl = mark + tick;
        }

        // ─── 3) round once to tick precision ──────────────────────────────
        double takeProfitRounded = new BigDecimal(rawTp)
            .setScale(priceScale, RoundingMode.UP)
            .doubleValue();
        double stopLossRounded   = new BigDecimal(rawSl)
            .setScale(priceScale, RoundingMode.DOWN)
            .doubleValue();

        // ─── 4) Build the TP/SL maps ───────────
        String tpType = "TAKE_PROFIT_MARKET";
        String slType = "STOP_MARKET";

        // … then build your two maps just like before …
        Map<String,Object> tpOrder = Map.of(
            "symbol",        symbol,
            "side",          side,
            "type",          tpType,
            "stopPrice",     String.format(Locale.US, "%." + priceScale + "f", takeProfitRounded),
            "closePosition", "true",
            "newOrderRespType","RESULT"
        );
        Map<String,Object> slOrder = Map.of(
            "symbol",        symbol,
            "side",          side,
            "type",          slType,
            "quantity",      String.format(Locale.US, "%.8f", qty),
            "stopPrice",     String.format(Locale.US, "%." + priceScale + "f", stopLossRounded),
            "closePosition", "true",
            "newOrderRespType","RESULT"
        );

        // 2) Serialize and URL-encode the array of orders
        String ordersJson = gson.toJson(List.of(tpOrder, slOrder));
        String encoded    = URLEncoder.encode(ordersJson, StandardCharsets.UTF_8);

        // 3) Build the query string (this is exactly what we will sign)
        long ts = now();
        String qs = "batchOrders=" + encoded + "&recvWindow=" + RECV_WINDOW + "&timestamp=" + ts;

        // 4) HMAC the full query string
        String signature = hmacSHA256(qs, Config.SECRET_KEY);

        // 5) Compose the final URL
        String url = BASE + "/fapi/v1/batchOrders?" + qs + "&signature=" + signature;

        // 6) Fire the POST with no body
        HttpRequest req = HttpRequest.newBuilder()
            .uri(URI.create(url))
            .version(HttpClient.Version.HTTP_1_1) 
            .header("X-MBX-APIKEY", Config.API_KEY)
            .POST(BodyPublishers.noBody())
            .build();

        HttpResponse<String> res = client.send(req, BodyHandlers.ofString());
        //System.out.println("⏎ batchOrders → " + res.body());
        if (res.statusCode() != 200) {
            System.err.println("❌ bracket orders failed: " + res.body());
            return;
        }

        // 7) Parse the two orderIds so your onOrderUpdate() can wire them up
        JsonArray arr = JsonParser.parseString(res.body()).getAsJsonArray();

        // collect only the successful orderIds; bail on any error entry
        List<Long> ids = new ArrayList<>();
        for (JsonElement elt : arr) {
        JsonObject o = elt.getAsJsonObject();
        if (o.has("code")) {
            // Binance rejected this leg
            System.err.printf("⚠️ bracket leg failed: %d %s%n",
                            o.get("code").getAsInt(),
                            o.get("msg").getAsString());
            return;
        }
        ids.add(o.get("orderId").getAsLong());
        }

        if (ids.size() != 2) {
        System.err.println("⚠️ unexpected batchOrders result, expected 2 orders");
        return;
        }

        long tpId = -1, slId = -1;
        for (JsonElement elt : arr) {
        JsonObject o = elt.getAsJsonObject();
        String t = o.get("type").getAsString();
        long  id = o.get("orderId").getAsLong();
        if      ("TAKE_PROFIT_MARKET".equals(t)) tpId = id;
        else if ("STOP_MARKET".equals(t)    ||
                "STOP_LOSS_LIMIT".equals(t) ) slId = id;        
        }
        if (tpId < 0 || slId < 0) {
        throw new IllegalStateException("Could not find both TP and SL in batchOrders reply");
        }

        Bracket b = new Bracket(
            symbol,
            qty,
            fillPrice, 
            System.currentTimeMillis(),  // openTs
            tpId,
            slId,
            wasBuy ? "LONG"  : "SHORT",
            takeProfitRounded,
            stopLossRounded
        );
        // ② store it in both maps/lists
        legMap.put(tpId, b);
        legMap.put(slId, b);
        brackets.add(b);
        SignalListener.tryingToEnter = false;

        WsServer.broadcast(Map.of(
            "type",     "brackets",
            "brackets", brackets.stream()
                                .map(x -> new BracketView(x, lastPrice))
                                .toList()
        ));

        String positionSide = wasBuy ? "LONG" : "SHORT";
        System.out.printf(
            "%-8s %-4s  entry=%8.2f  TP=%8.2f  SL=%8.2f  qty=%8.4f  (tpId=%d slId=%d)%n",
            symbol,
            positionSide,
            fillPrice,          // the fill price you just recorded
            takeProfitPrice,
            stopPrice,
            qty,
            tpId,
            slId
        );
    }
    
    

    /**
   * Fetch a single order by ID from Binance (signed).
   */
    public static JsonObject fetchOrder(String symbol, long orderId) throws Exception {
        long ts = now();
        String query = String.format(Locale.US,"symbol=%s&orderId=%d&recvWindow=%d&timestamp=%d", symbol, orderId, RECV_WINDOW, ts);
        String signature = hmacSHA256(query, Config.SECRET_KEY);
        String url = BASE + "/fapi/v1/order?" + query + "&signature=" + signature;

        HttpRequest req = HttpRequest.newBuilder()
        .uri(URI.create(url))
        .version(HttpClient.Version.HTTP_1_1)
        .header("X-MBX-APIKEY", Config.API_KEY)
        .GET()
        .build();

        HttpResponse<String> res = client.send(req, BodyHandlers.ofString());
        if (res.statusCode() != 200) {
        throw new RuntimeException("fetchOrder failed: " + res.body());
        }
        // parse and return the JSON object
        return JsonParser.parseString(res.body()).getAsJsonObject();
    }

    public static List<Map<String,Object>> getOpenOrders() {
        try {
            long ts = now();
            String query = String.format(Locale.US,"recvWindow=%d&timestamp=%d", RECV_WINDOW, ts);
            String sig   = hmacSHA256(query, Config.SECRET_KEY);
            String url   = BASE + "/fapi/v1/openOrders?" + query + "&signature=" + sig;
    
            HttpRequest req = HttpRequest.newBuilder()
                .uri(URI.create(url))
                .version(HttpClient.Version.HTTP_1_1)
                .header("X-MBX-APIKEY", Config.API_KEY)
                .GET()
                .build();
    
            HttpResponse<String> res = client.send(req, BodyHandlers.ofString());
            if (res.statusCode() != 200) {
                System.err.println("⚠️ openOrders returned " + res.statusCode() + "; body=" + res.body());
                return Collections.emptyList();
            }
            return gson.fromJson(
                res.body(),
                new TypeToken<List<Map<String,Object>>>(){}.getType()
            );
        } catch (Exception e) {
            System.err.println("⚠️ exception in getOpenOrders(): " + e.getMessage());
            return Collections.emptyList();
        }
    }

    public static void onOrderUpdate(String symbol,
                                    long   orderId,
                                    String status,
                                    double lastPrice,
                                    double lastQty,
                                    long   ts) {

        PendingEntry pe = pendingEntries.get(orderId);
        if (pe != null && "FILLED".equals(status)) {
            double fillPrice = lastPrice;
            double fillQty   = lastQty;
            pendingEntries.remove(orderId);
            try {
                handleEntryFill(pe.symbol, pe.side, fillPrice, fillQty, ts);
            } catch (Exception e) {
                // You could log the error; swallowing it is ok if you’re confident it won’t break anything.
                System.err.println("⚠️ Error in handleEntryFill: " + e.getMessage());
            }
            return;
        }                               

        Bracket b = legMap.get(orderId);

        // 1) If this leg got canceled, log it and remove it; if both legs are gone, remove the bracket.
        if (b != null && "CANCELED".equals(status)) {
            System.out.printf("⚪ %-8s %-4s LEG  CANCELED (orderId=%d)%n",
                            symbol, b.side, orderId);
            legMap.remove(orderId);
            // only drop the bracket once neither TP nor SL is still tracked
            if (!legMap.containsKey(b.tpOrderId) &&
                !legMap.containsKey(b.slOrderId)) {
                brackets.remove(b);
            }
            return;
        }

        // 2) Only care about filled executions beyond this point
        if (b == null || !"FILLED".equals(status)) {
            return;
        }

        // Determine which leg filled
        boolean tpLeg = (orderId == b.tpOrderId);
        double exit   = lastPrice > 0 ? lastPrice : b.entryPrice;

        // Compute PnL
        double pnl = "LONG".equals(b.side)
                ? (exit - b.entryPrice) * b.qty
                : (b.entryPrice - exit) * b.qty;

        // Pretty‐print the close
        String tag = tpLeg ? "TP ✅" : "SL ❌";
        String clr = tpLeg ? "\u001B[32m" : "\u001B[31m";
        String end = "\u001B[0m";

        // 3) Fire off cancellation of the other leg—but DON'T tear down the bracket yet
        long otherId = tpLeg ? b.slOrderId : b.tpOrderId;
        try {
            cancelOrder(symbol, otherId);
        } catch (Exception e) {
            System.err.println("❌ Failed to cancel other leg " + otherId + ": " + e.getMessage());
        }

        // Log the filled leg
        System.out.printf(Locale.US,
            "%s%-8s %-4s CLOSE  %s  entry=%8.2f  exit=%8.2f  qty=%7.4f  PnL=%+8.4f%s%n",
            clr, symbol, b.side, tag, b.entryPrice, exit, b.qty, pnl, end);

        // Bookkeeping: record the closed trade and update PnL
        String exitSide = "LONG".equals(b.side) ? "SELL" : "BUY";
        closedTrades.add(new ClosedTrade(
            symbol, exitSide,
            b.entryPrice, exit, b.qty, pnl,
            b.openTs, ts
        ));
        dailyPnL += pnl;

        WsServer.broadcast(new WsServer.PnLUpdate(dailyPnL));
        WsServer.broadcast(new WsServer.TradeUpdate(
            new Trade(exitSide, exit, b.qty, ts)));

        // 4) Finally, remove *just* the filled leg. The canceled‐leg handler above
        //    will fire when Binance reports it, and then clean out the bracket.
        legMap.remove(orderId);
    }

    public static Map<String, Double> getBalances() throws Exception {
    
        long ts      = now();
        String query = String.format(Locale.US,"recvWindow=%d&timestamp=%d", RECV_WINDOW, ts);
        String sig   = hmacSHA256(query, Config.SECRET_KEY);
        String url   = BASE + "/fapi/v2/account?" + query + "&signature=" + sig;

        HttpRequest req = HttpRequest.newBuilder()
            .uri(URI.create(url))
            .version(HttpClient.Version.HTTP_1_1)
            .header("X-MBX-APIKEY", Config.API_KEY)
            .GET()
            .build();

        HttpResponse<String> res = client.send(req, BodyHandlers.ofString());
        if (res.statusCode() != 200) {
            throw new RuntimeException("Failed to fetch balances: " + res.body());
        }

        // parse out the assets array
        JsonObject json = JsonParser.parseString(res.body()).getAsJsonObject();
        JsonArray assets = json.getAsJsonArray("assets");

        Map<String, Double> map = new HashMap<>();
        for (var elem : assets) {
            JsonObject a = elem.getAsJsonObject();
            String asset = a.get("asset").getAsString();
            double bal   = a.get("walletBalance").getAsDouble();
            if ("USDT".equals(asset) || "BTC".equals(asset)) {
                map.put(asset, bal);
            }
        }
        return map;
    }

    public static class ClosedTrade {
        public final String symbol;
        public final String side;           // "BUY" or "SELL"
        public final double entryPrice;
        public final double exitPrice;
        public final double qty;
        public final double pnl;
        public final long openTs, closeTs;
        public ClosedTrade(String symbol, String side,
                           double entryPrice, double exitPrice,
                           double qty, double pnl,
                           long openTs, long closeTs) {
          this.symbol     = symbol;
          this.side       = side;
          this.entryPrice = entryPrice;
          this.exitPrice  = exitPrice;
          this.qty        = qty;
          this.pnl        = pnl;
          this.openTs     = openTs;
          this.closeTs    = closeTs;
        }
    }

    public static List<ClosedTrade> closedTrades = new ArrayList<>();

    private static void handleEntryFill(
        String symbol,
        String side,
        double fillPrice,
        double fillQty,
        long   timestamp
    ) throws Exception {
        // 1) determine priceScale for this symbol
        int priceScale = priceScale(symbol);

        // 2) compute raw TP & SL triggers from fillPrice
        boolean wasBuy = side.equals("BUY");
        double rawTp  = wasBuy
                        ? fillPrice * (1 + Config.TAKE_PROFIT_PCT)
                        : fillPrice * (1 - Config.TAKE_PROFIT_PCT);
        double rawSl  = wasBuy
                        ? fillPrice * (1 - Config.STOP_LOSS_PCT)
                        : fillPrice * (1 + Config.STOP_LOSS_PCT);

        // 2a) fetch the _mark_ price (what Binance uses for TP/SL triggers)
        double mark = fetchMarkPrice(symbol);

        // 2b) fetch the tickSize (one‐time per symbol is enough; could cache this)
        JsonArray filterArray =
            JsonParser.parseString(
                client.send(
                    HttpRequest.newBuilder()
                        .uri(URI.create(BASE + "/fapi/v1/exchangeInfo?symbol=" + symbol))
                        .GET()
                        .build(),
                    BodyHandlers.ofString()
                ).body()
            )
            .getAsJsonObject()
            .getAsJsonArray("symbols")
            .get(0).getAsJsonObject()
            .getAsJsonArray("filters");

        BigDecimal tickBd = null;
        for (JsonElement elem : filterArray) {
            JsonObject f = elem.getAsJsonObject();
            if ("PRICE_FILTER".equals(f.get("filterType").getAsString())) {
                tickBd = new BigDecimal(f.get("tickSize").getAsString()).stripTrailingZeros();
                break;
            }
        }
        if (tickBd == null) {
            throw new IllegalStateException("PRICE_FILTER missing for " + symbol);
        }
        double tick = tickBd.doubleValue();
        
        // 2c) “Nudge” rawTp/rawSl so they lie strictly beyond the _mark_-price by one tick
        if (wasBuy) {
            if (rawTp <= mark) rawTp = mark + tick;
            if (rawSl >= mark) rawSl = mark - tick;
        } else {
            if (rawTp >= mark) rawTp = mark - tick;
            if (rawSl <= mark) rawSl = mark + tick;
        }

        // 3) round to tick‐precision
        BigDecimal tpBdRounded = BigDecimal.valueOf(rawTp)
                                .setScale(priceScale, RoundingMode.UP);
        BigDecimal slBdRounded = BigDecimal.valueOf(rawSl)
                                .setScale(priceScale, RoundingMode.DOWN);
        double takeProfitPrice = tpBdRounded.doubleValue();
        double stopPrice       = slBdRounded.doubleValue();

        // 4) place the two‐leg bracket
        placeBracketOrders(symbol, wasBuy, fillQty, takeProfitPrice, stopPrice, fillPrice);

        // 5) broadcast the original fill (same as before)
        Trade t = new Trade(side, fillPrice, fillQty, timestamp);
        tradeHistory.add(t);
        WsServer.broadcast(new WsServer.TradeUpdate(t));
        dailyPnL += side.equals("SELL") ? fillPrice * fillQty : -fillPrice * fillQty;

        Map<String,Object> snap = Map.of(
            "timestamp", System.currentTimeMillis(),
            "pnl",       dailyPnL
        );
        PnLServer.pnlHistory.add(snap);
        WsServer.broadcast(new WsServer.PnLUpdate(dailyPnL));
    }

    /**  
     * Fetch the current futures mark‐price (used for triggers).  
     */
    private static double fetchMarkPrice(String symbol) throws Exception {
        HttpResponse<String> r = client.send(
            HttpRequest.newBuilder()
                .uri(URI.create(BASE + "/fapi/v1/premiumIndex?symbol=" + symbol))
                .GET().build(),
            BodyHandlers.ofString()
        );
        if (r.statusCode() != 200) throw new IOException("markPrice failed: "+r.body());
        JsonObject o = JsonParser.parseString(r.body()).getAsJsonObject();
        return o.get("markPrice").getAsDouble();
    }

    private static double getCurrentMid(String symbol) throws Exception {
        HttpResponse<String> res = client.send(
            HttpRequest.newBuilder()
                .uri(URI.create(BASE + "/fapi/v1/ticker/price?symbol=" + symbol))
                .GET()
                .build(),
            BodyHandlers.ofString()
        );
        if (res.statusCode() != 200) {
            throw new RuntimeException("Failed to fetch mid-price: " + res.body());
        }
        return JsonParser.parseString(res.body())
                        .getAsJsonObject()
                        .get("price").getAsDouble();
    }

    private static String hmacSHA256(String data, String secret) throws NoSuchAlgorithmException, InvalidKeyException {
        Mac mac = Mac.getInstance("HmacSHA256");
        SecretKeySpec keySpec = new SecretKeySpec(secret.getBytes(StandardCharsets.UTF_8), "HmacSHA256");
        mac.init(keySpec);
        byte[] hash = mac.doFinal(data.getBytes(StandardCharsets.UTF_8));
        StringBuilder result = new StringBuilder();
        for (byte b : hash) result.append(String.format("%02x", b));
        return result.toString();
    }
}