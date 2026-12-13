// C:\ProjectsCaronia\MissFortune\js_dashboard\src\components\BalanceCard.jsx

export default function BalanceCard({ balances }) {
  /* helper to format numbers nicely */
  const fmt = (sym, v) => {
    if (v == null) return "–";
    return sym === "USDT" ? v.toFixed(2) : v.toFixed(6);
  };

  const rows = balances
    ? [
        { sym: "BTC", val: fmt("BTC", balances.BTC) },
        { sym: "USDT", val: fmt("USDT", balances.USDT) },
      ]
    : [];

  return (
    <div
      style={{
        padding: "1rem",
        background: "rgba(0, 0, 0, 0.4)",
        borderRadius: "0.75rem",
        boxShadow: "0 2px 4px rgba(0,0,0,0.1)",
        lineHeight: 1.25,
      }}
    >
      <h2 style={{ fontWeight: 700, marginBottom: "0.5rem" }}>Current&nbsp;Balances</h2>

      {/* loading */}
      {!balances && <p style={{ fontSize: "0.875rem" }}>Loading…</p>}

      {/* rows */}
      {balances &&
        rows.map(({ sym, val }) => (
          <div
            key={sym}
            style={{
              display: "flex",
              alignItems: "center",
              fontSize: "0.875rem",
              fontFamily: "monospace",
              marginBottom: "0.25rem",
            }}
          >
            <span style={{ width: "3.5rem" }}>{sym}</span>
            <span style={{ width: "6rem", textAlign: "right" }}>{val}</span>
          </div>
        ))}
    </div>
  );
}
  