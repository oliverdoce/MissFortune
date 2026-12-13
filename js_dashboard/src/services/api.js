// C:\ProjectsCaronia\MissFortune\js_dashboard\src\services\api.js

import axios from "axios";

const BASE_HTTP = "http://localhost:8081";
export const fetchSignal = () => axios.get("http://localhost:8000/predict").then(r=>r.data);
export const fetchPnL = () => axios.get(`${BASE_HTTP}/pnl`).then(r=>r.data);
export const fetchTradeHistory = () => axios.get(`${BASE_HTTP}/history`).then(r=>r.data);
export const fetchStatus = () => axios.get(`${BASE_HTTP}/status`).then(r=>r.data.running);

export const fetchPnlHistory = () => axios.get(`${BASE_HTTP}/pnlHistory`).then(r => r.data);
export const stopBot = () => axios.get(`${BASE_HTTP}/stop`);
export const fetchOpenOrders = () => axios.get(`${BASE_HTTP}/openOrders`).then(r=>r.data);
export const fetchBalances = () => axios.get(`${BASE_HTTP}/balances`).then(r => r.data);
export const fetchClosedTrades = () => axios.get(`${BASE_HTTP}/closedTrades`).then(r => r.data);
export const fetchOpenBrackets  = () => axios.get(`${BASE_HTTP}/openBrackets`).then(r => r.data);
export const fetchRealisedPnl   = () => axios.get(`${BASE_HTTP}/realisedPnl`).then(r => r.data.pnl);
export const flattenPositions = () => axios.post(`${BASE_HTTP}/flatten`).then(r => r.data);
export const fetchSignalBundle = (sym="BTCUSDT") =>
  axios.get(`http://localhost:8000/predict_bundle?symbol=${sym}`)
       .then(r => r.data);
  
