// C:\ProjectsCaronia\MissFortune\js_dashboard\src\components\PnLChart.jsx

import { LineChart, Line, XAxis, YAxis, Tooltip, ResponsiveContainer } from 'recharts';

export default function PnLChart({ history }) {
    // now every item has .timestamp + .pnl
    const data = history.map(p => ({
      time: new Date(p.timestamp).toLocaleTimeString(),
      pnl:  p.pnl
    }));
  
    return (
      <div className="p-4 bg-green-100 rounded shadow col-span-2">
        <h2 className="font-bold mb-2">PnL Live Chart</h2>
        <ResponsiveContainer width="100%" height={300}>
          <LineChart data={data}>
            <XAxis dataKey="time" />
            <YAxis />
            <Tooltip />
            <Line type="monotone" dataKey="pnl" stroke="#22c55e" dot={false} />
          </LineChart>
        </ResponsiveContainer>
      </div>
    );
  }