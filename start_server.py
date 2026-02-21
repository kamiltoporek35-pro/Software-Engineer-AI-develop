#!/usr/bin/env python3
"""
Startup script that fixes Windows Python 3.13 subprocess issue
"""
import asyncio
import sys
import os

# Fix for Windows subprocess issue with Python 3.13
if sys.platform == "win32":
    try:
        asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())
    except Exception:
        pass  # Fallback to default policy

# Add the current directory to Python path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# Now import and run uvicorn
if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app.main:app", host="0.0.0.0", port=8000, reload=True)
