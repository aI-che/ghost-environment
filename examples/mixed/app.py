"""Static evidence only. This is not a runnable application."""
import os
from ctypes import CDLL

if __name__ == "__main__":
    secret = os.environ["GHOST_DEMO_SECRET"]
    region = os.getenv("GHOST_DEMO_REGION", "local")
    CDLL("libz.so.1")
    PORT = 8000
