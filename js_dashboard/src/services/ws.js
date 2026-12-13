// C:\ProjectsCaronia\MissFortune\js_dashboard\src\services\ws.js

import ReconnectingWebSocket from "reconnecting-websocket";

const WS_URL = "ws://localhost:8082";
export function connectWebSocket(onMessage) {
  const rws = new ReconnectingWebSocket(WS_URL);
  rws.onopen = () => console.log("WS connected");
  rws.onclose = () => console.log("WS closed");
  rws.onerror = e => console.error("WS error", e);
  rws.onmessage = event => onMessage(JSON.parse(event.data));
}