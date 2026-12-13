// C:\ProjectsCaronia\MissFortune\js_dashboard\src\components\OrdersCard.jsx

import React from "react";

export default function OrdersCard({ orders }) {
  /* ── quick helpers ───────────────────────────── */
  const fmtQty = (o, all) => {
    const q = parseFloat(o.origQty);
    if (q > 0) return q.toFixed(6);

    // bracket legs: lookup the sibling that holds the size
    if (o.orderListId != null) {
      const sib = all.find(
        (x) => x.orderListId === o.orderListId && parseFloat(x.origQty) > 0
      );
      if (sib) return parseFloat(sib.origQty).toFixed(6);
    }
    return "—";
  };

  const fmtPrice = (o) => {
    const p = parseFloat(o.price);
    if (p > 0) return p.toFixed(2);
    const s = parseFloat(o.stopPrice);
    return !isNaN(s) ? s.toFixed(2) : "—";
  };

  /* ── styles ──────────────────────────────────── */
  const card = {
    padding: "1rem",
    background: "rgba(0, 0, 0, 0.4)",
    borderRadius: "1rem",
    boxShadow: "0 1px 4px rgba(0,0,0,0.1)",
    width: "100%",
  };

  const head = { fontWeight: 700, marginBottom: "0.5rem" };

  const table = {
    width: "100%",
    borderCollapse: "collapse",
    fontSize: "0.875rem",
  };

  const th = {
    fontWeight: 600,
    padding: "0.25rem 0.5rem",
    textAlign: "left",
    borderBottom: "1px solid #f1f5f9",
  };

  const td = {
    padding: "0.25rem 0.5rem",
    textAlign: "left",
    whiteSpace: "nowrap",
  };

  const tbody = { maxHeight: "16rem", overflowY: "auto", display: "block" };
  const tr    = { display: "table", width: "100%", tableLayout: "fixed" };

  /* ── render ──────────────────────────────────── */
  return (
    <div style={card}>
      <h2 style={head}>Open&nbsp;Orders</h2>

      {orders.length === 0 ? (
        <p style={{ fontStyle: "italic", color: "#64748b" /* gray-500 */ }}>
          No open&nbsp;orders
        </p>
      ) : (
        <div style={tbody}>
          <table style={table}>
            <thead style={{ display: "table", width: "100%", tableLayout: "fixed" }}>
              <tr style={tr}>
                <th style={th}>Symbol</th>
                <th style={th}>Side</th>
                <th style={th}>Qty</th>
                <th style={th}>Price</th>
                <th style={th}>Status</th>
              </tr>
            </thead>

            <tbody>
              {orders.map((o, i) => (
                <tr key={i} style={{ ...tr, borderTop: "1px solid #f1f5f9" }}>
                  <td style={td}>{o.symbol}</td>
                  <td style={td}>{o.side}</td>
                  <td style={td}>{fmtQty(o, orders)}</td>
                  <td style={td}>{fmtPrice(o)}</td>
                  <td style={td}>{o.status}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
  