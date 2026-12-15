import streamlit as st
import gspread
from google.oauth2.service_account import Credentials
import pandas as pd
from datetime import datetime, timedelta
import random

# --- CONFIGURACIÓN DE PÁGINA ---
st.set_page_config(page_title="Agenda Comercial & Cotizaciones", page_icon="📋", layout="wide")

# --- ESTILOS CSS (TARJETAS PASTEL TIPO PLANIFICADOR DIGITAL) ---
st.markdown("""
<style>
    .stApp { background-color: #F7F8FA; }
    .col-header {
        font-size: 1.05rem;
        font-weight: 700;
        padding: 10px 14px;
        border-radius: 12px;
        margin-bottom: 12px;
        text-align: center;
        color: #1E293B;
    }
    .hdr-pedir { background-color: #E2E8F0; }
    .hdr-esperando { background-color: #FEF3C7; }
    .hdr-lista { background-color: #D1FAE5; }
    .hdr-cerrada { background-color: #E0E7FF; }

    .card-box {
        border-radius: 16px;
        padding: 14px 16px;
        margin-bottom: 12px;
        box-shadow: 0 2px 6px rgba(0,0,0,0.05);
        border-left: 6px solid #94A3B8;
        font-family: 'Segoe UI', sans-serif;
    }
    .card-rosa { background-color: #FFE4E6; border-left-color: #F43F5E; }
    .card-amarillo { background-color: #FEF9C3; border-left-color: #EAB308; }
    .card-celeste { background-color: #E0F2FE; border-left-color: #0284C7; }
    .card-verde { background-color: #DCFCE7; border-left-color: #16A34A; }

    .card-title { font-size: 1.05rem; font-weight: 700; color: #0F172A; margin-bottom: 4px; }
    .card-meta { font-size: 0.82rem; color: #475569; margin-bottom: 6px; }
    .card-body { font-size: 0.92rem; color: #1E293B; margin-bottom: 10px; line-height: 1.35; }
    .wa-btn {
        display: inline-block;
        background-color: #25D366;
        color: white !important;
        text-decoration: none;
        padding: 5px 12px;
        border-radius: 8px;
        font-size: 0.82rem;
        font-weight: 600;
        margin-bottom: 6px;
    }
</style>
""", unsafe_allow_html=True)

# --- CONEXIÓN A GOOGLE SHEETS ---
SCOPES = ["https://www.googleapis.com/auth/spreadsheets", "https://www.googleapis.com/auth/drive"]

@st.cache_resource
def conectar_hoja():
    # Lee credenciales desde st.secrets["gcp_service_account"]
    creds_dict = dict(st.secrets["gcp_service_account"])
    creds = Credentials.from_service_account_info(creds_dict, scopes=SCOPES)
    client = gspread.authorize(creds)
    return client.open("Agenda_Cotizaciones").worksheet("Cotizaciones")

def cargar_datos():
    ws = conectar_hoja()
    registros = ws.get_all_records()
    if not registros:
        return pd.DataFrame(columns=[
            "ID", "Fecha_Ingreso", "Cliente", "Telefono", "Detalle",
            "Derivado_A", "Estado", "Hora_Alerta", "Color", "Alertado", "Notas"
        ])
    return pd.DataFrame(registros)

def actualizar_celda(cot_id, columna_idx, nuevo_valor):
    ws = conectar_hoja()
    celda = ws.find(str(cot_id))
    if celda:
        ws.update_cell(celda.row, columna_idx, nuevo_valor)

# --- BARRA SUPERIOR: CARGA RÁPIDA MANUAL ---
st.title("📋 Tablero de Seguimiento & Cotizaciones")

with st.expander("➕ Cargar nueva cotización rápido", expanded=False):
    with st.form("form_nueva", clear_on_submit=True):
        c1, c2, c3 = st.columns([2, 2, 1])
        cliente = c1.text_input("Cliente / Empresa")
        telefono = c2.text_input("WhatsApp (ej. 549351...)", value="549351")
        minutos_alerta = c3.number_input("Avisar en (min)", min_value=15, max_value=1440, value=90, step=15)

        c4, c5, c6 = st.columns([3, 2, 1])
        detalle = c4.text_input("¿Qué pidió cotizar? (Origen, destino, bultos/kg)")
        derivado = c5.text_input("Derivado a (Compañero / Depósito / Proveedor)", value="Por pedir")
        estado_ini = c6.selectbox("Estado inicial", ["Por pedir", "Esperando", "Lista para pasar"])

        if st.form_submit_button("Guardar en Agenda", use_container_width=True):
            if cliente and detalle:
                ws = conectar_hoja()
                ahora = datetime.now()
                alerta = ahora + timedelta(minutes=int(minutos_alerta))
                nuevo_id = f"COT-{random.randint(1000, 9999)}"
                color_map = {"Por pedir": "celeste", "Esperando": "amarillo", "Lista para pasar": "verde"}
                ws.append_row([
                    nuevo_id,
                    ahora.strftime("%Y-%m-%d %H:%M"),
                    cliente,
                    "".join(filter(str.isdigit, str(telefono))),
                    detalle,
                    derivado,
                    estado_ini,
                    alerta.strftime("%Y-%m-%d %H:%M"),
                    color_map[estado_ini],
                    "NO",
                    ""
                ])
                st.success(f"Cotización {nuevo_id} agregada.")
                st.rerun()

