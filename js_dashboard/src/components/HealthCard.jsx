// C:\ProjectsCaronia\MissFortune\js_dashboard\src\components\HealthCard.jsx

export default function HealthCard({ online }) {
  /* --- palette --- */
  const bg   = online ? "#dcfce7" : "#fee2e2"; // green-100 / red-100
  const text = online ? "#16a34a" : "#dc2626"; // green-600 / red-600

  /* --- shared row style --- */
  const row = {
    display: "flex",
    alignItems: "baseline",
    fontSize: "1.25rem",
    fontWeight: 700,
    color: text,
    marginTop: "0.25rem",
  };

  return (
    <div style={{
      padding: "1rem",
      background: "rgba(0, 0, 0, 0.4)",
      borderRadius: "0.75rem",
      boxShadow: "0 2px 4px rgba(0,0,0,0.1)",
      lineHeight: 1.25
    }}>
    
      <h2 style={{ fontWeight: 700, marginBottom: "0.5rem" }}>System&nbsp;Health</h2>

      <div style={row}>
        {online ? "ONLINE" : "OFFLINE"}
      </div>
    </div>
  );
}