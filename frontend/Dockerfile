FROM node:22-alpine AS build
WORKDIR /app
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
RUN npm dedupe
RUN mkdir -p node_modules/@tailwindcss/node/node_modules/@jridgewell node_modules/@tailwindcss/node/node_modules/magic-string/node_modules/@jridgewell \
    && cp -R node_modules/@jridgewell/sourcemap-codec node_modules/@tailwindcss/node/node_modules/@jridgewell/sourcemap-codec \
    && cp -R node_modules/@jridgewell/sourcemap-codec node_modules/@tailwindcss/node/node_modules/magic-string/node_modules/@jridgewell/sourcemap-codec
COPY frontend/ ./
RUN npm run build

FROM nginx:1.27-alpine
COPY deploy/nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 80