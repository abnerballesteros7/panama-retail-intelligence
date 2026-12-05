
import streamlit as st


TURNSTILE_COMPONENT = st.components.v2.component(
    name="pri_cloudflare_turnstile",
    html="""
        <div id="pri-turnstile-container">
            <div id="pri-turnstile-widget"></div>
            <div id="pri-turnstile-error"></div>
        </div>
    """,
    css="""
        #pri-turnstile-container {
            width: 100%;
            min-height: 66px;
            display: flex;
            flex-direction: column;
            justify-content: center;
            align-items: center;
            text-align: center;
        }

        #pri-turnstile-widget {
            width: 300px;
            max-width: 100%;
            margin: 0 auto;
            display: flex;
            justify-content: center;
            align-items: center;
        }

        #pri-turnstile-widget iframe {
            display: block;
            margin: 0 auto !important;
        }

        #pri-turnstile-error {
            color: #F87171;
            font-size: 12px;
            text-align: center;
        }
    """,
    js="""
        export default function(component) {
            const { parentElement, data, setStateValue } = component;

            const widget = parentElement.querySelector(
                "#pri-turnstile-widget"
            );

            const errorBox = parentElement.querySelector(
                "#pri-turnstile-error"
            );

            const siteKey = data?.site_key;

            if (!siteKey) {
                errorBox.textContent = "Falta configurar la Site Key.";
                return;
            }

            if (widget.dataset.initialized === "true") {
                return;
            }

            widget.dataset.initialized = "true";

            function renderWidget() {
                if (!window.turnstile) {
                    errorBox.textContent =
                        "No se pudo cargar la verificación de seguridad.";
                    return;
                }

                window.turnstile.render(widget, {
                    sitekey: siteKey,

                    callback: function(token) {
                        errorBox.textContent = "";
                        setStateValue("token", token);
                    },

                    "expired-callback": function() {
                        setStateValue("token", "");
                    },

                    "error-callback": function() {
                        setStateValue("token", "");
                        errorBox.textContent =
                            "Error en la verificación. Inténtalo nuevamente.";
                    }
                });
            }

            if (window.turnstile) {
                renderWidget();
                return;
            }

            const existingScript = document.querySelector(
                'script[src*="challenges.cloudflare.com/turnstile"]'
            );

            if (existingScript) {
                existingScript.addEventListener(
                    "load",
                    renderWidget,
                    { once: true }
                );
                return;
            }

            const script = document.createElement("script");

            script.src =
                "https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit";

            script.async = true;
            script.defer = true;

            script.onload = renderWidget;

            script.onerror = function() {
                errorBox.textContent =
                    "No se pudo conectar con Cloudflare.";
            };

            document.head.appendChild(script);
        }
    """
)


def show_turnstile():

    site_key = st.secrets.get("TURNSTILE_SITE_KEY")

    if not site_key:
        st.error("No está configurada la Site Key de Turnstile.")
        return None

    result = TURNSTILE_COMPONENT(
        data={"site_key": site_key},
        default={"token": ""},
        on_token_change=lambda: None,
        key=f"pri_turnstile_{int(st.session_state.get('pri_turnstile_reset', 0))}"
    )

    return result.token
