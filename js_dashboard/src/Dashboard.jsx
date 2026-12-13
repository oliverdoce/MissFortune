// C:\ProjectsCaronia\MissFortune\js_dashboard\src\Dashboard.jsx

import { useEffect, useState } from 'react';
import GlassCard from './components/GlassCard';
import Navbar    from './components/Navbar';
import Footer    from './components/Footer';
import SignalCard from './components/SignalCard';
import HealthCard from './components/HealthCard';
import OrdersCard from './components/OrdersCard';
import PnLCard    from './components/PnLCard';
import TradeHistoryCard from './components/TradeHistoryCard';
import PnLChart         from './components/PnLChart';
import StopButton       from './components/StopButton';
import AlertBanner from './components/AlertBanner';
import BalanceCard from './components/BalanceCard';
import { connectWebSocket } from './services/ws';
import { fetchTradeHistory, fetchStatus, fetchOpenOrders, fetchBalances, fetchClosedTrades, fetchOpenBrackets, fetchRealisedPnl } from './services/api';
import ClosedTradesCard from './components/ClosedTradesCard';
import LivePricesCard   from './components/LivePricesCard';
import BracketsCard       from './components/BracketsCard';
import FlattenButton from "./components/FlattenButton";

export default function Dashboard() {
  const [signal, setSignal]       = useState(null);
  const [confidence, setConf]     = useState(null);
  const [bundle,   setBundle]   = useState(null); 
  const [online, setOnline]       = useState(false);
  const [realised, setRealised]   = useState(0);
  const [history, setHistory]     = useState([]);
  const [realHist, setRealHist]   = useState([]); 
  const [status, setStatus]       = useState(false);
  const [alert, setAlert]         = useState(null);
  const [openOrders, setOpenOrders] = useState([]);
  const [brackets, setBrackets] = useState([]);
  const [balances,   setBalances] = useState(null);
  const [closed, setClosed] = useState([]);
  

  useEffect(() => {
    connectWebSocket(data => {
      if (data.type === 'signal') {
        setSignal(data.signal);
        setConf(data.confidence);
        setBundle(data.bundle); 
        setOnline(true);
      }
      
      if (data.type === 'brackets') {
        setBrackets(data.brackets);      
      }
    });
    const load = async () => {
      setHistory(await fetchTradeHistory());
      setStatus(await fetchStatus());
      setOpenOrders(await fetchOpenOrders());
      setBalances(await fetchBalances());
      setClosed(await fetchClosedTrades());
      setBrackets(await fetchOpenBrackets());

      const realisedPnl = await fetchRealisedPnl();
      setRealised(realisedPnl);
      if      (realisedPnl >  5) setAlert({ type: 'success', message: '🚀 Profit > +5 USD' });
      else if (realisedPnl < -5) setAlert({ type: 'danger',  message: '⚠️ Loss < ‑5 USD' });
      else                       setAlert(null);

      const now = Date.now(); 

      setRealHist(h => [...h, { timestamp: now, pnl: realisedPnl }].slice(-50));
    };

    load();
    const iv = setInterval(load, 5000);
    return () => clearInterval(iv);
  }, []);

  return (
    <div className="flex flex-col min-h-screen">
      <Navbar />

      <main className="flex-1 p-8 grid grid-rows-[auto_1fr_auto] gap-8">
        {alert && <AlertBanner {...alert} />}

        {/* Top row */}
        <div className="flex justify-between items-center">
          <GlassCard className="flex-1 mr-4">
            <h3>Bot Status</h3>
            <p style={{ color: status ? '#22c55e' : '#dc2626' }}>
              {status ? 'Running' : 'Stopped'}
            </p>
          </GlassCard>
          <GlassCard className="w-64">
            <BalanceCard balances={balances} />
          </GlassCard>
          <GlassCard className="w-40">
            <StopButton />
          </GlassCard>
          <GlassCard className="w-40">
            <FlattenButton />
          </GlassCard>
        </div>

        {/* Middle grid */}
        <div className="grid-4">
          <GlassCard>
            <SignalCard signal={signal} confidence={confidence} bundle={bundle} />
          </GlassCard>
          <GlassCard>
            <HealthCard online={online} />
          </GlassCard>
          <GlassCard>
            <OrdersCard orders={openOrders} />
          </GlassCard>
          <GlassCard>
            <BracketsCard brackets={brackets}/>
          </GlassCard>
          <GlassCard>
            <LivePricesCard />
          </GlassCard>
          <GlassCard>
           <PnLCard pnl={realised} />
          </GlassCard>
        </div>

        {/* Bottom: chart + history */}
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-8">
          <GlassCard className="lg:col-span-2">
            <PnLChart history={realHist} /> 
          </GlassCard>
          <GlassCard className="lg:col-span-1">
            <h2>Recent Trades</h2>
            <TradeHistoryCard history={history.slice(-10)} />
          </GlassCard>
          <GlassCard>
            <ClosedTradesCard trades={closed} />
          </GlassCard>
        </div>
      </main>

      <Footer />
    </div>
  );
}
