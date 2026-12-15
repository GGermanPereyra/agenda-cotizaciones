import streamlit as st
import pandas as pd
import gspread
from google.oauth2.service_account import Credentials
from datetime import datetime, timedelta
import urllib.parse

# --- 1. CONFIGURACIÓN DE PÁGINA ---
st.set_page_config(
    page_title="Agenda de Cotizaciones",
    page_icon="📋",
    layout="wide",
    initial_sidebar_state="collapsed"
)

# --- 2. BLOQUEO DE SEGURIDAD POR PIN ---
if "autenticado" not in st.session_state:
    st.session_state.autenticado = False

if not st.session_state.autenticado:
    st.markdown("### 🔒 Acceso Restringido")
    pin_ingresado = st.text_input("Ingresá tu PIN de acceso", type="password", max_chars=8)
    if pin_ingresado:
        pin_correcto = str(st.secrets.get("PIN_ACCESO", "1234"))
        if pin_ingresado == pin_correcto:
            st.session_state.autenticado = True
            st.rerun()
        else:
            st.error("PIN incorrecto.")
    st.stop()

# --- 3. ESTILOS VISUALES (TARJETAS COMPACTAS) ---
st.markdown("""
<style>
    .card {
        background-color: #1E2129;
        border-radius: 10px;
        padding: 14px;
        margin-bottom: 12px;
        border-left: 5px solid #4A90E2;
        box-shadow: 0 2px 5px rgba(0,0,0,0.2);
    }
    .card-vencida { border-left-color: #FF4B4B !important; }
    .card-hoy { border-left-color: #FFA500 !important; }
    .card-cerrada { border-left-color: #00C851 !important; opacity: 0.85; }
    .card-header {
        font-size: 1.05rem;
        font-weight: 700;
        color: #FFFFFF;
        margin-bottom: 4px;
    }
    .card-sub {
        font-size: 0.85rem;
        color: #A0AAB5;
        margin-bottom: 8px;
    }
    .card-body {
        font-size: 0.92rem;
        color: #E0E6ED;
        margin-bottom: 10px;
    }
    .badge {
        display: inline-block;
        padding: 2px 8px;
        border-radius: 12px;
        font-size: 0.75rem;
        font-weight: 600;
        background-color: #2C313C;
        color: #FFD166;
        margin-right: 6px;
    }
</style>
""", unsafe_allow_html=True)

# --- 4. CONEXIÓN A GOOGLE SHEETS ---
NOMBRE_PLANILLA = "Agenda_Cotizaciones"
NOMBRE_HOJA = "Cotizaciones"
COLUMNAS_ESPERADAS = [
    "ID", "Fecha_Ingreso", "Cliente", "Telefono", "Ruta_Carga",
    "Estado", "Recordatorio", "Monto", "Notas"
]

@st.cache_resource
def conectar_hoja():
    scopes = [
        "https://www.googleapis.com/auth/spreadsheets",
        "https://www.googleapis.com/auth/drive"
    ]
    creds_dict = dict(st.secrets["gcp_service_account"])
    creds = Credentials.from_service_account_info(creds_dict, scopes=scopes)
    gc = gspread.authorize(creds)
    sh = gc.open(NOMBRE_PLANILLA)
    try:
        ws = sh.worksheet(NOMBRE_HOJA)
    except gspread.WorksheetNotFound:
        ws = sh.add_worksheet(title=NOMBRE_HOJA, rows=1000, cols=10)
        ws.append_row(COLUMNAS_ESPERADAS)
    
    # Verificar encabezados si la hoja estaba vacía
    primera_fila = ws.row_values(1)
    if not primera_fila:
        ws.append_row(COLUMNAS_ESPERADAS)
    return ws

def cargar_datos():
    ws = conectar_hoja()
    registros = ws.get_all_records()
    if not registros:
        return pd.DataFrame(columns=COLUMNAS_ESPERADAS)
    df = pd.DataFrame(registros)
    for col in COLUMNAS_ESPERADAS:
        if col not in df.columns:
            df[col] = ""
    return df

