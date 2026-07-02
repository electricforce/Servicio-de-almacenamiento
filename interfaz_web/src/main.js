import './style.css';
import { Html5QrcodeScanner } from 'html5-qrcode';

// =====================================================================
// ESTADO Y CONFIGURACIÓN DINÁMICA DE LA API
// =====================================================================
// Resuelve la URL base de la API de forma dinámica para desarrollo local (Vite) y producción (Nginx proxy)
const getApiBaseUrl = () => {
    if (window.location.port === '5173') {
        return `http://${window.location.hostname}:8000`;
    }
    return window.location.origin;
};
const API_BASE_URL = getApiBaseUrl();

const state = {
    medicamentos: [],
    racks: [],
    bitacora: [],
    conexionActiva: false
};

let scannerInstance = null;
let idRackDetalleActivo = null;

// =====================================================================
// INICIALIZACIÓN Y CONTROL DE SESIÓN (LOGIN)
// =====================================================================
document.addEventListener("DOMContentLoaded", () => {
    verificarSesion();
    initFormsAndButtons();
    
    // Verificar conexión cada 5 segundos
    setInterval(checkAPIConnection, 5000);
});

function verificarSesion() {
    const usuarioStr = localStorage.getItem("usuario");
    const loginContainer = document.getElementById("login-container");
    const appContainer = document.getElementById("app-container");

    if (usuarioStr) {
        // Sesión activa
        const usuario = JSON.parse(usuarioStr);
        loginContainer.style.display = "none";
        appContainer.style.display = "flex";
        
        // Cargar datos en la barra lateral
        document.getElementById("user-display-name").textContent = usuario.nombre_completo;
        document.getElementById("user-display-role").textContent = usuario.rol;
        
        // Iniciar carga de datos de la base de datos
        checkAPIConnection().then(() => {
            cargarTodosLosDatos();
        });
    } else {
        // Sin sesión
        loginContainer.style.display = "flex";
        appContainer.style.display = "none";
        detenerScanner();
    }
}

// =====================================================================
// LOGIN / LOGOUT
// =====================================================================
async function ejecutarLogin(e) {
    e.preventDefault();
    const email = document.getElementById("login-email").value.trim();
    const password = document.getElementById("login-password").value;

    try {
        const response = await fetch(`${API_BASE_URL}/api/auth/login`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ email, password })
        });

        if (response.ok) {
            const data = await response.json();
            localStorage.setItem("usuario", JSON.stringify(data));
            showToast(`Bienvenido de nuevo, ${data.nombre_completo}`, "success");
            verificarSesion();
        } else {
            const err = await response.json();
            showToast(err.detail || "Correo o contraseña incorrectos", "error");
        }
    } catch (error) {
        showToast("Error al conectar con el servidor de autenticación", "error");
    }
}

function ejecutarLogout() {
    localStorage.removeItem("usuario");
    showToast("Sesión cerrada correctamente", "success");
    verificarSesion();
}

// =====================================================================
// NAVEGACIÓN Y CONFIGURACIÓN DE EVENTOS
// =====================================================================
function initFormsAndButtons() {
    // Formulario de login
    document.getElementById("login-form").addEventListener("submit", ejecutarLogin);
    
    // Botones logout (tanto desktop como móvil)
    document.getElementById("btn-logout").addEventListener("click", ejecutarLogout);
    document.getElementById("btn-mobile-logout").addEventListener("click", ejecutarLogout);

    // Navegación (Sidebar y Barra inferior móvil)
    const navItems = document.querySelectorAll(".nav-item, .mobile-nav-item");
    navItems.forEach(item => {
        item.addEventListener("click", (e) => {
            e.preventDefault();
            const panelName = item.getAttribute("data-panel");
            navTo(panelName);
        });
    });

    // Enlaces/botones programáticos
    document.getElementById("btn-nav-to-scan").addEventListener("click", () => navTo('scanner'));
    document.getElementById("btn-open-med-modal").addEventListener("click", () => openMedModal());
    document.getElementById("btn-open-rack-modal").addEventListener("click", () => openRackModal());
    
    // Botones para cerrar modales
    document.getElementById("btn-close-med-modal").addEventListener("click", closeMedModal);
    document.getElementById("btn-cancel-med-modal").addEventListener("click", closeMedModal);
    
    document.getElementById("btn-close-rack-modal").addEventListener("click", closeRackModal);
    document.getElementById("btn-cancel-rack-modal").addEventListener("click", closeRackModal);
    
    document.getElementById("btn-close-rack-detail-modal").addEventListener("click", closeRackDetailModal);
    document.getElementById("btn-close-rack-detail-modal-footer").addEventListener("click", closeRackDetailModal);

    // Formularios Submit
    document.getElementById("med-form").addEventListener("submit", guardarMedicamento);
    document.getElementById("rack-form").addEventListener("submit", guardarRack);
    document.getElementById("btn-dispatch-submit").addEventListener("click", ejecutarDespachoManual);
}

