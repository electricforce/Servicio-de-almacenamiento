import os
from typing import List, Optional
from fastapi import FastAPI, HTTPException, status, Depends, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, EmailStr
import bcrypt

from gestor_base_datos import GestorBD

# Inicializamos la aplicación FastAPI
app = FastAPI(
    title="API de Almacenamiento - Kiosko de Medicamentos",
    description="Servicio backend para la gestión de inventario, racks de la Ender 3, usuarios de la app y bitácora.",
    version="1.0.0"
)

# Configuramos CORS para permitir peticiones desde la App Móvil o clientes web
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Inicializamos el gestor de base de datos
db = GestorBD()

# Sembrar datos de prueba si la base de datos está vacía
try:
    db.sembrar_datos_prueba()
except Exception as e:
    print(f"Advertencia al sembrar datos de prueba: {e}")


# =====================================================================
# UTILERÍAS DE SEGURIDAD (BCRYPT)
# =====================================================================
def hash_password(password: str) -> str:
    salt = bcrypt.gensalt()
    return bcrypt.hashpw(password.encode('utf-8'), salt).decode('utf-8')

def verify_password(password: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode('utf-8'), hashed.encode('utf-8'))
    except Exception:
        return False


# =====================================================================
# ESQUEMAS DE VALIDACIÓN (PYDANTIC)
# =====================================================================

# Esquemas de Medicamento
class MedicamentoBase(BaseModel):
    codigo_barras: str = Field(..., description="Código de barras único del medicamento")
    nombre_comercial: str = Field(..., description="Nombre comercial")
    principio_activo: str = Field(..., description="Principio activo")
    presentacion: Optional[str] = Field(None, description="Presentación (ej. Caja x20, Blister)")
    laboratorio: Optional[str] = Field(None, description="Laboratorio fabricante")
    stock_critico_minimo: Optional[int] = Field(3, description="Umbral de stock mínimo")

class MedicamentoCreate(MedicamentoBase):
    pass

class MedicamentoUpdate(BaseModel):
    codigo_barras: Optional[str] = None
    nombre_comercial: Optional[str] = None
    principio_activo: Optional[str] = None
    presentacion: Optional[str] = None
    laboratorio: Optional[str] = None
    stock_critico_minimo: Optional[int] = None

class MedicamentoResponse(MedicamentoBase):
    id_medicamento: int

    class Config:
        from_attributes = True

# Esquemas de Rack
class RackBase(BaseModel):
    id_rack: str = Field(..., description="Identificador único del rack físico (ej: A1, B4)")
    id_medicamento: Optional[int] = Field(None, description="ID del medicamento almacenado")
    cantidad_actual: int = Field(0, ge=0, description="Cantidad actual de unidades")
    capacidad_maxima: int = Field(..., gt=0, description="Capacidad máxima de almacenamiento")
    numero_lote: Optional[str] = Field(None, description="Lote asignado")
    fecha_caducidad: Optional[str] = Field(None, description="Fecha de caducidad en formato YYYY-MM-DD")
    coord_x: float = Field(..., description="Coordenada X en la Ender 3")
    coord_y: float = Field(..., description="Coordenada Y en la Ender 3")
    coord_z: float = Field(..., description="Coordenada Z en la Ender 3")
    estado: Optional[str] = Field("operativo", description="Estado del rack ('operativo', 'mantenimiento')")

class RackCreate(RackBase):
    pass

class RackUpdate(BaseModel):
    id_medicamento: Optional[int] = None
    cantidad_actual: Optional[int] = Field(None, ge=0)
    capacidad_maxima: Optional[int] = Field(None, gt=0)
    numero_lote: Optional[str] = None
    fecha_caducidad: Optional[str] = None
    coord_x: Optional[float] = None
    coord_y: Optional[float] = None
    coord_z: Optional[float] = None
    estado: Optional[str] = None

class RackResponse(RackBase):
    nombre_comercial: Optional[str] = None
    codigo_barras: Optional[str] = None
    principio_activo: Optional[str] = None

    class Config:
        from_attributes = True

# Esquemas de Usuario
class UsuarioBase(BaseModel):
    nombre_completo: str
    email: EmailStr
    rol: Optional[str] = "reponedor"
    activo: Optional[int] = 1

