// C:\ProjectsCaronia\MissFortune\js_dashboard\src\components\LivePricesCard.jsx

import { useState, useEffect } from "react";

/* --- tiny helper to format prices consistently --- */
const fmt = (v) => (v == null ? "…" : v.toFixed(2));

export default function LivePricesCard() {
  const [btc, setBtc] = useState(null);
  const [eth, setEth] = useState(null);
  const [sol, setSol] = useState(null);

  /* ───── connect once on mount ───── */
  useEffect(() => {
    const ws = new WebSocket(
      "wss://stream.binancefuture.com/stream?streams=" +
        "btcusdt@miniTicker/" +
        "ethusdt@miniTicker/" +
        "solusdt@miniTicker"
    );

    ws.onmessage = ({ data }) => {
      const { s, c } = JSON.parse(data).data;      // symbol, price string
      const p = parseFloat(c);
      if (s === "BTCUSDT") setBtc(p);
      if (s === "ETHUSDT") setEth(p);
      if (s === "SOLUSDT") setSol(p);
    };
    return () => ws.close();
  }, []);

  /* --- shared row style --- */
  const row = {
    display: "flex",
    alignItems: "baseline",
    fontSize: "0.9rem",
    marginBottom: "0.25rem",
  };
  const left  = { width: "6.5rem", fontWeight: 500, color: "white" }; // gray-700
  const right = { width: "6.5rem", textAlign: "right", fontFamily: "monospace" };

  return (
    <div
      style={{
        padding: "1rem",
        background: "rgba(0, 0, 0, 0.4)",
        borderRadius: "1rem",
        boxShadow: "0 1px 4px rgba(0,0,0,0.1)",
      }}
    >
      <h2 style={{ fontWeight: 700, marginBottom: "0.75rem" }}>Live&nbsp;Prices</h2>

      <div style={row}>
        <span style={left}>BTC / USDT</span>
        <span style={right}>{fmt(btc)}</span>
      </div>

      <div style={row}>
        <span style={left}>ETH / USDT</span>
        <span style={right}>{fmt(eth)}</span>
      </div>

      <div style={{ ...row, marginBottom: 0 }}>
        <span style={left}>SOL / USDT</span>
        <span style={right}>{fmt(sol)}</span>
      </div>
    </div>
  );
}