function navTo(panelName) {
    if (panelName !== 'scanner') {
        detenerScanner();
    }

    // Actualizar menú (tanto sidebar como bottom nav)
    document.querySelectorAll(".nav-item, .mobile-nav-item").forEach(item => {
        if (item.getAttribute("data-panel") === panelName) {
            item.classList.add("active");
        } else {
            item.classList.remove("active");
        }
    });

    // Actualizar secciones
    document.querySelectorAll(".view-panel").forEach(panel => {
        if (panel.id === `panel-${panelName}`) {
            panel.classList.add("active");
        } else {
            panel.classList.remove("active");
        }
    });

    cargarTodosLosDatos();

    if (panelName === 'scanner') {
        iniciarScanner();
    }
}

// =====================================================================
// CONEXIÓN CON LA API
// =====================================================================
async function checkAPIConnection() {
    const dot = document.getElementById("connDot");
    const text = document.getElementById("connText");
    
    try {
        const response = await fetch(`${API_BASE_URL}/api/medicamentos`);
        if (response.ok) {
            if (!state.conexionActiva) {
                state.conexionActiva = true;
                // Si la sesión ya estaba iniciada, refrescar los datos al reconectar
                if (localStorage.getItem("usuario")) {
                    cargarTodosLosDatos();
                }
            }
            dot.classList.add("online");
            text.textContent = "Conectado a la DB";
        } else {
            throw new Error();
        }
    } catch (err) {
        state.conexionActiva = false;
        dot.classList.remove("online");
        text.textContent = "API Desconectada";
    }
}

// =====================================================================
// CARGA Y RENDERIZACIÓN DE DATOS
// =====================================================================
async function cargarTodosLosDatos() {
    if (!localStorage.getItem("usuario")) return; // Evitar cargar datos si no está autenticado

    await Promise.all([
        obtenerMedicamentos(),
        obtenerRacks(),
        obtenerBitacora()
    ]);

    renderDashboard();
    renderMedicamentos();
    renderRacks();
    renderBitacora();
}

async function obtenerMedicamentos() {
    try {
        const response = await fetch(`${API_BASE_URL}/api/medicamentos`);
        if (response.ok) state.medicamentos = await response.json();
    } catch (e) {
        console.error("Error cargando medicamentos:", e);
    }
}

async function obtenerRacks() {
    try {
        const response = await fetch(`${API_BASE_URL}/api/racks`);
        if (response.ok) state.racks = await response.json();
    } catch (e) {
        console.error("Error cargando racks:", e);
    }
}

async function obtenerBitacora() {
    try {
        const response = await fetch(`${API_BASE_URL}/api/bitacora`);
        if (response.ok) state.bitacora = await response.json();
    } catch (e) {
        console.error("Error cargando bitácora:", e);
    }
}