class UsuarioCreate(UsuarioBase):
    password: str = Field(..., min_length=4, description="Contraseña en texto plano")

class UsuarioResponse(UsuarioBase):
    id_usuario: int

    class Config:
        from_attributes = True

class LoginRequest(BaseModel):
    email: EmailStr
    password: str

# Esquemas de Operaciones de Despacho
class DespachoBusquedaRequest(BaseModel):
    codigo_barras: str

class DespachoConfirmadoRequest(BaseModel):
    id_rack: str
    token_hospital: str

# Esquemas de Bitácora
class BitacoraResponse(BaseModel):
    id_bitacora: int
    tipo_evento: str
    id_rack_involucrado: Optional[str] = None
    id_token_externo: Optional[str] = None
    id_usuario_asociado: Optional[int] = None
    diferencia_unidades: int
    confirmado_por_sensor: int
    creado_el: str
    nombre_usuario: Optional[str] = None

    class Config:
        from_attributes = True



def mover_impresora_background(coord_x: float, coord_y: float, coord_z: float):
    """Envía una solicitud HTTP POST al controlador serial de la Ender 3 en segundo plano."""
    try:
        import requests
        url_ender = os.getenv("ENDER_CONTROLLER_URL", "http://controlador_ender:8001")
        payload = {"coord_x": coord_x, "coord_y": coord_y, "coord_z": coord_z}
        print(f"📡 [BACKGROUND] Enviando comando de movimiento a la Ender 3 ({url_ender}/api/mover)...")
        response = requests.post(f"{url_ender}/api/mover", json=payload, timeout=35)
        if response.status_code == 200:
            print(f"✅ [BACKGROUND] Ender 3 se movió correctamente: {response.json()}")
        else:
            print(f"❌ [BACKGROUND] Error al mover la Ender 3: {response.status_code} - {response.text}")
    except Exception as e:
        print(f"⚠️ [BACKGROUND] No se pudo comunicar con el controlador de la Ender 3: {e}")


# =====================================================================
# ENDPOINTS: MEDICAMENTOS
# =====================================================================

@app.get("/api/medicamentos", response_model=List[MedicamentoResponse], tags=["Medicamentos"])
def listar_medicamentos():
    """Retorna todo el catálogo de medicamentos."""
    return db.obtener_medicamentos()

@app.get("/api/medicamentos/{id_o_codigo}", response_model=MedicamentoResponse, tags=["Medicamentos"])
def obtener_medicamento(id_o_codigo: str):
    """Obtiene un medicamento por ID o por su código de barras."""
    med = db.obtener_medicamento(id_o_codigo)
    if not med:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Medicamiento con ID o código de barras '{id_o_codigo}' no fue encontrado."
        )
    return med

@app.post("/api/medicamentos", response_model=MedicamentoResponse, status_code=status.HTTP_201_CREATED, tags=["Medicamentos"])
def crear_medicamento(med: MedicamentoCreate):
    """Registra un nuevo medicamento en el catálogo."""
    # Verificar si el código de barras ya existe
    existente = db.obtener_medicamento(med.codigo_barras)
    if existente:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"El código de barras '{med.codigo_barras}' ya se encuentra registrado."
        )
    
    try:
        nuevo_id = db.crear_medicamento(
            codigo_barras=med.codigo_barras,
            nombre_comercial=med.nombre_comercial,
            principio_activo=med.principio_activo,
            presentacion=med.presentacion,
            laboratorio=med.laboratorio,
            stock_critico_minimo=med.stock_critico_minimo
        )
        return {**med.model_dump(), "id_medicamento": nuevo_id}
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error al registrar medicamento: {e}"
        )

@app.put("/api/medicamentos/{id_medicamento}", tags=["Medicamentos"])
def actualizar_medicamento(id_medicamento: int, med: MedicamentoUpdate):
    """Actualiza campos seleccionados de un medicamento."""
    # Verificar existencia
    existente = db.obtener_medicamento(str(id_medicamento))
    if not existente:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"El medicamento con ID {id_medicamento} no existe."
        )
    
    # Excluir valores nulos que no se deseen actualizar
    datos_actualizar = med.model_dump(exclude_unset=True)
    if not datos_actualizar:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No se enviaron campos válidos para actualizar."
        )
        
    exito = db.actualizar_medicamento(id_medicamento, datos_actualizar)
    if not exito:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="No se pudo actualizar el medicamento."
        )
    return {"message": "Medicamento actualizado con éxito."}

