# One image recipe for both apps: --build-arg APP=web | admin
FROM node:22-alpine AS builder
WORKDIR /app
COPY package.json package-lock.json ./
COPY shared/package.json shared/
COPY web/package.json web/
COPY admin/package.json admin/
RUN --mount=type=cache,target=/root/.npm npm ci --no-audit --no-fund
ARG APP
COPY tailwind.preset.ts ./
COPY shared shared
COPY ${APP} ${APP}
ENV NEXT_STANDALONE=true NEXT_TELEMETRY_DISABLED=1
RUN cd ${APP} && npx next build

FROM node:22-alpine
ARG APP
WORKDIR /app
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1 PORT=3000 HOSTNAME=0.0.0.0 APP=${APP}
COPY --from=builder --chown=node:node /app/${APP}/.next/standalone ./
COPY --from=builder --chown=node:node /app/${APP}/.next/static ./${APP}/.next/static
USER node
EXPOSE 3000
CMD ["sh", "-c", "exec node $APP/server.js"]
