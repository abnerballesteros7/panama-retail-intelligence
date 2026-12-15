import logging

import streamlit as st

from src.auth import _get_verified_auth_user, _load_authorized_profile, login
from src.supabase_client import get_supabase_client, get_supabase_recovery_client
from src.turnstile import show_turnstile


def _obtener_url_pri():
    """Return the production web app URL for Supabase Auth redirects."""
    configured = str(st.secrets.get("APP_URL", "") or "").strip()
    if not configured or "streamlit.app" in configured.lower():
        configured = "https://pri-web-app.abnerballesteros7.workers.dev/"
    return configured.rstrip("/") + "/"


_AUTH_CALLBACK_COMPONENT = st.components.v2.component(
    name="pri_auth_callback",
    html="<span aria-hidden='true'></span>",
    js="""
    export default function(component) {
        const { setTriggerValue } = component;
        const hash = window.location.hash || "";
        if (!hash.includes("access_token=")) return;

        try {
            const params = new URLSearchParams(hash.slice(1));
            const authType = params.get("type");
            const accessToken = params.get("access_token");
            const refreshToken = params.get("refresh_token");

            if (
                !["invite", "recovery", "magiclink"].includes(authType) ||
                !accessToken ||
                !refreshToken
            ) {
                return;
            }

            // Remove the fragment before sending credentials to Python.
            // Tokens travel through Streamlit's component channel, never URL query parameters.
            const cleanUrl = window.location.pathname + window.location.search;
            window.history.replaceState({}, document.title, cleanUrl);

            setTriggerValue("tokens", {
                access_token: accessToken,
                refresh_token: refreshToken,
                type: authType,
            });
        } catch (error) {
            console.error("No se pudo procesar el retorno de autenticación PRI.");
        }
    }
    """,
)


def _capturar_tokens_autenticacion():
    """Capture Supabase callback tokens without putting them in the request URL."""
    result = _AUTH_CALLBACK_COMPONENT(
        on_tokens_change=lambda: None,
        key="pri_auth_callback",
    )
    tokens = getattr(result, "tokens", None)
    return tokens if isinstance(tokens, dict) else None


def _limpiar_estado_autenticacion():
    for key in (
        "pri_auth_verified",
        "pri_auth_user_id",
        "pri_auth_email",
        "pri_auth_type",
        "pri_invite_verified",
        "pri_invite_user_id",
        "pri_invite_email",
        "pri_recovery_email",
        "pri_recovery_code_requested"
    ):
        st.session_state.pop(key, None)


