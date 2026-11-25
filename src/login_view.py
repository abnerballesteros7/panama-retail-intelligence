
import streamlit as st
from src.auth import login


def show_login():

    # ======================================================
    # ESTILOS PRINCIPALES
    # ======================================================

    st.markdown(
        """
        <style>

        @import url(
            'https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap'
        );

        :root {
            --background: #07111F;
            --surface: #101E30;
            --surface-input: #0A1727;
            --border: #23384F;
            --primary: #14B8A6;
            --primary-light: #2DD4BF;
            --text: #F1F5F9;
            --muted: #8DA1B5;
        }

        /* ==============================================
           FONDO
        ============================================== */

        html, body, [class*="css"] {
            font-family: 'Inter', sans-serif;
        }

        .stApp {
            background:
                radial-gradient(
                    ellipse at 15% 20%,
                    rgba(20, 184, 166, 0.12),
                    transparent 36%
                ),
                radial-gradient(
                    ellipse at 90% 85%,
                    rgba(14, 116, 144, 0.12),
                    transparent 35%
                ),
                var(--background);

            color: var(--text);
        }

        [data-testid="stHeader"] {
            background: transparent;
        }

        [data-testid="stMainBlockContainer"] {
            max-width: 1120px;
            padding-top: 6vh;
            padding-bottom: 2rem;
        }

        #MainMenu, footer {
            visibility: hidden;
        }

        /* ==============================================
           CONTENEDOR PRINCIPAL
        ============================================== */

        .pri-layout {
            display: flex;
            justify-content: center;
            align-items: center;
            min-height: 590px;
            gap: 65px;
            padding: 20px;
        }

        .pri-brand-panel {
            flex: 1;
            max-width: 420px;
        }

        .pri-login-panel {
            width: 100%;
            max-width: 430px;
        }

        /* ==============================================
           IDENTIDAD PRI
        ============================================== */

        .pri-logo {
            width: 76px;
            height: 76px;
            border-radius: 21px;

            display: flex;
            align-items: center;
            justify-content: center;

            background: linear-gradient(
                145deg,
                #153D50,
                #0C2639
            );

            border: 1px solid rgba(45, 212, 191, 0.4);

            box-shadow:
                0 0 35px rgba(20, 184, 166, 0.15),
                inset 0 1px 0 rgba(255,255,255,0.08);

            margin-bottom: 28px;
        }

        .pri-logo-text {
            color: #2DD4BF;
            font-size: 29px;
            font-weight: 800;
            letter-spacing: -2px;
        }

        .pri-brand-name {
            font-size: 45px;
            font-weight: 800;
            letter-spacing: 5px;
            color: #F8FAFC;
            margin: 0;
            line-height: 1.2;
        }

        .pri-brand-name span {
            color: #2DD4BF;
        }

        .pri-brand-subtitle {
            color: #8299AF;
            font-size: 11px;
            font-weight: 600;
            letter-spacing: 3px;
            margin-top: 9px;
        }

        .pri-brand-line {
            width: 55px;
            height: 3px;
            background: #14B8A6;
            border-radius: 5px;
            margin-top: 35px;
            margin-bottom: 25px;
        }

        .pri-brand-heading {
            color: #EAF2F8;
            font-size: 26px;
            font-weight: 700;
            line-height: 1.4;
            max-width: 390px;
        }

        .pri-brand-description {
            color: #91A4B8;
            font-size: 14px;
            line-height: 1.9;
            max-width: 360px;
            margin-top: 13px;
        }

        .pri-brand-tag {
            display: inline-block;
            margin-top: 28px;
            padding: 9px 13px;
            border: 1px solid #24465A;
            border-radius: 8px;
            color: #2DD4BF;
            font-size: 10px;
            font-weight: 700;
            letter-spacing: 1.5px;
        }

        /* ==============================================
           TARJETA DE LOGIN
        ============================================== */

        [data-testid="stForm"] {
            background: rgba(16, 30, 48, 0.96);
            border: 1px solid #263B50;
            border-radius: 20px;
            padding: 34px 30px 28px 30px;

            box-shadow:
                0 25px 65px rgba(0,0,0,0.30),
                inset 0 1px 0 rgba(255,255,255,0.035);
        }

        .login-heading {
            color: #F8FAFC;
            font-size: 25px;
            font-weight: 700;
            margin-bottom: 7px;
        }

        .login-description {
            color: #91A4B8;
            font-size: 13px;
            line-height: 1.7;
            margin-bottom: 26px;
        }

        .login-overline {
            color: #2DD4BF;
            font-size: 10px;
            font-weight: 700;
            letter-spacing: 2px;
            margin-bottom: 19px;
        }

        /* ==============================================
           CAMPOS
        ============================================== */

        [data-testid="stForm"] label {
            color: #CBD5E1 !important;
            font-size: 12px !important;
            font-weight: 600 !important;
        }

        [data-testid="stForm"] input {
            background: #091726 !important;
            color: #F8FAFC !important;
            border: 1px solid #2A4055 !important;
            border-radius: 9px !important;
            min-height: 46px;
            font-family: 'Inter', sans-serif !important;
            font-size: 13px !important;
        }

        [data-testid="stForm"] input:focus {
            border-color: #14B8A6 !important;
            box-shadow: 0 0 0 1px #14B8A6 !important;
        }

        [data-testid="stForm"] input::placeholder {
            color: #64798E !important;
        }

        /* ==============================================
           BOTÓN
        ============================================== */

        [data-testid="stFormSubmitButton"] button {
            width: 100%;
            min-height: 47px;

            background: linear-gradient(
                100deg,
                #0F9488,
                #14B8A6
            ) !important;

            color: white !important;
            border: none !important;
            border-radius: 9px !important;

            font-family: 'Inter', sans-serif !important;
            font-size: 13px !important;
            font-weight: 700 !important;

            transition: all 0.2s ease;
        }

        [data-testid="stFormSubmitButton"] button:hover {
            background: linear-gradient(
                100deg,
                #0F766E,
                #0D9488
            ) !important;

            box-shadow: 0 5px 20px rgba(20,184,166,0.22);
            transform: translateY(-1px);
        }

        /* ==============================================
           SEGURIDAD Y FOOTER
        ============================================== */

        .login-security {
            color: #8195A9;
            text-align: center;
            font-size: 11px;
            margin-top: 21px;
        }

        .login-security span {
            color: #2DD4BF;
        }

        .pri-footer {
            color: #526A80;
            text-align: center;
            font-size: 10px;
            letter-spacing: 0.7px;
            margin-top: 65px;
        }

        /* ==============================================
           RESPONSIVE
        ============================================== */

        @media (max-width: 800px) {

            [data-testid="stMainBlockContainer"] {
                padding-top: 3vh;
                padding-left: 15px;
                padding-right: 15px;
            }

            .pri-layout {
                display: block;
                min-height: auto;
                padding: 5px;
            }

            .pri-brand-panel {
                text-align: center;
                margin: 0 auto 35px auto;
            }

            .pri-logo {
                margin-left: auto;
                margin-right: auto;
            }

            .pri-brand-name {
                font-size: 36px;
            }

            .pri-brand-line,
            .pri-brand-heading,
            .pri-brand-description,
            .pri-brand-tag {
                display: none;
            }

            .pri-login-panel {
                margin: auto;
            }

            .pri-footer {
                margin-top: 35px;
            }
        }

        @media (max-width: 480px) {

            [data-testid="stForm"] {
                padding: 25px 19px;
            }

            .pri-brand-subtitle {
                font-size: 9px;
                letter-spacing: 2px;
            }

        }

        </style>
        """,
        unsafe_allow_html=True
    )

    # ======================================================
    # ESTRUCTURA DE MARCA
    # ======================================================

    st.markdown(
        """
        <div class="pri-layout">

            <div class="pri-brand-panel">

                <div class="pri-logo">
                    <div class="pri-logo-text">PRI</div>
                </div>

                <div class="pri-brand-name">
                    P<span>R</span>I
                </div>

                <div class="pri-brand-subtitle">
                    PANAMA RETAIL INTELLIGENCE
                </div>

                <div class="pri-brand-line"></div>

                <div class="pri-brand-heading">
                    Inteligencia comercial
                    para el retail del futuro.
                </div>

                <div class="pri-brand-description">
                    Centraliza tus operaciones, comprende
                    tus datos y transforma la información
                    de tu supermercado en decisiones
                    estratégicas.
                </div>

                <div class="pri-brand-tag">
                    RETAIL INTELLIGENCE PLATFORM
                </div>

            </div>

            <div class="pri-login-panel">
            </div>

        </div>
        """,
        unsafe_allow_html=True
    )

    # ======================================================
    # FORMULARIO
    # ======================================================

    # Se presenta después de la identidad visual.
    # Streamlit administra el formulario y la autenticación.

    st.markdown(
        """
        <div style="
            max-width:430px;
            margin: -10px auto 0 auto;
        ">
            <div class="login-heading">
                Bienvenido de nuevo
            </div>

            <div class="login-description">
                Ingresa tus credenciales para acceder
                a tu espacio de trabajo.
            </div>
        </div>
        """,
        unsafe_allow_html=True
    )

    with st.container():

        with st.form("login_form"):

            st.markdown(
                '<div class="login-overline">'
                'ACCESO A LA PLATAFORMA'
                '</div>',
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
    # PIE DE PÁGINA
    # ======================================================

    st.markdown(
        """
        <div class="login-security">
            <span>●</span> Acceso seguro · Plataforma PRI
        </div>

        <div class="pri-footer">
            PANAMA RETAIL INTELLIGENCE
            <br><br>
            © 2026 PRI · TODOS LOS DERECHOS RESERVADOS
        </div>
        """,
        unsafe_allow_html=True
    )
