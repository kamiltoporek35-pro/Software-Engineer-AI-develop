"""Final debug: Show actual state matching what user sees in UI."""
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
            # Simulating what the API returns
            result = await session.execute(text("""
                SELECT 
                    vj.id,
                    COALESCE(vj.title, je.title) as title,
                    je.status,
                    COALESCE(jmr.overall_score, 0) as score,
                    CASE WHEN jmr.id IS NULL THEN 'no_match' ELSE 'has_match' END as match_status
                FROM valid_jobs vj
                LEFT JOIN job_extractions je ON vj.extraction_id = je.id
                LEFT JOIN job_match_results jmr ON vj.id = jmr.valid_job_id
                WHERE je.domain = 'builtin'
                ORDER BY je.created_at DESC
                LIMIT 20
            """))
            rows = result.fetchall()
            
            print("\n" + "=" * 100)
            print("BUILTIN.COM JOBS - AS THEY WOULD APPEAR IN UI")
            print("=" * 100)
            
            completed = []
            failed = []
            
            for vj_id, title, status, score, match_status in rows:
                title_short = (title[:50] + "...") if title and len(title) > 50 else (title or "[NO TITLE]")
                
                if status in ('COMPLETED', 'completed'):
                    completed.append((title_short, score, match_status))
                elif status in ('FAILED', 'failed'):
                    failed.append(title_short)
            
            print(f"\n✓ COMPLETED/SCRAPED ({len(completed)} jobs):")
            for i, (title, score, match_stat) in enumerate(completed, 1):
                badge = "Scraped" if i <= 3 else "Scraped"
                print(f"  {i}. [{badge}] Score:{score:3d} | {title}")
            
            print(f"\n✗ FAILED ({len(failed)} jobs):")
            for i, title in enumerate(failed, 1):
                print(f"  {i}. [Failed] [Rescrap] | {title}")
            
    finally:
        await engine.dispose()

asyncio.run(check())
