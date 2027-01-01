FROM node:20-alpine AS build

WORKDIR /app

COPY package.json package-lock.json ./
RUN npm ci

COPY . .

ARG VITE_API_BASE_URL=/api
ARG VITE_EMERGENCY_CONTACT_NUMBER=""
ARG VITE_EMERGENCY_CONTACT_PLACEHOLDER="Numero d'urgence local : A CONFIGURER - non verifie"
ENV VITE_API_BASE_URL=$VITE_API_BASE_URL \
    VITE_EMERGENCY_CONTACT_NUMBER=$VITE_EMERGENCY_CONTACT_NUMBER \
    VITE_EMERGENCY_CONTACT_PLACEHOLDER=$VITE_EMERGENCY_CONTACT_PLACEHOLDER

RUN npm run build

FROM nginx:1.27-alpine

COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html

EXPOSE 80

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD wget -qO- http://127.0.0.1/healthz >/dev/null || exit 1

CMD ["nginx", "-g", "daemon off;"]
