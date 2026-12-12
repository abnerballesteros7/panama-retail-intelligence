"""Mobile and physical barcode capture for the PRI product catalog.

The scanner only resolves a code against products visible to the authenticated
user. It never creates products or changes stock/sales by itself.
"""
from __future__ import annotations

from hashlib import sha256
from io import BytesIO
from typing import Any


def normalize_barcode_value(value: Any) -> str:
    """Keep a scanned identifier as text so leading zeroes are preserved."""
    code = str(value or "").strip()
    if not code:
        raise ValueError("Introduce o escanea un código de barras.")
    if len(code) > 160:
        raise ValueError("El código supera 160 caracteres.")
    if any(ord(char) < 32 for char in code):
        raise ValueError("El código contiene caracteres no válidos.")
    return code


def decode_barcode_image(image_bytes: bytes) -> str:
    """Decode one barcode/QR from a camera photo using the zxing-cpp engine."""
    if not image_bytes:
        raise ValueError("La captura de cámara está vacía.")
    try:
        import numpy as np
        from PIL import Image
        import zxingcpp
    except ImportError as error:
        raise RuntimeError(
            "El lector de códigos no está instalado. Actualiza las dependencias de PRI."
        ) from error

    try:
        image = Image.open(BytesIO(image_bytes)).convert("RGB")
        decoded = zxingcpp.read_barcodes(np.asarray(image))
    except Exception as error:
        raise ValueError("No se pudo procesar la imagen. Intenta tomar otra captura.") from error

    for result in decoded or []:
        value = str(getattr(result, "text", "") or "").strip()
        if value:
            return normalize_barcode_value(value)
    raise ValueError(
        "No se detectó ningún código. Centra el código, mejora la iluminación o introdúcelo manualmente."
    )


def render_barcode_scanner(
    supabase,
    principal: dict,
    readable_branch_ids: list[int],
    creatable_branches: list[dict],
) -> None:
    """Render camera/manual capture and look up only RLS-visible catalog rows."""
    if not readable_branch_ids:
        return

    import streamlit as st

    with st.expander("▦ Escanear código de barras", expanded=False):
        st.caption(
            "Usa la cámara del móvil o un lector USB/Bluetooth. El lector físico "
            "funciona como teclado: escanea y confirma el código. Escanear no vende "
            "el producto ni modifica existencias."
        )
        photo = st.camera_input(
            "Capturar código con la cámara",
            key="pri_barcode_camera_capture",
        )
        with st.form("pri_barcode_manual_lookup_form"):
            manual_code = st.text_input(
                "Código manual o lector USB/Bluetooth",
                placeholder="Escanea aquí; conserva los ceros iniciales",
            )
            manual_submit = st.form_submit_button("Buscar código")

        if manual_submit:
            try:
                st.session_state["pri_barcode_scanned_code"] = normalize_barcode_value(manual_code)
            except ValueError as error:
                st.error(str(error))

        if photo is not None:
            image_hash = sha256(photo.getvalue()).hexdigest()
            if image_hash != st.session_state.get("pri_barcode_last_image_hash"):
                st.session_state["pri_barcode_last_image_hash"] = image_hash
                try:
                    st.session_state["pri_barcode_scanned_code"] = decode_barcode_image(photo.getvalue())
                except (ValueError, RuntimeError) as error:
                    st.session_state.pop("pri_barcode_scanned_code", None)
                    st.warning(str(error))

        scanned_code = st.session_state.get("pri_barcode_scanned_code")
        if not scanned_code:
            return

        if st.button("Limpiar lectura", key="pri_barcode_clear_reading"):
            st.session_state.pop("pri_barcode_scanned_code", None)
            st.session_state.pop("pri_barcode_last_image_hash", None)
            st.rerun()

        st.code(scanned_code, language="text")
        try:
            response = (
                supabase.table("products")
                .select("id, supermarket_id, name, sku, barcode, brand, category, unit, is_active")
                .in_("supermarket_id", readable_branch_ids)
                .eq("barcode", scanned_code)
                .limit(20)
                .execute()
            )
            matches = getattr(response, "data", None)
            matches = matches if isinstance(matches, list) else []
        except Exception:
            st.error("No se pudo consultar el catálogo. Verifica tu sesión y permisos.")
            return

        if matches:
            st.success("Código encontrado en el catálogo autorizado.")
            branch_names = {
                int(item["id"]): str(item.get("name") or f"Sucursal {item['id']}")
                for item in principal.get("branches", [])
                if isinstance(item, dict) and item.get("id") is not None
            }
            for item in matches:
                st.markdown(
                    f"**{item.get('name') or 'Producto'}** · "
                    f"SKU: {item.get('sku') or '—'} · "
                    f"Sucursal: {branch_names.get(int(item['supermarket_id']), str(item['supermarket_id']))}"
                )
                st.caption(
                    f"Marca: {item.get('brand') or '—'} · "
                    f"Unidad: {item.get('unit') or '—'} · "
                    f"Estado: {'Activo' if item.get('is_active') else 'Inactivo'}"
                )
            return

        st.warning("No encontramos ese código en las sucursales que tienes autorizadas.")
        if not creatable_branches:
            st.info("Tu rol puede consultar el catálogo, pero no tiene permiso para crear productos.")
            return

        branch_by_label = {
            f"{branch.get('name') or 'Sucursal'} · #{branch['id']}": branch
            for branch in creatable_branches
        }
        selected_label = st.selectbox(
            "Sucursal donde registrar el producto",
            list(branch_by_label),
            key="pri_barcode_create_branch",
        )
        if st.button(
            "Preparar alta rápida con este código",
            key="pri_barcode_prepare_product",
            type="primary",
        ):
            st.session_state["pri_product_barcode_prefill"] = scanned_code
            st.session_state["pri_product_create_branch"] = selected_label
            st.success("Código preparado. Completa los datos del producto en «Registrar producto».")
            st.rerun()
