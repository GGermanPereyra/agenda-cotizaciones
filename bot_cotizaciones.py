import os
import re
import json
import threading
from datetime import datetime, timedelta, timezone
from flask import Flask, request
import telebot
import gspread
from google.oauth2.service_account import Credentials
from google import genai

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


def procesar_reporte_logincor(texto):
    """Detecta un REPORTE GERMÁN y carga cada ítem como fila separada en Google Sheets."""
    lineas = texto.splitlines()
    estado_actual = "Por Cotizar"
    ahora = ahora_arg()
    fecha_str = ahora.strftime("%Y-%m-%d %H:%M")
    rec_default = (ahora + timedelta(hours=2)).strftime("%Y-%m-%d %H:%M")
    filas_nuevas = []
    contador = 0

    for linea in lineas:
        l = linea.strip()
        if "PEDIDOS SIN COTIZAR" in l.upper():
            estado_actual = "Por Cotizar"
            continue
        if "PARA REFLOTAR" in l.upper():
            estado_actual = "Seguimiento"
            continue
        if "SEGUIMIENTOS AGENDADOS" in l.upper() or "EN CURSO" in l.upper():
            estado_actual = None
            continue

        if not estado_actual or not l.startswith("•"):
            continue

        contenido = l.lstrip("•").strip()
        # Buscar teléfono (+549...)
        m_tel = re.search(r"(\+?\d{10,15})", contenido)
        telefono = m_tel.group(1) if m_tel else ""

        # Separar partes por "—" (raya larga)
        partes_raya = [p.strip() for p in contenido.split("—")]
        izquierda = partes_raya[0] if len(partes_raya) > 0 else contenido
        ruta = partes_raya[1] if len(partes_raya) > 1 else "Sin ruta"
        antiguedad = partes_raya[2] if len(partes_raya) > 2 else ""

        # Separar cliente y monto opcional por "|"
        partes_pipe = [p.strip() for p in izquierda.split("|")]
        cliente_partes = []
        monto = ""
        for p in partes_pipe:
            if telefono and telefono in p:
                continue
            if p.startswith("$"):
                monto = p
            elif p:
                cliente_partes.append(p)
        cliente = " | ".join(cliente_partes).strip() or "Sin especificar"

        contador += 1
        nuevo_id = f"{ahora.strftime('%Y%m%d%H%M%S')}{contador:02d}"
        nota = f"Importado de reporte ({antiguedad})" if antiguedad else "Importado de reporte"

        filas_nuevas.append([
            nuevo_id,
            fecha_str,
            cliente,
            telefono,
            ruta,
            estado_actual,
            rec_default,
            monto,
            nota,
        ])

    if not filas_nuevas:
        bot.send_message(TU_CHAT_ID, "⚠️ No encontré pedidos con formato `•` para importar.", parse_mode="Markdown")
        return False

    try:
        ws = conectar_hoja()
        # Evitar duplicar teléfonos ya cargados en estado abierto
        existentes = ws.get_all_records()
        tels_abiertos = {
            "".join(filter(str.isdigit, str(r.get("Telefono", ""))))
            for r in existentes
            if r.get("Estado") in ["Por Cotizar", "Cotizado", "Seguimiento"]
        }

        a_insertar = []
        omitidos = 0
        for f in filas_nuevas:
            tel_limpio = "".join(filter(str.isdigit, f[3]))
            if tel_limpio and tel_limpio in tels_abiertos:
                omitidos += 1
            else:
                a_insertar.append(f)
                if tel_limpio:
                    tels_abiertos.add(tel_limpio)

        if a_insertar:
            ws.append_rows(a_insertar)

        bot.send_message(
            TU_CHAT_ID,
            f"📋 *Reporte procesado*\n"
            f"✅ Cargados nuevos: *{len(a_insertar)}*\n"
            f"⏭️ Omitidos (ya estaban cargados): *{omitidos}*\n\n"
            f"Tocá *Actualizar* en tu tablero de Streamlit para ver la cuadrícula.",
            parse_mode="Markdown",
        )
        return True
    except Exception as e:
        bot.send_message(TU_CHAT_ID, f"⚠️ Error al guardar el reporte en Sheets:\n`{e}`", parse_mode="Markdown")
        return False


