
import os
import uuid
import hashlib
import secrets
import smtplib
import ssl
import bcrypt

from pathlib import Path
from datetime import datetime, timedelta
from email.message import EmailMessage

from dotenv import load_dotenv

from flask import (
    Blueprint,
    request,
    session,
    redirect,
    render_template_string,
    current_app
)

from MVC.models.config.database import conectar_bd


# =====================================================
# CONFIGURACIÓN
# =====================================================

BASE_DIR = Path(__file__).resolve().parents[2]
load_dotenv(BASE_DIR / ".env", override=True)

auth = Blueprint("auth", __name__)


# =====================================================
# INICIO DE SESIÓN
# =====================================================

@auth.route("/login", methods=["POST"])
def login():

    correo = request.form.get("correo", "").strip()
    password = request.form.get("password", "")

    if not correo or not password:
        return "Debes ingresar el correo y la contraseña.", 400

    conexion = None
    cursor = None

    try:
        conexion = conectar_bd()
        cursor = conexion.cursor(dictionary=True)

        cursor.execute(
            """
            SELECT id, nombre, correo, password, rol
            FROM usuarios
            WHERE correo = %s
            LIMIT 1
            """,
            (correo,)
        )

        usuario = cursor.fetchone()

        if not usuario:
            return redirect("/login.html?error=credenciales")

        hash_guardado = usuario["password"]

        if isinstance(hash_guardado, str):
            hash_guardado = hash_guardado.encode("utf-8")

        if hash_guardado.startswith(b"$2y$"):
            hash_guardado = b"$2b$" + hash_guardado[4:]

        try:
            contraseña_valida = bcrypt.checkpw(
                password.encode("utf-8"),
                hash_guardado
            )
        except (ValueError, TypeError):
            contraseña_valida = False

        if not contraseña_valida:
            return redirect("/login.html?error=credenciales")

        session.clear()

        session["usuario_id"] = usuario["id"]
        session["usuario_nombre"] = usuario["nombre"]
        session["usuario_correo"] = usuario["correo"]

        rol = (usuario["rol"] or "").strip().lower()
        session["usuario_rol"] = rol

        if rol in ("admin", "administrador"):
            return redirect("/admin_lobby")

        return redirect("/panel_usuario")

    except Exception:

        current_app.logger.exception(
            "Error durante el inicio de sesión"
        )

        return "Ocurrió un error al iniciar sesión.", 500

    finally:

        if cursor is not None:
            cursor.close()

        if conexion is not None and conexion.is_connected():
            conexion.close()


# =====================================================
# REGISTRO
# =====================================================

@auth.route("/registro", methods=["POST"])
def registro():

    nombre = request.form.get("nombre", "").strip()
    correo = request.form.get("correo", "").strip()
    identificacion = request.form.get("identificacion", "").strip()
    password = request.form.get("password", "")

    if not nombre or not correo or not identificacion or not password:
        return "Todos los campos son obligatorios. <a href='/registro.html'>Volver</a>", 400

    if "@" not in correo or "." not in correo.split("@")[-1]:
        return "El correo electrónico no es válido. <a href='/registro.html'>Volver</a>", 400

    password_segura = bcrypt.hashpw(
        password.encode("utf-8"),
        bcrypt.gensalt()
    ).decode("utf-8")

    conexion = None
    cursor = None

    try:
        conexion = conectar_bd()
        cursor = conexion.cursor()

        cursor.execute(
            """
            INSERT INTO usuarios
            (nombre, correo, identificacion, password)
            VALUES (%s, %s, %s, %s)
            """,
            (nombre, correo, identificacion, password_segura)
        )

        conexion.commit()

        return """
        <!DOCTYPE html>
        <html lang="es">
        <head>
            <meta charset="UTF-8">
            <meta name="viewport" content="width=device-width, initial-scale=1.0">
            <title>Registro exitoso - Transiweb</title>
            <link rel="stylesheet" href="/vista/style/styles.css">
        </head>
        <body>
            <main class="mensaje-registro">
                <div class="tarjeta-mensaje">
                    <div class="icono-exito">&#10003;</div>
                    <h2>¡Cuenta creada!</h2>
                    <p>
                        Tu cuenta de Transiweb se creó correctamente.
                        Ya puedes iniciar sesión.
                    </p>
                    <a href="/login.html" class="btn-primary">
                        Iniciar sesión
                    </a>
                </div>
            </main>
        </body>
        </html>
        """

    except Exception as error:

        if conexion is not None:
            conexion.rollback()

        if getattr(error, "errno", None) == 1062:
            return """
            <div class="tarjeta-mensaje">
                <h2>Usuario ya registrado</h2>
                <p>El correo o la identificación ya existen.</p>
                <a href="/registro.html" class="btn-primary">
                    Volver al registro
                </a>
            </div>
            """, 409

        current_app.logger.exception("Error durante el registro")

        return "No se pudo registrar la cuenta. Verifica la tabla usuarios.", 500

    finally:

        if cursor is not None:
            cursor.close()

        if conexion is not None and conexion.is_connected():
            conexion.close()


