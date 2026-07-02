# Servicio de Almacenamiento y Despacho (SIMA)

Este proyecto es el motor de la máquina expendedora inteligente diseñada para la "Farmacia Autónoma". Su función principal es gestionar el inventario de medicamentos y ejecutar el despacho automatizado respaldado por tecnología blockchain y robótica.

## Características Principales

- **Gestión de Inventario:** Control total sobre medicamentos, racks y stock crítico.
- **Interfaz Robótica (Ende 3):** Integración para movimientos físicos precisos.
- **API REST:** Comunicación con Balena (Fleet/IoT) y la interfaz web.
- **Bitácora de Auditoría:** Registro inmutable de cada transacción de salida.

## Requisitos Previos

- Python 3.8 o superior.
- [MongoDB Atlas](https://www.mongodb.com/atlas) (Cluster gratuito necesario para la sincronización inicial).
- BalenaCloud configurado.

## Instalación

1. **Clonar el repositorio:**
   ```bash
   git clone <url-del-repositorio>
   cd Servicio-de-almacenamiento
   ```

2. **Instalar dependencias:**
   ```bash
   pip install -r requirements.txt
   ```

## Configuración Inicial (Variables de Entorno)

Crea un archivo `.env` en la raíz del proyecto y añade las siguientes variables:

```env
# MongoDB Atlas (Cluster gratuito)
MONGO_URI="mongodb+srv://<usuario>:<contraseña>@cluster0.xxxxx.mongodb.net/?retryWrites=true&w=majority"
MONGO_DB_NAME="sima_farmacia_autonoma"

# BalenaFleet Device UUID
BALENA_DEVICE_UUID="tu-uuid-balena-aqui"

# Ruta de la base de datos local
SQLITE_DB="inventario_local.db"

# Credenciales API
API_USERNAME="admin"
API_PASSWORD="[PASSWORD]"
```

## Uso

### Sincronización de Datos (Migración)
Ejecuta el script de migración para pasar los datos de MongoDB a tu base de datos SQLite local (y viceversa):

```bash
python sync_data.py --from-mongo
```

### Inicio de la API
La aplicación arranca automáticamente el servidor API y la lógica de sincronización.

```bash
python app.py
```

La API estará disponible en: `http://localhost:5000`

## Integración con Balena

1. Asegúrate de tener tu dispositivo Balena añadido y ejecutando un servicio con esta imagen.
2. La variable de entorno `BALENA_DEVICE_UUID` debe estar configurada en tu panel de BalenaCloud para esta aplicación.
3. El servicio se comunicará automáticamente con la base de datos MongoDB y sincronizará los cambios con otros dispositivos de la flota.
