import os
import base64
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
    page_title="LOGINCOR | Gestión Comercial & Cotizaciones",
    page_icon="logo_logincor.png" if os.path.exists("logo_logincor.png") else "🟠",
    layout="wide",
    initial_sidebar_state="collapsed"
)

def obtener_logo_base64(ruta="logo_logincor.png"):
    if os.path.exists(ruta):
        with open(ruta, "rb") as f:
            return base64.b64encode(f.read()).decode("utf-8")
    return None

LOGO_B64 = obtener_logo_base64()

# --- 2. ESTÉTICA DARK TECH LOGINCOR (logincor.com.ar) ---
st.markdown("""
<style>
    /* Fondo oscuro azul medianoche con grilla sutil estilo mapa/logística */
    .stApp {
        background-color: #060516;
        background-image:
            linear-gradient(rgba(255, 255, 255, 0.03) 1px, transparent 1px),
            linear-gradient(90deg, rgba(255, 255, 255, 0.03) 1px, transparent 1px);
        background-size: 38px 38px;
        color: #F8FAFC;
    }

    /* Encabezado institucional Logincor */
    .logincor-header {
        background-color: #04031A;
        border: 1px solid #1E1C3D;
        border-radius: 14px;
        padding: 14px 26px;
        margin-bottom: 20px;
        display: flex;
        align-items: center;
        justify-content: space-between;
        flex-wrap: wrap;
        gap: 16px;
        box-shadow: 0 8px 24px rgba(0, 0, 0, 0.45);
    }
    .logincor-img-crop {
        height: 54px;
        overflow: hidden;
        display: flex;
        align-items: center;
    }
    .logincor-img-crop img {
        height: 155px;
        width: auto;
        object-fit: contain;
        mix-blend-mode: lighten;
    }
    .logincor-wordmark {
        font-family: 'Arial Black', Impact, sans-serif;
        font-size: 1.85rem;
        font-weight: 900;
        font-style: italic;
        letter-spacing: -0.5px;
        color: #FFFFFF;
        line-height: 1;
    }
    .logincor-o-slash {
        color: #F2542D;
    }
    .logincor-sub-logo {
        font-size: 0.72rem;
        color: #94A3B8;
        letter-spacing: 0.8px;
        margin-top: 3px;
        text-align: right;
    }
    .logincor-hero-text {
        font-size: 1.35rem;
        font-weight: 800;
        letter-spacing: 0.4px;
        text-transform: uppercase;
        color: #FFFFFF;
    }
    .logincor-hero-text span {
        color: #F2542D;
    }

    /* Píldora verde estilo "FLOTA ACTIVA" */
    .status-pill {
        display: inline-flex;
        align-items: center;
        gap: 8px;
        background-color: rgba(16, 185, 129, 0.08);
        border: 1px solid rgba(16, 185, 129, 0.35);
        color: #10B981;
        padding: 6px 14px;
        border-radius: 999px;
        font-size: 0.75rem;
        font-weight: 700;
        letter-spacing: 1px;
        text-transform: uppercase;
    }
    .status-dot {
        width: 8px;
        height: 8px;
        background-color: #10B981;
        border-radius: 50%;
        box-shadow: 0 0 8px #10B981;
    }

    /* Tarjetas de métricas superiores */
    div[data-testid="stMetric"] {
        background-color: #0D0C24;
        border: 1px solid #1E1C3D;
        border-radius: 12px;
        padding: 14px 18px;
        box-shadow: 0 4px 14px rgba(0, 0, 0, 0.3);
    }
    div[data-testid="stMetric"] label {
        color: #94A3B8 !important;
        font-weight: 600 !important;
        font-size: 0.85rem !important;
    }
    div[data-testid="stMetric"] div[data-testid="stMetricValue"] {
        color: #FFFFFF !important;
        font-weight: 800 !important;
    }

    /* Tarjetas de cotizaciones */
    .card {
        background-color: #0D0C24;
        border-radius: 12px;
        padding: 16px;
        margin-bottom: 10px;
        border: 1px solid #1E1C3D;
        border-left: 4px solid #F2542D;
        box-shadow: 0 4px 16px rgba(0, 0, 0, 0.35);
    }
    .card-vencida {
        border-left-color: #EF4444 !important;
        border-color: rgba(239, 68, 68, 0.4) !important;
    }
    .card-hoy {
        border-left-color: #F59E0B !important;
    }
    .card-cerrada {
        border-left-color: #10B981 !important;
        opacity: 0.85;
    }
    .card-header {
        font-size: 1.08rem;
        font-weight: 800;
        color: #FFFFFF;
        margin-bottom: 6px;
    }
    .card-sub {
        font-size: 0.82rem;
        color: #94A3B8;
        margin-bottom: 10px;
    }
    .card-body {
        font-size: 0.92rem;
        color: #E2E8F0;
        line-height: 1.45;
    }
    .badge {
        display: inline-block;
        padding: 3px 10px;
        border-radius: 999px;
        font-size: 0.74rem;
        font-weight: 700;
        background-color: rgba(242, 84, 45, 0.15);
        color: #F2542D;
        border: 1px solid rgba(242, 84, 45, 0.4);
        margin-right: 6px;
    }
    .badge-vencida {
        background-color: rgba(239, 68, 68, 0.18);
        color: #F87171;
        border-color: rgba(239, 68, 68, 0.45);
    }
    .badge-cerrada {
        background-color: rgba(16, 185, 129, 0.15);
        color: #34D399;
        border-color: rgba(16, 185, 129, 0.4);
    }

    /* Botones naranjas estilo Logincor */
    button[kind="primary"] {
        background-color: #F2542D !important;
        border-color: #F2542D !important;
        color: #FFFFFF !important;
        font-weight: 700 !important;
        border-radius: 10px !important;
    }
    button[kind="primary"]:hover {
        background-color: #D9411E !important;
        border-color: #D9411E !important;
    }

    /* Caja de login PIN */
    .login-box {
        background: #04031A;
        border: 1px solid #1E1C3D;
        border-top: 4px solid #F2542D;
        border-radius: 14px;
        padding: 24px;
        box-shadow: 0 10px 30px rgba(0, 0, 0, 0.5);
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
    if LOGO_B64:
        st.markdown(f"""
        <div class="login-box">
            <div class="logincor-img-crop" style="justify-content:center; height:64px;">
                <img src="data:image/png;base64,{LOGO_B64}" alt="LOGINCOR">
            </div>
            <div style="font-size: 0.8rem; color: #94A3B8; margin-top: 8px; letter-spacing: 0.5px;">
                Gestión Comercial & Cotizaciones
            </div>
        </div>
        """, unsafe_allow_html=True)
    else:
        st.markdown("""
        <div class="login-box">
            <div style="font-family: 'Arial Black', sans-serif; font-size: 1.75rem; font-weight: 900; font-style: italic; color: #FFFFFF;">
                L<span style="color:#F2542D;">O</span>GINC<span style="color:#F2542D;">O</span>R
            </div>
            <div style="font-size: 0.8rem; color: #94A3B8; margin-top: 4px; letter-spacing: 0.5px;">
                Soluciones Logísticas • Gestión Comercial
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
    if LOGO_B64:
        logo_html = f'<div class="logincor-img-crop"><img src="data:image/png;base64,{LOGO_B64}" alt="LOGINCOR"></div>'
    else:
        logo_html = """
        <div>
            <div class="logincor-wordmark">
                L<span class="logincor-o-slash">O</span>GINC<span class="logincor-o-slash">O</span>R
            </div>
            <div class="logincor-sub-logo">Soluciones Logísticas</div>
        </div>
        """

    st.markdown(f"""
    <div class="logincor-header">
        {logo_html}
        <div class="logincor-hero-text">
            COTIZACIONES <span>EN VIVO</span>
        </div>
        <div class="status-pill">
            <span class="status-dot"></span>
            IIII FLOTA ACTIVA · BUENOS AIRES – CÓRDOBA
        </div>
    </div>
    """, unsafe_allow_html=True)

with col_act:
    st.write("")
    st.write("")
    if st.button("🔄 Actualizar", type="primary", use_container_width=True):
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

            monto_txt = f" | 💰 <b style='color:#F2542D;'>{row['Monto']}</b>" if str(row['Monto']).strip() else ""
            notas_txt = f"<br><span style='color:#94A3B8;'>📝 <i>{row['Notas']}</i></span>" if str(row['Notas']).strip() else ""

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
