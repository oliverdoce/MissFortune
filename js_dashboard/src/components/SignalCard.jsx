// C:\ProjectsCaronia\MissFortune\js_dashboard\src\components\SignalCard.jsx
import { useEffect, useRef } from "react";

/* ────── tiny Web-Audio beeps ────── */
let audioCtx = null;
let audioReady = false;
async function unlockAudio() {
  if (!audioCtx)
    audioCtx = new (window.AudioContext || window.webkitAudioContext)();
  if (audioCtx.state === "suspended") await audioCtx.resume().catch(() => {});
  audioReady = audioCtx.state === "running";
}
function beep(f = 440, d = 0.12) {
  if (!audioReady) return;
  const o = audioCtx.createOscillator();
  o.frequency.value = f;
  o.connect(audioCtx.destination);
  o.start();
  o.stop(audioCtx.currentTime + d);
}

/* helpers */
const TF_ORDER = ["15m", "30m", "1h", "4h", "1d"];
const decode   = (v) => (v === 1 ? "buy" : v === -1 ? "sell" : "hold");
const sideHex  = { buy: "#16A34A", sell: "#DC2626", hold: "#6B7280" };

/* component */
export default function SignalCard({ signal, confidence, bundle }) {
  /* unlock audio exactly once */
  const bound = useRef(false);
  useEffect(() => {
    if (bound.current) return;
    const h = () => unlockAudio();
    window.addEventListener("click", h, { once: true });
    window.addEventListener("keydown", h, { once: true });
    bound.current = true;
  }, []);

  /* cue beeps */
  useEffect(() => { if (audioReady && signal) beep(330, 0.25); }, [signal]);
  useEffect(() => { if (audioReady && confidence != null) beep(660, 0.07); }, [confidence]);

  /* ────── render ────── */
  return (
    <div style={{
      padding: "1rem",
      background: "rgba(0, 0, 0, 0.4)",
      borderRadius: "0.75rem",
      boxShadow: "0 2px 4px rgba(0,0,0,0.1)",
      lineHeight: 1.25
    }}>
      {/* headline */}
      <p style={{ fontWeight: 600, marginBottom: "0.5rem" }}>
        Consensus&nbsp;signal:&nbsp;
        <span style={{
          fontWeight: 800,
          color:
            signal === "buy"  ? "#16A34A" :
            signal === "sell" ? "#DC2626" : "#374151"
        }}>
          {signal?.toUpperCase() || "–"}
        </span>
      </p>

      {/* 15-m probability */}
      <p style={{ fontSize: "0.875rem", marginBottom: "0.5rem" }}>
        P(15-m model&nbsp;correct):&nbsp;
        <span style={{ fontFamily: "monospace" }}>
          {confidence != null ? confidence.toFixed(2) : "–"}
        </span>
      </p>

      {/* per-TF rows (fixed-width flex, plain CSS) */}
      {bundle && TF_ORDER.map((tf) => {
        const tfObj = bundle[tf] || {};
        const side  = decode(tfObj.signal ?? 0);
        const prob  = tfObj.prob ?? 0;
        return (
          <div
            key={tf}
            style={{
              display: "flex",
              alignItems: "center",
              marginBottom: "0.25rem",
              fontSize: "0.875rem",
              fontFamily: "monospace"
            }}
          >
            {/* timeframe */}
            <span style={{ width: "3.5rem" }}>{tf}</span>

            {/* side */}
            <span style={{
              width: "4.5rem",
              fontWeight: 600,
              color: sideHex[side] || sideHex.hold,
              textTransform: "uppercase"
            }}>
              {side}
            </span>

            {/* probability */}
            <span style={{ width: "3.5rem", textAlign: "right" }}>
              {prob.toFixed(2)}
            </span>
          </div>
        );
      })}
    </div>
  );
}
