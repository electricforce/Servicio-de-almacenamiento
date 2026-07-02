import os
import unittest
import sqlite3
from fastapi.testclient import TestClient

# Importamos la app de la API
from api import app, db

class TestAPI(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        # Usamos una base de datos de prueba separada para no dañar los datos locales
        cls.test_db_name = "test_inventario_kiosko.db"
        
        # Eliminar si ya existe de una corrida previa
        if os.path.exists(cls.test_db_name):
            try:
                os.remove(cls.test_db_name)
            except Exception:
                pass
                
        # Apuntar temporalmente el gestor de BD al archivo de pruebas
        db.archivo_db = cls.test_db_name
        db._crear_tablas()
        db.sembrar_datos_prueba()
        
        # Cliente de pruebas de FastAPI
        cls.client = TestClient(app)

    @classmethod
    def tearDownClass(cls):
        # Limpiar base de datos de prueba al terminar
        if os.path.exists(cls.test_db_name):
            try:
                os.remove(cls.test_db_name)
            except Exception:
                pass

    def test_01_listar_medicamentos(self):
        response = self.client.get("/api/medicamentos")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertGreaterEqual(len(data), 2)
        # Amoxicilina sembrada de prueba: 740111222333
        barcodes = [med["codigo_barras"] for med in data]
        self.assertIn("740111222333", barcodes)

    def test_02_obtener_medicamento(self):
        # Buscar por código de barras
        response = self.client.get("/api/medicamentos/740111222333")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["nombre_comercial"], "Amoxicilina 500mg")

        # Buscar por ID
        med_id = data["id_medicamento"]
        response = self.client.get(f"/api/medicamentos/{med_id}")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["codigo_barras"], "740111222333")

        # Buscar inexistente
        response = self.client.get("/api/medicamentos/999999999999")
        self.assertEqual(response.status_code, 404)

    def test_03_crear_medicamento(self):
        new_med = {
            "codigo_barras": "770123456789",
            "nombre_comercial": "Loratadina 10mg",
            "principio_activo": "Loratadina",
            "presentacion": "Caja x10",
            "laboratorio": "MK",
            "stock_critico_minimo": 4
        }
        response = self.client.post("/api/medicamentos", json=new_med)
        self.assertEqual(response.status_code, 201)
        data = response.json()
        self.assertEqual(data["nombre_comercial"], "Loratadina 10mg")
        self.assertIn("id_medicamento", data)

        # Intentar duplicar debe fallar con 400
        response = self.client.post("/api/medicamentos", json=new_med)
        self.assertEqual(response.status_code, 400)

    def test_04_actualizar_medicamento(self):
        # Primero buscamos la Loratadina
        response = self.client.get("/api/medicamentos/770123456789")
        self.assertEqual(response.status_code, 200)
        med = response.json()
        med_id = med["id_medicamento"]

        # Actualizamos
        update_data = {
            "nombre_comercial": "Loratadina Generica 10mg",
            "stock_critico_minimo": 10
        }
        response = self.client.put(f"/api/medicamentos/{med_id}", json=update_data)
        self.assertEqual(response.status_code, 200)

        # Verificamos
        response = self.client.get(f"/api/medicamentos/{med_id}")
        data = response.json()
        self.assertEqual(data["nombre_comercial"], "Loratadina Generica 10mg")
        self.assertEqual(data["stock_critico_minimo"], 10)

    def test_05_listar_y_obtener_racks(self):
        response = self.client.get("/api/racks")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertGreaterEqual(len(data), 2)
        
        # Obtener rack específico B4
        response = self.client.get("/api/racks/B4")
        self.assertEqual(response.status_code, 200)
        rack = response.json()
        self.assertEqual(rack["id_rack"], "B4")
        self.assertEqual(rack["nombre_comercial"], "Amoxicilina 500mg")

    def test_06_crear_y_actualizar_rack(self):
        new_rack = {
            "id_rack": "C2",
            "id_medicamento": 1, # Amoxicilina
            "cantidad_actual": 5,
            "capacidad_maxima": 10,
            "numero_lote": "LOTE-C2",
            "fecha_caducidad": "2029-01-01",
            "coord_x": 50.0,
            "coord_y": 50.0,
            "coord_z": 15.0,
            "estado": "operativo"
        }
        # Crear
        response = self.client.post("/api/racks", json=new_rack)
        self.assertEqual(response.status_code, 201)
        data = response.json()
        self.assertEqual(data["id_rack"], "C2")

        # Actualizar stock
        update_rack = {
            "cantidad_actual": 8,
            "estado": "mantenimiento"
        }
        response = self.client.put("/api/racks/C2", json=update_rack)
        self.assertEqual(response.status_code, 200)

        # Verificar
        response = self.client.get("/api/racks/C2")
        data = response.json()
        self.assertEqual(data["cantidad_actual"], 8)
        self.assertEqual(data["estado"], "mantenimiento")

    def test_07_buscar_y_procesar_despacho(self):
        # Buscar rack con stock para Amoxicilina (740111222333)
        # B4 tiene Amoxicilina y cantidad_actual = 8, estado = operativo
        search_req = {"codigo_barras": "740111222333"}
        response = self.client.post("/api/racks/buscar-despacho", json=search_req)
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["id_rack"], "B4")
        self.assertEqual(data["coord_x"], 120.0)

        # Procesar despacho
        despacho_req = {
            "id_rack": "B4",
            "token_hospital": "RECETA-TEST-123"
        }
        response = self.client.post("/api/racks/procesar-despacho", json=despacho_req)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "ok")

        # Verificar que el stock de B4 disminuyó de 8 a 7
        response = self.client.get("/api/racks/B4")
        self.assertEqual(response.json()["cantidad_actual"], 7)

    def test_08_usuarios_y_autenticacion(self):
        # Listar usuarios iniciales (debe estar el sembrado admin@kiosko.com)
        response = self.client.get("/api/usuarios")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertGreaterEqual(len(data), 1)

        # Crear nuevo reponedor
        new_user = {
            "nombre_completo": "Juan Reponedor",
            "email": "juan@kiosko.com",
            "password": "mi_password_seguro_123",
            "rol": "reponedor",
            "activo": 1
        }
        response = self.client.post("/api/usuarios", json=new_user)
        self.assertEqual(response.status_code, 201)
        data = response.json()
        self.assertEqual(data["email"], "juan@kiosko.com")
        self.assertNotIn("password", data)

        # Intentar login exitoso
        login_req = {
            "email": "juan@kiosko.com",
            "password": "mi_password_seguro_123"
        }
        response = self.client.post("/api/auth/login", json=login_req)
        self.assertEqual(response.status_code, 200)
        usr_data = response.json()
        self.assertEqual(usr_data["nombre_completo"], "Juan Reponedor")

        # Intentar login con password incorrecto
        login_req["password"] = "clave_errada"
        response = self.client.post("/api/auth/login", json=login_req)
        self.assertEqual(response.status_code, 401)

    def test_09_bitacora(self):
        # Listar bitácora, debe tener los despachos realizados en las pruebas
        response = self.client.get("/api/bitacora")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertGreaterEqual(len(data), 1)
        # El evento debe ser de despacho
        tipos_evento = [evt["tipo_evento"] for evt in data]
        self.assertIn("DESPACHO_RECETA", tipos_evento)

if __name__ == "__main__":
    unittest.main()
