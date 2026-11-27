import streamlit as st
import streamlit.components.v1 as components

from src.auth import login
from src.supabase_client import get_supabase_client
from src.turnstile import show_turnstile


def _capturar_tokens_invitacion():
    """
    Supabase usa el enlace predeterminado de invitación y devuelve la sesión
    en el fragmento URL (#access_token=...). El fragmento no llega al servidor,
    por lo que lo trasladamos temporalmente a parámetros de consulta para que
    Streamlit pueda intercambiarlo por una sesión validada.
    """
    components.html(
        """
        <script>
        (() => {
            try {
                const parentWindow = window.parent;
                const hash = parentWindow.location.hash || "";
                if (!hash || !hash.includes("access_token=")) return;

                const tokens = new URLSearchParams(hash.substring(1));
                if (tokens.get("type") !== "invite") return;

                const accessToken = tokens.get("access_token");
                const refreshToken = tokens.get("refresh_token");
                if (!accessToken || !refreshToken) return;

                const target = new URL(parentWindow.location.href);
                target.hash = "";
                target.searchParams.set("pri_invite_access_token", accessToken);
                target.searchParams.set("pri_invite_refresh_token", refreshToken);
                target.searchParams.set("pri_invite_type", "invite");

                parentWindow.history.replaceState({}, "", target.toString());
                parentWindow.location.reload();
            } catch (error) {
                console.error("No se pudo procesar el retorno de invitación PRI.", error);
            }
        })();
        </script>
        """,
        height=0,
        width=0
    )


def _procesar_enlace_invitacion():
    supabase = get_supabase_client()

    if st.session_state.get("pri_invite_verified"):
        return True

    access_token = st.query_params.get("pri_invite_access_token")
    refresh_token = st.query_params.get("pri_invite_refresh_token")
    tipo_token = st.query_params.get("pri_invite_type")

    token_hash = st.query_params.get("token_hash")
    tipo = st.query_params.get("type")

    try:
        if access_token and refresh_token and tipo_token == "invite":
            respuesta = supabase.auth.set_session(access_token, refresh_token)
        elif token_hash and tipo == "invite":
            respuesta = supabase.auth.verify_otp({
                "token_hash": token_hash,
                "type": "invite"
            })
        else:
            return False

        usuario = respuesta.user
        if not usuario:
            raise Exception("El enlace no devolvió una sesión válida.")

        st.session_state["pri_invite_verified"] = True
        st.session_state["pri_invite_user_id"] = str(usuario.id)
        st.session_state["pri_invite_email"] = usuario.email or ""
        st.query_params.clear()
        return True
    except Exception:
        st.error(
            "El enlace de invitación no es válido o ha expirado. "
            "Solicita al administrador de PRI que envíe una nueva invitación."
        )
        return True


def _mostrar_aceptacion_invitacion():
    supabase = get_supabase_client()
    st.markdown("## Bienvenido a PRI")
    st.markdown(
        "Tu invitación fue validada. Crea una contraseña segura "
        "para completar la activación de tu cuenta."
    )
    st.caption(f"Cuenta: {st.session_state.get('pri_invite_email', '')}")

    with st.form("pri_aceptar_invitacion_form"):
        password = st.text_input("Nueva contraseña", type="password")
        confirmar = st.text_input("Confirmar contraseña", type="password")
        enviar = st.form_submit_button(
            "Establecer contraseña y acceder",
            use_container_width=True
        )

    if enviar:
        if len(password) < 10:
            st.warning("La contraseña debe tener al menos 10 caracteres.")
        elif password != confirmar:
            st.warning("Las contraseñas no coinciden.")
        else:
            try:
                respuesta = supabase.auth.update_user({"password": password})
                usuario = respuesta.user
                if not usuario:
                    raise Exception("No se pudo actualizar la contraseña.")

                perfil_respuesta = (
                    supabase.table("profiles")
                    .select("id, full_name, role, is_active, supermarket_id")
                    .eq("id", str(usuario.id))
                    .single()
                    .execute()
                )
                perfil = perfil_respuesta.data
                if not perfil or not perfil.get("is_active"):
                    supabase.auth.sign_out()
                    raise Exception("La cuenta no tiene un perfil activo en PRI.")

                st.session_state["user"] = {
                    "id": str(usuario.id),
                    "email": usuario.email or st.session_state.get("pri_invite_email", "")
                }
                st.session_state["profile"] = perfil
                st.session_state.pop("pri_invite_verified", None)
                st.session_state.pop("pri_invite_user_id", None)
                st.session_state.pop("pri_invite_email", None)
                st.success("Tu cuenta está lista. Bienvenido a PRI.")
                st.rerun()
            except Exception as error:
                st.error(
                    "No se pudo activar la cuenta. "
                    "Comprueba el enlace e inténtalo nuevamente."
                )
                print(f"Error al aceptar invitación PRI: {error}")


