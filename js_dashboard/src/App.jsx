// C:\ProjectsCaronia\MissFortune\js_dashboard\src\App.jsx

import { useEffect, useState } from "react";
import { connectWebSocket } from "./services/ws";
import { fetchPnL, fetchTradeHistory, fetchStatus, fetchPnlHistory } from "./services/api";
import SignalCard from "./components/SignalCard";
import HealthCard from "./components/HealthCard";
import OrdersCard from "./components/OrdersCard";
import PnLCard from "./components/PnLCard";
import TradeHistoryCard from "./components/TradeHistoryCard";
import PnLChart from "./components/PnLChart";
import StopButton from "./components/StopButton";
import AlertBanner from "./components/AlertBanner";

function App() {
  const [signal, setSignal] = useState(null);
  const [confidence, setConfidence] = useState(null);
  const [online, setOnline] = useState(false);
  const [pnl, setPnL] = useState(0);
  const [history, setHistory] = useState([]);
  const [pnlHistory, setPnlHistory] = useState([]);
  const [status, setStatus] = useState(false);
  const [alert, setAlert] = useState(null);

  useEffect(() => {
    connectWebSocket(data => {
      if (data.type === "signal") {
        setSignal(data.signal);
        setConfidence(data.confidence);
        setOnline(true);
      }
      if (data.type === "pnl") setPnL(data.pnl);
    });

    const fetchAll = async () => {
      setHistory(await fetchTradeHistory());
      setPnlHistory(await fetchPnlHistory());
      setStatus(await fetchStatus());
    };
    fetchAll();
    const interval = setInterval(fetchAll, 5000);
    return () => clearInterval(interval);
  }, []);

  useEffect(() => {
    if (pnl >= 5) setAlert({ type: "success", message: "🚀 Profit > +5%!" });
    else if (pnl <= -5) setAlert({ type: "danger", message: "⚠️ Loss < -5%!" });
    else setAlert(null);
  }, [pnl]);

  return (
    <div className="p-8 grid grid-cols-1 md:grid-cols-2 gap-4">
      {alert && <AlertBanner {...alert} />}
      <div className={`p-4 text-white rounded ${status ? 'bg-green-500' : 'bg-red-500'}`}>
        {status ? '🟢 Bot Running' : '🔴 Bot Stopped'}
      </div>
      <SignalCard signal={signal} confidence={confidence} />
      <HealthCard online={online} />
      <OrdersCard />
      <PnLCard pnl={pnl} />
      <StopButton />
      <TradeHistoryCard history={history} />
      <PnLChart history={pnlHistory} />
    </div>
  );
}

export default App;