// --- RENDERS ---
function renderDashboard() {
    document.getElementById("stat-total-meds").textContent = state.medicamentos.length;
    document.getElementById("stat-total-racks").textContent = state.racks.length;
    document.getElementById("stat-total-txs").textContent = state.bitacora.length;

    let stockCritico = 0;
    const alertas = [];
    
    state.racks.forEach(rack => {
        if (rack.id_medicamento) {
            const med = state.medicamentos.find(m => m.id_medicamento === rack.id_medicamento);
            const stockMin = med ? med.stock_critico_minimo : 3;
            
            if (rack.cantidad_actual <= stockMin) {
                stockCritico++;
                alertas.push({
                    rackId: rack.id_rack,
                    medNombre: rack.nombre_comercial || "Desconocido",
                    cantidad: rack.cantidad_actual,
                    minimo: stockMin,
                    lote: rack.numero_lote || "N/A",
                    estado: rack.estado
                });
            }
        }
    });

    document.getElementById("stat-critical-stock").textContent = stockCritico;

    const alertsBody = document.getElementById("dashboard-alerts-body");
    alertsBody.innerHTML = "";
    if (alertas.length === 0) {
        alertsBody.innerHTML = `<tr><td colspan="6" style="text-align: center; color: var(--color-text-muted);">No hay alertas de stock bajo. ¡Buen trabajo!</td></tr>`;
    } else {
        alertas.forEach(a => {
            alertsBody.innerHTML += `
                <tr>
                    <td><strong>${a.rackId}</strong></td>
                    <td>${a.medNombre}</td>
                    <td><span class="badge badge-danger">${a.cantidad} uds</span></td>
                    <td class="hide-mobile">${a.minimo} uds</td>
                    <td class="hide-mobile"><small>${a.lote}</small></td>
                    <td class="hide-mobile"><span class="badge ${a.estado === 'operativo' ? 'badge-success' : 'badge-warning'}">${a.estado}</span></td>
                </tr>
            `;
        });
    }

    const eventsBody = document.getElementById("dashboard-recent-events-body");
    eventsBody.innerHTML = "";
    const ultimosEventos = state.bitacora.slice(0, 5);
    
    if (ultimosEventos.length === 0) {
        eventsBody.innerHTML = `<tr><td colspan="3" style="text-align: center; color: var(--color-text-muted);">No hay transacciones registradas.</td></tr>`;
    } else {
        ultimosEventos.forEach(evt => {
            const fecha = new Date(evt.creado_el).toLocaleString('es-ES', {hour: '2-digit', minute:'2-digit', second:'2-digit'});
            eventsBody.innerHTML += `
                <tr>
                    <td><small class="text-muted">${fecha}</small></td>
                    <td><strong>${evt.tipo_evento}</strong></td>
                    <td><span class="badge badge-success">${evt.id_rack_involucrado || 'N/A'}</span></td>
                </tr>
            `;
        });
    }
}

function renderMedicamentos() {
    const body = document.getElementById("meds-table-body");
    body.innerHTML = "";

    const searchVal = document.getElementById("med-search-input").value.toLowerCase();
    const filtrados = state.medicamentos.filter(med => 
        med.nombre_comercial.toLowerCase().includes(searchVal) ||
        med.principio_activo.toLowerCase().includes(searchVal) ||
        med.codigo_barras.includes(searchVal)
    );

    if (filtrados.length === 0) {
        body.innerHTML = `<tr><td colspan="8" style="text-align: center; color: var(--color-text-muted);">No se encontraron medicamentos.</td></tr>`;
        return;
    }

    filtrados.forEach(med => {
        // Enlazar los botones mediante app globales expuestas en window
        body.innerHTML += `
            <tr>
                <td class="hide-mobile">${med.id_medicamento}</td>
                <td><code style="color:var(--accent-cyan); font-weight:600;">${med.codigo_barras}</code></td>
                <td><strong>${med.nombre_comercial}</strong></td>
                <td>${med.principio_activo}</td>
                <td class="hide-mobile">${med.presentacion || '<span class="text-muted">N/A</span>'}</td>
                <td class="hide-mobile">${med.laboratorio || '<span class="text-muted">N/A</span>'}</td>
                <td><span class="badge badge-warning">${med.stock_critico_minimo}</span></td>
                <td>
                    <div style="display:flex; gap: 8px;">
                        <button class="btn btn-secondary btn-icon" onclick="app.openMedModal(${med.id_medicamento})" title="Editar"><i class="fa-solid fa-edit"></i></button>
                        <button class="btn btn-danger btn-icon" onclick="app.eliminarMedicamento(${med.id_medicamento})" title="Eliminar"><i class="fa-solid fa-trash"></i></button>
                    </div>
                </td>
            </tr>
        `;
    });
}

document.getElementById("med-search-input").addEventListener("input", renderMedicamentos);

