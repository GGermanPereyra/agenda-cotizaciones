import os
import json
import threading
from datetime import datetime, timedelta, timezone
from flask import Flask
import telebot
import gspread
from google.oauth2.service_account import Credentials
from google import genai

# --- CONFIGURACIÓN DE ZONA HORARIA Y VARIABLES ---
TZ_ARG = timezone(timedelta(hours=-3))

def ahora_arg():
    return datetime.now(TZ_ARG).replace(tzinfo=None)

TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN")
TU_CHAT_ID = str(os.environ.get("TU_CHAT_ID", "1197921490"))
GRUPO_ID = str(os.environ.get("GRUPO_ID", "-1005761005368"))
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY")
GCP_CREDS_JSON = os.environ.get("GCP_CREDS_JSON")

NOMBRE_PLANILLA = "Agenda_Cotizaciones"
NOMBRE_HOJA = "Cotizaciones"
COLUMNAS_ESPERADAS = [
    "ID", "Fecha_Ingreso", "Cliente", "Telefono", "Ruta_Carga",
    "Estado", "Recordatorio", "Monto", "Notas"
]

# Chats permitidos: tu chat privado y el grupo puente Central Cotizaciones Logincor
CHATS_PERMITIDOS = {TU_CHAT_ID, GRUPO_ID}

bot = telebot.TeleBot(TELEGRAM_TOKEN)
app = Flask(__name__)
client_ia = genai.Client(api_key=GEMINI_API_KEY) if GEMINI_API_KEY else None


def conectar_hoja():
    scopes = [
        "https://www.googleapis.com/auth/spreadsheets",
        "https://www.googleapis.com/auth/drive",
    ]
    creds_dict = json.loads(GCP_CREDS_JSON)
    creds = Credentials.from_service_account_info(creds_dict, scopes=scopes)
    gc = gspread.authorize(creds)
    sh = gc.open(NOMBRE_PLANILLA)
    try:
        ws = sh.worksheet(NOMBRE_HOJA)
    except gspread.WorksheetNotFound:
        ws = sh.add_worksheet(title=NOMBRE_HOJA, rows=1000, cols=10)
        ws.append_row(COLUMNAS_ESPERADAS)
    return ws


def extraer_datos_cotizacion(texto_mensaje):
    ahora = ahora_arg()
    recordatorio_default = (ahora + timedelta(hours=2)).strftime("%Y-%m-%d %H:%M")

    if not client_ia:
        return {
            "cliente": "Sin especificar",
            "telefono": "",
            "ruta_carga": texto_mensaje[:120],
            "notas": texto_mensaje,
            "recordatorio": recordatorio_default,
        }

    prompt = f"""
    Sos el asistente comercial de Logincor (transporte de cargas generales en Córdoba, Argentina).
    Analizá el siguiente mensaje de solicitud de cotización y devolvé ÚNICAMENTE un JSON válido con estas claves exactas:
    - "cliente": nombre o empresa del cliente (si dice "Cliente: X - ...", extraé X).
    - "telefono": número de teléfono si aparece en el texto o título (solo dígitos, o vacío "" si no hay).
    - "ruta_carga": resumen breve de Origen - Destino y carga (ej: "Córdoba -> Buenos Aires | 3 pallets").
    - "notas": detalles extra (bultos, peso, m3, urgencia o texto original resumido).

    Mensaje: "{texto_mensaje}"
    """
    try:
        resp = client_ia.models.generate_content(
            model="gemini-2.5-flash",
            contents=prompt,
        )
        limpio = resp.text.replace("```json", "").replace("```", "").strip()
        datos = json.loads(limpio)
        return {
            "cliente": str(datos.get("cliente", "Sin especificar")).strip(),
            "telefono": str(datos.get("telefono", "")).strip(),
            "ruta_carga": str(datos.get("ruta_carga", texto_mensaje[:120])).strip(),
            "notas": str(datos.get("notas", texto_mensaje)).strip(),
            "recordatorio": recordatorio_default,
        }
    except Exception:
        return {
            "cliente": "Revisar manual",
            "telefono": "",
            "ruta_carga": texto_mensaje[:120],
            "notas": texto_mensaje,
            "recordatorio": recordatorio_default,
        }


@app.route("/")
def health_check():
    return "Agenda Cotizaciones Logincor activa", 200


@bot.message_handler(commands=["start", "help"])
def bienvenida(message):
    if str(message.chat.id) not in CHATS_PERMITIDOS:
        return
    bot.send_message(
        TU_CHAT_ID,
        "🚛 *Agenda Cotizaciones Logincor* conectada.\n"
        "Escuchando pedidos directos y desde el grupo puente de WhatsApp Business.",
        parse_mode="Markdown",
    )


@bot.message_handler(func=lambda message: True)
def procesar_cotizacion(message):
    chat_actual = str(message.chat.id)
    if chat_actual not in CHATS_PERMITIDOS:
        return

    texto = message.text or ""
    if not texto.strip():
        return

    datos = extraer_datos_cotizacion(texto)
    ahora = ahora_arg()
    nuevo_id = ahora.strftime("%Y%m%d%H%M%S")
    fecha_str = ahora.strftime("%Y-%m-%d %H:%M")

    try:
        ws = conectar_hoja()
        fila = [
            nuevo_id,
            fecha_str,
            datos["cliente"],
            datos["telefono"],
            datos["ruta_carga"],
            "Por Cotizar",
            datos["recordatorio"],
            "",
            datos["notas"],
        ]
        ws.append_row(fila)

        resumen = (
            f"✅ *Cotización agendada en Logincor*\n"
            f"👤 *Cliente:* {datos['cliente']}\n"
            f"🚚 *Ruta/Carga:* {datos['ruta_carga']}\n"
            f"📝 *Notas:* {datos['notas']}\n"
            f"⏰ *Recordatorio:* {datos['recordatorio']}"
        )
        bot.send_message(TU_CHAT_ID, resumen, parse_mode="Markdown")

    except Exception as e:
        bot.send_message(
            TU_CHAT_ID,
            f"⚠️ Llegó el pedido de *{datos['cliente']}*, pero falló al guardar en Google Sheets:\n`{e}`",
            parse_mode="Markdown",
        )


def iniciar_bot():
    bot.infinity_polling(timeout=60, long_polling_timeout=60)


if __name__ == "__main__":
    hilo_bot = threading.Thread(target=iniciar_bot, daemon=True)
    hilo_bot.start()
    puerto = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=puerto)
