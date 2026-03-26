"""Debug script to check what profile text is generated for empty users."""

import asyncio
import os
from dotenv import load_dotenv
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker
from app.models.database import User
from app.utils.profile_converter import user_profile_to_openai_text

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql+asyncpg://postgres:postgres@localhost:5432/job_scraper")


async def check_profile_text():
    """Check what text is generated for the empty profile user."""
    engine = create_async_engine(DATABASE_URL, echo=False)
    async_session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    try:
        async with async_session() as session:
            # Get the empty profile user
            user_id = "7a22f67b-7896-4dd6-88ee-49b7c72e8370"
            result = await session.execute(
                select(User).where(User.id == user_id)
            )
            user = result.scalar_one_or_none()
            
            if not user:
                print(f"User {user_id} not found!")
                return
            
            print(f"=== User Profile ===")
            print(f"ID: {user.id}")
            print(f"Name: {user.name_first} {user.name_middle} {user.name_last}")
            print(f"Title: {user.profile_title}")
            print(f"Email: {user.profile_email}")
            print(f"Summary: {user.profile_summary}")
            print(f"Cache: {user.profile_openai_cache}\n")
            
            # Generate profile text
            profile_text = user_profile_to_openai_text(user)
            print(f"=== Generated Profile Text ===")
            print(f"Length: {len(profile_text)} chars")
            print(f"Stripped length: {len(profile_text.strip())} chars")
            print(f"Content:\n{repr(profile_text)}\n")
            
            # Check if it's empty
            if not profile_text.strip():
                print("✓ Profile text is EMPTY (would return score 0)")
            else:
                print("✗ Profile text is NOT EMPTY (would send to OpenAI)")
                print(f"First 200 chars: {profile_text[:200]}")

    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(check_profile_text())
