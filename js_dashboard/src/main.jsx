// C:\ProjectsCaronia\MissFortune\js_dashboard\src\main.jsx
import React from 'react';
import { createRoot } from 'react-dom/client';
import Dashboard from "./Dashboard";
import './index.css';   

// Find the root <div> in index.html…
const container = document.getElementById('root')

createRoot(container).render(<Dashboard />)
