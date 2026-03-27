"""Debug script to inspect job match scores in the database."""

import asyncio
import os
from dotenv import load_dotenv
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql+asyncpg://postgres:postgres@localhost:5432/job_scraper")


async def inspect_db():
    """Connect to database and inspect job match scores."""
    engine = create_async_engine(DATABASE_URL, echo=False)
    async_session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    try:
        async with async_session() as session:
            # Query job match results
            print("=== Querying job_match_results table ===\n")
            result = await session.execute(
                text("""
                SELECT jmr.id, jmr.valid_job_id, jmr.user_id, jmr.overall_score, jmr.created_at
                FROM job_match_results jmr
                ORDER BY jmr.created_at DESC
                LIMIT 10;
                """)
            )
            rows = result.fetchall()
            
            if not rows:
                print("No job match results found in database!")
            else:
                print(f"Found {len(rows)} job match results:\n")
                for row in rows:
                    print(f"  ID: {row[0]}")
                    print(f"  Valid Job ID: {row[1]}")
                    print(f"  User ID: {row[2]}")
                    print(f"  Overall Score: {row[3]}")
                    print(f"  Created At: {row[4]}")
                    print()
            
            # Get unique score values
            print("\n=== Unique overall_score values ===\n")
            unique_result = await session.execute(
                text("""
                SELECT DISTINCT overall_score, COUNT(*) as count
                FROM job_match_results
                GROUP BY overall_score
                ORDER BY overall_score;
                """)
            )
            unique_rows = unique_result.fetchall()
            for score, count in unique_rows:
                print(f"  Score {score}: {count} jobs")
            
            # Check for valid_jobs without match results
            print("\n=== Valid jobs without match results ===\n")
            no_match_result = await session.execute(
                text("""
                SELECT COUNT(*) as count
                FROM valid_jobs vj
                LEFT JOIN job_match_results jmr ON vj.id = jmr.valid_job_id
                WHERE jmr.id IS NULL AND vj.is_active = true;
                """)
            )
            count_row = no_match_result.scalar()
            print(f"  Jobs without match results: {count_row}\n")
            
            # Check user profile completeness
            print("=== User Profiles ===\n")
            user_result = await session.execute(
                text("""
                SELECT u.id, u.name_first, u.profile_title, u.profile_summary, 
                       COALESCE(u.profile_openai_cache, '') as has_cache
                FROM users u
                LIMIT 5;
                """)
            )
            user_rows = user_result.fetchall()
            for row in user_rows:
                print(f"  User ID: {row[0]}")
                print(f"  Name: {row[1]}")
                print(f"  Title: {row[2]}")
                print(f"  Summary length: {len(row[3]) if row[3] else 0} chars")
                print(f"  Cache filled: {bool(row[4])}")
                print()

    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(inspect_db())
