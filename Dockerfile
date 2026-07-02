# Imagen base liviana de Python
FROM python:3.11-slim

# Directorio de trabajo en el contenedor
WORKDIR /app

# Instalar dependencias del sistema necesarias
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

# Copiar el archivo de requerimientos
COPY requirements.txt .

# Instalar dependencias de Python
RUN pip install --no-cache-dir -r requirements.txt

# Copiar el código del backend
COPY gestor_base_datos.py .
COPY api.py .

# Exponer el puerto de la API
EXPOSE 8000

# Comando para iniciar la API escuchando en todas las interfaces (0.0.0.0)
CMD ["uvicorn", "api:app", "--host", "0.0.0.0", "--port", "8000"]
