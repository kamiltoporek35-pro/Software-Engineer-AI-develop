"""Simpler debug: List recent builtin jobs with their status."""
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
            # Get all builtin jobs in recent order
            result = await session.execute(text("""
                SELECT vj.id, vj.title, je.source_url, je.status, 
                       COALESCE(jmr.overall_score, -1) as score,
                       je.error_message
                FROM valid_jobs vj
                JOIN job_extractions je ON vj.extraction_id = je.id
                LEFT JOIN job_match_results jmr ON vj.id = jmr.valid_job_id
                WHERE je.domain = 'builtin'
                ORDER BY je.created_at DESC
                LIMIT 20
            """))
            rows = result.fetchall()
            
            print("\nBUILTIN.COM JOBS - COMPARISON\n")
            print(f"{'Status':<12} | {'Score':<6} | {'Title':<50} | Error")
            print("-" * 130)
            
            for vj_id, title, url, status, score, error in rows:
                score_str = str(int(score)) if score >= 0 else "N/A"
                status_str = str(status).upper()
                title_short = (title[:45] + "...") if title and len(title) > 45 else title
                error_short = (error[:40] + "...") if error and len(error) > 40 else error
                print(f"{status_str:<12} | {score_str:<6} | {title_short:<50} | {error_short}")
            
    finally:
        await engine.dispose()

asyncio.run(check())
