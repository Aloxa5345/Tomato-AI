import axios from 'axios'

// Vite exposes env vars as import.meta.env.VITE_*
// Falls back to safe defaults for local dev (gateway + agent proxied via vite.config.js)
export const GW    = import.meta.env.VITE_GATEWAY_URL  || ''
export const CP    = import.meta.env.VITE_CP_URL       || 'http://localhost:8001'
export const AGENT = import.meta.env.VITE_AGENT_URL    || ''   // '' = use Vite proxy
const ADMIN_KEY    = import.meta.env.VITE_ADMIN_KEY    || 'tomato-admin-secret'

// Gateway — /api/* and /v1/* are proxied by Vite to localhost:8000
export const gw = axios.create({ baseURL: GW })

// Control plane — always sends admin key
export const cp = axios.create({
  baseURL: CP,
  headers: { 'X-Admin-Key': ADMIN_KEY },
})

// Refund agent — /orders and /resolve proxied by Vite to localhost:8002
export const agent = axios.create({ baseURL: AGENT })
