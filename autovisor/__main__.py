"""Allow running as: python -m autovisor"""
import asyncio
from .main import main

if __name__ == "__main__":
    asyncio.run(main())
