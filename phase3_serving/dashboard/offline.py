"""Streamlit Community Cloud entry point for the historical Gold snapshot."""

from app import render_dashboard

render_dashboard(offline_only=True)
