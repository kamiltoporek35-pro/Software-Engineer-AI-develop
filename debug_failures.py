"""Debug script to inspect failed job extractions."""

import asyncio
import os
from dotenv import load_dotenv
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql+asyncpg://postgres:postgres@localhost:5432/job_scraper")


async def inspect_failures():
    """Check failed job extractions."""
    engine = create_async_engine(DATABASE_URL, echo=False)
    async_session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    try:
        async with async_session() as session:
            print("=== Failed Job Extractions ===\n")
            result = await session.execute(
                text("""
                SELECT 
                    je.id, 
                    je.source_url, 
                    je.domain,
                    je.status, 
                    je.extraction_method,
                    je.error_message,
                    je.retry_count,
                    je.created_at,
                    je.updated_at
                FROM job_extractions je
                WHERE je.status = 'failed'
                ORDER BY je.updated_at DESC
                LIMIT 10;
                """)
            )
            rows = result.fetchall()
            
            if not rows:
                print("No failed extractions found!")
            else:
                print(f"Found {len(rows)} failed extractions:\n")
                for row in rows:
                    print(f"ID: {row[0]}")
                    print(f"URL: {row[1]}")
                    print(f"Domain: {row[2]}")
                    print(f"Status: {row[3]}")
                    print(f"Method: {row[4]}")
                    print(f"Error: {row[5]}")
                    print(f"Retries: {row[6]}")
                    print(f"Created: {row[7]}")
                    print(f"Updated: {row[8]}")
                    print()
            
            # Check for builtin.com specifically
            print("\n=== Builtin.com Extractions ===\n")
            builtin_result = await session.execute(
                text("""
                SELECT 
                    je.id,
                    je.source_url,
                    je.status,
                    je.extraction_method,
                    je.error_message,
                    COUNT(vj.id) as valid_job_count
                FROM job_extractions je
                LEFT JOIN valid_jobs vj ON je.id = vj.extraction_id
                WHERE je.domain = 'builtin'
                GROUP BY je.id, je.source_url, je.status, je.extraction_method, je.error_message
                ORDER BY je.created_at DESC
                LIMIT 15;
                """)
            )
            builtin_rows = builtin_result.fetchall()
            
            success_count = 0
            failed_count = 0
            
            for row in builtin_rows:
                status = row[2]
                if status == 'completed':
                    success_count += 1
                    print(f"✓ {row[0][:8]}... COMPLETED | {row[1]}")
                elif status == 'failed':
                    failed_count += 1
                    print(f"✗ {row[0][:8]}... FAILED | {row[1]}")
                    print(f"  Error: {row[4]}")
                else:
                    print(f"• {row[0][:8]}... {status.upper()} | {row[1]}")
            
            print(f"\nSummary: {success_count} completed, {failed_count} failed")

    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(inspect_failures())