# =====================================================
# CERRAR SESIÓN
# =====================================================

@auth.route("/cerrar_sesion")
def cerrar_sesion():

    session.clear()

    return redirect("/login.html")



# =====================================================
# ENVÍO DE CORREOS - DISEÑO PROFESIONAL TRANSIWEB
# =====================================================

from html import escape


def _plantilla_correo(titulo, descripcion, codigo=None, aviso=None):

    codigo_html = ""

    if codigo:
        codigo_html = f"""
        <div style="
            margin: 28px 0;
            padding: 22px;
            background-color: #F2F4F7;
            border: 1px solid #dce3e9;
            border-radius: 12px;
            text-align: center;
        ">
            <p style="
                margin: 0 0 12px;
                color: #64748b;
                font-size: 13px;
                font-weight: bold;
                letter-spacing: 1px;
            ">
                TU CÓDIGO DE VERIFICACIÓN
            </p>

            <div style="
                color: #227F87;
                font-size: 36px;
                font-weight: bold;
                letter-spacing: 9px;
            ">
                {escape(str(codigo))}
            </div>
        </div>
        """

    aviso_html = ""

    if aviso:
        aviso_html = f"""
        <div style="
            margin-top: 20px;
            padding: 14px;
            background-color: #fff8e8;
            border-left: 4px solid #FFB627;
            border-radius: 6px;
            color: #66501b;
            font-size: 13px;
            line-height: 1.6;
        ">
            {escape(aviso)}
        </div>
        """

    return f"""
    <!DOCTYPE html>
    <html lang="es">
    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <title>{escape(titulo)} | Transiweb</title>
    </head>

    <body style="
        margin: 0;
        padding: 30px 12px;
        background-color: #F2F4F7;
        font-family: Arial, Helvetica, sans-serif;
    ">

        <div style="
            max-width: 560px;
            margin: 0 auto;
            background-color: #ffffff;
            border-radius: 14px;
            overflow: hidden;
            border: 1px solid #e2e8f0;
        ">

            <!-- ENCABEZADO -->

            <div style="
                padding: 27px 20px;
                background-color: #227F87;
                text-align: center;
                border-bottom: 5px solid #FFB627;
            ">
                <div style="
                    color: #ffffff;
                    font-size: 27px;
                    font-weight: bold;
                    letter-spacing: 2px;
                ">
                    TRANSIWEB
                </div>

                <p style="
                    margin: 8px 0 0;
                    color: #cbd5e1;
                    font-size: 12px;
                    letter-spacing: 1px;
                ">
                    TU RUTA, EN TIEMPO REAL
                </p>
            </div>

            <!-- CONTENIDO -->

            <div style="padding: 35px 30px;">

                <div style="
                    width: 54px;
                    height: 5px;
                    background-color: #16223F;
                    border-radius: 5px;
                    margin-bottom: 20px;
                "></div>

                <h1 style="
                    margin: 0 0 17px;
                    color: #16223F;
                    font-size: 23px;
                ">
                    {escape(titulo)}
                </h1>

                <p style="
                    margin: 0;
                    color: #475569;
                    font-size: 15px;
                    line-height: 1.8;
                ">
                    {escape(descripcion)}
                </p>

                {codigo_html}

                {aviso_html}

                <p style="
                    margin: 28px 0 0;
                    color: #475569;
                    font-size: 14px;
                    line-height: 1.7;
                ">
                    Gracias por utilizar los servicios de
                    <strong style="color: #227F87;">Transiweb</strong>.
                </p>

            </div>

            <!-- PIE DE PÁGINA -->

            <div style="
                padding: 20px;
                background-color: #F2F4F7;
                text-align: center;
                border-top: 1px solid #e2e8f0;
            ">
                <p style="
                    margin: 0 0 7px;
                    color: #16223F;
                    font-size: 13px;
                    font-weight: bold;
                ">
                    TRANSIWEB
                </p>

                <p style="
                    margin: 0;
                    color: #64748b;
                    font-size: 11px;
                    line-height: 1.6;
                ">
                    Mensaje automático del sistema.<br>
                    Por favor, no respondas a este correo.
                </p>

                <p style="
                    margin: 12px 0 0;
                    color: #94a3b8;
                    font-size: 10px;
                ">
                    © Transiweb - Todos los derechos reservados.
                </p>
            </div>

        </div>

    </body>
    </html>
    """


