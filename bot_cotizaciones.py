import os
import json
import threading
from datetime import datetime
from flask import Flask
import telebot
import gspread
from oauth2client.service_account import ServiceAccountCredentials
import google.generativeai as genai

# --- CONFIGURACIÓN DE VARIABLES DE ENTORNO ---
TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN")
TU_CHAT_ID = str(os.environ.get("TU_CHAT_ID", "1197921490"))
GRUPO_ID = str(os.environ.get("GRUPO_ID", "-1005761005368"))
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY")
SHEET_NAME = os.environ.get("SHEET_NAME", "Cotizaciones_Logincor")
GOOGLE_CREDS_JSON = os.environ.get("GOOGLE_CREDENTIALS_JSON")

# Chats desde los cuales el bot acepta mensajes (tu privado y el grupo puente)
CHATS_PERMITIDOS = {TU_CHAT_ID, GRUPO_ID}

# Inicializar Bot y Flask (para UptimeRobot en Render)
bot = telebot.TeleBot(TELEGRAM_TOKEN)
app = Flask(__name__)

# Configurar Gemini
if GEMINI_API_KEY:
    genai.configure(api_key=GEMINI_API_KEY)
    modelo_ia = genai.GenerativeModel("gemini-1.5-flash")
else:
    modelo_ia = None


def conectar_google_sheets():
    scope = [
        "https://spreadsheets.google.com/feeds",
        "https://www.googleapis.com/auth/drive",
    ]
    creds_dict = json.loads(GOOGLE_CREDS_JSON)
    creds = ServiceAccountCredentials.from_json_keyfile_dict(creds_dict, scope)
    client = gspread.authorize(creds)
    return client.open(SHEET_NAME).sheet1


def extraer_datos_cotizacion(texto_mensaje):
    """Usa Gemini para estructurar el pedido de cotización de transporte."""
    fecha_hoy = datetime.now().strftime("%d/%m/%Y %H:%M")
    if not modelo_ia:
        return {
            "fecha": fecha_hoy,
            "cliente": "Sin especificar",
            "origen": "A confirmar",
            "destino": "A confirmar",
            "carga": texto_mensaje,
            "estado": "Pendiente",
        }

    prompt = f"""
    Sos el asistente comercial de Logincor (empresa de transporte de cargas generales en Córdoba, Argentina).
    Analizá el siguiente mensaje de solicitud de cotización y devolvé ÚNICAMENTE un JSON válido con estas claves exactas:
    - "cliente": nombre o teléfono del cliente (si dice "Cliente: X - ...", extraé X).
    - "origen": ciudad/provincia de origen (si no se menciona, poné "A confirmar").
    - "destino": ciudad/provincia de destino (si no se menciona, poné "A confirmar").
    - "carga": resumen de bultos, pallets, peso, medidas o tipo de mercadería.

    Mensaje: "{texto_mensaje}"
    """
    try:
        respuesta = modelo_ia.generate_content(prompt)
        limpio = respuesta.text.replace("```json", "").replace("```", "").strip()
        datos = json.loads(limpio)
        return {
            "fecha": fecha_hoy,
            "cliente": datos.get("cliente", "Sin especificar"),
            "origen": datos.get("origen", "A confirmar"),
            "destino": datos.get("destino", "A confirmar"),
            "carga": datos.get("carga", texto_mensaje),
            "estado": "Pendiente",
        }
    except Exception:
        return {
            "fecha": fecha_hoy,
            "cliente": "Revisar manual",
            "origen": "A confirmar",
            "destino": "A confirmar",
            "carga": texto_mensaje,
            "estado": "Pendiente",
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
        "🚛 *Agenda Cotizaciones Logincor* lista.\n"
        "Escuchando pedidos directos y desde el puente de WhatsApp Business.",
        parse_mode="Markdown",
    )


@bot.message_handler(func=lambda message: True)
def procesar_cotizacion(message):
    chat_actual = str(message.chat.id)

    # Ignorar chats no autorizados
    if chat_actual not in CHATS_PERMITIDOS:
        return

    texto = message.text or ""
    if not texto.strip():
        return

    # Si viene del grupo puente, nos aseguramos de procesar lo que envía Puente_Logincor_bot
    # (o cualquier mensaje tuyo de prueba en el grupo)
    datos = extraer_datos_cotizacion(texto)

    try:
        hoja = conectar_google_sheets()
        fila = [
            datos["fecha"],
            datos["cliente"],
            datos["origen"],
            datos["destino"],
            datos["carga"],
            datos["estado"],
        ]
        hoja.append_row(fila)

        resumen = (
            f"✅ *Cotización agendada*\n"
            f"👤 *Cliente:* {datos['cliente']}\n"
            f"📍 *Ruta:* {datos['origen']} ➔ {datos['destino']}\n"
            f"📦 *Carga:* {datos['carga']}\n"
            f"🕒 *Fecha:* {datos['fecha']}"
        )
        # Siempre envía la confirmación a tu chat privado para no ensucian el grupo puente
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