def _procesar_enlace_autenticacion(callback_tokens=None):
    callback_type = (
        callback_tokens.get("type")
        if isinstance(callback_tokens, dict)
        else None
    )
    recovery_callback = (
        callback_type == "recovery"
        or st.query_params.get("pri_auth_type") == "recovery"
        or st.query_params.get("type") == "recovery"
    )
    # Recovery uses its own implicit-flow client so the callback does not
    # depend on a PKCE verifier stored in the browser session that requested it.
    supabase = (
        get_supabase_recovery_client()
        if recovery_callback
        else get_supabase_client()
    )

    if st.session_state.get("pri_auth_verified"):
        return True

    # Compatibilidad con una invitación que ya hubiera quedado validada
    # durante una sesión anterior de esta versión.
    if st.session_state.get("pri_invite_verified"):
        st.session_state["pri_auth_verified"] = True
        st.session_state["pri_auth_user_id"] = st.session_state.get(
            "pri_invite_user_id"
        )
        st.session_state["pri_auth_email"] = st.session_state.get(
            "pri_invite_email", ""
        )
        st.session_state["pri_auth_type"] = "invite"
        return True

    access_token = None
    refresh_token = None
    auth_type = None

    if isinstance(callback_tokens, dict):
        access_token = callback_tokens.get("access_token")
        refresh_token = callback_tokens.get("refresh_token")
        auth_type = callback_tokens.get("type")

    # Temporary compatibility for links issued by previous deployed versions.
    # New callbacks never place access or refresh tokens in the URL.
    if not access_token:
        access_token = st.query_params.get("pri_auth_access_token")
        refresh_token = st.query_params.get("pri_auth_refresh_token")
        auth_type = st.query_params.get("pri_auth_type")

    # Compatibility with the older invite parameter names.
    if not access_token:
        access_token = st.query_params.get("pri_invite_access_token")
        refresh_token = st.query_params.get("pri_invite_refresh_token")
        auth_type = st.query_params.get("pri_invite_type")

    token_hash = st.query_params.get("token_hash")
    query_type = st.query_params.get("type")
    code = st.query_params.get("code")

    try:
        if code:
            # Supabase PKCE devuelve ?code=... y requiere intercambiarlo
            # por una sesión autenticada antes de mostrar el formulario.
            respuesta = supabase.auth.exchange_code_for_session(code)
            tipo_validado = "recovery"
        elif (
            access_token
            and refresh_token
            and auth_type in ("invite", "recovery", "magiclink")
        ):
            respuesta = supabase.auth.set_session(
                access_token,
                refresh_token
            )
            tipo_validado = auth_type
            if auth_type == "magiclink":
                recovery_email = str(
                    st.session_state.get("pri_recovery_email", "")
                ).strip().lower()
                recovery_pending = bool(
                    st.session_state.get("pri_recovery_code_requested")
                )
                callback_email = str(
                    getattr(respuesta.user, "email", "") or ""
                ).strip().lower()
                if (
                    not recovery_pending
                    or not recovery_email
                    or callback_email != recovery_email
                ):
                    raise PermissionError(
                        "El enlace de acceso no corresponde a una recuperación solicitada en esta sesión."
                    )
                tipo_validado = "recovery"
        elif token_hash and query_type in ("invite", "recovery"):
            respuesta = supabase.auth.verify_otp({
                "token_hash": token_hash,
                "type": query_type
            })
            tipo_validado = query_type
        else:
            return False

        usuario = respuesta.user
        if not usuario:
            raise Exception("El enlace no devolvió una sesión válida.")

        # Bind the one-time link identity to the live Auth session before
        # allowing the password form to use that session.
        usuario = _get_verified_auth_user(supabase, str(usuario.id))

        st.session_state["pri_auth_verified"] = True
        st.session_state["pri_auth_user_id"] = str(usuario.id)
        st.session_state["pri_auth_email"] = usuario.email or ""
        st.session_state["pri_auth_type"] = tipo_validado

        # Los tokens ya se intercambiaron por una sesión de Supabase.
        st.query_params.clear()
        return True

    except Exception as error:
        print(f"Error al validar enlace de autenticación PRI: {error}")
        st.error(
            "El enlace no es válido, ya fue utilizado o ha expirado. "
            "Solicita un nuevo enlace desde PRI."
        )
        return True


def _mostrar_configuracion_password():
    tipo = st.session_state.get("pri_auth_type", "invite")
    supabase = (
        get_supabase_recovery_client()
        if tipo == "recovery"
        else get_supabase_client()
    )

    if tipo == "recovery":
        st.markdown("## Restablecer contraseña")
        st.markdown(
            "Verificamos tu código de recuperación. "
            "Ahora puedes crear una contraseña nueva."
        )
    else:
        st.markdown("## Bienvenido a PRI")
        st.markdown(
            "Tu invitación fue validada. Crea una contraseña segura "
            "para completar la activación de tu cuenta."
        )

    st.caption(
        f"Cuenta: {st.session_state.get('pri_auth_email', '')}"
    )

    with st.form("pri_configurar_password_form"):
        password = st.text_input(
            "Nueva contraseña",
            type="password"
        )
        confirmar = st.text_input(
            "Confirmar contraseña",
            type="password"
        )
        enviar = st.form_submit_button(
            "Guardar contraseña y acceder",
            use_container_width=True
        )

    if enviar:
        if len(password) < 10:
            st.warning(
                "La contraseña debe tener al menos 10 caracteres."
            )
        elif password != confirmar:
            st.warning("Las contraseñas no coinciden.")
        else:
            try:
                # Aplicar exactamente las mismas reglas de autorización
                # que se utilizan al iniciar y revalidar una sesión.
                usuario_id = st.session_state.get("pri_auth_user_id", "")
                auth_user = _get_verified_auth_user(supabase, usuario_id)
                perfil = _load_authorized_profile(supabase, str(auth_user.id))

                respuesta = supabase.auth.update_user({
                    "password": password
                })
                usuario = respuesta.user

                if not usuario:
                    raise Exception(
                        "Supabase no devolvió el usuario actualizado."
                    )
                if str(usuario.id) != str(auth_user.id):
                    raise PermissionError(
                        "La cuenta actualizada no coincide con la sesión verificada."
                    )

                # Keep the verified recovery session as the active client for
                # this Streamlit session; the regular PKCE client cannot adopt
                # implicit-grant tokens.
                if tipo == "recovery":
                    st.session_state["supabase_client"] = supabase

                st.session_state["user"] = {
                    "id": str(usuario.id),
                    "email": (
                        usuario.email
                        or st.session_state.get("pri_auth_email", "")
                    )
                }
                st.session_state["profile"] = perfil
                _limpiar_estado_autenticacion()

                st.success(
                    "Tu contraseña fue guardada. Bienvenido a PRI."
                )
                st.rerun()

            except Exception as error:
                print(
                    f"Error al guardar contraseña de autenticación PRI: {error}"
                )
                st.error(
                    "No se pudo guardar la contraseña. "
                    "Comprueba que la verificación siga vigente e "
                    "inténtalo nuevamente."
                )


