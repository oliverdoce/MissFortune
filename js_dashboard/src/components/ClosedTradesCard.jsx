// C:\ProjectsCaronia\MissFortune\js_dashboard\src\components\ClosedTradesCard.jsx

import React from "react";

export default function ClosedTradesCard({ trades }) {
  /* ——— base styles ——— */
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

  const pnlColour = (v) =>
    v >= 0 ? { color: "#16a34a", fontWeight: 600 } : { color: "#dc2626", fontWeight: 600 };

  /* ——— render ——— */
  return (
    <div style={card}>
      <h2 style={head}>Closed Trades</h2>

      {trades.length === 0 ? (
        <p style={{ fontStyle: "italic", color: "#6b7280" }}>No completed trades yet</p>
      ) : (
        <div style={{ overflowY: "auto", maxHeight: 260 }}>
          <table style={table}>
            <thead>
              <tr>
                <th style={th}>Side</th>
                <th style={th}>Entry</th>
                <th style={th}>Exit</th>
                <th style={th}>Qty</th>
                <th style={th}>PnL</th>
              </tr>
            </thead>

            <tbody>
              {trades.map((t, i) => (
                <tr key={i}>
                  <td style={td}>{t.side}</td>
                  <td style={td}>{t.entryPrice.toFixed(2)}</td>
                  <td style={td}>{t.exitPrice.toFixed(2)}</td>
                  <td style={td}>{t.qty}</td>
                  <td style={{ ...td, ...pnlColour(t.pnl) }}>{t.pnl.toFixed(4)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
  