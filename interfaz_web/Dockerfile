# Etapa 1: Build de la aplicación Vite
FROM node:20-alpine AS build

WORKDIR /app

# Copiar archivos de dependencias
COPY package.json ./

# Instalar dependencias
RUN npm install

# Copiar el código del frontend
COPY . .

# Construir el paquete estático (genera la carpeta dist/)
RUN npm run build

# Etapa 2: Servir con Nginx en producción
FROM nginx:alpine

# Instalar openssl para generar certificados SSL autofirmados
RUN apk add --no-cache openssl && \
    openssl req -x509 -nodes -days 365 -newkey rsa:2048 \
    -keyout /etc/ssl/private/nginx.key \
    -out /etc/ssl/certs/nginx.crt \
    -subj "/C=CO/ST=Bogota/L=Bogota/O=SIMA/CN=localhost"

# Copiar archivos compilados a la ruta por defecto de Nginx
COPY --from=build /app/dist /usr/share/nginx/html

# Copiar configuración personalizada de Nginx (con redirecciones HTTPS)
COPY nginx.conf /etc/nginx/conf.d/default.conf

# Exponer puertos HTTP (80) y HTTPS (443)
EXPOSE 80 443

# Iniciar Nginx
CMD ["nginx", "-g", "daemon off;"]