@app.delete("/api/medicamentos/{id_medicamento}", tags=["Medicamentos"])
def eliminar_medicamento(id_medicamento: int):
    """Elimina un medicamento. SQLite fallará si está asignado a un rack activo (Foreign Key)."""
    existente = db.obtener_medicamento(str(id_medicamento))
    if not existente:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"El medicamento con ID {id_medicamento} no existe."
        )
    
    try:
        exito = db.eliminar_medicamento(id_medicamento)
        if not exito:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="No se pudo eliminar el medicamento."
            )
        return {"message": "Medicamento eliminado con éxito."}
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Error de base de datos (posible conflicto de clave foránea): {e}"
        )


# =====================================================================
# ENDPOINTS: RACKS (INVENTARIO FÍSICO Y COORDENADAS)
# =====================================================================

@app.get("/api/racks", response_model=List[RackResponse], tags=["Racks"])
def listar_racks():
    """Retorna la lista de todos los racks configurados."""
    return db.obtener_racks()

@app.get("/api/racks/{id_rack}", response_model=RackResponse, tags=["Racks"])
def obtener_rack(id_rack: str):
    """Obtiene información física e inventario de un rack específico."""
    rack = db.obtener_rack(id_rack)
    if not rack:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Rack '{id_rack}' no encontrado."
        )
    return rack

@app.post("/api/racks", response_model=RackResponse, status_code=status.HTTP_201_CREATED, tags=["Racks"])
def crear_rack(rack: RackCreate):
    """Crea y registra un nuevo rack en la estructura."""
    existente = db.obtener_rack(rack.id_rack)
    if existente:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"El rack con ID '{rack.id_rack}' ya existe."
        )
    
    # Validar que el medicamento asignado exista si no es None
    if rack.id_medicamento is not None:
        med = db.obtener_medicamento(str(rack.id_medicamento))
        if not med:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"El medicamento asignado con ID {rack.id_medicamento} no existe."
            )
            
    # Validar cantidad
    if rack.cantidad_actual > rack.capacidad_maxima:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="La cantidad actual no puede ser mayor que la capacidad máxima."
        )

    try:
        db.crear_rack(
            id_rack=rack.id_rack,
            id_medicamento=rack.id_medicamento,
            cantidad_actual=rack.cantidad_actual,
            capacidad_maxima=rack.capacidad_maxima,
            numero_lote=rack.numero_lote,
            fecha_caducidad=rack.fecha_caducidad,
            coord_x=rack.coord_x,
            coord_y=rack.coord_y,
            coord_z=rack.coord_z,
            estado=rack.estado
        )
        return db.obtener_rack(rack.id_rack)
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error al registrar el rack: {e}"
        )

@app.put("/api/racks/{id_rack}", tags=["Racks"])
def actualizar_rack(id_rack: str, rack_data: RackUpdate):
    """Actualiza campos específicos de un rack (ej. reabastecimiento, cambiar medicamento, coordenadas)."""
    existente = db.obtener_rack(id_rack)
    if not existente:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"El rack '{id_rack}' no existe."
        )
    
    datos_actualizar = rack_data.model_dump(exclude_unset=True)
    if not datos_actualizar:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No se enviaron campos válidos para actualizar."
        )

    # Validar lógica de medicamento si se desea actualizar
    if "id_medicamento" in datos_actualizar and datos_actualizar["id_medicamento"] is not None:
        med = db.obtener_medicamento(str(datos_actualizar["id_medicamento"]))
        if not med:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"El medicamento con ID {datos_actualizar['id_medicamento']} no existe."
            )
            
    # Validar límites de cantidad actual / capacidad
    cant_final = datos_actualizar.get("cantidad_actual", existente["cantidad_actual"])
    cap_final = datos_actualizar.get("capacidad_maxima", existente["capacidad_maxima"])
    if cant_final > cap_final:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"La cantidad actual ({cant_final}) excede la capacidad máxima ({cap_final})."
        )

    exito = db.actualizar_rack(id_rack, datos_actualizar)
    if not exito:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="No se pudo actualizar la información del rack."
        )
    return {"message": f"Rack '{id_rack}' actualizado con éxito."}