def respaldo_extraccion(texto_mensaje):
    cliente = "Sin especificar"
    telefono = ""
    cuerpo = texto_mensaje.strip()

    if cuerpo.startswith("Cliente:") and " - " in cuerpo:
        encabezado, cuerpo = cuerpo.split(" - ", 1)
        cliente = encabezado.replace("Cliente:", "").strip()

    digitos = "".join(filter(str.isdigit, cliente))
    if len(digitos) >= 8:
        telefono = digitos

    return {
        "cliente": cliente or "Sin especificar",
        "telefono": telefono,
        "ruta_carga": cuerpo[:120],
        "notas": cuerpo,
    }


def extraer_datos_cotizacion(texto_mensaje):
    ahora = ahora_arg()
    recordatorio_default = (ahora + timedelta(hours=2)).strftime("%Y-%m-%d %H:%M")
    base = respaldo_extraccion(texto_mensaje)

    if not client_ia:
        base["recordatorio"] = recordatorio_default
        return base

    prompt = f"""
    Sos el asistente comercial de Logincor (transporte de cargas generales en Córdoba, Argentina).
    Analizá el siguiente mensaje de solicitud de cotización y devolvé ÚNICAMENTE un JSON válido (sin markdown) con estas claves exactas:
    - "cliente": nombre o empresa del cliente (si dice "Cliente: X - ...", extraé X).
    - "telefono": número de teléfono si aparece en el título o mensaje (solo dígitos, o vacío "" si no hay).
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
        tel_ia = "".join(filter(str.isdigit, str(datos.get("telefono", ""))))
        return {
            "cliente": str(datos.get("cliente") or base["cliente"]).strip(),
            "telefono": tel_ia or base["telefono"],
            "ruta_carga": str(datos.get("ruta_carga") or base["ruta_carga"]).strip(),
            "notas": str(datos.get("notas") or base["notas"]).strip(),
            "recordatorio": recordatorio_default,
        }
    except Exception:
        base["recordatorio"] = recordatorio_default
        return base


def guardar_y_notificar(texto):
    # Si es un reporte masivo, lo procesa por lotes en lugar de un solo pedido
    if "REPORTE GERMÁN" in texto.upper() or "PEDIDOS SIN COTIZAR:" in texto.upper():
        return procesar_reporte_logincor(texto)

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
            f"📱 *Tel:* {datos['telefono'] or 'Sin especificar'}\n"
            f"🚚 *Ruta/Carga:* {datos['ruta_carga']}\n"
            f"📝 *Notas:* {datos['notas']}\n"
            f"⏰ *Recordatorio:* {datos['recordatorio']}"
        )
        bot.send_message(TU_CHAT_ID, resumen, parse_mode="Markdown")
        return True
    except Exception as e:
        bot.send_message(
            TU_CHAT_ID,
            f"⚠️ Llegó el pedido de *{datos['cliente']}*, pero falló al guardar en Google Sheets:\n`{e}`",
            parse_mode="Markdown",
        )
        return False


@app.route("/")
def health_check():
    return "Agenda Cotizaciones Logincor activa", 200


@app.route("/webhook", methods=["GET", "POST"])
def recibir_macrodroid():
    texto = request.args.get("text") or request.form.get("text") or ""
    if not texto.strip():
        return "Falta parametro text", 400
    threading.Thread(target=guardar_y_notificar, args=(texto,), daemon=True).start()
    return "OK", 200


@bot.message_handler(commands=["start", "help"])
def bienvenida(message):
    if str(message.chat.id) not in CHATS_PERMITIDOS:
        return
    bot.send_message(
        TU_CHAT_ID,
        "🚛 *Agenda Cotizaciones Logincor* conectada.\n"
        "Podés reenviarme un pedido individual o el *REPORTE GERMÁN* completo para cargarlo en lote.",
        parse_mode="Markdown",
    )


@bot.message_handler(func=lambda message: True)
def procesar_cotizacion(message):
    if str(message.chat.id) not in CHATS_PERMITIDOS:
        return
    texto = message.text or ""
    if texto.strip():
        guardar_y_notificar(texto)


def iniciar_bot():
    bot.infinity_polling(timeout=60, long_polling_timeout=60)


if __name__ == "__main__":
    hilo_bot = threading.Thread(target=iniciar_bot, daemon=True)
    hilo_bot.start()
    puerto = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=puerto)
