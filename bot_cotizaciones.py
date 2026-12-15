import asyncio
import json
import random
from datetime import datetime, timedelta
import gspread
from google.oauth2.service_account import Credentials
from google import genai
from telegram import Update
from telegram.ext import Application, MessageHandler, filters, ContextTypes

# --- CONFIGURACIÓN (REEMPLAZAR CON TUS CLAVES) ---
TELEGRAM_TOKEN = "TU_TOKEN_DE_BOTFATHER"
TU_CHAT_ID = 123456789  # Tu ID numérico de Telegram (te lo da @userinfobot)
GEMINI_API_KEY = "TU_API_KEY_DE_GEMINI"
ARCHIVO_CREDENCIALES_GOOGLE = "credenciales_google.json"

# --- INICIALIZACIÓN ---
client_ai = genai.Client(api_key=GEMINI_API_KEY)
SCOPES = ["https://www.googleapis.com/auth/spreadsheets", "https://www.googleapis.com/auth/drive"]
creds = Credentials.from_service_account_file(ARCHIVO_CREDENCIALES_GOOGLE, scopes=SCOPES)
gc = gspread.authorize(creds)
ws = gc.open("Agenda_Cotizaciones").worksheet("Cotizaciones")

def extraer_datos_con_gemini(texto_reenviado: str) -> dict:
    prompt = f"""
    Analizá este mensaje reenviado de WhatsApp sobre un pedido de cotización de transporte/logística.
    Devolvé SOLO un JSON válido con estas claves exactas:
    - "cliente": nombre del cliente o empresa (si no figura, poner "Cliente WhatsApp")
    - "telefono": número de teléfono si aparece en el texto, sino ""
    - "detalle": resumen corto de qué quiere cotizar (origen, destino, carga)
    - "derivado_a": a quién se le pidió cotizar si se menciona (ej. "Depósito"), sino "Por pedir"
    - "estado": "Esperando" si dice que ya se pidió, sino "Por pedir"
    - "minutos_espera": entero con minutos para alertar (por defecto 90)

    Mensaje:
    {texto_reenviado}
    """
    resp = client_ai.models.generate_content(
        model="gemini-2.5-flash",
        contents=prompt,
        config={"response_mime_type": "application/json"}
    )
    return json.loads(resp.text)

async def recibir_mensaje(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_chat.id != TU_CHAT_ID:
        return  # Seguridad: solo responde a tu usuario

    texto = update.message.text or update.message.caption or ""
    if not texto.strip():
        await update.message.reply_text("⚠️ Mandame el texto del pedido para agendarlo.")
        return

    try:
        datos = extraer_datos_con_gemini(texto)
        ahora = datetime.now()
        alerta = ahora + timedelta(minutes=int(datos.get("minutos_espera", 90)))
        nuevo_id = f"COT-{random.randint(1000, 9999)}"
        estado = datos.get("estado", "Por pedir")
        color = "amarillo" if estado == "Esperando" else "celeste"

        ws.append_row([
            nuevo_id,
            ahora.strftime("%Y-%m-%d %H:%M"),
            datos.get("cliente", "Cliente WhatsApp"),
            "".join(filter(str.isdigit, str(datos.get("telefono", "")))),
            datos.get("detalle", texto[:120]),
            datos.get("derivado_a", "Por pedir"),
            estado,
            alerta.strftime("%Y-%m-%d %H:%M"),
            color,
            "NO",
            ""
        ])
        await update.message.reply_text(
            f"✅ Agendado ({nuevo_id})\n"
            f"👤 Cliente: {datos.get('cliente')}\n"
            f"📦 Detalle: {datos.get('detalle')}\n"
            f"⏰ Te aviso a las {alerta.strftime('%H:%M')} hs."
        )
    except Exception as e:
        await update.message.reply_text(f"❌ Error al procesar: {e}")

async def revisar_vencimientos(context: ContextTypes.DEFAULT_TYPE):
    registros = ws.get_all_records()
    ahora = datetime.now()
    for idx, row in enumerate(registros, start=2):
        if row["Estado"] in ["Por pedir", "Esperando"] and row["Alertado"] == "NO":
            try:
                dt_alerta = datetime.strptime(str(row["Hora_Alerta"]), "%Y-%m-%d %H:%M")
                if ahora >= dt_alerta:
                    await context.bot.send_message(
                        chat_id=TU_CHAT_ID,
                        text=(
                            f"⏰ *¿Te contestaron la cotización?*\n\n"
                            f"🆔 *{row['ID']}* — *{row['Cliente']}*\n"
                            f"📦 {row['Detalle']}\n"
                            f"👉 Derivado a: _{row['Derivado_A']}_\n\n"
                            f"Entrá al tablero para pasarla o posponer 1 hora."
                        ),
                        parse_mode="Markdown"
                    )
                    ws.update_cell(idx, 10, "SI")  # Marca Alertado = SI
                    ws.update_cell(idx, 9, "rosa") # Pinta la tarjeta en rosa
            except Exception:
                continue

def main():
    app = Application.builder().token(TELEGRAM_TOKEN).build()
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, recibir_mensaje))
    # Revisa vencimientos cada 10 minutos (600 segundos)
    app.job_queue.run_repeating(revisar_vencimientos, interval=600, first=15)
    print("🤖 Bot de Cotizaciones activo...")
    app.run_polling()

if __name__ == "__main__":
    main()