def _enviar_correo(destinatario, asunto, contenido, contenido_html=None):

    correo_emisor = os.environ.get("TRANSIWEB_EMAIL")
    clave_emisor = os.environ.get("TRANSIWEB_EMAIL_PASSWORD")

    if not correo_emisor or not clave_emisor:
        raise RuntimeError(
            "Faltan las variables de configuración de Gmail."
        )

    mensaje = EmailMessage()

    mensaje["Subject"] = asunto
    mensaje["From"] = correo_emisor
    mensaje["To"] = destinatario

    # Versión de texto para clientes que no muestran HTML.
    mensaje.set_content(contenido)

    # Versión visual profesional.
    if contenido_html:
        mensaje.add_alternative(
            contenido_html,
            subtype="html"
        )

    contexto_ssl = ssl.create_default_context()

    with smtplib.SMTP_SSL(
        "smtp.gmail.com",
        465,
        timeout=30,
        context=contexto_ssl
    ) as servidor:

        servidor.login(correo_emisor, clave_emisor)
        servidor.send_message(mensaje)


# =====================================================
# CORREO CON CÓDIGO DE RECUPERACIÓN
# =====================================================

def _enviar_codigo_recuperacion(destinatario, codigo):

    contenido = f"""
Hola,

Recibimos una solicitud para recuperar tu contraseña de Transiweb.

Tu código de verificación es: {codigo}

Este código vence en 10 minutos y solo puede utilizarse una vez.

Si no solicitaste este código, puedes ignorar este mensaje.

Equipo Transiweb
"""

    contenido_html = _plantilla_correo(
        titulo="Recuperación de contraseña",
        descripcion=(
            "Recibimos una solicitud para recuperar tu contraseña. "
            "Utiliza el siguiente código para verificar tu identidad "
            "y continuar con el proceso."
        ),
        codigo=codigo,
        aviso=(
            "Este código vence en 10 minutos y solo puede utilizarse "
            "una vez. Si no solicitaste esta recuperación, ignora "
            "este mensaje."
        )
    )

    _enviar_correo(
        destinatario,
        "Código de recuperación - Transiweb",
        contenido,
        contenido_html
    )


# =====================================================
# CORREO DE CONFIRMACIÓN DE CONTRASEÑA
# =====================================================

def _enviar_confirmacion_password(destinatario):

    contenido = """
Hola,

Te confirmamos que la contraseña de tu cuenta de Transiweb
se cambió correctamente.

Si no realizaste este cambio, comunícate con el equipo de Transiweb.

Equipo Transiweb
"""

    contenido_html = _plantilla_correo(
        titulo="¡Contraseña actualizada!",
        descripcion=(
            "Te confirmamos que la contraseña de tu cuenta de "
            "Transiweb se cambió correctamente. Ya puedes iniciar "
            "sesión utilizando tu nueva contraseña."
        ),
        aviso=(
            "Si no realizaste este cambio, comunícate con el equipo "
            "de Transiweb para revisar la seguridad de tu cuenta."
        )
    )

    _enviar_correo(
        destinatario,
        "Contraseña actualizada - Transiweb",
        contenido,
        contenido_html
    )



# =====================================================
# LIMPIAR DATOS DE RECUPERACIÓN DE LA SESIÓN
# =====================================================

def _limpiar_sesion_recuperacion():

    session.pop("recuperacion_usuario_id", None)
    session.pop("recuperacion_correo", None)
    session.pop("recuperacion_registro_id", None)
    session.pop("recuperacion_verificada", None)
    session.pop("recuperacion_intentos", None)
    session.pop("recuperacion_reenvios", None)


# =====================================================
# GENERAR Y GUARDAR CÓDIGO
# =====================================================

