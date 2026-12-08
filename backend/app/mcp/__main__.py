"""Entry point: python -m backend.app.mcp"""
import asyncio

from .server import main

if __name__ == "__main__":
    asyncio.run(main())
