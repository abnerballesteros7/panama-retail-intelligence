"""AppTest entry point for the authenticated workspace smoke tests."""
import streamlit as st

from src.workspace import show_workspace

show_workspace(st.session_state.get("pri_test_role", "employee"))
