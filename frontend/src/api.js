import axios from 'axios'

// Vite exposes env vars as import.meta.env.VITE_*.
// Defaults target a locally running docker-compose stack, so both the dev
// server (via vite.config.js proxy) and the Workers-hosted build work against
// localhost services. The Docker image sets VITE_* to '' so requests stay
// same-origin and are proxied by nginx instead.
export const GW    = import.meta.env.VITE_GATEWAY_URL  || 'http://localhost:8000'
export const CP    = import.meta.env.VITE_CP_URL       || 'http://localhost:8001'
export const AGENT = import.meta.env.VITE_AGENT_URL    || 'http://localhost:8002'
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