function renderRacks() {
    const grid = document.getElementById("racks-grid-view");
    grid.innerHTML = "";

    if (state.racks.length === 0) {
        grid.innerHTML = `<div style="grid-column: 1/-1; text-align: center; color: var(--color-text-muted); padding: 2rem;">No hay racks configurados.</div>`;
        return;
    }

    const racksOrdenados = [...state.racks].sort((a, b) => a.id_rack.localeCompare(b.id_rack));

    racksOrdenados.forEach(rack => {
        let isLowStock = false;
        let pct = 0;
        if (rack.id_medicamento) {
            const med = state.medicamentos.find(m => m.id_medicamento === rack.id_medicamento);
            const stockMin = med ? med.stock_critico_minimo : 3;
            isLowStock = rack.cantidad_actual <= stockMin;
            pct = Math.min(100, Math.round((rack.cantidad_actual / rack.capacidad_maxima) * 100));
        }

        const clss = [
            'rack-box',
            rack.estado === 'mantenimiento' ? 'mantenimiento' : '',
            isLowStock ? 'low-stock' : ''
        ].join(' ').trim();

        grid.innerHTML += `
            <div class="${clss}" onclick="app.openRackDetailModal('${rack.id_rack}')">
                <div class="rack-header">
                    <span class="rack-id">${rack.id_rack}</span>
                    <span class="rack-status-dot"></span>
                </div>
                <div class="rack-med-name">${rack.nombre_comercial || '<em class="text-muted">Vacío</em>'}</div>
                <div>
                    <div class="rack-progress-bar">
                        <div class="rack-progress-fill" style="width: ${pct}%"></div>
                    </div>
                    <div class="rack-qty">${rack.cantidad_actual}/${rack.capacidad_maxima} uds</div>
                </div>
            </div>
        `;
    });
}

function renderBitacora() {
    const body = document.getElementById("bitacora-table-body");
    body.innerHTML = "";

    if (state.bitacora.length === 0) {
        body.innerHTML = `<tr><td colspan="8" style="text-align: center; color: var(--color-text-muted);">No hay transacciones registradas en la bitácora.</td></tr>`;
        return;
    }

    state.bitacora.forEach(evt => {
        const fecha = new Date(evt.creado_el).toLocaleString('es-ES');
        const colorDiff = evt.diferencia_unidades < 0 ? 'color: var(--status-danger)' : 'color: var(--status-success)';
        
        body.innerHTML += `
            <tr>
                <td class="hide-mobile">${evt.id_bitacora}</td>
                <td><small>${fecha}</small></td>
                <td><span class="badge ${evt.tipo_evento.includes('DESPACHO') ? 'badge-danger' : 'badge-success'}">${evt.tipo_evento}</span></td>
                <td><strong>${evt.id_rack_involucrado || 'N/A'}</strong></td>
                <td><strong style="${colorDiff}">${evt.diferencia_unidades > 0 ? '+' : ''}${evt.diferencia_unidades}</strong></td>
                <td class="hide-mobile"><code>${evt.id_token_externo || 'N/A'}</code></td>
                <td class="hide-mobile"><span class="badge ${evt.confirmado_por_sensor ? 'badge-success' : 'badge-warning'}">${evt.confirmado_por_sensor ? 'SÍ' : 'NO'}</span></td>
                <td class="hide-mobile">${evt.nombre_usuario || '<span class="text-muted">Sistema</span>'}</td>
            </tr>
        `;
    });
}

// =====================================================================
// FORMULARIOS CRUD: MEDICAMENTOS
// =====================================================================
function openMedModal(id = null) {
    const modal = document.getElementById("modal-med");
    const title = document.getElementById("med-modal-title");
    const form = document.getElementById("med-form");
    
    form.reset();
    document.getElementById("med-id-field").value = "";
    document.getElementById("med-barcode").disabled = false;

    if (id) {
        title.textContent = "Editar Medicamento";
        const med = state.medicamentos.find(m => m.id_medicamento === id);
        if (med) {
            document.getElementById("med-id-field").value = med.id_medicamento;
            document.getElementById("med-barcode").value = med.codigo_barras;
            document.getElementById("med-barcode").disabled = true;
            document.getElementById("med-name").value = med.nombre_comercial;
            document.getElementById("med-active").value = med.principio_activo;
            document.getElementById("med-pres").value = med.presentacion || "";
            document.getElementById("med-lab").value = med.laboratorio || "";
            document.getElementById("med-stock-min").value = med.stock_critico_minimo;
        }
    } else {
        title.textContent = "Nuevo Medicamento";
    }

    modal.classList.add("active");
}

function closeMedModal() {
    document.getElementById("modal-med").classList.remove("active");
}

