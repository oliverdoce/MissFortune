// C:\ProjectsCaronia\MissFortune\js_dashboard\src\components\Navbar.jsx

import { BarChart } from "lucide-react";

export default function Navbar() {
  return (
    <nav className="bg-gray-900 text-white px-6 py-3 flex justify-between items-center">
      <div className="flex items-center space-x-2">
        <BarChart className="h-6 w-6 text-green-400" />
        <span className="text-xl font-bold">MissFortune</span>
      </div>
      <ul className="flex space-x-4">
        <li><a href="#dashboard" className="hover:text-green-400">Dashboard</a></li>
        <li><a href="#trades"    className="hover:text-green-400">Trades</a></li>
        <li><a href="#settings"  className="hover:text-green-400">Settings</a></li>
      </ul>
    </nav>
  );
}
