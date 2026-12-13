// C:\ProjectsCaronia\MissFortune\java_execution\src\Trade.java

package com.example.tradingbot;

public class Trade {
    public String side;
    public double price;
    public double quantity;
    public long timestamp;

    public Trade(String side, double price, double quantity, long timestamp) {
        this.side = side;
        this.price = price;
        this.quantity = quantity;
        this.timestamp = timestamp;
    }
}