async function guardarMedicamento(e) {
    e.preventDefault();
    
    const id = document.getElementById("med-id-field").value;
    const barcode = document.getElementById("med-barcode").value.trim();
    const name = document.getElementById("med-name").value.trim();
    const active = document.getElementById("med-active").value.trim();
    const pres = document.getElementById("med-pres").value.trim() || null;
    const lab = document.getElementById("med-lab").value.trim() || null;
    const stockMin = parseInt(document.getElementById("med-stock-min").value);

    const payload = {
        codigo_barras: barcode,
        nombre_comercial: name,
        principio_activo: active,
        presentacion: pres,
        laboratorio: lab,
        stock_critico_minimo: stockMin
    };

    try {
        let response;
        if (id) {
            response = await fetch(`${API_BASE_URL}/api/medicamentos/${id}`, {
                method: "PUT",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify(payload)
            });
        } else {
            response = await fetch(`${API_BASE_URL}/api/medicamentos`, {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify(payload)
            });
        }

        if (response.ok) {
            showToast("Medicamento guardado correctamente", "success");
            closeMedModal();
            cargarTodosLosDatos();
        } else {
            const error = await response.json();
            showToast(`Error: ${error.detail || "No se pudo guardar"}`, "error");
        }
    } catch (err) {
        showToast("Error de conexión al guardar", "error");
    }
}

async function eliminarMedicamento(id) {
    if (!confirm("¿Está seguro de eliminar este medicamento?")) return;

    try {
        const response = await fetch(`${API_BASE_URL}/api/medicamentos/${id}`, {
            method: "DELETE"
        });

        if (response.ok) {
            showToast("Medicamento eliminado con éxito", "success");
            cargarTodosLosDatos();
        } else {
            const err = await response.json();
            showToast(`Error: ${err.detail || "Conflicto con racks activos"}`, "error");
        }
    } catch (e) {
        showToast("Error de conexión al eliminar", "error");
    }
}

// =====================================================================
// FORMULARIOS CRUD: RACKS
// =====================================================================
function poblarMedicamentosDropdown(selectId, selectedId = "") {
    const select = document.getElementById(selectId);
    select.innerHTML = `<option value="">-- Ninguno (Vacío) --</option>`;
    
    const medOrdenados = [...state.medicamentos].sort((a,b) => a.nombre_comercial.localeCompare(b.nombre_comercial));
    
    medOrdenados.forEach(med => {
        const sel = String(med.id_medicamento) === String(selectedId) ? "selected" : "";
        select.innerHTML += `<option value="${med.id_medicamento}" ${sel}>${med.nombre_comercial} (${med.codigo_barras})</option>`;
    });
}

function openRackModal(id = null) {
    const modal = document.getElementById("modal-rack");
    const title = document.getElementById("rack-modal-title");
    const form = document.getElementById("rack-form");
    
    form.reset();
    document.getElementById("rack-id").disabled = false;
    poblarMedicamentosDropdown("rack-med-id");

    if (id) {
        title.textContent = "Editar Rack";
        const rack = state.racks.find(r => r.id_rack === id);
        if (rack) {
            document.getElementById("rack-id").value = rack.id_rack;
            document.getElementById("rack-id").disabled = true;
            poblarMedicamentosDropdown("rack-med-id", rack.id_medicamento);
            document.getElementById("rack-qty").value = rack.cantidad_actual;
            document.getElementById("rack-max").value = rack.capacidad_maxima;
            document.getElementById("rack-lote").value = rack.numero_lote || "";
            document.getElementById("rack-expiration").value = rack.fecha_caducidad || "";
            document.getElementById("rack-x").value = rack.coord_x;
            document.getElementById("rack-y").value = rack.coord_y;
            document.getElementById("rack-z").value = rack.coord_z;
            document.getElementById("rack-state").value = rack.estado;
        }
    } else {
        title.textContent = "Configurar Nuevo Rack";
    }

    modal.classList.add("active");
}

function closeRackModal() {
    document.getElementById("modal-rack").classList.remove("active");
}

