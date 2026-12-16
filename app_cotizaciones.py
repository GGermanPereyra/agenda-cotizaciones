import os
import streamlit as st
import pandas as pd
import gspread
from google.oauth2.service_account import Credentials
from datetime import datetime, timedelta, timezone
import urllib.parse

# --- 1. CONFIGURACIÓN DE PÁGINA Y ZONA HORARIA ---
TZ_ARG = timezone(timedelta(hours=-3))

def ahora_arg():
    return datetime.now(TZ_ARG).replace(tzinfo=None)

st.set_page_config(
    page_title="Logincor | Tablero de Cotizaciones",
    page_icon="🚚",
    layout="wide",
    initial_sidebar_state="collapsed"
)

# --- 2. ESTILOS CORPORATIVOS LOGINCOR ---
st.markdown("""
<style>
    /* Fondo general limpio corporativo */
    .stApp {
        background-color: #F4F7FA;
        color: #102A43;
    }

    /* Encabezado institucional Logincor */
    .logincor-banner {
        background: linear-gradient(135deg, #0A2540 0%, #103A63 75%, #0052CC 100%);
        border-bottom: 4px solid #D92D20;
        border-radius: 12px;
        padding: 18px 26px;
        margin-bottom: 20px;
        display: flex;
        align-items: center;
        justify-content: space-between;
        box-shadow: 0 4px 12px rgba(10, 37, 64, 0.15);
    }
    .logincor-brand {
        display: flex;
        align-items: center;
        gap: 16px;
    }
    .logincor-title {
        color: #FFFFFF;
        font-size: 1.55rem;
        font-weight: 800;
        letter-spacing: 0.5px;
        margin: 0;
        line-height: 1.2;
    }
    .logincor-subtitle {
        color: #BCCCDC;
        font-size: 0.88rem;
        margin: 3px 0 0 0;
        font-weight: 500;
    }
    .logincor-tag {
        background-color: #D92D20;
        color: #FFFFFF;
        padding: 5px 12px;
        border-radius: 20px;
        font-size: 0.78rem;
        font-weight: 700;
        letter-spacing: 0.6px;
        text-transform: uppercase;
    }

    /* Tarjetas de métricas superiores */
    div[data-testid="stMetric"] {
        background-color: #FFFFFF;
        border: 1px solid #D9E2EC;
        border-top: 4px solid #0052CC;
        border-radius: 10px;
        padding: 12px 16px;
        box-shadow: 0 2px 6px rgba(16, 42, 67, 0.06);
    }
    div[data-testid="stMetric"] label {
        color: #486581 !important;
        font-weight: 700 !important;
        font-size: 0.85rem !important;
    }
    div[data-testid="stMetric"] div[data-testid="stMetricValue"] {
        color: #0A2540 !important;
        font-weight: 800 !important;
    }

    /* Tarjetas de cotizaciones */
    .card {
        background-color: #FFFFFF;
        border-radius: 10px;
        padding: 16px;
        margin-bottom: 10px;
        border: 1px solid #D9E2EC;
        border-left: 6px solid #0052CC;
        box-shadow: 0 3px 8px rgba(16, 42, 67, 0.07);
    }
    .card-vencida {
        border-left-color: #D92D20 !important;
        background-color: #FFFBFB;
    }
    .card-hoy {
        border-left-color: #F59E0B !important;
    }
    .card-cerrada {
        border-left-color: #059669 !important;
        opacity: 0.88;
    }
    .card-header {
        font-size: 1.08rem;
        font-weight: 800;
        color: #0A2540;
        margin-bottom: 5px;
    }
    .card-sub {
        font-size: 0.83rem;
        color: #486581;
        margin-bottom: 10px;
        font-weight: 500;
    }
    .card-body {
        font-size: 0.92rem;
        color: #102A43;
        line-height: 1.45;
    }
    .badge {
        display: inline-block;
        padding: 3px 9px;
        border-radius: 12px;
        font-size: 0.74rem;
        font-weight: 700;
        background-color: #E6F0FF;
        color: #0052CC;
        margin-right: 6px;
        border: 1px solid #B3D4FF;
    }
    .badge-vencida {
        background-color: #FEE2E2;
        color: #B91C1C;
        border-color: #FCA5A5;
    }
    .badge-cerrada {
        background-color: #D1FAE5;
        color: #047857;
        border-color: #6EE7B7;
    }

    /* Botones primarios corporativos */
    button[kind="primary"] {
        background-color: #0052CC !important;
        border-color: #0052CC !important;
        color: #FFFFFF !important;
        font-weight: 700 !important;
    }
    button[kind="primary"]:hover {
        background-color: #0A2540 !important;
        border-color: #0A2540 !important;
    }

    /* Caja de login PIN */
    .login-box {
        background: #FFFFFF;
        border-top: 5px solid #0A2540;
        border-radius: 12px;
        padding: 24px;
        box-shadow: 0 4px 14px rgba(10, 37, 64, 0.12);
        max-width: 420px;
        margin: 40px auto 15px auto;
        text-align: center;
    }
</style>
""", unsafe_allow_html=True)

# --- 3. BLOQUEO DE SEGURIDAD POR PIN ---
if "autenticado" not in st.session_state:
    st.session_state.autenticado = False

