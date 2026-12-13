// C:\ProjectsCaronia\MissFortune\java_execution\src\PnLServer.java

package com.example.tradingbot;


import com.sun.net.httpserver.HttpServer;
import com.sun.net.httpserver.HttpExchange;
import com.example.tradingbot.OrderExecutor;
import com.google.gson.Gson;

import java.io.IOException;
import java.io.OutputStream;
import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.Collections;


public class PnLServer {
    private static final Gson gson = new Gson();

    public static List<Map<String,Object>> pnlHistory = new ArrayList<>();

    public static void start() throws Exception {
        HttpServer server = HttpServer.create(new InetSocketAddress(Config.HTTP_SERVER_PORT), 0);

        server.createContext("/pnl", exchange -> {
            if (isPreflight(exchange)) return;
            double pnl = OrderExecutor.dailyPnL;
            String response = gson.toJson(Map.of("pnl", pnl));
            writeResponse(exchange, response);
        });

        server.createContext("/flatten", ex -> {
            if (isPreflight(ex)) return;           // keeps CORS happy
            OrderExecutor.closeAllBrackets();      // helper we wrote earlier
            writeResponse(ex, "{\"ok\":true}");
        });

        server.createContext("/realisedPnl", ex -> {
            if (isPreflight(ex)) return;

            double realised = OrderExecutor.closedTrades
                                           .stream()
                                           .mapToDouble(c -> c.pnl)
                                           .sum();

            writeResponse(ex, gson.toJson(Map.of("pnl", realised)));
        });

        server.createContext("/openBrackets", exchange -> {
            if (isPreflight(exchange)) return;
            OrderExecutor.rebuildBracketsFromExchange();     // ← fill the `brackets` list
            double mkt = OrderExecutor.lastPrice;
            var list  = OrderExecutor.brackets
                                .stream()
                                .map(b -> new OrderExecutor.BracketView(b, mkt))
                                .toList();
            writeResponse(exchange, gson.toJson(list));
        });

        server.createContext("/pnlHistory", exchange -> {
            if (isPreflight(exchange)) return;
            String json = gson.toJson(pnlHistory);
            writeResponse(exchange, json);
        });

        server.createContext("/history", exchange -> {
            if (isPreflight(exchange)) return;
            List<Map<String, Object>> list = new ArrayList<>();
            for (Trade t : OrderExecutor.tradeHistory) {
                Map<String, Object> m = new HashMap<>();
                m.put("side", t.side);
                m.put("price", t.price);
                m.put("quantity", t.quantity);
                m.put("timestamp", t.timestamp);
                list.add(m);
            }
            String response = gson.toJson(list);
            writeResponse(exchange, response);
        });

        server.createContext("/stop", exchange -> {
            if (isPreflight(exchange)) return;
            OrderExecutor.stopTrading = true;
            String response = "Bot stopping...";
            writeResponse(exchange, response);
        });

        server.createContext("/status", exchange -> {
            if (isPreflight(exchange)) return;
            boolean running = !OrderExecutor.stopTrading;
            String response = gson.toJson(Map.of("running", running));
            writeResponse(exchange, response);
        });

        server.createContext("/openOrders", exchange -> {
            if (isPreflight(exchange)) return;
            List<Map<String,Object>> orders = OrderExecutor.getOpenOrders();
            String json = gson.toJson(orders);
            writeResponse(exchange, json);
        });

        server.createContext("/balances", exchange -> {
            if (isPreflight(exchange)) return;
            try {
              Map<String, Double> bals = OrderExecutor.getBalances();
              String json = gson.toJson(bals);
              writeResponse(exchange, json);
            } catch (Exception e) {
              e.printStackTrace();
              writeResponse(exchange, "{\"error\":\"" + e.getMessage() + "\"}");
            }
        });

        server.createContext("/closedTrades", exchange -> {
            if (isPreflight(exchange)) return;
            String json = gson.toJson(OrderExecutor.closedTrades);
            writeResponse(exchange, json);
        }); 

        server.start();
        System.out.println("PnLServer started on port " + Config.HTTP_SERVER_PORT);
    }

    /**  
     * Handles preflight CORS requests by sending only headers and no body.
     * Returns true if it was an OPTIONS request (and has been handled).
     */
    private static boolean isPreflight(HttpExchange exchange) throws IOException {
        if ("OPTIONS".equalsIgnoreCase(exchange.getRequestMethod())) {
            writeResponse(exchange, "");
            return true;
        }
        return false;
    }

    /**
     * Sends CORS + JSON headers and writes the response body.
     */
    private static void writeResponse(HttpExchange exchange, String response) throws IOException {
        var headers = exchange.getResponseHeaders();
        headers.add("Access-Control-Allow-Origin", "*");
        headers.add("Access-Control-Allow-Methods", "GET,POST,OPTIONS");
        headers.add("Access-Control-Allow-Headers", "Content-Type");
        headers.add("Content-Type", "application/json");

        byte[] bytes = response.getBytes();
        exchange.sendResponseHeaders(200, bytes.length);

        try (OutputStream os = exchange.getResponseBody()) {
            os.write(bytes);
        } catch (IOException e) {
            // client went away while we were writing – not a server error
            System.out.println("⚠️  client aborted response: " + e.getMessage());
        }
    }
}