def agregar_cotizacion(cliente, telefono, ruta_carga, estado, recordatorio, monto, notas):
    ws = conectar_hoja()
    ahora = datetime.now()
    nuevo_id = ahora.strftime("%Y%m%d%H%M%S")
    fecha_str = ahora.strftime("%Y-%m-%d %H:%M")
    fila = [
        nuevo_id,
        fecha_str,
        cliente.strip(),
        str(telefono).strip(),
        ruta_carga.strip(),
        estado,
        recordatorio,
        str(monto).strip(),
        notas.strip()
    ]
    ws.append_row(fila)

def actualizar_celda(row_id, columna, nuevo_valor):
    ws = conectar_hoja()
    celda = ws.find(str(row_id), in_column=1)
    if celda:
        col_idx = COLUMNAS_ESPERADAS.index(columna) + 1
        ws.update_cell(celda.row, col_idx, nuevo_valor)

def link_whatsapp(telefono, cliente, ruta):
    tel_limpio = "".join(filter(str.isdigit, str(telefono)))
    if not tel_limpio:
        return None
    if not tel_limpio.startswith("54"):
        tel_limpio = "549" + tel_limpio
    texto = f"Hola {cliente}, te escribo por la cotización de {ruta}."
    return f"https://wa.me/{tel_limpio}?text={urllib.parse.quote(texto)}"

# --- 5. INTERFAZ PRINCIPAL ---
col_tit, col_btn = st.columns([5, 1])
with col_tit:
    st.title("📋 Tablero de Seguimiento & Cotizaciones")
with col_btn:
    st.write("")
    if st.button("🔄 Actualizar", use_container_width=True):
        st.rerun()

# Formulario desplegable de carga rápida
with st.expander("➕ Cargar nueva cotización rápido", expanded=False):
    with st.form("form_nueva_cotizacion", clear_on_submit=True):
        c1, c2, c3 = st.columns([2, 1.5, 2.5])
        cliente_in = c1.text_input("Cliente / Empresa *")
        tel_in = c2.text_input("WhatsApp (ej: 3512345678)")
        ruta_in = c3.text_input("Origen - Destino / Carga *")

        c4, c5, c6, c7 = st.columns([1.5, 1.5, 1.5, 2.5])
        estado_in = c4.selectbox("Estado", ["Por Cotizar", "Cotizado", "Seguimiento", "Cerrado / Ganado", "Perdido"])
        rec_fecha = c5.date_input("Fecha recordatorio", value=datetime.now().date())
        rec_hora = c6.time_input("Hora recordatorio", value=(datetime.now() + timedelta(hours=2)).time())
        monto_in = c7.text_input("Tarifa / Monto ($)", placeholder="Ej: $ 450.000 + IVA")

        notas_in = st.text_input("Notas / Detalles (bultos, m3, peso, condiciones)")
        enviado = st.form_submit_button("💾 Guardar en Agenda", type="primary", use_container_width=True)

        if enviado:
            if not cliente_in or not ruta_in:
                st.warning("Completá al menos Cliente y Ruta/Carga.")
            else:
                rec_str = f"{rec_fecha.strftime('%Y-%m-%d')} {rec_hora.strftime('%H:%M')}"
                agregar_cotizacion(cliente_in, tel_in, ruta_in, estado_in, rec_str, monto_in, notas_in)
                st.success(f"Cotización de {cliente_in} guardada.")
                st.rerun()

# Cargar datos y filtros
df = cargar_datos()

if df.empty:
    st.info("No hay cotizaciones cargadas todavía. Usá el botón de arriba o reenviá un mensaje a tu bot de Telegram.")
    st.stop()

# Barra de búsqueda y filtro
f1, f2, f3 = st.columns([3, 2, 1.5])
busqueda = f1.text_input("🔍 Buscar cliente, ruta o nota", placeholder="Filtrar tarjetas...")
filtro_estado = f2.multiselect(
    "Filtrar por estado",
    ["Por Cotizar", "Cotizado", "Seguimiento", "Cerrado / Ganado", "Perdido"],
    default=["Por Cotizar", "Cotizado", "Seguimiento"]
)
solo_urgentes = f3.checkbox("🔥 Solo vencidas / hoy", value=False)

# Aplicar filtros
df_filtrado = df.copy()
if filtro_estado:
    df_filtrado = df_filtrado[df_filtrado["Estado"].isin(filtro_estado)]