def _crear_codigo_recuperacion(usuario_id, correo):

    codigo = f"{secrets.randbelow(1000000):06d}"

    codigo_hash = hashlib.sha256(
        codigo.encode("utf-8")
    ).hexdigest()

    referencia = uuid.uuid4().hex

    conexion = None
    cursor = None
    registro_id = None

    try:
        conexion = conectar_bd()
        cursor = conexion.cursor()

        cursor.execute(
            """
            UPDATE password_reset_tokens
            SET used_at = NOW()
            WHERE usuario_id = %s
              AND used_at IS NULL
            """,
            (usuario_id,)
        )

        cursor.execute(
            """
            INSERT INTO password_reset_tokens
            (
                usuario_id,
                token,
                expiracion,
                token_hash,
                expires_at
            )
            VALUES (
                %s,
                %s,
                DATE_ADD(NOW(), INTERVAL 10 MINUTE),
                %s,
                DATE_ADD(NOW(), INTERVAL 10 MINUTE)
            )
            """,
            (
                usuario_id,
                referencia,
                codigo_hash
            )
        )

        registro_id = cursor.lastrowid

        conexion.commit()

    except Exception:

        if conexion is not None:
            conexion.rollback()

        current_app.logger.exception(
            "Error al guardar el código de recuperación"
        )

        raise

    finally:

        if cursor is not None:
            cursor.close()

        if conexion is not None and conexion.is_connected():
            conexion.close()

    try:

        _enviar_codigo_recuperacion(correo, codigo)

    except Exception:

        current_app.logger.exception(
            "No se pudo enviar el código de recuperación"
        )

        conexion = None
        cursor = None

        try:
            conexion = conectar_bd()
            cursor = conexion.cursor()

            cursor.execute(
                """
                UPDATE password_reset_tokens
                SET used_at = NOW()
                WHERE id = %s
                """,
                (registro_id,)
            )

            conexion.commit()

        except Exception:

            if conexion is not None:
                conexion.rollback()

            current_app.logger.exception(
                "No se pudo invalidar el código"
            )

        finally:

            if cursor is not None:
                cursor.close()

            if conexion is not None and conexion.is_connected():
                conexion.close()

        raise

    return registro_id


# =====================================================
# PÁGINA DE RECUPERACIÓN
# =====================================================

