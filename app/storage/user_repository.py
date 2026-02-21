from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.models.database import User
from app.services.auth_service import AuthService
from app.core.logging import get_logger

logger = get_logger(__name__)


class UserRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_by_email(self, email: str) -> User | None:
        """Get user by email"""
        stmt = select(User).where(User.email == email.lower().strip())
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_by_id(self, user_id: str) -> User | None:
        """Get user by ID"""
        stmt = select(User).where(User.id == user_id)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def create(self, email: str, password: str) -> User:
        """Create a new user with hashed password"""
        email = email.lower().strip()
        password_hash = AuthService.hash_password(password)
        
        user = User(
            email=email,
            password_hash=password_hash,
            is_active=True
        )
        
        self.session.add(user)
        await self.session.flush()
        logger.info("user_created", user_id=user.id, email=email)
        return user

    async def verify_credentials(self, email: str, password: str) -> User | None:
        """Verify user credentials and return user if valid"""
        user = await self.get_by_email(email)
        if not user or not user.is_active:
            return None
        
        if not AuthService.verify_password(password, user.password_hash):
            return None
        
        return user

    async def update_user(self, user_id: str, **kwargs) -> User | None:
        """Update user fields"""
        user = await self.get_by_id(user_id)
        if not user:
            return None
        
        for key, value in kwargs.items():
            if hasattr(user, key):
                setattr(user, key, value)
        
        await self.session.flush()
        return user

    async def deactivate(self, user_id: str) -> bool:
        """Deactivate a user"""
        user = await self.update_user(user_id, is_active=False)
        if user:
            logger.info("user_deactivated", user_id=user_id)
            return True
        return False