if busqueda:
    q = busqueda.lower()
    mask = (
        df_filtrado["Cliente"].astype(str).str.lower().str.contains(q) |
        df_filtrado["Ruta_Carga"].astype(str).str.lower().str.contains(q) |
        df_filtrado["Notas"].astype(str).str.lower().str.contains(q) |
        df_filtrado["Telefono"].astype(str).str.lower().str.contains(q)
    )
    df_filtrado = df_filtrado[mask]

ahora = datetime.now()
hoy_str = ahora.strftime("%Y-%m-%d")

# Evaluar urgencia de recordatorio
def clasificar_tiempo(rec_str):
    if not rec_str:
        return "sin_fecha"
    try:
        dt = datetime.strptime(str(rec_str).strip(), "%Y-%m-%d %H:%M")
        if dt < ahora:
            return "vencida"
        elif dt.strftime("%Y-%m-%d") == hoy_str:
            return "hoy"
        return "futura"
    except ValueError:
        return "sin_fecha"

df_filtrado["Urgencia"] = df_filtrado["Recordatorio"].apply(clasificar_tiempo)

if solo_urgentes:
    df_filtrado = df_filtrado[df_filtrado["Urgencia"].isin(["vencida", "hoy"])]

# Métricas superiores
m1, m2, m3, m4 = st.columns(4)
m1.metric("Por Cotizar", len(df[df["Estado"] == "Por Cotizar"]))
m2.metric("Cotizados / Seguimiento", len(df[df["Estado"].isin(["Cotizado", "Seguimiento"])]))
m3.metric("Alertas Hoy / Vencidas", len(df_filtrado[df_filtrado["Urgencia"].isin(["vencida", "hoy"])]))
m4.metric("Cerrados / Ganados", len(df[df["Estado"] == "Cerrado / Ganado"]))

st.divider()

# --- 6. GRILLA VISUAL DE TARJETAS ---
if df_filtrado.empty:
    st.warning("No hay tarjetas que coincidan con los filtros seleccionados.")
else:
    cols = st.columns(3)
    for idx, (_, row) in enumerate(df_filtrado.iterrows()):
        col_actual = cols[idx % 3]
        with col_actual:
            clase_extra = ""
            etiqueta_alerta = f"⏰ {row['Recordatorio']}" if row['Recordatorio'] else "Sin alarma"
            if row["Estado"] == "Cerrado / Ganado":
                clase_extra = "card-cerrada"
                etiqueta_alerta = "✅ Cerrada"
            elif row["Urgencia"] == "vencida":
                clase_extra = "card-vencida"
                etiqueta_alerta = f"🚨 VENCIDA ({row['Recordatorio']})"
            elif row["Urgencia"] == "hoy":
                clase_extra = "card-hoy"
                etiqueta_alerta = f"⚡ HOY ({row['Recordatorio']})"

            monto_txt = f" | 💰 {row['Monto']}" if str(row['Monto']).strip() else ""
            notas_txt = f"<br><i>📝 {row['Notas']}</i>" if str(row['Notas']).strip() else ""

            st.markdown(f"""
            <div class="card {clase_extra}">
                <div class="card-header">{row['Cliente']}</div>
                <div class="card-sub">
                    <span class="badge">{row['Estado']}</span> {etiqueta_alerta}{monto_txt}
                </div>
                <div class="card-body">
                    🚚 <b>{row['Ruta_Carga']}</b>{notas_txt}
                </div>
            </div>
            """, unsafe_allow_html=True)

            # Acciones rápidas debajo de cada tarjeta
            a1, a2 = st.columns([1.4, 1])
            nuevo_estado = a1.selectbox(
                "Estado",
                ["Por Cotizar", "Cotizado", "Seguimiento", "Cerrado / Ganado", "Perdido"],
                index=["Por Cotizar", "Cotizado", "Seguimiento", "Cerrado / Ganado", "Perdido"].index(row["Estado"])
                if row["Estado"] in ["Por Cotizar", "Cotizado", "Seguimiento", "Cerrado / Ganado", "Perdido"] else 0,
                key=f"est_{row['ID']}_{idx}",
                label_visibility="collapsed"
            )
            if nuevo_estado != row["Estado"]:
                actualizar_celda(row["ID"], "Estado", nuevo_estado)
                st.rerun()

            url_wa = link_whatsapp(row["Telefono"], row["Cliente"], row["Ruta_Carga"])
            if url_wa:
                a2.link_button("📲 WhatsApp", url_wa, use_container_width=True)
            else:
                a2.caption("Sin teléfono")
