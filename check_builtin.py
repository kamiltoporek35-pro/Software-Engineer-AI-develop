"""Simple script to check builtin.com failures."""
import asyncio
import os
from dotenv import load_dotenv
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker

load_dotenv()
DATABASE_URL = os.getenv('DATABASE_URL')

async def check():
    engine = create_async_engine(DATABASE_URL, echo=False)
    async_session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with async_session() as session:
        result = await session.execute(text(
            "SELECT source_url, status, error_message FROM job_extractions WHERE domain = 'builtin' AND status IN ('failed', 'completed') ORDER BY created_at DESC LIMIT 10"
        ))
        rows = result.fetchall()
        for url, status, error in rows:
            print(f'{status:10} | {url}')
            if error:
                print(f'   Error: {error[:150]}...')
                print()
    await engine.dispose()

asyncio.run(check())
