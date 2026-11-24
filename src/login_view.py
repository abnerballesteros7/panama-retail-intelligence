
import streamlit as st

from src.auth import login


def show_login():

    st.title("🇵🇦 Panama Retail Intelligence")
    st.subheader("Iniciar sesión")

    st.write("Accede a tu cuenta de PRI.")

    with st.form("login_form"):

        email = st.text_input(
            "Correo electrónico",
            placeholder="correo@empresa.com"
        )

        password = st.text_input(
            "Contraseña",
            type="password"
        )

        submitted = st.form_submit_button(
            "Iniciar sesión",
            use_container_width=True
        )

        if submitted:

            if not email or not password:
                st.warning("Introduce tu correo y contraseña.")

            else:
                try:
                    login(email, password)

                    st.success("¡Bienvenido a PRI!")
                    st.rerun()

                except Exception:
                    st.error(
                        "No se pudo iniciar sesión. "
                        "Verifica tus credenciales o el estado de tu cuenta."
                    )
