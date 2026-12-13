// C:\ProjectsCaronia\MissFortune\java_execution\src\SignalListener.java
package com.example.tradingbot;

import com.google.gson.Gson;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.util.Arrays;
import java.util.Map;
import java.util.concurrent.Executors;
import java.util.concurrent.TimeUnit;

public class SignalListener {

    private static final HttpClient client = HttpClient.newHttpClient();
    private static final Gson       gson   = new Gson();

    private static final String[] ORDERED_TFS = { "15m", "30m", "1h", "4h", "1d" };

    /** shared USDT balance for sizing (updated every minute) */
    public static volatile Map<String, Double> cachedBalances = Map.of();

    /** guards against double-click while we wait for order-acks */
    public static volatile boolean tryingToEnter = false;

    //──────────────────────────────────────────────────────────────
    public static void main(String[] args) throws Exception {

        final String symbol = "BTCUSDT";          // any USDT pair you trade

        /* ── start auxiliary threads ──────────────────────────── */
        new Thread(() -> { try { PnLServer.start(); } catch (Exception e) { e.printStackTrace(); } }).start();
        new Thread(() -> { WsServer server = new WsServer(); server.start(); }).start();
        new UserDataStream();

        Executors.newSingleThreadScheduledExecutor()
                 .scheduleAtFixedRate(() -> OrderExecutor.refreshPrice(symbol),
                                      0, 3, TimeUnit.SECONDS);

        Executors.newSingleThreadScheduledExecutor()
                 .scheduleAtFixedRate(() -> {
                     try { cachedBalances = OrderExecutor.getBalances(); }
                     catch (Exception ignore) {}
                 }, 0, 60, TimeUnit.SECONDS);

        /* ──────────────────  MAIN LOOP  ─────────────────────── */
        while (!OrderExecutor.stopTrading) {

            /* need a fresh mark-price for sizing */
            double price = OrderExecutor.lastPrice;
            if (Double.isNaN(price)) { Thread.sleep(1_000); continue; }

            /* pull ALL time-frames in one REST call */
            String bundleUrl = Config.SIGNAL_API_URL
                                   .replace("/predict", "/predict_bundle")
                               + "?symbol=" + symbol;

            String body;                     // raw JSON (for dashboard)
            Map<?, ?> bundle;                // parsed map (for logic)

            try {
                HttpResponse<String> resp = client.send(
                        HttpRequest.newBuilder()
                                   .uri(URI.create(bundleUrl))
                                   .GET()
                                   .build(),
                        HttpResponse.BodyHandlers.ofString());

                body    = resp.body();
                bundle  = gson.fromJson(body, Map.class);

            } catch (Exception e) {          // API hiccup → retry later
                Thread.sleep(2_000);
                continue;
            }

            /* decide: adjacent‑pair BUY / SELL ? */
            int   pairSide = 0;          // -1 = sell, 1 = buy, 0 = hold
            String drivingTf = null;     // the faster TF in the pair we used

            for (int i = 0; i < ORDERED_TFS.length - 1; i++) {
                String tfA = ORDERED_TFS[i];
                String tfB = ORDERED_TFS[i + 1];

                Map<?,?> a = (Map<?,?>) bundle.get(tfA);
                Map<?,?> b = (Map<?,?>) bundle.get(tfB);
                if (a == null || b == null) continue;

                int sigA = ((Number) a.get("signal")).intValue();   // ‑1 / 0 / +1
                int sigB = ((Number) b.get("signal")).intValue();

                if (sigA != 0 && sigA == sigB) {           // ← adjacent match!
                    pairSide  = sigA;
                    drivingTf = tfA;                       // use the faster TF
                    break;                                 // first match wins
                }
            }

            /* translate to dashboard fields */
            String sigTxt = "hold";
            double prob   = 0.0;
            double vol5   = 0.0;

            if (pairSide != 0) {
                sigTxt = pairSide == 1 ? "buy" : "sell";

                // probability & volatility come from the leading TF in the pair
                @SuppressWarnings("unchecked")
                Map<String,?> tfMap = (Map<String,?>) bundle.get(drivingTf);
                if (tfMap != null) {
                    prob = ((Number) tfMap.get("prob")).doubleValue();
                    Object raw = tfMap.get("vol_5");
                    if (raw instanceof Number n) vol5 = n.doubleValue();
                }
            }

            /* push to websocket dashboard */
            WsServer.broadcast(new WsServer.SignalUpdate(sigTxt, prob, body));

            /* current exposure side: +1 long / -1 short / 0 flat */
            int posSide = OrderExecutor.exposureSide(symbol);

            /* simple FSM */
            switch (posSide) {

                case 0:  // FLAT
                    if (tryingToEnter) break;
                    if (!"buy".equals(sigTxt) && !"sell".equals(sigTxt)) break;
                    if (prob < Config.MIN_EDGE_PROB) break;

                    double qty = OrderExecutor.computeQty(symbol, prob, price, vol5);
                    if (qty <= 0) break;

                    tryingToEnter = true;
                    OrderExecutor.enterPosition(
                            "buy".equals(sigTxt) ? "BUY" : "SELL",
                            qty, symbol);
                    break;

                case +1: // LONG – hold until exit bracket
                    // hard-flip logic can go here
                    break;

                case -1: // SHORT
                    // hard-flip logic can go here
                    break;
            }

            Thread.sleep(3_000);             // ~3 s cadence
        }
        System.out.println("Trading stopped.");
    }
}