def show_login():
    _capturar_tokens_invitacion()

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
            max-width: 1100px; padding-top: 7vh;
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
        .pri-subtitle { color: #8198AD; font-size: 10px; letter-spacing: 3px; font-weight: 600; }
        .pri-line {
            width: 55px; height: 3px; background: #14B8A6; margin-top: 32px;
            margin-bottom: 25px; border-radius: 5px;
        }
        .pri-description { color: #91A4B8; font-size: 14px; line-height: 1.9; max-width: 390px; }
        .pri-tag {
            display: inline-block; color: #2DD4BF; border: 1px solid #24465A;
            padding: 9px 12px; border-radius: 7px; font-size: 10px;
            font-weight: 700; letter-spacing: 1.5px; margin-top: 25px;
        }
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
        .login-caption { color: #91A4B8; font-size: 13px; line-height: 1.7; }
        .login-overline { color: #2DD4BF; font-size: 10px; font-weight: 700; letter-spacing: 2px; }
        .pri-footer {
            color: #526A80; text-align: center; font-size: 10px;
            letter-spacing: 1px; margin-top: 55px;
        }
        @media (max-width: 700px) {
            [data-testid="stMainBlockContainer"] { padding-top: 3vh; padding-left: 15px; padding-right: 15px; }
            .pri-wordmark { font-size: 34px; }
            [data-testid="stForm"] { padding: 22px 18px; }
        }
        </style>
        """,
        unsafe_allow_html=True
    )

    if _procesar_enlace_invitacion():
        if st.session_state.get("pri_invite_verified"):
            _mostrar_aceptacion_invitacion()
        else:
            st.markdown("## Invitación de PRI")
        return

    left, right = st.columns([1.1, 0.9], gap="large", vertical_alignment="center")
    with left:
        st.markdown('<div class="pri-logo">PRI</div>', unsafe_allow_html=True)
        st.markdown('<div class="pri-wordmark">P<span>R</span>I</div>', unsafe_allow_html=True)
        st.markdown('<div class="pri-subtitle">PANAMA RETAIL INTELLIGENCE</div>', unsafe_allow_html=True)
        st.markdown('<div class="pri-line"></div>', unsafe_allow_html=True)
        st.markdown("### Inteligencia comercial para el retail del futuro.")
        st.markdown(
            '<div class="pri-description">Centraliza tus operaciones, comprende tus datos '
            'y transforma la información de tu supermercado en decisiones estratégicas.</div>',
            unsafe_allow_html=True
        )
        st.markdown('<div class="pri-tag">RETAIL INTELLIGENCE PLATFORM</div>', unsafe_allow_html=True)

    with right:
        st.markdown("## Bienvenido de nuevo")
        st.markdown(
            '<div class="login-caption">Ingresa tus credenciales para acceder a tu espacio de trabajo.</div>',
            unsafe_allow_html=True
        )
        st.write("")
        st.markdown('<div class="login-overline">VERIFICACIÓN DE SEGURIDAD</div>', unsafe_allow_html=True)
        captcha_token = show_turnstile()
        st.write("")

        with st.form("login_form"):
            st.markdown('<div class="login-overline">ACCESO A LA PLATAFORMA</div>', unsafe_allow_html=True)
            st.write("")
            email = st.text_input("Correo electrónico", placeholder="nombre@empresa.com")
            password = st.text_input("Contraseña", placeholder="Introduce tu contraseña", type="password")
            st.write("")
            submitted = st.form_submit_button("Iniciar sesión  →", use_container_width=True)

            if submitted:
                if not email or not password:
                    st.warning("Introduce tu correo electrónico y contraseña.")
                elif not captcha_token:
                    st.warning("Completa la verificación de seguridad antes de continuar.")
                else:
                    try:
                        login(email.strip(), password, captcha_token)
                        st.rerun()
                    except Exception as error:
                        st.error(
                            "No se pudo iniciar sesión. Verifica tus credenciales "
                            "o el estado de tu cuenta."
                        )
                        print(f"Error de autenticación PRI: {error}")

    st.markdown(
        '<div class="pri-footer">PANAMA RETAIL INTELLIGENCE<br><br>'
        '© 2026 PRI · TODOS LOS DERECHOS RESERVADOS</div>',
        unsafe_allow_html=True
    )
