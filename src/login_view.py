
import streamlit as st

from src.auth import login
from src.turnstile import show_turnstile


def show_login():

    # ==================================================
    # CONFIGURACIÓN VISUAL
    # ==================================================

    st.markdown(
        """
        <style>
        @import url(
            'https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap'
        );

        html, body, [class*="css"] {
            font-family: 'Inter', sans-serif;
        }

        .stApp {
            background:
                radial-gradient(
                    circle at 15% 20%,
                    rgba(20,184,166,0.12),
                    transparent 35%
                ),
                radial-gradient(
                    circle at 85% 85%,
                    rgba(14,116,144,0.12),
                    transparent 35%
                ),
                #07111F;
        }

        [data-testid="stHeader"] {
            background: transparent;
        }

        [data-testid="stMainBlockContainer"] {
            max-width: 1100px;
            padding-top: 7vh;
        }

        #MainMenu, footer {
            visibility: hidden;
        }

        /* Marca */

        .pri-logo {
            display: inline-block;
            padding: 15px 19px;
            background: #102B3D;
            border: 1px solid #246075;
            border-radius: 17px;
            color: #2DD4BF;
            font-size: 25px;
            font-weight: 800;
            letter-spacing: -2px;
            box-shadow: 0 0 35px rgba(20,184,166,.12);
        }

        .pri-wordmark {
            color: #F8FAFC;
            font-size: 43px;
            font-weight: 800;
            letter-spacing: 5px;
            margin-top: 20px;
        }

        .pri-wordmark span {
            color: #2DD4BF;
        }

        .pri-subtitle {
            color: #8198AD;
            font-size: 10px;
            letter-spacing: 3px;
            font-weight: 600;
        }

        .pri-line {
            width: 55px;
            height: 3px;
            background: #14B8A6;
            margin-top: 32px;
            margin-bottom: 25px;
            border-radius: 5px;
        }

        .pri-description {
            color: #91A4B8;
            font-size: 14px;
            line-height: 1.9;
            max-width: 390px;
        }

        .pri-tag {
            display: inline-block;
            color: #2DD4BF;
            border: 1px solid #24465A;
            padding: 9px 12px;
            border-radius: 7px;
            font-size: 10px;
            font-weight: 700;
            letter-spacing: 1.5px;
            margin-top: 25px;
        }

        /* Formulario */

        [data-testid="stForm"] {
            background: #101E30;
            border: 1px solid #263B50;
            border-radius: 18px;
            padding: 30px;
            box-shadow: 0 20px 55px rgba(0,0,0,.28);
        }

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
            min-height: 45px;
            font-family: 'Inter', sans-serif !important;
        }

        [data-testid="stForm"] input:focus {
            border-color: #14B8A6 !important;
            box-shadow: 0 0 0 1px #14B8A6 !important;
        }

        [data-testid="stFormSubmitButton"] button {
            width: 100%;
            min-height: 47px;
            background: #0F9488 !important;
            color: white !important;
            border: none !important;
            border-radius: 9px !important;
            font-weight: 700 !important;
            font-family: 'Inter', sans-serif !important;
        }

        [data-testid="stFormSubmitButton"] button:hover {
            background: #0D766E !important;
            box-shadow: 0 5px 20px rgba(20,184,166,.2);
        }

        .login-caption {
            color: #91A4B8;
            font-size: 13px;
            line-height: 1.7;
        }

        .login-overline {
            color: #2DD4BF;
            font-size: 10px;
            font-weight: 700;
            letter-spacing: 2px;
        }

        .pri-footer {
            color: #526A80;
            text-align: center;
            font-size: 10px;
            letter-spacing: 1px;
            margin-top: 55px;
        }

        @media (max-width: 700px) {
            [data-testid="stMainBlockContainer"] {
                padding-top: 3vh;
                padding-left: 15px;
                padding-right: 15px;
            }

            .pri-wordmark {
                font-size: 34px;
            }

            [data-testid="stForm"] {
                padding: 22px 18px;
            }
        }
        </style>
        """,
        unsafe_allow_html=True
    )

    # ==================================================
    # DISTRIBUCIÓN PRINCIPAL
    # ==================================================

    left, right = st.columns(
        [1.1, 0.9],
        gap="large",
        vertical_alignment="center"
    )

    # ==================================================
    # IDENTIDAD DE MARCA
    # ==================================================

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
            '<div class="pri-subtitle">'
            'PANAMA RETAIL INTELLIGENCE'
            '</div>',
            unsafe_allow_html=True
        )

        st.markdown(
            '<div class="pri-line"></div>',
            unsafe_allow_html=True
        )

        st.markdown(
            "### Inteligencia comercial para el retail del futuro."
        )

        st.markdown(
            """
            <div class="pri-description">
                Centraliza tus operaciones, comprende tus datos
                y transforma la información de tu supermercado
                en decisiones estratégicas.
            </div>
            """,
            unsafe_allow_html=True
        )

        st.markdown(
            '<div class="pri-tag">'
            'RETAIL INTELLIGENCE PLATFORM'
            '</div>',
            unsafe_allow_html=True
        )

    # ==================================================
    # FORMULARIO DE ACCESO
    # ==================================================

    with right:

        st.markdown("## Bienvenido de nuevo")

        st.markdown(
            '<div class="login-caption">'
            'Ingresa tus credenciales para acceder '
            'a tu espacio de trabajo.'
            '</div>',
            unsafe_allow_html=True
        )

        st.write("")

        # ----------------------------------------------
        # CLOUDFLARE TURNSTILE
        # ----------------------------------------------

        st.markdown(
            '<div class="login-overline">'
            'VERIFICACIÓN DE SEGURIDAD'
            '</div>',
            unsafe_allow_html=True
        )

        captcha_token = show_turnstile()

        st.write("")

        # ----------------------------------------------
        # CREDENCIALES
        # ----------------------------------------------

        with st.form("login_form"):

            st.markdown(
                '<div class="login-overline">'
                'ACCESO A LA PLATAFORMA'
                '</div>',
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
                        "Introduce tu correo electrónico "
                        "y contraseña."
                    )

                elif not captcha_token:

                    st.warning(
                        "Completa la verificación de seguridad "
                        "antes de continuar."
                    )

                else:

                    try:

                        login(
                            email.strip(),
                            password,
                            captcha_token
                        )

                        st.rerun()

                    except Exception as error:

                        st.error(
                            "No se pudo iniciar sesión. "
                            "Verifica tus credenciales o "
                            "el estado de tu cuenta."
                        )

                        print(
                            f"Error de autenticación PRI: {error}"
                        )

        st.caption("● Acceso seguro · Plataforma PRI")

    # ==================================================
    # PIE DE PÁGINA
    # ==================================================

    st.markdown(
        """
        <div class="pri-footer">
            PANAMA RETAIL INTELLIGENCE
            <br><br>
            © 2026 PRI · TODOS LOS DERECHOS RESERVADOS
        </div>
        """,
        unsafe_allow_html=True
    )
