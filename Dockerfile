FROM node:20-alpine
WORKDIR /app
ENV NODE_ENV=production
ENV HOST=0.0.0.0
ENV PORT=8787
COPY package.json ./
RUN npm install --omit=dev
COPY server ./server
EXPOSE 8787
CMD ["node", "server/skland-proxy.mjs"]
