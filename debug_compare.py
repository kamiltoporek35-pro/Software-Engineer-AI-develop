"""Debug: Compare failed vs successful builtin.com extractions."""
import asyncio
import os
from dotenv import load_dotenv
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker

load_dotenv()
DATABASE_URL = os.getenv('DATABASE_URL')

async def compare():
    engine = create_async_engine(DATABASE_URL, echo=False)
    async_session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    
    try:
        async with async_session() as session:
            print("=" * 100)
            print("BUILTIN.COM EXTRACTION COMPARISON: FAILED vs SUCCESSFUL")
            print("=" * 100)
            
            # Get failed extractions
            print("\n[FAILED EXTRACTIONS - TOP 3]")
            result = await session.execute(text("""
                SELECT je.id, je.source_url, je.status, je.extraction_method, 
                       je.error_message, je.retry_count, je.created_at
                FROM job_extractions je
                WHERE je.domain = 'builtin' AND je.status = 'FAILED'::extractionstatus
                ORDER BY je.created_at DESC 
                LIMIT 3
            """))
            failed_rows = result.fetchall()
            for row in failed_rows:
                print(f"\nID: {row[0][:12]}")
                print(f"URL: {row[1]}")
                print(f"Status: {row[2]}")
                print(f"Method: {row[3]}")
                print(f"Error: {row[4]}")
                print(f"Retry Count: {row[5]}")
            
            # Get successful extractions
            print("\n" + "=" * 100)
            print("[SUCCESSFUL EXTRACTIONS - RECENT]")
            result = await session.execute(text("""
                SELECT je.id, je.source_url, je.status, je.extraction_method, 
                       je.title, je.description, je.confidence_score, je.created_at
                FROM job_extractions je
                WHERE je.domain = 'builtin' AND je.status = 'COMPLETED'::extractionstatus
                ORDER BY je.created_at DESC 
                LIMIT 5
            """))
            success_rows = result.fetchall()
            for row in success_rows:
                print(f"\nID: {row[0][:12]}")
                print(f"URL: {row[1]}")
                print(f"Status: {row[2]}")
                print(f"Method: {row[3]}")
                print(f"Title: {row[4]}")
                print(f"Description length: {len(row[5]) if row[5] else 0}")
                print(f"Confidence: {row[6]}")
            
            # Check match scores for successful extractions
            print("\n" + "=" * 100)
            print("[MATCH SCORES FOR SUCCESSFUL JOBS]")
            result = await session.execute(text("""
                SELECT vj.title, je.source_url, jmr.overall_score, jmr.created_at
                FROM valid_jobs vj
                JOIN job_extractions je ON vj.extraction_id = je.id
                LEFT JOIN job_match_results jmr ON vj.id = jmr.valid_job_id
                WHERE je.domain = 'builtin' AND je.status = 'COMPLETED'::extractionstatus
                ORDER BY je.created_at DESC
                LIMIT 10
            """))
            match_rows = result.fetchall()
            for row in match_rows:
                score = row[2] if row[2] is not None else "NULL"
                print(f"Title: {row[0][:50]}")
                print(f"URL: {row[1]}")
                print(f"Match Score: {score}")
                print()
                
    finally:
        await engine.dispose()

asyncio.run(compare())