# --- RENDERIZADO DEL TABLERO EN COLUMNAS ---
df = cargar_datos()
ahora = datetime.now()

if st.button("🔄 Actualizar tablero"):
    st.rerun()

col1, col2, col3, col4 = st.columns(4)

columnas_config = [
    (col1, "Por pedir", "📥 Por pedir", "hdr-pedir"),
    (col2, "Esperando", "⏳ Esperando respuesta", "hdr-esperando"),
    (col3, "Lista para pasar", "✅ Lista para pasar", "hdr-lista"),
    (col4, "Cerrada", "📁 Enviadas hoy", "hdr-cerrada"),
]

for col_ui, estado_filtro, titulo_col, clase_hdr in columnas_config:
    with col_ui:
        st.markdown(f'<div class="col-header {clase_hdr}">{titulo_col}</div>', unsafe_allow_html=True)
        if df.empty:
            continue

        sub = df[df["Estado"] == estado_filtro]
        for _, row in sub.iterrows():
            # Detectar si venció el tiempo de alerta
            vencida = False
            tiempo_txt = row["Hora_Alerta"]
            try:
                dt_alerta = datetime.strptime(str(row["Hora_Alerta"]), "%Y-%m-%d %H:%M")
                if ahora > dt_alerta and estado_filtro in ["Por pedir", "Esperando"]:
                    vencida = True
                    minutos_pasados = int((ahora - dt_alerta).total_seconds() // 60)
                    tiempo_txt = f"⚠️ Vencida hace {minutos_pasados} min"
                else:
                    tiempo_txt = f"⏰ Límite: {dt_alerta.strftime('%H:%M')} hs"
            except Exception:
                pass

            clase_color = "card-rosa" if vencida else f"card-{row['Color']}"
            tel = str(row["Telefono"]).strip()
            link_wa = f'<a class="wa-btn" href="https://wa.me/{tel}" target="_blank">📲 Abrir WhatsApp</a>' if len(tel) >= 8 else ""

            st.markdown(f"""
            <div class="card-box {clase_color}">
                <div class="card-title">{row['Cliente']} <span style="font-size:0.75rem; color:#64748B;">({row['ID']})</span></div>
                <div class="card-meta"><b>Para:</b> {row['Derivado_A']} | {tiempo_txt}</div>
                <div class="card-body">{row['Detalle']}</div>
                {link_wa}
            </div>
            """, unsafe_allow_html=True)

            # Botones de acción rápida debajo de cada tarjeta
            b1, b2, b3 = st.columns(3)
            if estado_filtro == "Por pedir":
                if b1.button("📤 Pedida", key=f"ped_{row['ID']}", help="Pasar a Esperando"):
                    actualizar_celda(row["ID"], 7, "Esperando")
                    actualizar_celda(row["ID"], 9, "amarillo")
                    st.rerun()
            if estado_filtro in ["Por pedir", "Esperando"]:
                if b2.button("✅ Lista", key=f"lst_{row['ID']}", help="Ya tengo el costo"):
                    actualizar_celda(row["ID"], 7, "Lista para pasar")
                    actualizar_celda(row["ID"], 9, "verde")
                    st.rerun()
                if b3.button("⏰ +1h", key=f"pos_{row['ID']}", help="Posponer alerta 1 hora"):
                    nueva_alerta = (datetime.now() + timedelta(hours=1)).strftime("%Y-%m-%d %H:%M")
                    actualizar_celda(row["ID"], 8, nueva_alerta)
                    actualizar_celda(row["ID"], 10, "NO")
                    st.rerun()
            if estado_filtro == "Lista para pasar":
                if b1.button("🏁 Enviada", key=f"cer_{row['ID']}", help="Marcar como enviada al cliente"):
                    actualizar_celda(row["ID"], 7, "Cerrada")
                    actualizar_celda(row["ID"], 9, "celeste")
                    st.rerun()