def _pagina_recuperacion(etapa, mensaje="", correo=""):

    return render_template_string("""
    <!DOCTYPE html>
    <html lang="es">

    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">

        <title>Recuperar contraseña | Transiweb</title>

        <style>

            * {
                box-sizing: border-box;
            }

            body {
                margin: 0;
                min-height: 100vh;
                display: flex;
                align-items: center;
                justify-content: center;
                padding: 20px;
                font-family: Arial, sans-serif;
                background: linear-gradient(135deg, #16223F, #227F87);
            }

            .contenedor {
                width: 100%;
                max-width: 440px;
                padding: 40px 35px;
                background: white;
                border-radius: 18px;
                box-shadow: 0 15px 40px rgba(0,0,0,0.2);
                text-align: center;
            }

            .logo {
                color: #227F87;
                font-size: 28px;
                font-weight: bold;
                margin-bottom: 25px;
            }

            .icono {
                width: 70px;
                height: 70px;
                margin: 0 auto 20px;
                display: flex;
                align-items: center;
                justify-content: center;
                border-radius: 50%;
                background: #e0f2f1;
                color: #227F87;
                font-size: 32px;
            }

            h2 {
                color: #16223F;
                margin-bottom: 12px;
            }

            .descripcion {
                color: #64748b;
                font-size: 14px;
                line-height: 1.6;
                margin-bottom: 25px;
            }

            input {
                width: 100%;
                padding: 14px;
                margin-bottom: 16px;
                border: 1px solid #cbd5e1;
                border-radius: 9px;
                font-size: 15px;
                outline: none;
            }

            input:focus {
                border-color: #227F87;
                box-shadow: 0 0 0 3px rgba(34,127,135,0.15);
            }

            button {
                width: 100%;
                padding: 14px;
                border: none;
                border-radius: 9px;
                background: #227F87;
                color: white;
                font-size: 16px;
                font-weight: bold;
                cursor: pointer;
                transition: 0.3s;
            }

            button:hover {
                background: #1b686f;
            }

            .mensaje {
                padding: 12px;
                margin-bottom: 18px;
                border-radius: 8px;
                background: #f1f5f9;
                color: #334155;
                font-size: 14px;
                line-height: 1.5;
            }

            .volver {
                display: inline-block;
                margin-top: 24px;
                color: #227F87;
                text-decoration: none;
                font-size: 14px;
                font-weight: bold;
            }

            .volver:hover {
                text-decoration: underline;
            }

            .secundario {
                margin-top: 15px;
                background: transparent;
                color: #227F87;
                border: 1px solid #227F87;
            }

            .secundario:hover {
                background: #e0f2f1;
                color: #16223F;
            }

        </style>
    </head>

    <body>

        <div class="contenedor">

            <div class="logo">TRANSIWEB</div>

            {% if etapa == "exito" %}

                <div class="icono">✓</div>

                <h2>¡Contraseña actualizada!</h2>

                <p class="descripcion">
                    Tu contraseña se cambió correctamente.
                    Ya puedes ingresar a tu cuenta con tu nueva contraseña.
                </p>

                {% if mensaje %}
                    <div class="mensaje">{{ mensaje }}</div>
                {% endif %}

                <a href="/login.html" class="volver">
                    Ir al inicio de sesión
                </a>

            {% elif etapa == "codigo" %}

                <div class="icono">✉</div>

                <h2>Verificar correo</h2>

                <p class="descripcion">
                    Si el correo pertenece a una cuenta registrada,
                    recibirás un código de verificación.
                    Ingrésalo para continuar.
                </p>

                {% if mensaje %}
                    <div class="mensaje">{{ mensaje }}</div>
                {% endif %}

                <form method="POST">

                    <input type="hidden" name="accion" value="verificar_codigo">

                    <input
                        type="text"
                        name="codigo"
                        placeholder="Código de 6 dígitos"
                        inputmode="numeric"
                        pattern="[0-9]{6}"
                        maxlength="6"
                        required
                    >

                    <button type="submit">
                        Verificar código
                    </button>

                </form>

                <form method="POST">

                    <input type="hidden" name="accion" value="reenviar_codigo">

                    <button type="submit" class="secundario">
                        Enviar otro código
                    </button>

                </form>

            {% elif etapa == "password" %}

                <div class="icono">🔒</div>

                <h2>Nueva contraseña</h2>

                <p class="descripcion">
                    Verificación correcta. Ahora puedes crear
                    una nueva contraseña para tu cuenta.
                </p>

                {% if mensaje %}
                    <div class="mensaje">{{ mensaje }}</div>
                {% endif %}

                <form method="POST">

                    <input type="hidden" name="accion" value="cambiar_password">

                    <input
                        type="password"
                        name="password"
                        placeholder="Nueva contraseña"
                        minlength="8"
                        required
                    >

                    <input
                        type="password"
                        name="confirmar_password"
                        placeholder="Confirmar nueva contraseña"
                        minlength="8"
                        required
                    >

                    <button type="submit">
                        Cambiar contraseña
                    </button>

                </form>

            {% else %}

                <div class="icono">✉</div>

                <h2>¿Olvidaste tu contraseña?</h2>

                <p class="descripcion">
                    Ingresa el correo electrónico asociado a tu cuenta.
                    Te enviaremos un código para verificar tu identidad.
                </p>

                {% if mensaje %}
                    <div class="mensaje">{{ mensaje }}</div>
                {% endif %}

                <form method="POST">

                    <input type="hidden" name="accion" value="solicitar_codigo">

                    <input
                        type="email"
                        name="correo"
                        placeholder="Ingresa tu correo electrónico"
                        value="{{ correo }}"
                        required
                    >

                    <button type="submit">
                        Enviar código de verificación
                    </button>

                </form>

            {% endif %}

            {% if etapa != "exito" %}

                <a href="/login.html" class="volver">
                    Volver al inicio de sesión
                </a>

            {% endif %}

        </div>

    </body>
    </html>
    """, etapa=etapa, mensaje=mensaje, correo=correo)


# =====================================================
# RECUPERAR CONTRASEÑA
# =====================================================

