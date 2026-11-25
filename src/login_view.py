
import streamlit as st
from src.auth import login


def show_login():

    # ======================================================
    # ESTILOS VISUALES
    # ======================================================

    st.markdown(
        """
        <style>

        /* Fondo general */

        .stApp {
            background:
                radial-gradient(
                    circle at 15% 15%,
                    rgba(20, 184, 166, 0.13),
                    transparent 32%
                ),
                radial-gradient(
                    circle at 85% 85%,
                    rgba(14, 116, 144, 0.12),
                    transparent 35%
                ),
                #07111F;

            color: #E2E8F0;
        }

        [data-testid="stHeader"] {
            background: transparent;
        }

        [data-testid="stMainBlockContainer"] {
            max-width: 540px;
            padding-top: 7vh;
            padding-bottom: 3rem;
        }

        /* Ocultar elementos innecesarios */

        #MainMenu {
            visibility: hidden;
        }

        footer {
            visibility: hidden;
        }

        /* Logo */

        .pri-logo {
            display: flex;
            justify-content: center;
            align-items: center;
            margin-bottom: 18px;
        }

        .pri-logo-box {
            width: 76px;
            height: 76px;
            border-radius: 22px;

            display: flex;
            align-items: center;
            justify-content: center;

            background: linear-gradient(
                145deg,
                #153B50,
                #0B2435
            );

            border: 1px solid rgba(45, 212, 191, 0.35);

            box-shadow:
                0 0 35px rgba(20, 184, 166, 0.16),
                inset 0 1px 0 rgba(255,255,255,0.08);
        }

        .pri-logo-box svg {
            width: 48px;
            height: 48px;
        }

        /* Marca */

        .pri-brand {
            text-align: center;
            font-size: 34px;
            font-weight: 800;
            letter-spacing: 5px;
            color: #F8FAFC;
            margin-bottom: 2px;
        }

        .pri-brand span {
            color: #2DD4BF;
        }

        .pri-subtitle {
            text-align: center;
            color: #7890A8;
            font-size: 11px;
            letter-spacing: 3px;
            font-weight: 600;
            margin-bottom: 38px;
        }

        /* Encabezado del login */

        .login-title {
            color: #F8FAFC;
            text-align: center;
            font-size: 25px;
            font-weight: 700;
            margin-bottom: 7px;
        }

        .login-description {
            color: #91A4B8;
            text-align: center;
            font-size: 14px;
            margin-bottom: 25px;
        }

        /* Tarjeta del formulario */

        [data-testid="stForm"] {
            background: rgba(15, 30, 48, 0.94);
            border: 1px solid #20384D;
            border-radius: 20px;
            padding: 30px 28px 24px 28px;

            box-shadow:
                0 20px 60px rgba(0,0,0,0.30),
                inset 0 1px 0 rgba(255,255,255,0.03);
        }

        /* Etiquetas */

        [data-testid="stForm"] label {
            color: #CBD5E1 !important;
            font-size: 13px !important;
            font-weight: 600 !important;
        }

        /* Campos */

        [data-testid="stForm"] input {
            background: #0A1929 !important;
            color: #F8FAFC !important;
            border: 1px solid #29445C !important;
            border-radius: 10px !important;
            min-height: 46px;
        }

        [data-testid="stForm"] input:focus {
            border-color: #2DD4BF !important;
            box-shadow: 0 0 0 1px #2DD4BF !important;
        }

        [data-testid="stForm"] input::placeholder {
            color: #60758A !important;
        }

        /* Botón de acceso */

        [data-testid="stFormSubmitButton"] button {
            width: 100%;
            min-height: 48px;

            background: linear-gradient(
                100deg,
                #0D9488,
                #14B8A6
            ) !important;

            color: #FFFFFF !important;
            border: none !important;
            border-radius: 10px !important;

            font-size: 14px !important;
            font-weight: 700 !important;

            transition: all 0.2s ease;
        }

        [data-testid="stFormSubmitButton"] button:hover {
            background: linear-gradient(
                100deg,
                #0F766E,
                #0D9488
            ) !important;

            box-shadow: 0 5px 22px rgba(20,184,166,0.25);
            transform: translateY(-1px);
        }

        /* Separador */

        .login-security {
            text-align: center;
            color: #71869B;
            font-size: 12px;
            margin-top: 22px;
        }

        .login-security span {
            color: #2DD4BF;
        }

        /* Pie de página */

        .pri-footer {
            text-align: center;
            color: #536A80;
            font-size: 11px;
            margin-top: 38px;
            letter-spacing: 0.5px;
        }

        /* Móvil */

        @media (max-width: 600px) {

            [data-testid="stMainBlockContainer"] {
                padding-top: 4vh;
                padding-left: 1rem;
                padding-right: 1rem;
            }

            [data-testid="stForm"] {
                padding: 23px 18px;
            }

            .pri-brand {
                font-size: 29px;
            }

        }

        </style>
        """,
        unsafe_allow_html=True
    )

    # ======================================================
    # IDENTIDAD PRI
    # ======================================================

    st.markdown(
        """
        <div class="pri-logo">
            <div class="pri-logo-box">

                <svg
                    viewBox="0 0 100 100"
                    fill="none"
                    xmlns="http://www.w3.org/2000/svg"
                >

                    <path
                        d="M17 73V27H43C56 27 64 34 64 45C64 57 56 64 43 64H29"
                        stroke="#2DD4BF"
                        stroke-width="8"
                        stroke-linecap="round"
                        stroke-linejoin="round"
                    />

                    <path
                        d="M29 64V80"
                        stroke="#2DD4BF"
                        stroke-width="8"
                        stroke-linecap="round"
                    />

                    <path
                        d="M67 27V73"
                        stroke="#F8FAFC"
                        stroke-width="8"
                        stroke-linecap="round"
                    />

                    <path
                        d="M67 27L84 73"
                        stroke="#F8FAFC"
                        stroke-width="8"
                        stroke-linecap="round"
                    />

                </svg>

            </div>
        </div>

        <div class="pri-brand">
            P<span>R</span>I
        </div>

        <div class="pri-subtitle">
            PANAMA RETAIL INTELLIGENCE
        </div>

        <div class="login-title">
            Bienvenido de nuevo
        </div>

        <div class="login-description">
            Accede a tu centro de inteligencia comercial.
        </div>
        """,
        unsafe_allow_html=True
    )

    # ======================================================
    # FORMULARIO DE ACCESO
    # ======================================================

    with st.form("login_form"):

        st.markdown(
            """
            <div style="
                color:#2DD4BF;
                font-size:11px;
                font-weight:700;
                letter-spacing:2px;
                margin-bottom:20px;
            ">
                ACCESO A LA PLATAFORMA
            </div>
            """,
            unsafe_allow_html=True
        )

        email = st.text_input(
            "Correo electrónico",
            placeholder="nombre@empresa.com"
        )

        password = st.text_input(
            "Contraseña",
            placeholder="Introduce tu contraseña",
            type="password"
        )

        submitted = st.form_submit_button(
            "Iniciar sesión  →",
            use_container_width=True
        )

        if submitted:

            if not email or not password:

                st.warning(
                    "Introduce tu correo electrónico "
                    "y contraseña."
                )

            else:

                try:

                    login(email.strip(), password)

                    st.rerun()

                except Exception:

                    st.error(
                        "No se pudo iniciar sesión. "
                        "Verifica tus credenciales o "
                        "el estado de tu cuenta."
                    )

    # ======================================================
    # SEGURIDAD Y FOOTER
    # ======================================================

    st.markdown(
        """
        <div class="login-security">
            <span>●</span> Acceso seguro · Plataforma PRI
        </div>

        <div class="pri-footer">
            PANAMA RETAIL INTELLIGENCE<br><br>
            © 2026 PRI · Todos los derechos reservados
        </div>
        """,
        unsafe_allow_html=True
    )