def _reset_turnstile_after_attempt():
    """Force a fresh one-time Turnstile challenge on the next Streamlit run."""
    st.session_state["pri_turnstile_reset"] = (
        int(st.session_state.get("pri_turnstile_reset", 0)) + 1
    )


def _request_password_recovery(supabase, email, captcha_token):
    """Send a password recovery email only with a verified CAPTCHA token."""
    if not captcha_token:
        raise ValueError("Completa la verificación de seguridad.")
    supabase.auth.reset_password_for_email(
        email,
        options={
            "captcha_token": captcha_token,
            "redirect_to": _obtener_url_pri(),
        },
    )


def _mostrar_recuperacion_password(captcha_token=None):
    if not st.session_state.get("pri_recovery_code_requested"):
        st.markdown("### ¿Olvidaste tu contraseña?")
        st.caption(
            "Te enviaremos un código de verificación al correo asociado a tu cuenta."
        )

        with st.form("pri_solicitar_recuperacion_form"):
            correo = st.text_input(
                "Correo electrónico",
                placeholder="nombre@empresa.com"
            )
            solicitar = st.form_submit_button(
                "Enviar código de recuperación",
                use_container_width=True
            )

        if solicitar:
            correo_limpio = correo.strip().lower() if correo else ""
            if (
                not correo_limpio
                or "@" not in correo_limpio
                or "." not in correo_limpio.split("@")[-1]
            ):
                st.warning("Introduce un correo electrónico válido.")
                return

            if not captcha_token:
                st.warning(
                    "Completa la verificación de seguridad antes de solicitar el código."
                )
                return

            try:
                try:
                    supabase = get_supabase_recovery_client()
                except Exception:
                    logging.exception(
                        "PRI recovery diagnostic: failed to initialize "
                        "the Supabase recovery client."
                    )
                    raise

                try:
                    _request_password_recovery(
                        supabase,
                        correo_limpio,
                        captcha_token,
                    )
                except Exception:
                    logging.exception(
                        "PRI recovery diagnostic: Supabase Auth rejected "
                        "or could not process the recovery request."
                    )
                    raise

                st.session_state["pri_recovery_email"] = correo_limpio
                st.session_state["pri_recovery_code_requested"] = True
                _reset_turnstile_after_attempt()
                st.rerun()
            except Exception as error:
                error_text = str(error).lower()

                if "captcha" in error_text or "turnstile" in error_text:
                    feedback = (
                        "Cloudflare rechazó la verificación de seguridad. "
                        "No se envió ninguna solicitud de recuperación."
                    )
                elif "rate" in error_text or "too many" in error_text or "429" in error_text:
                    feedback = (
                        "Supabase limitó temporalmente las solicitudes de correo. "
                        "No solicites más códigos por ahora."
                    )
                elif "smtp" in error_text or "email" in error_text or "mail" in error_text:
                    feedback = (
                        "El servicio de correo de recuperación rechazó el envío. "
                        "El administrador debe revisar la configuración SMTP."
                    )
                elif "redirect" in error_text or "url" in error_text:
                    feedback = (
                        "La dirección de retorno de recuperación no es válida. "
                        "El administrador debe revisar APP_URL en Streamlit."
                    )
                else:
                    feedback = (
                        "PRI no pudo iniciar la recuperación por un error de "
                        "configuración o conexión. El detalle técnico quedó "
                        "registrado para diagnosticarlo."
                    )

                st.session_state["pri_recovery_feedback"] = feedback
                _reset_turnstile_after_attempt()
                st.rerun()
        return

    correo_guardado = st.session_state.get("pri_recovery_email", "")
    st.markdown("### Verificar código de recuperación")
    st.caption(
        f"Introduce el código que enviamos a {correo_guardado}."
    )

    with st.form("pri_verificar_codigo_recuperacion_form"):
        codigo = st.text_input(
            "Código de verificación",
            max_chars=12,
            placeholder="Introduce el código recibido"
        )
        verificar = st.form_submit_button(
            "Verificar código",
            use_container_width=True
        )

    if verificar:
        codigo_limpio = codigo.strip() if codigo else ""
        if not codigo_limpio:
            st.warning("Introduce el código recibido por correo.")
            return

        try:
            supabase = get_supabase_recovery_client()
            respuesta = supabase.auth.verify_otp({
                "email": correo_guardado,
                "token": codigo_limpio,
                "type": "recovery"
            })
            usuario = respuesta.user

            if not usuario:
                raise Exception(
                    "Supabase no devolvió un usuario después de verificar el código."
                )

            st.session_state["pri_auth_verified"] = True
            st.session_state["pri_auth_user_id"] = str(usuario.id)
            st.session_state["pri_auth_email"] = usuario.email or correo_guardado
            st.session_state["pri_auth_type"] = "recovery"
            st.session_state.pop("pri_recovery_email", None)
            st.session_state.pop("pri_recovery_code_requested", None)
            st.rerun()

        except Exception as error:
            print(
                f"Error al verificar código de recuperación PRI: {error}"
            )
            st.error(
                "El código no es válido o ha expirado. "
                "Solicita uno nuevo e inténtalo nuevamente."
            )


