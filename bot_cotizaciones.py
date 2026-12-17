import os
import json
import pandas as pd
import streamlit as st
import gspread
from google.oauth2.service_account import Credentials
from datetime import datetime, timedelta, timezone

# --- CONFIGURACIÓN DE PÁGINA ---
st.set_page_config(
    page_title="LOGINCOR — Agenda de Cotizaciones",
    page_icon="🚛",
    layout="wide",
)

TZ_ARG = timezone(timedelta(hours=-3))

def ahora_arg():
    return datetime.now(TZ_ARG).replace(tzinfo=None)

NOMBRE_PLANILLA = "Agenda_Cotizaciones"
NOMBRE_HOJA = "Cotizaciones"
COLUMNAS_ESPERADAS = [
    "ID", "Fecha_Ingreso", "Cliente", "Telefono", "Ruta_Carga",
    "Estado", "Recordatorio", "Monto", "Notas"
]
ESTADOS = ["Por Cotizar", "Cotizado", "Seguimiento", "Cerrado"]


# --- CONEXIÓN A GOOGLE SHEETS ---
@st.cache_resource
def obtener_cliente_gspread():
    scopes = [
        "https://www.googleapis.com/auth/spreadsheets",
        "https://www.googleapis.com/auth/drive",
    ]
    if "gcp_service_account" in st.secrets:
        creds_dict = dict(st.secrets["gcp_service_account"])
    elif "GCP_CREDS_JSON" in st.secrets:
        creds_dict = json.loads(st.secrets["GCP_CREDS_JSON"])
    elif os.environ.get("GCP_CREDS_JSON"):
        creds_dict = json.loads(os.environ["GCP_CREDS_JSON"])
    else:
        st.error("No se encontraron las credenciales de Google Sheets en st.secrets ni en variables de entorno.")
        st.stop()

    creds = Credentials.from_service_account_info(creds_dict, scopes=scopes)
    return gspread.authorize(creds)


def conectar_hoja():
    gc = obtener_cliente_gspread()
    sh = gc.open(NOMBRE_PLANILLA)
    try:
        return sh.worksheet(NOMBRE_HOJA)
    except gspread.WorksheetNotFound:
        ws = sh.add_worksheet(title=NOMBRE_HOJA, rows=1000, cols=10)
        ws.append_row(COLUMNAS_ESPERADAS)
        return ws


@st.cache_data(ttl=15)
def cargar_datos():
    ws = conectar_hoja()
    registros = ws.get_all_records()
    if not registros:
        return pd.DataFrame(columns=COLUMNAS_ESPERADAS)
    df = pd.DataFrame(registros)
    for col in COLUMNAS_ESPERADAS:
        if col not in df.columns:
            df[col] = ""
    return df[COLUMNAS_ESPERADAS]


def actualizar_estado_en_hoja(id_registro, nuevo_estado):
    ws = conectar_hoja()
    celda = ws.find(str(id_registro))
    if celda:
        col_estado = COLUMNAS_ESPERADAS.index("Estado") + 1
        ws.update_cell(celda.row, col_estado, nuevo_estado)
        st.cache_data.clear()


def link_whatsapp(telefono):
    tel_limpio = "".join(filter(str.isdigit, str(telefono)))
    if not tel_limpio:
        return None
    if not tel_limpio.startswith("54"):
        tel_limpio = "549" + tel_limpio
    return f"https://wa.me/{tel_limpio}"


