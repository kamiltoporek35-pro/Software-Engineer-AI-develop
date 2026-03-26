"""Check if valid_jobs are being created."""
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
            # Count valid jobs
            result = await session.execute(text("SELECT COUNT(*) FROM valid_jobs WHERE is_active = true;"))
            valid_count = result.scalar()
            print(f"Valid jobs: {valid_count}")
            
            # Count job extractions  
            result = await session.execute(text("SELECT COUNT(*) FROM job_extractions;"))
            extraction_count = result.scalar()
            print(f"Job extractions: {extraction_count}")
            
            # Get recent valid jobs
            print("\nRecent valid jobs:")
            result = await session.execute(text("""
                SELECT id, title, extraction_id FROM valid_jobs 
                WHERE is_active = true ORDER BY created_at DESC LIMIT 5
            """))
            rows = result.fetchall()
            for vj_id, title, ext_id in rows:
                title_str = (title[:50] if title else "NO TITLE")
                print(f"  {title_str} | ext_id: {ext_id[:12] if ext_id else 'NULL'}")
            
            # Get extraction details for those
            print("\nExtraction statuses:")
            result = await session.execute(text("""
                SELECT id, status, title, domain FROM job_extractions 
                ORDER BY created_at DESC LIMIT 8
            """))
            rows = result.fetchall()
            for ext_id, status, title, domain in rows:
                title_str = (title[:40] if title else "NO TITLE")
                print(f"  [{domain:10}] {status:10} | {title_str}")
    finally:
        await engine.dispose()

asyncio.run(check())
