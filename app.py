"""Root Streamlit entry point; runs the application on every Streamlit rerun."""
from pathlib import Path
import runpy

runpy.run_path(str(Path(__file__).resolve().parent / "src" / "app.py"), run_name="__main__")
