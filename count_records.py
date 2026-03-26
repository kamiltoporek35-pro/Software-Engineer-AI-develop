"""Debug: Simple count of all records."""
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
    
    try:
        async with async_session() as session:
            # Count each table
            print("\nRecords by domain:")
            result = await session.execute(text("SELECT domain, COUNT(*) FROM job_extractions GROUP BY domain;"))
            for domain, count in result:
                print(f"  {domain}: {count}")
            
            # Get first few job extractions
            print("\nFirst 5 job_extractions:")
            result = await session.execute(text("SELECT domain, status, title FROM job_extractions LIMIT 5;"))
            for domain, status, title in result:
                print(f"  {domain} | {status} | {title[:40] if title else 'NULL'}")
            
    finally:
        await engine.dispose()

asyncio.run(check())
