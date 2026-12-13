// C:\ProjectsCaronia\MissFortune\java_execution\src\UserDataStream.java

package com.example.tradingbot;

import com.google.gson.JsonObject;
import com.google.gson.JsonParser;
import com.google.gson.reflect.TypeToken;

import org.java_websocket.client.WebSocketClient;
import org.java_websocket.handshake.ServerHandshake;

import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Duration;
import java.util.List;
import java.util.concurrent.*;

import static java.net.http.HttpRequest.BodyPublishers.noBody;

import java.io.IOException;

/** Maintains the Binance user-data stream (listenKey + WS) and
 *  relays every executionReport to OrderExecutor.onOrderUpdate().
 */
public final class UserDataStream {


    private static final HttpClient HTTP = HttpClient.newBuilder()
                                               .version(HttpClient.Version.HTTP_1_1)
                                               .build();

    private static final ScheduledExecutorService SES =
            Executors.newSingleThreadScheduledExecutor();

    private volatile String listenKey;

    private WebSocketClient ws;

    public UserDataStream() throws Exception {
        listenKey = openStream();
        connectWs();                  // wss:// … /<listenKey>
        keepAlive();                  // PUT every 25 min
    }

    /* ========== private helpers ========== */

    private String openStream() throws Exception {
        HttpRequest req = HttpRequest.newBuilder()
                .uri(URI.create(OrderExecutor.BASE + "/fapi/v1/listenKey"))
                .version(HttpClient.Version.HTTP_1_1)
                .header("X-MBX-APIKEY", Config.API_KEY)
                .POST(noBody())
                .timeout(Duration.ofSeconds(5))
                .build();

        HttpResponse<String> res = HTTP.send(req, HttpResponse.BodyHandlers.ofString());
        if (res.statusCode() != 200)
            throw new IllegalStateException("userDataStream failed: " + res.body());

        return JsonParser.parseString(res.body())
                         .getAsJsonObject()
                         .get("listenKey").getAsString();
    }

    private void keepAlive() {
      SES.scheduleAtFixedRate(() -> {
        try {
          HttpRequest ping = HttpRequest.newBuilder()
            .uri(URI.create(OrderExecutor.BASE + "/fapi/v1/listenKey?listenKey=" + listenKey))
            .header("X-MBX-APIKEY", Config.API_KEY)
            .method("PUT", noBody())
            .timeout(Duration.ofSeconds(5))
            .build();
          HTTP.send(ping, HttpResponse.BodyHandlers.discarding());
        } catch (IOException e) {
          // Binance closed the HTTP/2 session (GOAWAY) or network hiccup – no need to alarm
        } catch (InterruptedException e) {
          // restore interrupt status and give up
          Thread.currentThread().interrupt();
        }
      }, 25, 25, TimeUnit.MINUTES);
    }


    private void connectWs() throws Exception {
        final String wsHost;
        if (OrderExecutor.BASE.contains("testnet")) {
            // For USDT-M futures TESTNET
            wsHost = "wss://stream.binancefuture.com/ws/";
        } else {
            // For USDT-M futures MAINNET
            wsHost = "wss://fstream.binance.com/ws/";
        }

        URI uri = URI.create(wsHost + listenKey);
        System.out.println("👉 opening user-data WS at " + uri);

        // final String wsHost = OrderExecutor.BASE.contains("testnet")
        // ? "wss://stream.testnet.binance.vision:9443/ws/"   // 👈  NOTE the “stream.” sub-domain
        // : "wss://stream.binance.com:9443/ws/";

        ws = new WebSocketClient(uri) {
            @Override public void onOpen(ServerHandshake h) {
                System.out.println("🔌 user-data stream OPEN");
            }
            @Override public void onMessage(String m) { handle(m); }
            @Override public void onError(Exception ex) { ex.printStackTrace(); }

            @Override
            public void onClose(int code, String reason, boolean remote) {
            System.err.println("user-data stream CLOSED: " + reason + "  – reconnecting in 5s…");
            SES.schedule(() -> {
                try {
                // get a fresh listen key
                listenKey = openStream();
                // now tear down this socket
                ws.close();
                // spin up a new one (this reassigns `ws`)
                connectWs();
                } catch (Exception e) {
                e.printStackTrace();  // or log it, but don’t let it bubble
                }
            }, 5, TimeUnit.SECONDS);
            }

        };
        ws.connectBlocking();
    }

    private void handle(String raw) {
        JsonObject msg = JsonParser.parseString(raw).getAsJsonObject();

        // 1) unwrap “data” if it’s there (combined‐stream mode), else use top level
        JsonObject data = msg.has("data")
                        ? msg.getAsJsonObject("data")
                        : msg;

        // 2) only care about ORDER_TRADE_UPDATE
        if (!"ORDER_TRADE_UPDATE".equals(data.get("e").getAsString())) return;

        // 3) pull out the order report
        JsonObject o      = data.getAsJsonObject("o");
        long      oid    = o.get("i").getAsLong();    // orderId
        String    sym    = o.get("s").getAsString();  // symbol
        String    status = o.get("X").getAsString();  // orderStatus
        double    lastPx = o.get("L").getAsDouble();  // lastExecutedPrice
        double    lastQty= o.get("l").getAsDouble();  // lastExecutedQty
        long      ts     = o.get("T").getAsLong();    // transactTime

        // 4) hand off to your existing bracket‐cleanup logic
        OrderExecutor.onOrderUpdate(sym, oid, status, lastPx, lastQty, ts);
    }
}
