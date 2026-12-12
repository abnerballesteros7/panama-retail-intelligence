import streamlit as st


TURNSTILE_COMPONENT = st.components.v2.component(
    name="pri_cloudflare_turnstile",
    html="""
        <div id="pri-turnstile-container">
            <div id="pri-turnstile-widget"></div>
            <div id="pri-turnstile-error" role="status" aria-live="polite"></div>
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
            const widget = parentElement.querySelector("#pri-turnstile-widget");
            const errorBox = parentElement.querySelector("#pri-turnstile-error");
            const siteKey = data?.site_key;

            function reportError(message, code = "") {
                const detail = code ? message + " (código: " + code + ")" : message;
                errorBox.textContent = detail;
                setStateValue("error", detail);
                setStateValue("token", "");
            }

            if (!siteKey) {
                reportError("Falta configurar TURNSTILE_SITE_KEY en Streamlit.");
                return;
            }

            if (widget.dataset.initialized === "true") {
                return;
            }

            function renderWidget() {
                if (!window.turnstile) {
                    reportError("Cloudflare cargó el script, pero Turnstile no está disponible.");
                    return;
                }

                if (widget.dataset.rendered === "true") {
                    return;
                }
                widget.dataset.rendered = "true";

                try {
                    window.turnstile.render(widget, {
                        sitekey: siteKey,
                        callback: function(token) {
                            errorBox.textContent = "";
                            setStateValue("error", "");
                            setStateValue("token", token || "");
                        },
                        "expired-callback": function() {
                            reportError("La verificación expiró. Vuelve a completarla.");
                        },
                        "timeout-callback": function() {
                            reportError("La verificación tardó demasiado. Inténtalo otra vez.");
                        },
                        "error-callback": function(errorCode) {
                            reportError(
                                "Cloudflare rechazó o no pudo completar la verificación.",
                                errorCode || ""
                            );
                        }
                    });
                } catch (error) {
                    reportError("No se pudo inicializar el componente de seguridad.");
                }
            }

            if (window.turnstile) {
                renderWidget();
                widget.dataset.initialized = "true";
                return;
            }

            const existingScript = document.querySelector(
                'script[src*="challenges.cloudflare.com/turnstile"]'
            );

            if (existingScript) {
                existingScript.addEventListener("load", renderWidget, { once: true });
                existingScript.addEventListener(
                    "error",
                    function() {
                        reportError("No se pudo conectar con Cloudflare.");
                    },
                    { once: true }
                );
                return;
            }

            widget.dataset.initialized = "true";
            const script = document.createElement("script");
            script.src = "https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit";
            script.async = true;
            script.defer = true;
            script.onload = renderWidget;
            script.onerror = function() {
                reportError("No se pudo conectar con Cloudflare.");
            };
            document.head.appendChild(script);
        }
    """,
)


def show_turnstile():
    site_key = st.secrets.get("TURNSTILE_SITE_KEY")
    if not site_key:
        st.error(
            "Falta configurar TURNSTILE_SITE_KEY en los secretos de esta "
            "aplicación de Lácteos Rafa."
        )
        return None

    result = TURNSTILE_COMPONENT(
        data={"site_key": site_key},
        default={"token": "", "error": ""},
        on_token_change=lambda: None,
        on_error_change=lambda: None,
        key=f"pri_turnstile_{int(st.session_state.get('pri_turnstile_reset', 0))}",
    )

    error = getattr(result, "error", "")
    token = getattr(result, "token", None)
    if error:
        st.error(f"Verificación de seguridad: {error}")
    elif token:
        st.success("Verificación de seguridad completada.")

    return token
