FROM node:22-alpine AS build
WORKDIR /app
COPY package*.json ./
RUN npm ci --ignore-scripts
COPY src.jsx ./
RUN npm run build
FROM nginxinc/nginx-unprivileged:alpine
COPY site.conf /etc/nginx/conf.d/default.conf
COPY index.html style.css /usr/share/nginx/html/
COPY --from=build /app/app.js /usr/share/nginx/html/app.js
