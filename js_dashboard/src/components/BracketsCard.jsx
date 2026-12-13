// C:\ProjectsCaronia\MissFortune\js_dashboard\src\components\BracketsCard.jsx

import React from "react";

export default function BracketsCard({ brackets }) {
  /* ── helpers ───────────────────────────────────────────── */
  const fmt = (v, d = 2) => (v != null ? v.toFixed(d) : "—");

  /* ── shared styles ─────────────────────────────────────── */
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
    padding: "0.25rem 0.4rem",
    textAlign: "left",
    borderBottom: "1px solid #f1f5f9",
  };

  const td = {
    padding: "0.25rem 0.4rem",
    whiteSpace: "nowrap",
    textAlign: "left",
  };

  const scrollWrap = {
    maxHeight: "16rem",
    overflowY: "auto",
  };

  const trBase = {
    display: "table",
    width: "100%",
    tableLayout: "fixed",
  };

  /* ── render ────────────────────────────────────────────── */
  return (
    <div style={card}>
      <h2 style={head}>Live&nbsp;Positions</h2>

      {brackets.length === 0 ? (
        <p style={{ fontStyle: "italic", color: "#64748b" /* gray-500 */ }}>
          No open&nbsp;positions
        </p>
      ) : (
        <div style={scrollWrap}>
          <table style={table}>
            <thead style={{ ...trBase }}>
              <tr style={trBase}>
                <th style={th}>Sym</th>
                <th style={th}>Side</th>
                <th style={th}>Entry</th>
                <th style={th}>TP</th>
                <th style={th}>SL</th>
                <th style={th}>Qty</th>
                <th style={th}>Market</th>
                <th style={th}>PnL</th>
              </tr>
            </thead>

            <tbody>
              {brackets.map((b, i) => (
                <tr
                  key={i}
                  style={{
                    ...trBase,
                    borderTop: "1px solid #f1f5f9",
                  }}
                >
                  <td style={td}>{b.symbol}</td>
                  <td style={td}>{b.side}</td>
                  <td style={td}>{fmt(b.entry)}</td>
                  <td style={td}>{fmt(b.tp)}</td>
                  <td style={td}>{fmt(b.sl)}</td>
                  <td style={td}>{b.qty}</td>
                  <td style={td}>{fmt(b.market)}</td>
                  <td
                    style={{
                      ...td,
                      color: b.pnl >= 0 ? "#16a34a" /* green-600 */ : "#dc2626", /* red-600 */
                      fontWeight: 600,
                    }}
                  >
                    {fmt(b.pnl)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
  