async function guardarRack(e) {
    e.preventDefault();
    
    const id = document.getElementById("rack-id").value.trim();
    const medId = document.getElementById("rack-med-id").value ? parseInt(document.getElementById("rack-med-id").value) : null;
    const qty = parseInt(document.getElementById("rack-qty").value);
    const max = parseInt(document.getElementById("rack-max").value);
    const lote = document.getElementById("rack-lote").value.trim() || null;
    const exp = document.getElementById("rack-expiration").value || null;
    const x = parseFloat(document.getElementById("rack-x").value);
    const y = parseFloat(document.getElementById("rack-y").value);
    const z = parseFloat(document.getElementById("rack-z").value);
    const stateVal = document.getElementById("rack-state").value;

    if (qty > max) {
        showToast("La cantidad actual excede la capacidad máxima", "error");
        return;
    }

    const payload = {
        id_rack: id,
        id_medicamento: medId,
        cantidad_actual: qty,
        capacidad_maxima: max,
        numero_lote: lote,
        fecha_caducidad: exp,
        coord_x: x,
        coord_y: y,
        coord_z: z,
        estado: stateVal
    };

    try {
        const rackExistente = state.racks.find(r => r.id_rack === id);
        let response;
        
        if (rackExistente) {
            response = await fetch(`${API_BASE_URL}/api/racks/${id}`, {
                method: "PUT",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify(payload)
            });
        } else {
            response = await fetch(`${API_BASE_URL}/api/racks`, {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify(payload)
            });
        }

        if (response.ok) {
            showToast("Configuración del rack guardada con éxito", "success");
            closeRackModal();
            cargarTodosLosDatos();
        } else {
            const err = await response.json();
            showToast(`Error: ${err.detail || "No se pudo guardar"}`, "error");
        }
    } catch (err) {
        showToast("Error de conexión al configurar rack", "error");
    }
}

// =====================================================================
// MODAL DETALLES DEL RACK Y DESPACHO MANUAL
// =====================================================================
function openRackDetailModal(id_rack) {
    const rack = state.racks.find(r => r.id_rack === id_rack);
    if (!rack) return;
    
    idRackDetalleActivo = id_rack;

    document.getElementById("detail-rack-title-id").textContent = rack.id_rack;
    document.getElementById("detail-rack-med").textContent = rack.nombre_comercial || "Vacío (Sin medicamento)";
    document.getElementById("detail-rack-qty").innerHTML = `<strong>${rack.cantidad_actual}</strong> / ${rack.capacidad_maxima} unidades`;
    document.getElementById("detail-rack-lote").textContent = rack.numero_lote || "N/A";
    document.getElementById("detail-rack-exp").textContent = rack.fecha_caducidad || "N/A";
    document.getElementById("detail-rack-x").textContent = rack.coord_x.toFixed(1);
    document.getElementById("detail-rack-y").textContent = rack.coord_y.toFixed(1);
    document.getElementById("detail-rack-z").textContent = rack.coord_z.toFixed(1);
    
    const stateSpan = document.getElementById("detail-rack-state");
    stateSpan.textContent = rack.estado.toUpperCase();
    stateSpan.className = `badge ${rack.estado === 'operativo' ? 'badge-success' : 'badge-warning'}`;

    const dispatchContainer = document.getElementById("detail-rack-dispatch-container");
    document.getElementById("dispatch-token").value = "";

    if (rack.id_medicamento && rack.cantidad_actual > 0 && rack.estado === 'operativo') {
        dispatchContainer.style.display = "block";
    } else {
        dispatchContainer.style.display = "none";
    }

    document.getElementById("btn-detail-edit-rack").onclick = () => {
        closeRackDetailModal();
        openRackModal(rack.id_rack);
    };

    document.getElementById("modal-rack-detail").classList.add("active");
}

function closeRackDetailModal() {
    document.getElementById("modal-rack-detail").classList.remove("active");
    idRackDetalleActivo = null;
}

async function ejecutarDespachoManual() {
    const tokenInput = document.getElementById("dispatch-token");
    const token = tokenInput.value.trim();

    if (!token) {
        showToast("Debes ingresar el token de receta del hospital", "error");
        return;
    }

    try {
        const response = await fetch(`${API_BASE_URL}/api/racks/procesar-despacho`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                id_rack: idRackDetalleActivo,
                token_hospital: token
            })
        });

        if (response.ok) {
            showToast("Despacho enviado exitosamente. Iniciando movimiento físico.", "success");
            closeRackDetailModal();
            cargarTodosLosDatos();
        } else {
            const err = await response.json();
            showToast(`Error: ${err.detail || "Error al procesar despacho"}`, "error");
        }
    } catch (e) {
        showToast("Error de conexión al enviar el despacho", "error");
    }
}