def show_login():
    callback_tokens = _capturar_tokens_autenticacion()

    st.markdown(
        """
        <style>
        @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');
        html, body, [class*="css"] { font-family: 'Inter', sans-serif; }
        .stApp {
            background:
                radial-gradient(circle at 15% 20%, rgba(20,184,166,0.12), transparent 35%),
                radial-gradient(circle at 85% 85%, rgba(14,116,144,0.12), transparent 35%),
                #07111F;
        }
        [data-testid="stHeader"] { background: transparent; }
        [data-testid="stMainBlockContainer"] {
            max-width: 1180px; padding-top: 2.2rem; padding-bottom: 1.5rem;
        }
        #MainMenu, footer { visibility: hidden; }
        .pri-logo {
            display: inline-block; padding: 15px 19px; background: #102B3D;
            border: 1px solid #246075; border-radius: 17px; color: #2DD4BF;
            font-size: 25px; font-weight: 800; letter-spacing: -2px;
            box-shadow: 0 0 35px rgba(20,184,166,.12);
        }
        .pri-wordmark {
            color: #F8FAFC; font-size: 43px; font-weight: 800;
            letter-spacing: 5px; margin-top: 20px;
        }
        .pri-wordmark span { color: #2DD4BF; }
        .pri-subtitle { color: #9AAFC1; font-size: 12px; letter-spacing: 2.5px; font-weight: 700; }
        .pri-line {
            width: 55px; height: 3px; background: #14B8A6; margin-top: 22px;
            margin-bottom: 18px; border-radius: 5px;
        }
        .pri-login-headline { color: #F0F5FA; font-family: 'Manrope', 'Inter', sans-serif; font-size: 29px; font-weight: 800; line-height: 1.25; letter-spacing: -.7px; margin: 0 0 13px; max-width: 540px; }
        .pri-description { color: #A9BBCB; font-size: 16px; line-height: 1.8; max-width: 520px; }
        .pri-tag {
            display: inline-block; color: #2DD4BF; border: 1px solid #24465A;
            padding: 8px 11px; border-radius: 7px; font-size: 10px;
            font-weight: 700; letter-spacing: 1.3px; margin-top: 18px;
        }
        .pri-feature-title {
            color: #E2E8F0; font-size: 14px; font-weight: 800;
            letter-spacing: 1.1px; line-height: 1.45; margin-top: 25px; margin-bottom: 13px;
        }
        .pri-feature-grid {
            display: grid; grid-template-columns: repeat(2, minmax(0, 1fr));
            gap: 10px; max-width: 470px;
        }
        .pri-feature {
            background: rgba(16, 30, 48, .72); border: 1px solid #20394E;
            border-radius: 10px; padding: 12px 13px; min-height: 74px;
        }
        .pri-feature strong {
            display: block; color: #DCE8F2; font-size: 15px;
            line-height: 1.35; margin-bottom: 7px; font-weight: 750;
        }
        .pri-feature span { color: #9AAFC1; font-size: 13px; line-height: 1.6; }
        .pri-assurance {
            color: #9AAFC1; font-size: 13px; line-height: 1.7;
            margin-top: 17px; max-width: 520px;
        }
        .pri-assurance b { color: #2DD4BF; font-weight: 600; }
        [data-testid="stForm"] {
            background: #101E30; border: 1px solid #263B50;
            border-radius: 18px; padding: 30px;
            box-shadow: 0 20px 55px rgba(0,0,0,.28);
        }
        [data-testid="stForm"] label { color: #CBD5E1 !important; font-size: 12px !important; font-weight: 600 !important; }
        [data-testid="stForm"] input {
            background: #091726 !important; color: #F8FAFC !important;
            border: 1px solid #2A4055 !important; border-radius: 9px !important;
            min-height: 45px; font-family: 'Inter', sans-serif !important;
        }
        [data-testid="stFormSubmitButton"] button {
            width: 100%; min-height: 47px; background: #0F9488 !important;
            color: white !important; border: none !important;
            border-radius: 9px !important; font-weight: 700 !important;
        }
        .login-title { color: #F0F5FA; font-family: 'Manrope', 'Inter', sans-serif; font-size: 28px; font-weight: 800; line-height: 1.25; letter-spacing: -.6px; margin: 0 0 9px; }
        .login-caption { color: #A9BBCB; font-size: 15px; line-height: 1.7; margin-bottom: 15px; }
        .login-overline { color: #2DD4BF; font-size: 11px; font-weight: 800; letter-spacing: 1.7px; line-height: 1.5; }
        .pri-security-label { text-align: center; margin-bottom: 8px; }
        .pri-footer {
            color: #526A80; text-align: center; font-size: 10px;
            letter-spacing: 1px; margin-top: 28px;
        }
        @media (max-width: 700px) {
            [data-testid="stMainBlockContainer"] { padding-top: 1.2rem; padding-left: 15px; padding-right: 15px; }
            .pri-wordmark { font-size: 34px; }
            .pri-login-headline { font-size: 24px; }
            .pri-description { font-size: 15px; }
            .pri-feature-title { font-size: 13px; }
            .pri-feature strong { font-size: 14px; }
            .pri-feature span { font-size: 12px; }
            .pri-assurance { font-size: 12px; }
            .login-title { font-size: 24px; }
            .login-caption { font-size: 14px; }
            [data-testid="stForm"] { padding: 22px 18px; }
            .pri-feature-grid { grid-template-columns: 1fr 1fr; gap: 8px; }
            .pri-feature { padding: 10px; min-height: 70px; }
        }
        </style>
        """,
        unsafe_allow_html=True
    )

    if _procesar_enlace_autenticacion(callback_tokens):
        if st.session_state.get("pri_auth_verified"):
            _mostrar_configuracion_password()
        return

    left, right = st.columns(
        [1.1, 0.9],
        gap="large",
        vertical_alignment="top"
    )

    with left:
        st.markdown(
            '<div class="pri-logo">PRI</div>',
            unsafe_allow_html=True
        )
        st.markdown(
            '<div class="pri-wordmark">P<span>R</span>I</div>',
            unsafe_allow_html=True
        )
        st.markdown(
            '<div class="pri-subtitle">PANAMA RETAIL INTELLIGENCE</div>',
            unsafe_allow_html=True
        )
        st.markdown(
            '<div class="pri-line"></div>',
            unsafe_allow_html=True
        )
        st.markdown(
            '<div class="pri-login-headline">Inteligencia comercial para el retail del futuro.</div>',
            unsafe_allow_html=True
        )
        st.markdown(
            '<div class="pri-description">Centraliza tus operaciones, comprende tus datos '
            'y transforma la información de tu supermercado en decisiones estratégicas.</div>',
            unsafe_allow_html=True
        )
        st.markdown(
            '<div class="pri-tag">RETAIL INTELLIGENCE PLATFORM</div>',
            unsafe_allow_html=True
        )
        st.markdown(
            '<div class="pri-feature-title">TODO LO QUE NECESITAS PARA OPERAR MEJOR</div>'
            '<div class="pri-feature-grid">'
            '<div class="pri-feature"><strong>Ventas e indicadores</strong><span>Consulta el rendimiento comercial de tus sucursales.</span></div>'
            '<div class="pri-feature"><strong>Inventario y productos</strong><span>Organiza existencias, catálogos y movimientos operativos.</span></div>'
            '<div class="pri-feature"><strong>Precios e historial</strong><span>Da seguimiento a los precios registrados.</span></div>'
            '<div class="pri-feature"><strong>Reportes y sucursales</strong><span>Centraliza información para tomar decisiones.</span></div>'
            '</div>'
            '<div class="pri-assurance"><b>Acceso protegido</b> · Cada cuenta visualiza las funciones y la información que corresponden a su rol y organización.</div>',
            unsafe_allow_html=True
        )

    with right:
        st.markdown(
            '<div class="login-title">Bienvenido de nuevo</div>',
            unsafe_allow_html=True
        )
        st.markdown(
            '<div class="login-caption">Ingresa tus credenciales para acceder a tu espacio de trabajo.</div>',
            unsafe_allow_html=True
        )
        st.markdown(
            '<div class="login-overline pri-security-label">VERIFICACIÓN DE SEGURIDAD</div>',
            unsafe_allow_html=True
        )
        captcha_token = show_turnstile()

        recovery_feedback = st.session_state.pop(
            "pri_recovery_feedback", None
        )
        if recovery_feedback:
            st.error(recovery_feedback)

        login_feedback = st.session_state.pop("pri_login_feedback", None)
        if login_feedback:
            st.error(login_feedback)

        with st.form("login_form"):
            st.markdown(
                '<div class="login-overline">ACCESO A LA PLATAFORMA</div>',
                unsafe_allow_html=True
            )
            st.write("")
            email = st.text_input(
                "Correo electrónico",
                placeholder="nombre@empresa.com"
            )
            password = st.text_input(
                "Contraseña",
                placeholder="Introduce tu contraseña",
                type="password"
            )
            st.write("")
            submitted = st.form_submit_button(
                "Iniciar sesión  →",
                use_container_width=True
            )

            if submitted:
                if not email or not password:
                    st.warning(
                        "Introduce tu correo electrónico y contraseña."
                    )
                elif not captcha_token:
                    st.warning(
                        "Completa la verificación de seguridad antes de continuar."
                    )
                else:
                    try:
                        login(email.strip(), password, captcha_token)
                        st.rerun()
                    except Exception as error:
                        print(f"Error de autenticación PRI: {error}")
                        st.session_state["pri_login_feedback"] = (
                            "No se pudo iniciar sesión. Verifica tus credenciales "
                            "o el estado de tu cuenta."
                        )
                        _reset_turnstile_after_attempt()
                        st.rerun()

        with st.expander("¿Olvidaste tu contraseña?"):
            _mostrar_recuperacion_password(captcha_token)

    st.markdown(
        '<div class="pri-footer">PANAMA RETAIL INTELLIGENCE<br><br>'
        '© 2026 PRI · TODOS LOS DERECHOS RESERVADOS</div>',
        unsafe_allow_html=True
    )
