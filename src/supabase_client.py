
import streamlit as st
from supabase import create_client


def get_supabase_client():

    if "supabase_client" not in st.session_state:

        supabase_url = st.secrets["SUPABASE_URL"]
        supabase_key = st.secrets["SUPABASE_KEY"]

        st.session_state["supabase_client"] = create_client(
            supabase_url,
            supabase_key
        )

    return st.session_state["supabase_client"]


def get_supabase_admin_client():

    if "supabase_admin_client" not in st.session_state:

        supabase_url = st.secrets["SUPABASE_URL"]
        service_role_key = st.secrets["SUPABASE_SERVICE_ROLE_KEY"]

        st.session_state["supabase_admin_client"] = create_client(
            supabase_url,
            service_role_key
        )

    return st.session_state["supabase_admin_client"]
