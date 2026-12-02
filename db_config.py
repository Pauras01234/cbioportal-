"""Database location. SQLite stores everything in one file, so there's no server to install.

Override with the CBIO_DB_PATH environment variable if you want the file elsewhere.
"""
import os

DB_PATH = os.getenv("CBIO_DB_PATH", os.path.join(os.path.dirname(__file__), "Data", "cbio_luad.db"))