# =====================================================================
# OPERACIONES DE NEGOCIO / DESPACHOS
# =====================================================================

@app.post("/api/racks/buscar-despacho", tags=["Lógica de Despacho"])
def buscar_despacho(req: DespachoBusquedaRequest):
    """
    Busca el primer rack operativo que tenga stock del medicamento indicado por el código de barras.
    Retorna las coordenadas físicas para que el hardware del Kiosko (Ender 3 / ESP32) se posicione.
    """
    rack_encontrado = db.buscar_rack_para_despacho(req.codigo_barras)
    if not rack_encontrado:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No hay stock disponible u operativo para ese código de barras."
        )
    
    # Convertimos sqlite3.Row a dict
    return dict(rack_encontrado)

@app.post("/api/racks/procesar-despacho", tags=["Lógica de Despacho"])
def procesar_despacho(req: DespachoConfirmadoRequest, background_tasks: BackgroundTasks):
    """
    Ejecuta el despacho definitivo de una unidad:
    Resta 1 al stock del rack físico y escribe en la bitácora de auditoría.
    """
    rack = db.obtener_rack(req.id_rack)
    if not rack:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"El rack '{req.id_rack}' no existe."
        )
    
    if rack["cantidad_actual"] <= 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"El rack '{req.id_rack}' no cuenta con unidades disponibles para despachar."
        )

    exito = db.procesar_despacho_confirmado(req.id_rack, req.token_hospital)
    if not exito:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Ocurrió un error al procesar el despacho de la medicina."
        )
    
    # Encolar el movimiento físico de la impresora en segundo plano para no demorar la respuesta de la API
    background_tasks.add_task(mover_impresora_background, rack["coord_x"], rack["coord_y"], rack["coord_z"])
    
    return {"message": "Despacho procesado con éxito y bitácora registrada.", "status": "ok"}


# =====================================================================
# ENDPOINTS: USUARIOS Y AUTENTICACIÓN
# =====================================================================

@app.get("/api/usuarios", response_model=List[UsuarioResponse], tags=["Usuarios"])
def listar_usuarios():
    """Retorna la lista de usuarios administradores/reponedores."""
    return db.obtener_usuarios()

@app.post("/api/usuarios", response_model=UsuarioResponse, status_code=status.HTTP_201_CREATED, tags=["Usuarios"])
def registrar_usuario(usr: UsuarioCreate):
    """Registra un nuevo usuario, cifrando su contraseña."""
    existente = db.obtener_usuario_por_email(usr.email)
    if existente:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="El email ingresado ya se encuentra registrado."
        )
        
    try:
        hashed = hash_password(usr.password)
        nuevo_id = db.crear_usuario(
            nombre_completo=usr.nombre_completo,
            email=usr.email,
            password_hash=hashed,
            rol=usr.rol,
            activo=usr.activo
        )
        return {
            "id_usuario": nuevo_id,
            "nombre_completo": usr.nombre_completo,
            "email": usr.email,
            "rol": usr.rol,
            "activo": usr.activo
        }
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error al registrar usuario: {e}"
        )

@app.post("/api/auth/login", tags=["Autenticación"])
def login(req: LoginRequest):
    """Valida las credenciales de un usuario y retorna su información básica."""
    usr = db.obtener_usuario_por_email(req.email)
    if not usr:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Credenciales inválidas (email o contraseña incorrectos)."
        )
        
    if not usr["activo"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="La cuenta de este usuario está desactivada."
        )
        
    if not verify_password(req.password, usr["password_hash"]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Credenciales inválidas (email o contraseña incorrectos)."
        )
        
    return {
        "id_usuario": usr["id_usuario"],
        "nombre_completo": usr["nombre_completo"],
        "email": usr["email"],
        "rol": usr["rol"],
        "activo": usr["activo"]
    }


# =====================================================================
# ENDPOINTS: BITÁCORA / EVENTOS
# =====================================================================

@app.get("/api/bitacora", response_model=List[BitacoraResponse], tags=["Bitácora"])
def listar_eventos_bitacora():
    """Retorna los registros de auditoría y movimientos del kiosko."""
    return db.obtener_bitacora()
