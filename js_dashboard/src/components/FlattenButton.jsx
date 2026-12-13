// C:\ProjectsCaronia\MissFortune\js_dashboard\src\components\FlattenButton.jsx

import { useState } from "react";
import { flattenPositions } from "../services/api";

export default function FlattenButton({ className = "" }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);

  const handleClick = async () => {
    if (!window.confirm("Close ALL open positions?")) return;

    setBusy(true);
    setError(null);
    try {
      await flattenPositions();
      // success: the backend will broadcast normal order updates,
      // so the UI refreshes automatically via your polling / WS.
    } catch (e) {
      console.error(e);
      setError("Failed to flatten positions");
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      <h2 className="font-bold">Close All Positions</h2>
      <button
        onClick={handleClick}
        disabled={busy}
        className={`w-full px-4 py-2 rounded-lg shadow
                    ${busy
                      ? "bg-gray-400 cursor-not-allowed"
                      : "bg-red-600 hover:bg-red-700 text-white"}
                    transition-colors duration-150 ${className}`}
      >
        {busy ? "Closing…" : "Close all"}
      </button>

      {error && (
        <p className="mt-2 text-xs text-red-400 text-center">{error}</p>
      )}
    </>
  );
}
