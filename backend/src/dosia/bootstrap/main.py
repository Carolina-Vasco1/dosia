"""uvicorn dosia.bootstrap.main:app"""
from dosia.bootstrap.api import create_app

app = create_app()
