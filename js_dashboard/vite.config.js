// C:\ProjectsCaronia\MissFortune\js_dashboard\vite.config.js
import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [
    react({
      // use the new JSX transform so you don't need `import React` everywhere
      jsxRuntime: 'automatic'
    })
  ]
})
