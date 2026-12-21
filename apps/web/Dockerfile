FROM node:22-alpine AS build
WORKDIR /w
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
ARG API_URL
ENV API_URL=$API_URL
RUN npm run build

FROM node:22-alpine
WORKDIR /w
ENV NODE_ENV=production
COPY --from=build /w/.next/standalone ./
COPY --from=build /w/.next/static ./.next/static
COPY --from=build /w/public ./public
ENV PORT=3000 HOSTNAME=0.0.0.0
EXPOSE 3000
CMD ["node", "server.js"]