if not st.session_state.autenticado:
    st.markdown("""
    <div class="login-box">
        <div style="font-size: 1.5rem; font-weight: 800; color: #0A2540; letter-spacing: 1px;">
            LOGINCOR <span style="color: #D92D20;">●</span>
        </div>
        <div style="font-size: 0.85rem; color: #486581; margin-top: 4px;">
            Gestión Comercial & Cotizaciones de Transporte
        </div>
    </div>
    """, unsafe_allow_html=True)
    _, col_pin, _ = st.columns([1.2, 1, 1.2])
    with col_pin:
        pin_ingresado = st.text_input("🔒 Ingresá tu PIN de acceso", type="password", max_chars=8)
        if pin_ingresado:
            pin_correcto = str(st.secrets.get("PIN_ACCESO", "1234"))
            if pin_ingresado == pin_correcto:
                st.session_state.autenticado = True
                st.rerun()
            else:
                st.error("PIN incorrecto.")
    st.stop()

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
    ahora = ahora_arg()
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
    texto = f"Hola {cliente}, te escribo desde Logincor por la cotización de {ruta}."
    return f"https://wa.me/{tel_limpio}?text={urllib.parse.quote(texto)}"

# --- 5. ENCABEZADO CORPORATIVO LOGINCOR ---
col_head, col_act = st.columns([5.2, 1])
with col_head:
    if os.path.exists("logo_logincor.png"):
        c_logo, c_txt = st.columns([1.2, 4.5])
        with c_logo:
            st.image("logo_logincor.png", use_container_width=True)
        with c_txt:
            st.markdown("""
            <div class="logincor-banner">
                <div>
                    <div class="logincor-title">Tablero de Cotizaciones & Seguimiento</div>
                    <div class="logincor-subtitle">Logincor Transporte & Logística • Gestión Comercial</div>
                </div>
                <div class="logincor-tag">Operativo 24/7</div>
            </div>
            """, unsafe_allow_html=True)
    else:
        st.markdown("""
        <div class="logincor-banner">
            <div class="logincor-brand">
                <svg width="46" height="46" viewBox="0 0 48 48" fill="none" xmlns="http://www.w3.org/2000/svg">
                    <rect width="48" height="48" rx="10" fill="#FFFFFF"/>
                    <path d="M11 13H18V30H35V36H11V13Z" fill="#0A2540"/>
                    <path d="M23 13H37L32 23H23V13Z" fill="#D92D20"/>
                </svg>
                <div>
                    <div class="logincor-title">LOGINCOR • Tablero de Cotizaciones</div>
                    <div class="logincor-subtitle">Transporte de Cargas Generales & Logística Integral</div>
                </div>
            </div>
            <div class="logincor-tag">Gestión Comercial</div>
        </div>
        """, unsafe_allow_html=True)

with col_act:
    st.write("")
    st.write("")
    if st.button("🔄 Actualizar", use_container_width=True):
        st.rerun()

# Formulario desplegable de carga rápida
with st.expander("➕ Cargar nueva cotización rápido", expanded=False):
    with st.form("form_nueva_cotizacion", clear_on_submit=True):
        ahora_form = ahora_arg()
        c1, c2, c3 = st.columns([2, 1.5, 2.5])
        cliente_in = c1.text_input("Cliente / Empresa *")
        tel_in = c2.text_input("WhatsApp (ej: 3512345678)")
        ruta_in = c3.text_input("Origen - Destino / Carga *")

        c4, c5, c6, c7 = st.columns([1.5, 1.5, 1.5, 2.5])
        estado_in = c4.selectbox("Estado", ["Por Cotizar", "Cotizado", "Seguimiento", "Cerrado / Ganado", "Perdido"])
        rec_fecha = c5.date_input("Fecha recordatorio", value=ahora_form.date())
        rec_hora = c6.time_input("Hora recordatorio", value=(ahora_form + timedelta(hours=2)).time())
        monto_in = c7.text_input("Tarifa / Monto ($)", placeholder="Ej: $ 450.000 + IVA")

        notas_in = st.text_input("Notas / Detalles (bultos, m3, peso, condiciones)")
        enviado = st.form_submit_button("💾 Guardar en Agenda Logincor", type="primary", use_container_width=True)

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

ahora = ahora_arg()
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
            clase_badge = ""
            etiqueta_alerta = f"⏰ {row['Recordatorio']}" if row['Recordatorio'] else "Sin alarma"
            if row["Estado"] == "Cerrado / Ganado":
                clase_extra = "card-cerrada"
                clase_badge = "badge-cerrada"
                etiqueta_alerta = "✅ Cerrada"
            elif row["Urgencia"] == "vencida":
                clase_extra = "card-vencida"
                clase_badge = "badge-vencida"
                etiqueta_alerta = f"🚨 VENCIDA ({row['Recordatorio']})"
            elif row["Urgencia"] == "hoy":
                clase_extra = "card-hoy"
                etiqueta_alerta = f"⚡ HOY ({row['Recordatorio']})"

            monto_txt = f" | 💰 <b>{row['Monto']}</b>" if str(row['Monto']).strip() else ""
            notas_txt = f"<br><span style='color:#486581;'>📝 <i>{row['Notas']}</i></span>" if str(row['Notas']).strip() else ""

            st.markdown(f"""
            <div class="card {clase_extra}">
                <div class="card-header">{row['Cliente']}</div>
                <div class="card-sub">
                    <span class="badge {clase_badge}">{row['Estado']}</span> {etiqueta_alerta}{monto_txt}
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
