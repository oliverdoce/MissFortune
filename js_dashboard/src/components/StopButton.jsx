// C:\ProjectsCaronia\MissFortune\js_dashboard\src\components\StopButton.jsx

import { stopBot } from '../services/api';

export default function StopButton() {
  return (
    <div className="p-4 bg-red-200 rounded shadow">
      <h2 className="font-bold">Emergency STOP</h2>
      <button onClick={()=>stopBot()} className="mt-2 p-2 bg-red-600 text-white rounded hover:bg-red-700">
        STOP Bot
      </button>
    </div>
  );
}