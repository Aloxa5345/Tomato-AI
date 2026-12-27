FROM node:20-alpine AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --legacy-peer-deps
COPY . .
# Vite exposes env vars as VITE_* (baked in at build time)
ENV VITE_GATEWAY_URL=
ENV VITE_CP_URL=http://localhost:8001
ENV VITE_AGENT_URL=
ENV VITE_ADMIN_KEY=tomato-admin-secret
RUN npm run build

FROM nginx:alpine
COPY --from=build /app/dist /usr/share/nginx/html
COPY nginx.conf /etc/nginx/conf.d/default.conf
EXPOSE 3000