@auth.route("/recuperar_password", methods=["GET", "POST"])
def recuperar_password():

    if request.method == "GET":

        _limpiar_sesion_recuperacion()

        return _pagina_recuperacion("correo")

    accion = request.form.get("accion", "").strip()

    # -----------------------------------------
    # SOLICITAR CÓDIGO
    # -----------------------------------------

    if accion == "solicitar_codigo":

        correo = request.form.get("correo", "").strip().lower()

        if not correo:

            return _pagina_recuperacion(
                "correo",
                "Debes ingresar tu correo electrónico."
            ), 400

        conexion = None
        cursor = None

        try:
            conexion = conectar_bd()
            cursor = conexion.cursor(dictionary=True)

            cursor.execute(
                """
                SELECT id, correo
                FROM usuarios
                WHERE correo = %s
                LIMIT 1
                """,
                (correo,)
            )

            usuario = cursor.fetchone()

        except Exception:

            current_app.logger.exception(
                "Error al buscar el usuario"
            )

            return _pagina_recuperacion(
                "correo",
                "No se pudo procesar la solicitud. Inténtalo más tarde."
            ), 500

        finally:

            if cursor is not None:
                cursor.close()

            if conexion is not None and conexion.is_connected():
                conexion.close()

        if not usuario:

            return _pagina_recuperacion(
                "correo",
                "Si el correo pertenece a una cuenta registrada, "
                "recibirás un código de verificación."
            )

        try:

            registro_id = _crear_codigo_recuperacion(
                usuario["id"],
                usuario["correo"]
            )

        except Exception:

            return _pagina_recuperacion(
                "correo",
                "No se pudo enviar el correo. Revisa la configuración de Gmail."
            ), 500

        _limpiar_sesion_recuperacion()

        session["recuperacion_usuario_id"] = usuario["id"]
        session["recuperacion_correo"] = usuario["correo"]
        session["recuperacion_registro_id"] = registro_id
        session["recuperacion_verificada"] = False
        session["recuperacion_intentos"] = 0
        session["recuperacion_reenvios"] = 0

        return _pagina_recuperacion(
            "codigo",
            "Si el correo pertenece a una cuenta registrada, "
            "recibirás un código de verificación."
        )

    # -----------------------------------------
    # REENVIAR CÓDIGO
    # -----------------------------------------

    if accion == "reenviar_codigo":

        usuario_id = session.get("recuperacion_usuario_id")
        correo = session.get("recuperacion_correo")

        if not usuario_id or not correo:

            _limpiar_sesion_recuperacion()

            return _pagina_recuperacion(
                "correo",
                "La solicitud venció. Ingresa nuevamente tu correo."
            )

        reenvios = session.get("recuperacion_reenvios", 0)

        if reenvios >= 3:

            _limpiar_sesion_recuperacion()

            return _pagina_recuperacion(
                "correo",
                "Alcanzaste el límite de reenvíos. "
                "Inicia nuevamente el proceso."
            )

        try:

            registro_id = _crear_codigo_recuperacion(
                usuario_id,
                correo
            )

        except Exception:

            current_app.logger.exception(
                "Error al reenviar el código"
            )

            return _pagina_recuperacion(
                "codigo",
                "No se pudo enviar otro código. Inténtalo más tarde."
            ), 500

        session["recuperacion_registro_id"] = registro_id
        session["recuperacion_intentos"] = 0
        session["recuperacion_verificada"] = False
        session["recuperacion_reenvios"] = reenvios + 1

        return _pagina_recuperacion(
            "codigo",
            "Se envió un nuevo código a tu correo electrónico."
        )

    # -----------------------------------------
    # VERIFICAR CÓDIGO
    # -----------------------------------------

    if accion == "verificar_codigo":

        usuario_id = session.get("recuperacion_usuario_id")
        registro_id = session.get("recuperacion_registro_id")

        if not usuario_id or not registro_id:

            _limpiar_sesion_recuperacion()

            return _pagina_recuperacion(
                "correo",
                "La solicitud venció. Ingresa nuevamente tu correo."
            )

        codigo = request.form.get("codigo", "").strip()

        if not codigo.isdigit() or len(codigo) != 6:

            return _pagina_recuperacion(
                "codigo",
                "Debes ingresar un código válido de 6 dígitos."
            ), 400

        intentos = session.get("recuperacion_intentos", 0)

        if intentos >= 5:

            _limpiar_sesion_recuperacion()

            return _pagina_recuperacion(
                "correo",
                "Se alcanzó el límite de intentos. Solicita un código nuevo."
            )

        codigo_hash = hashlib.sha256(
            codigo.encode("utf-8")
        ).hexdigest()

        conexion = None
        cursor = None

        try:
            conexion = conectar_bd()
            cursor = conexion.cursor(dictionary=True)

            cursor.execute(
                """
                SELECT id
                FROM password_reset_tokens
                WHERE id = %s
                  AND usuario_id = %s
                  AND token_hash = %s
                  AND used_at IS NULL
                  AND expiracion > NOW()
                  AND expires_at > NOW()
                LIMIT 1
                """,
                (
                    registro_id,
                    usuario_id,
                    codigo_hash
                )
            )

            registro = cursor.fetchone()

        except Exception:

            current_app.logger.exception(
                "Error al verificar el código"
            )

            return _pagina_recuperacion(
                "codigo",
                "No se pudo verificar el código. Inténtalo nuevamente."
            ), 500

        finally:

            if cursor is not None:
                cursor.close()

            if conexion is not None and conexion.is_connected():
                conexion.close()

        if not registro:

            session["recuperacion_intentos"] = intentos + 1

            return _pagina_recuperacion(
                "codigo",
                "El código es incorrecto o ha vencido. "
                "Verifica e inténtalo nuevamente."
            ), 400

        session["recuperacion_verificada"] = True

        return _pagina_recuperacion("password")

    # -----------------------------------------
    # CAMBIAR CONTRASEÑA
    # -----------------------------------------

    if accion == "cambiar_password":

        usuario_id = session.get("recuperacion_usuario_id")
        registro_id = session.get("recuperacion_registro_id")
        correo = session.get("recuperacion_correo")

        if (
            not usuario_id
            or not registro_id
            or not correo
            or not session.get("recuperacion_verificada")
        ):

            _limpiar_sesion_recuperacion()

            return _pagina_recuperacion(
                "correo",
                "Debes verificar tu correo antes de cambiar la contraseña."
            ), 403

        password = request.form.get("password", "")
        confirmar = request.form.get("confirmar_password", "")

        if len(password) < 8:

            return _pagina_recuperacion(
                "password",
                "La contraseña debe tener al menos 8 caracteres."
            ), 400

        if password != confirmar:

            return _pagina_recuperacion(
                "password",
                "Las contraseñas no coinciden."
            ), 400

        password_segura = bcrypt.hashpw(
            password.encode("utf-8"),
            bcrypt.gensalt()
        ).decode("utf-8")

        conexion = None
        cursor = None

        try:
            conexion = conectar_bd()
            cursor = conexion.cursor(dictionary=True)

            conexion.start_transaction()

            cursor.execute(
                """
                SELECT id
                FROM password_reset_tokens
                WHERE id = %s
                  AND usuario_id = %s
                  AND used_at IS NULL
                  AND expiracion > NOW()
                  AND expires_at > NOW()
                LIMIT 1
                FOR UPDATE
                """,
                (registro_id, usuario_id)
            )

            registro = cursor.fetchone()

            if not registro:

                conexion.rollback()

                _limpiar_sesion_recuperacion()

                return _pagina_recuperacion(
                    "correo",
                    "El código venció o ya fue utilizado. "
                    "Solicita uno nuevo."
                ), 400

            cursor.execute(
                """
                UPDATE usuarios
                SET password = %s
                WHERE id = %s
                """,
                (password_segura, usuario_id)
            )

            cursor.execute(
                """
                UPDATE password_reset_tokens
                SET used_at = NOW()
                WHERE usuario_id = %s
                  AND used_at IS NULL
                """,
                (usuario_id,)
            )

            conexion.commit()

        except Exception:

            if conexion is not None:
                conexion.rollback()

            current_app.logger.exception(
                "Error al cambiar la contraseña"
            )

            return _pagina_recuperacion(
                "password",
                "No se pudo cambiar la contraseña. Inténtalo nuevamente."
            ), 500

        finally:

            if cursor is not None:
                cursor.close()

            if conexion is not None and conexion.is_connected():
                conexion.close()

        _limpiar_sesion_recuperacion()

        try:

            _enviar_confirmacion_password(correo)

            mensaje = (
                "También enviamos una notificación "
                "a tu correo electrónico."
            )

        except Exception:

            current_app.logger.exception(
                "No se pudo enviar la confirmación por correo"
            )

            mensaje = (
                "Tu contraseña cambió correctamente, "
                "pero no pudimos enviar el correo de confirmación."
            )

        return _pagina_recuperacion(
            "exito",
            mensaje
        )

    return _pagina_recuperacion(
        "correo",
        "La solicitud no es válida."
    ), 400
