"""Check match scores for the specific jobs."""
import asyncio
import os
from dotenv import load_dotenv
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker

load_dotenv()
DATABASE_URL = os.getenv('DATABASE_URL')

async def check_scores():
    engine = create_async_engine(DATABASE_URL, echo=False)
    async_session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    
    try:
        async with async_session() as session:
            # Get builtin jobs with match info
            result = await session.execute(text("""
                SELECT 
                    vj.id, vj.title, je.source_url,
                    COALESCE(jmr.overall_score, -1) as score,
                    jmr.summary,
                    ROW_NUMBER() OVER (ORDER BY je.created_at DESC) as row_num
                FROM valid_jobs vj
                JOIN job_extractions je ON vj.extraction_id = je.id
                LEFT JOIN job_match_results jmr ON vj.id = jmr.valid_job_id
                WHERE je.domain = 'builtin' AND je.status = 'COMPLETED'::extractionstatus
                ORDER BY je.created_at DESC
                LIMIT 20
            """))
            rows = result.fetchall()
            
            print("\nBUILTIN.COM JOBS - MATCH SCORE ANALYSIS\n")
            print(f"{'#':<3} {'Score':<6} {'Title':<50} {'Summary':<40}")
            print("-" * 110)
            
            for vj_id, title, url, score, summary, row_num in rows:
                score_str = str(int(score)) if score >= 0 else "NONE"
                title_short = (title[:47] + "...") if title and len(title) > 50 else (title or "")
                summary_short = (summary[:37] + "...") if summary and len(summary) > 40 else (summary or "")
                
                prefix = "⚠️ " if score == 0 else "✓ "
                print(f"{row_num:<3} {score_str:<6} {title_short:<50} {summary_short:<40}")
            
    finally:
        await engine.dispose()

asyncio.run(check_scores())
