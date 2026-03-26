"""
Startup script for the FastAPI application.
Handles Windows event loop configuration for Python 3.13+.
"""
import asyncio
import os
import sys

# Add the current directory to Python path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

if __name__ == "__main__":
    import uvicorn

    # On Windows with reload=True, uvicorn spawns a child that doesn't run this script.
    # The child creates the event loop before loading our app, so our policy is never set.
    # Playwright then fails with NotImplementedError. Use reload=False on Windows.
    # Set RELOAD=1 to force reload (browser will not work).
    use_reload = sys.platform != "win32" and os.environ.get("RELOAD", "1").lower() in (
        "1",
        "true",
        "yes",
    )

    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=8000,
        reload=use_reload,
    )
