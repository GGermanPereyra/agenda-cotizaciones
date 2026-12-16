import os
import json
import time
import threading
from http.server import HTTPServer, BaseHTTPRequestHandler
from datetime import datetime, timedelta, timezone
import telebot
import gspread
from google.oauth2.service_account import Credentials
from google import genai
from google.genai import types

# --- 1. CONFIGURACIÓN DESDE VARIABLES DE ENTORNO ---
TELEGRAM_TOKEN = os.environ["TELEGRAM_TOKEN"]
TU_CHAT_ID = int(os.environ["TU_CHAT_ID"])
GEMINI_API_KEY = os.environ["GEMINI_API_KEY"]
GCP_CREDS_JSON = json.loads(os.environ["GCP_CREDS_JSON"])

NOMBRE_PLANILLA = "Agenda_Cotizaciones"
NOMBRE_HOJA = "Cotizaciones"
TZ_ARG = timezone(timedelta(hours=-3))

bot = telebot.TeleBot(TELEGRAM_TOKEN)
client_ai = genai.Client(api_key=GEMINI_API_KEY)

def ahora_arg():
    return datetime.now(TZ_ARG).replace(tzinfo=None)

def conectar_hoja():
    scopes = [
        "https://www.googleapis.com/auth/spreadsheets",
        "https://www.googleapis.com/auth/drive"
    ]
    creds = Credentials.from_service_account_info(GCP_CREDS_JSON, scopes=scopes)
    gc = gspread.authorize(creds)
    sh = gc.open(NOMBRE_PLANILLA)
    return sh.worksheet(NOMBRE_HOJA)

def analizar_mensaje_cotizacion(texto_mensaje):
    ahora_str = ahora_arg().strftime("%Y-%m-%d %H:%M")
    prompt = f"""
    Sos un asistente comercial de transporte de cargas generales en Argentina.
    Extraé los datos de este pedido de cotización reenviado desde WhatsApp.
    Fecha y hora actual: {ahora_str}.

    Devolvé ÚNICAMENTE un JSON válido con estas claves exactas:
    - "cliente": nombre del cliente o empresa (si no figura, poner "Cliente WhatsApp")
    - "telefono": número de teléfono/celular limpio solo dígitos (si no figura, poner "")
    - "ruta_carga": resumen corto de origen, destino y tipo de carga/bultos/peso
    - "monto": tarifa si se menciona, sino ""
    - "recordatorio": fecha y hora sugerida de seguimiento en formato "YYYY-MM-DD HH:MM" (por defecto 2 horas después de la hora actual si es horario laboral, o mañana a las 09:00)
    - "notas": detalles adicionales relevantes (medidas, urgencia, condiciones)

    Mensaje recibido:
    {texto_mensaje}
    """
    respuesta = client_ai.models.generate_content(
        model="gemini-3.5-flash-lite",
        contents=prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            temperature=0.1
        )
    )
    return json.loads(respuesta.text)

@bot.message_handler(func=lambda message: True)
def recibir_pedido(message):
    if message.chat.id != TU_CHAT_ID:
        return

    texto = message.text or message.caption or ""
    if not texto.strip():
        bot.reply_to(message, "⚠️ Reenviame un mensaje con texto para poder extraer la cotización.")
        return

    msg_espera = bot.reply_to(message, "⏳ Analizando pedido y guardando en la agenda...")

    try:
        datos = analizar_mensaje_cotizacion(texto)
        ws = conectar_hoja()
        ahora = ahora_arg()
        nuevo_id = ahora.strftime("%Y%m%d%H%M%S")
        fecha_ingreso = ahora.strftime("%Y-%m-%d %H:%M")

        fila = [
            nuevo_id,
            fecha_ingreso,
            datos.get("cliente", "Cliente WhatsApp"),
            str(datos.get("telefono", "")),
            datos.get("ruta_carga", texto[:60]),
            "Por Cotizar",
            datos.get("recordatorio", (ahora + timedelta(hours=2)).strftime("%Y-%m-%d %H:%M")),
            str(datos.get("monto", "")),
            datos.get("notas", "")
        ]
        ws.append_row(fila)

        confirmacion = (
            f"✅ *Cotización agendada*\n"
            f"👤 *Cliente:* {fila[2]}\n"
            f"📱 *Tel:* {fila[3] or 'No detectado'}\n"
            f"🚚 *Ruta/Carga:* {fila[4]}\n"
            f"⏰ *Recordatorio:* {fila[6]}"
        )
        bot.edit_message_text(confirmacion, chat_id=message.chat.id, message_id=msg_espera.message_id, parse_mode="Markdown")

    except Exception as e:
        bot.edit_message_text(f"❌ Error al procesar: {e}", chat_id=message.chat.id, message_id=msg_espera.message_id)

alertas_enviadas = set()

def revisar_recordatorios():
    while True:
        try:
            ws = conectar_hoja()
            registros = ws.get_all_records()
            ahora = ahora_arg()

            for row in registros:
                row_id = str(row.get("ID", ""))
                estado = str(row.get("Estado", ""))
                rec_str = str(row.get("Recordatorio", "")).strip()

                if estado in ["Por Cotizar", "Cotizado", "Seguimiento"] and rec_str and row_id not in alertas_enviadas:
                    try:
                        dt_rec = datetime.strptime(rec_str, "%Y-%m-%d %H:%M")
                        if dt_rec <= ahora:
                            alerta = (
                                f"🚨 *RECORDATORIO DE COTIZACIÓN*\n"
                                f"👤 *Cliente:* {row.get('Cliente')}\n"
                                f"🚚 *Ruta:* {row.get('Ruta_Carga')}\n"
                                f"📌 *Estado:* {estado}\n"
                                f"📱 *Tel:* {row.get('Telefono') or 'Sin teléfono'}"
                            )
                            bot.send_message(TU_CHAT_ID, alerta, parse_mode="Markdown")
                            alertas_enviadas.add(row_id)
                    except ValueError:
                        pass
        except Exception as e:
            print(f"Error revisando recordatorios: {e}")

        time.sleep(600)

# Micro-servidor web para mantener activo el servicio gratuito en Render
class HealthHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"Bot Cotizaciones OK")
    def log_message(self, format, *args):
        pass

def iniciar_servidor_web():
    puerto = int(os.environ.get("PORT", 10000))
    server = HTTPServer(("0.0.0.0", puerto), HealthHandler)
    server.serve_forever()

if __name__ == "__main__":
    threading.Thread(target=iniciar_servidor_web, daemon=True).start()
    threading.Thread(target=revisar_recordatorios, daemon=True).start()
    print("🤖 Bot de Cotizaciones 24/7 iniciado...")
    bot.infinity_polling(timeout=60, long_polling_timeout=60)
