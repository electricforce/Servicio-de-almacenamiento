import os
import time
import threading
from fastapi import FastAPI, HTTPException, status
from pydantic import BaseModel, Field

app = FastAPI(
    title="Controlador Físico Ender 3 - Kiosko de Almacenamiento",
    description="Microservicio para controlar los ejes X, Y, Z de la Ender 3 mediante comandos GCode sobre puerto serial.",
    version="1.0.0"
)

# Configuración del puerto serial mediante variables de entorno
SERIAL_PORT = os.getenv("SERIAL_PORT", "/dev/ttyUSB0")
SERIAL_BAUDRATE = int(os.getenv("SERIAL_BAUDRATE", "115200"))

# Estado de la conexión
ser = None
simulation_mode = False
is_homed = False
serial_lock = threading.Lock()

class MovimientoRequest(BaseModel):
    coord_x: float = Field(..., description="Coordenada X en la Ender 3")
    coord_y: float = Field(..., description="Coordenada Y en la Ender 3")
    coord_z: float = Field(..., description="Coordenada Z en la Ender 3")

# Bloque de inicio: intentamos conectar con la impresora
try:
    import serial
    print(f"🔌 Intentando conectar a la Ender 3 en el puerto {SERIAL_PORT} a {SERIAL_BAUDRATE} baudios...")
    ser = serial.Serial(SERIAL_PORT, SERIAL_BAUDRATE, timeout=5)
    time.sleep(2)  # Esperar a que reinicie la placa tras conectar
    # Leer el buffer inicial si hay algo
    if ser.in_waiting:
        ser.read(ser.in_waiting)
    print("✅ Conexión establecida con éxito con la Ender 3.")
except Exception as e:
    simulation_mode = True
    print(f"⚠️ No se pudo establecer conexión serial: {e}")
    print("📢 El microservicio iniciará en MODO SIMULACIÓN. Los comandos se escribirán en los logs.")

def enviar_gcode(comando: str) -> str:
    """Envía un comando GCode de forma segura a través del puerto serial y espera por el 'ok'."""
    if simulation_mode:
        print(f"🤖 [SIMULACIÓN GCODE] {comando}")
        return "ok"
    
    with serial_lock:
        try:
            print(f"➡️ Enviando a Ender 3: {comando}")
            ser.write((comando + '\n').encode('utf-8'))
            
            # Leer buffer de respuesta buscando la confirmación 'ok'
            start_time = time.time()
            while True:
                # Si pasa más de 20 segundos de inactividad, dar timeout
                if time.time() - start_time > 20:
                    print("⚠️ Timeout esperando respuesta de la Ender 3.")
                    return "timeout"
                
                line = ser.readline().decode('utf-8').strip()
                if line:
                    print(f"⬅️ Ender 3 responde: {line}")
                    if "ok" in line.lower():
                        return "ok"
        except Exception as ex:
            print(f"❌ Error durante la comunicación serial: {ex}")
            return f"error: {ex}"

def autocalibrar_al_arrancar():
    global is_homed
    print("🏠 [ARRANQUE] Iniciando autocalibración G28 (Home)...")
    res = enviar_gcode("G28")
    if "ok" in res:
        is_homed = True
        print("🏠 [ARRANQUE] Calibración G28 completada con éxito.")
    else:
        print(f"⚠️ [ARRANQUE] Falló la calibración automática: {res}")

@app.on_event("startup")
def startup_event():
    # Arrancar la calibración en un hilo secundario para no bloquear el inicio de Uvicorn
    thread = threading.Thread(target=autocalibrar_al_arrancar, daemon=True)
    thread.start()

@app.on_event("shutdown")
def shutdown_event():
    global ser
    if ser and ser.is_open:
        ser.close()
        print("🔌 Conexión serial cerrada.")

@app.get("/api/status", tags=["Estado"])
def obtener_estado():
    """Retorna el estado de conexión del controlador serial."""
    return {
        "conexion": "activa" if not simulation_mode else "simulada",
        "puerto": SERIAL_PORT,
        "baudios": SERIAL_BAUDRATE,
        "is_homed": is_homed,
        "modo_simulacion": simulation_mode
    }

@app.post("/api/home", tags=["Control Impresora"])
def calibrar_home():
    """Ejecuta un comando de calibración general (G28) en la Ender 3."""
    global is_homed
    res = enviar_gcode("G28")
    if "ok" in res:
        is_homed = True
        return {"status": "ok", "message": "Calibración Home (G28) completada con éxito."}
    else:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"No se pudo calibrar la impresora. Respuesta: {res}"
        )

@app.post("/api/mover", tags=["Control Impresora"])
def mover_cabezal(req: MovimientoRequest):
    """Mueve la Ender 3 a las coordenadas especificadas."""
    global is_homed
    
    # 1. Asegurar Home si no se ha realizado
    if not is_homed:
        print("ℹ️ Ejecutando Home automático antes del primer movimiento...")
        res_home = enviar_gcode("G28")
        if "ok" not in res_home:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Fallo el autocalibrado (G28). Respuesta: {res_home}"
            )
        is_homed = True
        # Pequeño retardo tras el G28
        time.sleep(1)

    # 2. Enviar coordenadas de movimiento
    # G1 indica movimiento lineal coordinado, F3000 especifica la velocidad (feedrate)
    comando_mover = f"G1 X{req.coord_x} Y{req.coord_y} Z{req.coord_z} F3000"
    res_move = enviar_gcode(comando_mover)
    
    if "ok" in res_move:
        return {
            "status": "ok",
            "message": f"Cabezal movido a X:{req.coord_x}, Y:{req.coord_y}, Z:{req.coord_z}.",
            "comando_enviado": comando_mover
        }
    else:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Fallo la orden de movimiento. Respuesta: {res_move}"
        )
