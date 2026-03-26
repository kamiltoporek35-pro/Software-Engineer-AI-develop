"""Check what domains and jobs exist."""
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
            # Check domains
            result = await session.execute(text("""
                SELECT DISTINCT domain, COUNT(*) as count
                FROM job_extractions
                GROUP BY domain
                ORDER BY count DESC
            """))
            rows = result.fetchall()
            
            print("\nDOMAINS IN DATABASE:")
            for domain, count in rows:
                print(f"  {domain}: {count} jobs")
            
            # Check job_extractions status counts
            print("\nEXTRACTION STATUS SUMMARY:")
            result = await session.execute(text("""
                SELECT status, COUNT(*) as count
                FROM job_extractions
                GROUP BY status
            """))
            status_rows = result.fetchall()
            for status, count in status_rows:
                print(f"  {status}: {count} jobs")
            
            # Get recent jobs
            print("\n RECENT JOBS (ANY DOMAIN):")
            result = await session.execute(text("""
                SELECT domain, status, title, error_message
                FROM job_extractions
                ORDER BY created_at DESC
                LIMIT 15
            """))
            recent_rows = result.fetchall()
            for domain, status, title, error in recent_rows:
                title_short = (title[:40] + "...") if title and len(title) > 40 else (title or "N/A")
                error_short = (error[:40] + "...") if error and len(error) > 40 else ""
                print(f"  [{domain:10}] {str(status):10} | {title_short:<45} | {error_short}")
            
    finally:
        await engine.dispose()

asyncio.run(check())