# --- ESTILOS ---
st.markdown(
    """
    <style>
    .tarjeta {
        background-color: #131722;
        border: 1px solid #2a2e39;
        border-left: 4px solid #f59e0b;
        border-radius: 10px;
        padding: 14px 16px;
        margin-bottom: 10px;
    }
    .badge {
        display: inline-block;
        padding: 2px 10px;
        border-radius: 12px;
        font-size: 12px;
        font-weight: 600;
        background-color: #3f1d1d;
        color: #f87171;
        margin-right: 8px;
    }
    .badge-ok {
        background-color: #143326;
        color: #4ade80;
    }
    .badge-seg {
        background-color: #1e293b;
        color: #60a5fa;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

# --- ENCABEZADO ---
col_t, col_b = st.columns([5, 1])
with col_t:
    st.title("🚛 LOGINCOR — Agenda de Cotizaciones")
with col_b:
    st.write("")
    if st.button("🔄 Actualizar", use_container_width=True):
        st.cache_data.clear()
        st.rerun()

# --- CARGA ---
df = cargar_datos()

# --- MÉTRICAS ---
c1, c2, c3, c4 = st.columns(4)
c1.metric("Por Cotizar", int((df["Estado"] == "Por Cotizar").sum()))
c2.metric("Cotizado", int((df["Estado"] == "Cotizado").sum()))
c3.metric("Seguimiento", int((df["Estado"] == "Seguimiento").sum()))
c4.metric("Cerrado", int((df["Estado"] == "Cerrado").sum()))

st.divider()

# --- FILTROS ---
fc1, fc2 = st.columns([2, 3])
with fc1:
    filtro_estado = st.multiselect(
        "Filtrar por estado",
        options=ESTADOS,
        default=["Por Cotizar", "Cotizado", "Seguimiento"],
    )
with fc2:
    busqueda = st.text_input("Buscar cliente, teléfono o ruta", "")

df_vista = df.copy()
if filtro_estado:
    df_vista = df_vista[df_vista["Estado"].isin(filtro_estado)]
if busqueda.strip():
    q = busqueda.strip().lower()
    df_vista = df_vista[
        df_vista["Cliente"].astype(str).str.lower().str.contains(q, na=False)
        | df_vista["Telefono"].astype(str).str.lower().str.contains(q, na=False)
        | df_vista["Ruta_Carga"].astype(str).str.lower().str.contains(q, na=False)
        | df_vista["Notas"].astype(str).str.lower().str.contains(q, na=False)
    ]

if df_vista.empty:
    st.info("No hay cotizaciones para mostrar con los filtros actuales.")
else:
    cols_grid = st.columns(3)
    for idx, (_, row) in enumerate(df_vista.iterrows()):
        with cols_grid[idx % 3]:
            estado = str(row["Estado"])
            clase_badge = "badge"
            if estado == "Cotizado":
                clase_badge = "badge badge-ok"
            elif estado == "Seguimiento":
                clase_badge = "badge badge-seg"

            monto_html = f" | <strong>{row['Monto']}</strong>" if str(row["Monto"]).strip() else ""
            rec_str = str(row["Recordatorio"]).strip()
            notas_str = str(row["Notas"]).strip()

            st.markdown(
                f"""
                <div class="tarjeta">
                    <h4 style="margin:0 0 6px 0; color:#ffffff;">{row['Cliente']}</h4>
                    <div style="margin-bottom:8px;">
                        <span class="{clase_badge}">{estado}</span>
                        <span style="font-size:12px; color:#cbd5e1;">⚡ {rec_str}{monto_html}</span>
                    </div>
                    <div style="font-size:14px; color:#f1f5f9; margin-bottom:4px;">
                        🚚 <strong>{row['Ruta_Carga']}</strong>
                    </div>
                    <div style="font-size:13px; color:#94a3b8; font-style:italic;">
                        📝 {notas_str}
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )

            ac1, ac2 = st.columns([3, 2])
            with ac1:
                idx_est = ESTADOS.index(estado) if estado in ESTADOS else 0
                nuevo_est = st.selectbox(
                    "Estado",
                    ESTADOS,
                    index=idx_est,
                    key=f"est_{row['ID']}_{idx}",
                    label_visibility="collapsed",
                )
                if nuevo_est != estado:
                    actualizar_estado_en_hoja(row["ID"], nuevo_est)
                    st.rerun()
            with ac2:
                url_wa = link_whatsapp(row["Telefono"])
                if url_wa:
                    st.link_button("📲 WhatsApp", url_wa, use_container_width=True)
                else:
                    st.caption("Sin teléfono")
