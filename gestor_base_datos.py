import os
import sqlite3
from datetime import datetime


class GestorBD:

    def __init__(self, archivo_db="inventario_kiosko.db"):
        self.archivo_db = archivo_db
        self._crear_tablas()

    def _conectar(self):
        """Crea una conexión segura configurada para nuestro kiosko."""
        conn = sqlite3.connect(self.archivo_db)
        # CRÍTICO: Obligar a SQLite a respetar las relaciones entre tablas
        conn.execute("PRAGMA foreign_keys = ON;")
        # Permite acceder a las columnas por nombre: fila['nombre'] en vez de fila[0]
        conn.row_factory = sqlite3.Row
        return conn

    def _crear_tablas(self):
        with self._conectar() as conn:
            cursor = conn.cursor()

            # TABLA 1: Catálogo de Medicamentos
            cursor.execute(
                """
            CREATE TABLE IF NOT EXISTS medicamentos (
                id_medicamento INTEGER PRIMARY KEY AUTOINCREMENT,
                codigo_barras TEXT UNIQUE NOT NULL,
                nombre_comercial TEXT NOT NULL,
                principio_activo TEXT NOT NULL,
                presentacion TEXT,
                laboratorio TEXT,
                stock_critico_minimo INTEGER DEFAULT 3
            );
            """
            )

            # TABLA 2: Mapa físico de la Ender 3
            cursor.execute(
                """
            CREATE TABLE IF NOT EXISTS racks (
                id_rack TEXT PRIMARY KEY, 
                id_medicamento INTEGER,
                cantidad_actual INTEGER DEFAULT 0 CHECK(cantidad_actual >= 0),
                capacidad_maxima INTEGER NOT NULL,
                numero_lote TEXT,
                fecha_caducidad TEXT, -- SQLite guarda fechas como texto ISO 'YYYY-MM-DD'
                coord_x REAL NOT NULL,
                coord_y REAL NOT NULL,
                coord_z REAL NOT NULL,
                estado TEXT DEFAULT 'operativo',
                FOREIGN KEY (id_medicamento) REFERENCES medicamentos(id_medicamento) ON DELETE SET NULL
            );
            """
            )

            # TABLA 3: Usuarios para la App Móvil del reponedor
            cursor.execute(
                """
            CREATE TABLE IF NOT EXISTS usuarios_admin (
                id_usuario INTEGER PRIMARY KEY AUTOINCREMENT,
                nombre_completo TEXT NOT NULL,
                email TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                rol TEXT DEFAULT 'reponedor',
                activo INTEGER DEFAULT 1 -- 1 es True, 0 es False
            );
            """
            )

            # TABLA 4: Bitácora de movimientos (Auditoría)
            cursor.execute(
                """
            CREATE TABLE IF NOT EXISTS bitacora_transacciones (
                id_bitacora INTEGER PRIMARY KEY AUTOINCREMENT,
                tipo_evento TEXT NOT NULL,
                id_rack_involucrado TEXT,
                id_token_externo TEXT, -- El código que vino de la receta del hospital
                id_usuario_asociado INTEGER,
                diferencia_unidades INTEGER NOT NULL,
                confirmado_por_sensor INTEGER DEFAULT 0,
                creado_el TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (id_rack_involucrado) REFERENCES racks(id_rack)
            );
            """
            )
            conn.commit()

    # =====================================================================
    # MÉTODOS DE CONSULTA PARA TU MAIN.PY (BALENA)
    # =====================================================================

    def buscar_rack_para_despacho(self, codigo_barras: str):
        """Busca el primer rack que tenga stock de la medicina solicitada y esté operativo."""
        query = """
            SELECT r.id_rack, r.coord_x, r.coord_y, r.coord_z, m.nombre_comercial
            FROM racks r
            JOIN medicamentos m ON r.id_medicamento = m.id_medicamento
            WHERE m.codigo_barras = ? 
              AND r.cantidad_actual > 0 
              AND r.estado = 'operativo'
            ORDER BY r.fecha_caducidad ASC -- Prioriza despachar lo que vence primero (FEFO)
            LIMIT 1;
        """
        with self._conectar() as conn:
            return conn.execute(query, (codigo_barras,)).fetchone()

    def procesar_despacho_confirmado(self, id_rack: str, token_hospital: str) -> bool:
        """Resta el stock e inserta el comprobante en una sola transacción segura."""
        try:
            with self._conectar() as conn:
                cursor = conn.cursor()

                # 1. Restamos -1 al rack físicamente
                cursor.execute(
                    """
                    UPDATE racks 
                    SET cantidad_actual = cantidad_actual - 1 
                    WHERE id_rack = ?
                """,
                    (id_rack,),
                )

                # 2. Dejamos huella en la bitácora
                cursor.execute(
                    """
                    INSERT INTO bitacora_transacciones 
                    (tipo_evento, id_rack_involucrado, id_token_externo, diferencia_unidades, confirmado_por_sensor)
                    VALUES ('DESPACHO_RECETA', ?, ?, -1, 1)
                """,
                    (id_rack, token_hospital),
                )

                conn.commit()
                return True
        except sqlite3.Error as e:
            print(f"✖ Error en transacción SQL: {e}")
            return False

    # --- MÉTODOS CRUD DE MEDICAMENTOS ---

    def obtener_medicamentos(self):
        """Obtiene todo el catálogo de medicamentos."""
        query = "SELECT * FROM medicamentos;"
        with self._conectar() as conn:
            return [dict(row) for row in conn.execute(query).fetchall()]

    def obtener_medicamento(self, id_o_codigo: str):
        """Busca un medicamento por ID o por su código de barras."""
        with self._conectar() as conn:
            if str(id_o_codigo).isdigit():
                query = "SELECT * FROM medicamentos WHERE id_medicamento = ?;"
                row = conn.execute(query, (int(id_o_codigo),)).fetchone()
                if row:
                    return dict(row)
            
            query = "SELECT * FROM medicamentos WHERE codigo_barras = ?;"
            row = conn.execute(query, (str(id_o_codigo),)).fetchone()
            return dict(row) if row else None

    def crear_medicamento(self, codigo_barras: str, nombre_comercial: str, principio_activo: str, presentacion: str = None, laboratorio: str = None, stock_critico_minimo: int = 3):
        """Inserta un nuevo medicamento en el catálogo."""
        query = """
            INSERT INTO medicamentos (codigo_barras, nombre_comercial, principio_activo, presentacion, laboratorio, stock_critico_minimo)
            VALUES (?, ?, ?, ?, ?, ?);
        """
        with self._conectar() as conn:
            cursor = conn.cursor()
            cursor.execute(query, (codigo_barras, nombre_comercial, principio_activo, presentacion, laboratorio, stock_critico_minimo))
            conn.commit()
            return cursor.lastrowid

    def actualizar_medicamento(self, id_medicamento: int, datos: dict):
        """Actualiza campos seleccionados de un medicamento."""
        campos_validos = ["codigo_barras", "nombre_comercial", "principio_activo", "presentacion", "laboratorio", "stock_critico_minimo"]
        updates = []
        valores = []
        for k, v in datos.items():
            if k in campos_validos:
                updates.append(f"{k} = ?")
                valores.append(v)
        if not updates:
            return False
        valores.append(id_medicamento)
        query = f"UPDATE medicamentos SET {', '.join(updates)} WHERE id_medicamento = ?;"
        with self._conectar() as conn:
            cursor = conn.cursor()
            cursor.execute(query, valores)
            conn.commit()
            return cursor.rowcount > 0

    def eliminar_medicamento(self, id_medicamento: int):
        """Elimina un medicamento de la base de datos."""
        query = "DELETE FROM medicamentos WHERE id_medicamento = ?;"
        with self._conectar() as conn:
            cursor = conn.cursor()
            cursor.execute(query, (id_medicamento,))
            conn.commit()
            return cursor.rowcount > 0

    # --- MÉTODOS CRUD DE RACKS (INVENTARIO Y COORDENADAS) ---

    def obtener_racks(self):
        """Obtiene el mapa completo de racks con la información del medicamento asignado."""
        query = """
            SELECT r.*, m.nombre_comercial, m.codigo_barras, m.principio_activo
            FROM racks r
            LEFT JOIN medicamentos m ON r.id_medicamento = m.id_medicamento;
        """
        with self._conectar() as conn:
            return [dict(row) for row in conn.execute(query).fetchall()]

    def obtener_rack(self, id_rack: str):
        """Obtiene la información de un rack específico."""
        query = """
            SELECT r.*, m.nombre_comercial, m.codigo_barras, m.principio_activo
            FROM racks r
            LEFT JOIN medicamentos m ON r.id_medicamento = m.id_medicamento
            WHERE r.id_rack = ?;
        """
        with self._conectar() as conn:
            row = conn.execute(query, (id_rack,)).fetchone()
            return dict(row) if row else None

    def crear_rack(self, id_rack: str, id_medicamento: int, cantidad_actual: int, capacidad_maxima: int, numero_lote: str, fecha_caducidad: str, coord_x: float, coord_y: float, coord_z: float, estado: str = 'operativo'):
        """Crea o registra un nuevo rack físico."""
        query = """
            INSERT INTO racks (id_rack, id_medicamento, cantidad_actual, capacidad_maxima, numero_lote, fecha_caducidad, coord_x, coord_y, coord_z, estado)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
        """
        with self._conectar() as conn:
            cursor = conn.cursor()
            cursor.execute(query, (id_rack, id_medicamento, cantidad_actual, capacidad_maxima, numero_lote, fecha_caducidad, coord_x, coord_y, coord_z, estado))
            conn.commit()
            return True

    def actualizar_rack(self, id_rack: str, datos: dict):
        """Actualiza campos dinámicos de un rack."""
        campos_validos = ["id_medicamento", "cantidad_actual", "capacidad_maxima", "numero_lote", "fecha_caducidad", "coord_x", "coord_y", "coord_z", "estado"]
        updates = []
        valores = []
        for k, v in datos.items():
            if k in campos_validos:
                updates.append(f"{k} = ?")
                valores.append(v)
        if not updates:
            return False
        valores.append(id_rack)
        query = f"UPDATE racks SET {', '.join(updates)} WHERE id_rack = ?;"
        with self._conectar() as conn:
            cursor = conn.cursor()
            cursor.execute(query, valores)
            conn.commit()
            return cursor.rowcount > 0

    # --- MÉTODOS DE USUARIOS ---

    def obtener_usuarios(self):
        """Lista los usuarios admin/reponedor sin retornar sus password_hash."""
        query = "SELECT id_usuario, nombre_completo, email, rol, activo FROM usuarios_admin;"
        with self._conectar() as conn:
            return [dict(row) for row in conn.execute(query).fetchall()]

    def obtener_usuario_por_email(self, email: str):
        """Busca un usuario por su email (útil para login, incluye hash)."""
        query = "SELECT * FROM usuarios_admin WHERE email = ?;"
        with self._conectar() as conn:
            row = conn.execute(query, (email,)).fetchone()
            return dict(row) if row else None

    def crear_usuario(self, nombre_completo: str, email: str, password_hash: str, rol: str = 'reponedor', activo: int = 1):
        """Registra un nuevo usuario en el sistema."""
        query = """
            INSERT INTO usuarios_admin (nombre_completo, email, password_hash, rol, activo)
            VALUES (?, ?, ?, ?, ?);
        """
        with self._conectar() as conn:
            cursor = conn.cursor()
            cursor.execute(query, (nombre_completo, email, password_hash, rol, activo))
            conn.commit()
            return cursor.lastrowid

    # --- MÉTODOS DE BITÁCORA ---

    def obtener_bitacora(self):
        """Obtiene la bitácora completa ordenada por fecha de creación descendente."""
        query = """
            SELECT b.*, u.nombre_completo as nombre_usuario
            FROM bitacora_transacciones b
            LEFT JOIN usuarios_admin u ON b.id_usuario_asociado = u.id_usuario
            ORDER BY b.creado_el DESC;
        """
        with self._conectar() as conn:
            return [dict(row) for row in conn.execute(query).fetchall()]

    def registrar_evento_bitacora(self, tipo_evento: str, id_rack_involucrado: str = None, id_token_externo: str = None, id_usuario_asociado: int = None, diferencia_unidades: int = 0, confirmado_por_sensor: int = 0):
        """Crea de forma manual una entrada en la bitácora de transacciones."""
        query = """
            INSERT INTO bitacora_transacciones 
            (tipo_evento, id_rack_involucrado, id_token_externo, id_usuario_asociado, diferencia_unidades, confirmado_por_sensor)
            VALUES (?, ?, ?, ?, ?, ?);
        """
        with self._conectar() as conn:
            cursor = conn.cursor()
            cursor.execute(query, (tipo_evento, id_rack_involucrado, id_token_externo, id_usuario_asociado, diferencia_unidades, confirmado_por_sensor))
            conn.commit()
            return cursor.lastrowid

    def sembrar_datos_prueba(self):
        """Método temporal para rellenar tu base de datos y hacer pruebas físicas."""
        with self._conectar() as conn:
            cursor = conn.cursor()

            # Asegurar que el usuario admin de pruebas existe y tiene el hash correcto de la contraseña "1234"
            cursor.execute("SELECT count(*) FROM usuarios_admin WHERE email = 'admin@kiosko.com';")
            if cursor.fetchone()[0] == 0:
                cursor.execute(
                    "INSERT INTO usuarios_admin (nombre_completo, email, password_hash, rol, activo) VALUES ('Carlos Admin', 'admin@kiosko.com', '$2b$12$LfxdotIJJvTahJUixsiZzOQuiz0zNeoqEclR44tFUCpwnz9ZqEY4O', 'super_admin', 1);"
                )
            else:
                cursor.execute(
                    "UPDATE usuarios_admin SET password_hash = '$2b$12$LfxdotIJJvTahJUixsiZzOQuiz0zNeoqEclR44tFUCpwnz9ZqEY4O' WHERE email = 'admin@kiosko.com';"
                )

            # Revisamos si ya hay datos de medicamentos para no duplicar
            if cursor.execute("SELECT count(*) FROM medicamentos").fetchone()[0] > 0:
                conn.commit()
                return

            print("🌱 Sembrando datos de prueba en SQLite...")

            # Insertar 2 medicamentos
            cursor.execute(
                "INSERT INTO medicamentos VALUES (1, '740111222333', 'Amoxicilina 500mg', 'Amoxicilina', 'Blister x10', 'Genfar', 2)"
            )
            cursor.execute(
                "INSERT INTO medicamentos VALUES (2, '740999888777', 'Ibuprofeno 400mg', 'Ibuprofeno', 'Caja x20', 'Bayer', 5)"
            )

            # Insertar 2 Racks en el esqueleto de la Ender 3
            # Rack B4 tiene Amoxicilina (Coordenadas X:120, Y:45, Z:10)
            cursor.execute(
                "INSERT INTO racks VALUES ('B4', 1, 8, 10, 'LOTE-A1', '2027-12-01', 120.0, 45.0, 10.0, 'operativo')"
            )
            # Rack A1 tiene Ibuprofeno (Coordenadas X:10, Y:10, Z:10)
            cursor.execute(
                "INSERT INTO racks VALUES ('A1', 2, 15, 15, 'LOTE-X9', '2028-05-20', 10.0, 10.0, 10.0, 'operativo')"
            )

            conn.commit()


# =====================================================================
# BLOQUE DE PRUEBA RÁPIDA (Ejecuta este archivo directamente para probar)
# =====================================================================
if __name__ == "__main__":
    db = GestorBD()
    db.sembrar_datos_prueba()

    print("\n--- simulando que la api del hospital pide amoxicilina ---")
    codigo_barras_receta = "740111222333"

    rack_encontrado = db.buscar_rack_para_despacho(codigo_barras_receta)

    if rack_encontrado:
        print(f"✔ Medicina encontrada: {rack_encontrado['nombre_comercial']}")
        print(
            f"📍 Ordenar al ESP32 ir a -> X:{rack_encontrado['coord_x']} | Y:{rack_encontrado['coord_y']} | Z:{rack_encontrado['coord_z']}"
        )

        # Simulamos que el motor giró y el sensor leyó la caja:
        guardado_ok = db.procesar_despacho_confirmado(
            rack_encontrado["id_rack"], "TOKEN-HOSPITAL-8821"
        )
        if guardado_ok:
            print("✔ Transacción cerrada. Base de datos actualizada.")
    else:
        print("✖ No hay stock disponible para ese código de barras.")
