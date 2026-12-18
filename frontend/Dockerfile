FROM node:22-alpine AS build
WORKDIR /app
COPY package*.json ./
RUN --mount=type=cache,target=/root/.npm npm ci --no-audit --no-fund
COPY index.html vite.config.ts tsconfig.json session-gateway.ts ./
COPY src/ src/
ARG NODE_OPTIONS
RUN NODE_OPTIONS="$NODE_OPTIONS" npm run build

FROM node:22-alpine
WORKDIR /app
ENV NODE_ENV=production
RUN apk upgrade --no-cache && rm -rf /usr/local/lib/node_modules/npm /usr/local/lib/node_modules/corepack /usr/local/bin/npm /usr/local/bin/npx /usr/local/bin/corepack
COPY --from=build /app/dist ./dist
COPY server.mjs session-gateway.ts ./
USER node
EXPOSE 8443
CMD ["node", "--experimental-strip-types", "server.mjs"]