// =====================================================================
// INTEGRACIÓN SCANNER DE CÁMARA (HTML5-QRCODE IMPORTADO)
// =====================================================================
function iniciarScanner() {
    detenerScanner();
    
    document.getElementById("scanner-output-code").textContent = "Ninguno";
    document.getElementById("scanner-result-details").style.display = "none";
    document.getElementById("scanner-result-not-found").style.display = "none";
    document.getElementById("scanner-searching-loader").style.display = "none";

    scannerInstance = new Html5QrcodeScanner(
        "reader",
        {
            fps: 10,
            qrbox: { width: 280, height: 160 },
            rememberLastUsedCamera: true
        },
        false
    );

    scannerInstance.render(onScanSuccess, onScanFailure);
}

function detenerScanner() {
    if (scannerInstance) {
        scannerInstance.clear().then(() => {
            scannerInstance = null;
        }).catch(err => {
            console.error("Error al limpiar la cámara:", err);
        });
    }
}

function onScanFailure(error) {
    // Silencioso
}

async function onScanSuccess(decodedText, decodedResult) {
    detenerScanner();
    
    document.getElementById("scanner-output-code").textContent = decodedText;
    document.getElementById("scanner-searching-loader").style.display = "block";
    document.getElementById("scanner-result-details").style.display = "none";
    document.getElementById("scanner-result-not-found").style.display = "none";

    try {
        const response = await fetch(`${API_BASE_URL}/api/medicamentos/${decodedText}`);
        document.getElementById("scanner-searching-loader").style.display = "none";

        if (response.ok) {
            const med = await response.json();
            
            document.getElementById("scanned-med-name").textContent = med.nombre_comercial;
            document.getElementById("scanned-med-principle").textContent = med.principio_activo;
            document.getElementById("scanned-med-barcode").textContent = med.codigo_barras;
            document.getElementById("scanned-med-pres").textContent = med.presentacion || "N/A";
            document.getElementById("scanned-med-lab").textContent = med.laboratorio || "N/A";
            document.getElementById("scanned-med-stock-min").textContent = `${med.stock_critico_minimo} uds`;

            document.getElementById("scanner-result-details").style.display = "block";

            document.getElementById("btn-scanned-update-stock").onclick = () => {
                navTo('racks');
                highlightRacksWithMed(med.id_medicamento);
            };

            document.getElementById("btn-scanned-edit-med").onclick = () => {
                openMedModal(med.id_medicamento);
            };

        } else if (response.status === 404) {
            document.getElementById("scanner-result-not-found").style.display = "block";
            
            document.getElementById("btn-scanned-create-med").onclick = () => {
                openMedModal();
                document.getElementById("med-barcode").value = decodedText;
            };
        } else {
            showToast("Error al buscar medicamento", "error");
            iniciarScanner();
        }
    } catch (e) {
        document.getElementById("scanner-searching-loader").style.display = "none";
        showToast("Error de conexión al buscar el código", "error");
        iniciarScanner();
    }
}

function highlightRacksWithMed(id_medicamento) {
    setTimeout(() => {
        const boxes = document.querySelectorAll(".rack-box");
        boxes.forEach((box, index) => {
            const rack = state.racks.find(r => r.id_rack === box.querySelector(".rack-id").textContent);
            if (rack && rack.id_medicamento === id_medicamento) {
                box.classList.add("active-selected");
                if (index === 0) {
                    box.scrollIntoView({ behavior: 'smooth', block: 'center' });
                }
            } else {
                box.classList.remove("active-selected");
            }
        });
    }, 100);
}

// =====================================================================
// UTILERÍAS COMPARTIDAS Y TOASTS
// =====================================================================
function showToast(message, type = "success") {
    const toast = document.getElementById("toast");
    const icon = document.getElementById("toast-icon");
    const msgSpan = document.getElementById("toast-message");
    
    msgSpan.textContent = message;
    toast.className = `notification-toast active ${type}`;

    if (type === "success") {
        icon.className = "fa-solid fa-circle-check";
    } else {
        icon.className = "fa-solid fa-circle-xmark";
    }

    setTimeout(() => {
        toast.classList.remove("active");
    }, 3000);
}

// Exponer funciones globales de la app en window para las llamadas dinámicas desde html
window.app = {
    navTo,
    openMedModal,
    closeMedModal,
    eliminarMedicamento,
    openRackModal,
    closeRackModal,
    openRackDetailModal,
    closeRackDetailModal
};
