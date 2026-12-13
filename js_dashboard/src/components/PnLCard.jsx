// C:\ProjectsCaronia\MissFortune\js_dashboard\src\components\PnLCard.jsx

import React from "react";

export default function PnLCard({ pnl }) {
  /* ── shared styles ───────────────────────────── */
  const card = {
    padding: "1rem",
    background: "rgba(0, 0, 0, 0.4)",
    borderRadius: "1rem",
    boxShadow: "0 1px 4px rgba(0,0,0,.1)",
    width: "100%",
  };

  const head = { fontWeight: 700, marginBottom: "0.5rem" };

  const number = {
    fontSize: "1.5rem",
    fontWeight: 700,
    color: pnl >= 0 ? "#16a34a" /* green-600 */ : "#dc2626", /* red-600 */
    letterSpacing: 0.4,
  };

  /* ── render ──────────────────────────────────── */
  return (
    <div style={card}>
      <h2 style={head}>Profit&nbsp;/&nbsp;Loss</h2>
      <p style={number}>{pnl.toFixed(2)}&nbsp;USD</p>
    </div>
  );
}