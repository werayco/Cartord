FROM node:20-alpine AS dev
WORKDIR /app
COPY package.json package-lock.json* ./
RUN npm install && chown -R node:node /app
EXPOSE 5173
USER node
# Compose persists node_modules separately from the source bind mount. Sync
# dependencies on startup so that an older volume picks up package changes.
CMD ["sh", "-c", "npm install && exec npm run dev -- --host 0.0.0.0 --port 5173 --force"]

FROM node:20-alpine AS build
WORKDIR /app
COPY package.json package-lock.json* ./
RUN npm install
COPY . .
RUN npm run build

FROM nginx:1.27-alpine
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
COPY docker-entrypoint.sh /docker-entrypoint-cartord.sh
RUN chmod +x /docker-entrypoint-cartord.sh \
    && chown -R nginx:nginx /var/cache/nginx \
    && touch /var/run/nginx.pid /usr/share/nginx/html/config.js \
    && chown nginx:nginx /var/run/nginx.pid /usr/share/nginx/html/config.js
EXPOSE 8080
USER nginx
ENTRYPOINT ["/docker-entrypoint-cartord.sh"]
