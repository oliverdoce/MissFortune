// C:\ProjectsCaronia\MissFortune\java_execution\src\WsServer.java

package com.example.tradingbot;

import org.java_websocket.server.WebSocketServer;
import org.java_websocket.WebSocket;
import org.java_websocket.handshake.ClientHandshake;

import com.google.gson.Gson;
import com.google.gson.reflect.TypeToken;

import java.lang.reflect.Type;
import java.net.InetSocketAddress;
import java.util.HashSet;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.Executors;
import java.util.concurrent.ScheduledExecutorService;
import java.util.concurrent.TimeUnit;

public class WsServer extends WebSocketServer {

    private static final Set<WebSocket> clients = new HashSet<>();
    static final Gson gson = new Gson();          // ← also accessed by inner class

    /* ---------- heartbeat pinger ---------- */
    private final ScheduledExecutorService pinger =
            Executors.newSingleThreadScheduledExecutor();

    public WsServer() {
        super(new InetSocketAddress(Config.WEBSOCKET_SERVER_PORT));
        setConnectionLostTimeout(0);
        pinger.scheduleAtFixedRate(() -> {
            synchronized (clients) {
                for (WebSocket c : clients) {
                    if (c.isOpen()) {
                        try { c.sendPing(); } catch (Exception ignore) {}
                    }
                }
            }
        }, 30, 30, TimeUnit.SECONDS);
    }

    /* ---------- ws-lifecycle overrides ---------- */

    @Override public void onOpen (WebSocket c, ClientHandshake h){ clients.add(c); }
    @Override public void onClose(WebSocket c, int code, String reason, boolean remote){ clients.remove(c);}
    @Override public void onMessage(WebSocket c, String msg){ /* dashboard is read-only */ }
    @Override public void onError  (WebSocket c, Exception ex){ ex.printStackTrace(); }
    @Override public void onStart  (){ System.out.println("WsServer on " + getPort()); }

    public void stopServer() throws InterruptedException {
        pinger.shutdownNow();
        super.stop();
    }

    /* ---------- broadcast helpers ---------- */

    public static void broadcast(Object dto){
        String json = gson.toJson(dto);
        for (WebSocket c : clients) if (c.isOpen()) c.send(json);
    }

    /* ---------- DTOs sent to dashboard ---------- */

    public static final class TradeUpdate {
        public final String type = "trade";
        public final Trade  trade;
        public TradeUpdate(Trade t){ this.trade = t; }
    }

    public static final class PnLUpdate {
        public final String type = "pnl";
        public final double pnl;
        public PnLUpdate(double p){ this.pnl = p; }
    }

    /** one message every time *any* TF or the consensus changes */
    public static final class SignalUpdate {
        public final String type = "signal";

        public final String  signal;       // consensus side: buy / sell / hold
        public final double  confidence;   // probability supplied by backend
        public final Map<String,Object> bundle; 

        private static final Type BUNDLE_TYPE =
        new TypeToken<Map<String,Object>>(){}.getType();

        /**
         * @param s        consensus side
         * @param c        probability in [0,1]
         * @param rawJson  exact JSON returned by /predict_bundle
         */
        public SignalUpdate(String s,double c,String rawJson){
            this.signal     = s;
            this.confidence = c;
            this.bundle     = gson.fromJson(rawJson, BUNDLE_TYPE); // type-safe
        }
    }
}