FROM node:20-alpine AS build
WORKDIR /app
COPY package.json .
RUN npm install --legacy-peer-deps
COPY . .
ENV REACT_APP_GATEWAY_URL=
ENV REACT_APP_CP_URL=http://localhost:8001
ENV REACT_APP_AGENT_URL=http://localhost:8002
ENV REACT_APP_ADMIN_KEY=tomato-admin-secret
RUN npm run build:ci

FROM nginx:alpine
COPY --from=build /app/build /usr/share/nginx/html
COPY nginx.conf /etc/nginx/conf.d/default.conf
EXPOSE 3000
