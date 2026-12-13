// C:\ProjectsCaronia\MissFortune\js_dashboard\src\components\TradeHistoryCard.jsx

import React from "react";

export default function TradeHistoryCard({ history }) {
  /* ——— shared styles ——— */
  const card = {
    padding: "1rem",
    background: "rgba(0, 0, 0, 0.4)",
    borderRadius: "1rem",
    boxShadow: "0 1px 4px rgba(0,0,0,.1)",
    width: "100%",
  };

  const head = { fontWeight: 700, marginBottom: "0.5rem" };

  const table = {
    width: "100%",
    borderCollapse: "collapse",
    fontSize: "0.85rem",
  };

  const th = {
    textAlign: "left",
    fontWeight: 600,
    padding: "0.35rem 0.4rem",
    borderBottom: "1px solid #e5e7eb",
    whiteSpace: "nowrap",
  };

  const td = {
    padding: "0.35rem 0.4rem",
    borderBottom: "1px solid #f4f4f5",
    textAlign: "left",
    whiteSpace: "nowrap",
  };

  /* green/red helpers for side column */
  const sideColour = (side) =>
    side === "BUY"
      ? { color: "#16a34a", fontWeight: 600 } // green-600
      : side === "SELL"
      ? { color: "#dc2626", fontWeight: 600 } // red-600
      : { color: "#64748b" };

  /* ——— render ——— */
  return (
    <div style={card}>
      <h2 style={head}>Recent Trades</h2>

      <div style={{ overflowX: "auto", maxHeight: 260 }}>
        <table style={table}>
          <thead>
            <tr>
              <th style={th}>Side</th>
              <th style={th}>Price</th>
              <th style={th}>Qty</th>
              <th style={th}>Time</th>
            </tr>
          </thead>

          <tbody>
            {history.map((t, i) => (
              <tr key={i}>
                <td style={{ ...td, ...sideColour(t.side) }}>{t.side}</td>
                <td style={td}>{t.price.toFixed(2)}</td>
                <td style={td}>{t.quantity}</td>
                <td style={td}>
                  {new Date(t.timestamp).toLocaleString(undefined, {
                    hour12: false,
                    month: "short",
                    day: "2-digit",
                    hour: "2-digit",
                    minute: "2-digit",
                  })}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}