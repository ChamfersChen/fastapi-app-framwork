import base64
import json
import logging
import secrets
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from typing import Any, Optional, cast

from pydantic import BaseModel
from redis import asyncio as aioredis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session
from werkzeug.exceptions import Unauthorized

from src.core.config import config
from src.core.helper import TokenManager
from src.core.passport import PassportService
from src.core.password import compare_password, hash_password, valid_password
from src.models.account import (
    Account,
    AccountStatus,
)
from src.services.errors.account import (
    AccountAlreadyExistsError,
    AccountLoginError,
    AccountNotFoundError,
    AccountPasswordError,
    AccountRegisterError,
    CurrentPasswordIncorrectError,
)
from src.services.errors.workspace import WorkSpaceNotAllowedCreateError


class TokenPair(BaseModel):
    access_token: str
    refresh_token: str

account_config = config.account

EDITION = account_config.edition # "SELF_HOSTED"
REFRESH_TOKEN_EXPIRE_DAYS = account_config.refresh_token_expire_days # 30
ACCESS_TOKEN_EXPIRE_MINUTES = account_config.access_token_expire_minutes # 30
REFRESH_TOKEN_PREFIX = "refresh_token:"
ACCOUNT_REFRESH_TOKEN_PREFIX = "account_refresh_token:"
REFRESH_TOKEN_EXPIRY = timedelta(days=30)


class AccountService:
    LOGIN_MAX_ERROR_LIMITS = 5
    FORGOT_PASSWORD_MAX_ERROR_LIMITS = 5
    CHANGE_EMAIL_MAX_ERROR_LIMITS = 5
    OWNER_TRANSFER_MAX_ERROR_LIMITS = 5

    @staticmethod
    def _get_refresh_token_key(refresh_token: str) -> str:
        return f"{REFRESH_TOKEN_PREFIX}{refresh_token}"

    @staticmethod
    def _get_account_refresh_token_key(account_id: str) -> str:
        return f"{ACCOUNT_REFRESH_TOKEN_PREFIX}{account_id}"

    @staticmethod
    async def _store_refresh_token(refresh_token: str, account_id: str, redis_client: aioredis.Redis) -> None:
        await redis_client.setex(AccountService._get_refresh_token_key(refresh_token), REFRESH_TOKEN_EXPIRY, account_id)
        await redis_client.setex(
            AccountService._get_account_refresh_token_key(account_id), REFRESH_TOKEN_EXPIRY, refresh_token
        )

    @staticmethod
    async def _delete_refresh_token(refresh_token: str, account_id: str, redis_client: aioredis.Redis) -> None:
        await redis_client.delete(AccountService._get_refresh_token_key(refresh_token))
        await redis_client.delete(AccountService._get_account_refresh_token_key(account_id))

    @staticmethod
    async def load_user(user_id: str, session: AsyncSession) -> None | Account:
        # account = session.query(Account).filter_by(id=user_id).first()
        result = await session.execute(
            select(Account).where(Account.id == user_id)
        )
        account = result.scalar_one_or_none()
        if not account:
            return None

        if account.status == AccountStatus.BANNED.value:
            raise Unauthorized("Account is banned.")

        return cast(Account, account)

    @staticmethod
    def get_account_jwt_token(account: Account) -> str:
        exp_dt = datetime.now(UTC) + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
        exp = int(exp_dt.timestamp())
        payload = {
            "account_id": account.id,
            "exp": exp,
            "iss": EDITION,
            "sub": "Console API Passport",
        }

        token: str = PassportService().issue(payload)
        return token

    @staticmethod
    async def authenticate(email: str, password: str, session: AsyncSession, invite_token: Optional[str] = None) -> Account:
        """authenticate account with email and password"""

        # account = db.session.query(Account).filter_by(email=email).first()
        result = await session.execute(
            select(Account).where(Account.email == email)
        )
        account = result.scalar_one_or_none()
        if not account:
            raise AccountNotFoundError()

        if account.status == AccountStatus.BANNED.value:
            raise AccountLoginError("Account is banned.")

        if password and invite_token and account.password is None:
            # if invite_token is valid, set password and password_salt
            salt = secrets.token_bytes(16)
            base64_salt = base64.b64encode(salt).decode()
            password_hashed = hash_password(password, salt)
            base64_password_hashed = base64.b64encode(password_hashed).decode()
            account.password = base64_password_hashed
            account.password_salt = base64_salt

        if account.password is None or not compare_password(password, account.password, account.password_salt):
            raise AccountPasswordError("Invalid email or password.")

        await session.commit()

        return cast(Account, account)

    @staticmethod
    async def update_account_password(account:Account, password, new_password, session: AsyncSession):
        """update account password"""
        if account.password and not compare_password(password, account.password, account.password_salt):
            raise CurrentPasswordIncorrectError("Current password is incorrect.")

        # may be raised
        valid_password(new_password)

        # generate password salt
        salt = secrets.token_bytes(16)
        base64_salt = base64.b64encode(salt).decode()

        # encrypt password with salt
        password_hashed = hash_password(new_password, salt)
        base64_password_hashed = base64.b64encode(password_hashed).decode()
        account.password = base64_password_hashed
        account.password_salt = base64_salt
        await session.commit()
        return account

    @staticmethod
    async def create_account(
        email: str,
        name: str,
        session: AsyncSession,
        password: Optional[str] = None,
        is_setup: Optional[bool] = False,

    ) -> Account:
        """create account"""
        result = await session.execute(
            select(Account).where(Account.email == email)
        )
        account = result.scalar_one_or_none()
        if account:
            raise AccountAlreadyExistsError("Account already exists.")
        account = Account()
        account.email = email
        account.name = name

        if password:
            # generate password salt
            salt = secrets.token_bytes(16)
            base64_salt = base64.b64encode(salt).decode()

            # encrypt password with salt
            password_hashed = hash_password(password, salt)
            base64_password_hashed = base64.b64encode(password_hashed).decode()

            account.password = base64_password_hashed
            account.password_salt = base64_salt

        session.add(account)
        await session.commit()
        return account

    @staticmethod
    def generate_account_deletion_verification_code(account: Account, redis_client: aioredis.Redis) -> tuple[str, str]:
        code = "".join([str(secrets.randbelow(exclusive_upper_bound=10)) for _ in range(6)])
        token = TokenManager.generate_token(
            account=account, token_type="account_deletion", redis_client=redis_client, additional_data={"code": code}
        )
        return token, code

    @staticmethod
    def verify_account_deletion_code(token: str, code: str, redis_client: aioredis.Redis) -> bool:
        token_data = TokenManager.get_token_data(token, "account_deletion", redis_client)
        if token_data is None:
            return False

        if token_data["code"] != code:
            return False

        return True


    @staticmethod
    async def close_account(account: Account, session: AsyncSession) -> None:
        """Close account"""
        account.status = AccountStatus.CLOSED.value
        await session.commit()

    @staticmethod
    async def update_account(account, session:AsyncSession, **kwargs):
        """Update account fields"""
        for field, value in kwargs.items():
            if hasattr(account, field):
                setattr(account, field, value)
            else:
                raise AttributeError(f"Invalid field: {field}")

        session.commit()
        return account


    @staticmethod
    async def login(account: Account, session: AsyncSession, redis_client: aioredis.Redis, *, ip_address: Optional[str] = None) -> TokenPair:
        # if ip_address:
        #     AccountService.update_login_info(account=account, ip_address=ip_address)

        if account.status == AccountStatus.PENDING.value:
            account.status = AccountStatus.ACTIVE.value
            await session.commit()

        access_token = AccountService.get_account_jwt_token(account=account)
        refresh_token = _generate_refresh_token()

        await AccountService._store_refresh_token(refresh_token, account.id, redis_client=redis_client)

        return TokenPair(access_token=access_token, refresh_token=refresh_token)

    @staticmethod
    async def logout(*, account: Account, redis_client: aioredis.Redis) -> None:
        refresh_token = await redis_client.get(AccountService._get_account_refresh_token_key(account.id))
        if refresh_token:
            AccountService._delete_refresh_token(refresh_token, account.id, redis_client=redis_client)

    @staticmethod
    async def refresh_token(refresh_token: str, session: AsyncSession, redis_client: aioredis.Redis) -> TokenPair:
        # Verify the refresh token
        account_id = await redis_client.get(AccountService._get_refresh_token_key(refresh_token))
        if not account_id:
            raise ValueError("Invalid refresh token")

        account = await AccountService.load_user(account_id, session=session)
        # account = await AccountService.load_user(account_id.decode("utf-8"))
        if not account:
            raise ValueError("Invalid account")

        # Generate new access token and refresh token
        new_access_token = AccountService.get_account_jwt_token(account)
        new_refresh_token = _generate_refresh_token()

        await AccountService._delete_refresh_token(refresh_token, account.id, redis_client=redis_client)
        await AccountService._store_refresh_token(new_refresh_token, account.id, redis_client=redis_client)

        return TokenPair(access_token=new_access_token, refresh_token=new_refresh_token)

    @staticmethod
    async def load_logged_in_account(*, account_id: str, session: AsyncSession):
        return await AccountService.load_user(account_id, session=session)


    @classmethod
    def generate_reset_password_token(
        cls,
        email: str,
        redis_client: aioredis.Redis,
        account: Optional[Account] = None,
        code: Optional[str] = None,
        additional_data: dict[str, Any] = {},
    ):
        if not code:
            code = "".join([str(secrets.randbelow(exclusive_upper_bound=10)) for _ in range(6)])
        additional_data["code"] = code
        token = TokenManager.generate_token(
            account=account, email=email, token_type="reset_password", additional_data=additional_data, redis_client=redis_client
        )
        return code, token

    @classmethod
    def generate_change_email_token(
        cls,
        email: str,
        redis_client: aioredis.Redis,
        account: Optional[Account] = None,
        code: Optional[str] = None,
        old_email: Optional[str] = None,
        additional_data: dict[str, Any] = {},
    ):
        if not code:
            code = "".join([str(secrets.randbelow(exclusive_upper_bound=10)) for _ in range(6)])
        additional_data["code"] = code
        additional_data["old_email"] = old_email
        token = TokenManager.generate_token(
            account=account, email=email, token_type="change_email", additional_data=additional_data, redis_client=redis_client
        )
        return code, token

    @classmethod
    def revoke_reset_password_token(cls, token: str, redis_client: aioredis.Redis):
        TokenManager.revoke_token(token, "reset_password", redis_client=redis_client)

    @classmethod
    def revoke_change_email_token(cls, token: str, redis_client: aioredis.Redis):
        TokenManager.revoke_token(token, "change_email", redis_client=redis_client)

    @classmethod
    def get_reset_password_data(cls, token: str, redis_client: aioredis) -> Optional[dict[str, Any]]:
        return TokenManager.get_token_data(token, "reset_password", redis_client=redis_client)

    @classmethod
    def get_change_email_data(cls, token: str, redis_client: aioredis) -> Optional[dict[str, Any]]:
        return TokenManager.get_token_data(token, "change_email", redis_client=redis_client)

    @staticmethod
    async def check_email_unique(email: str, session:AsyncSession) -> bool:
        result = await session.execute(
            select(Account).where(Account.email == email)
        )
        account = result.scalar_one_or_none()
        return account is None


class RegisterService:
    @classmethod
    def _get_invitation_token_key(cls, token: str) -> str:
        return f"member_invite:token:{token}"

    @classmethod
    async def setup(cls, email: str, name: str, password: str, ip_address: str, session: AsyncSession) -> None:
        """
        Setup dify

        :param email: email
        :param name: username
        :param password: password
        :param ip_address: ip address
        """
        try:
            # Register
            account = AccountService.create_account(
                email=email,
                name=name,
                password=password,
                is_setup=True,
            )

            # dify_setup = DifySetup(version=dify_config.project.version)
            # db.session.add(dify_setup)
            # await session.commit()
        except Exception as e:
            # db.session.query(DifySetup).delete()
            await session.delete(account)
            await session.commit()

            logging.exception("Setup account failed, email: %s, name: %s", email, name)
            raise ValueError(f"Setup failed: {e}")

    @classmethod
    async def register(
        cls,
        email,
        name,
        session: Session,
        password: Optional[str] = None,
        status: Optional[AccountStatus] = None,
        is_setup: Optional[bool] = False,
    ) -> Account:
        session.begin_nested()
        """Register account"""
        try:
            # email = email(email)
            account = await AccountService.create_account(
                email=email,
                name=name,
                password=password,
                is_setup=is_setup,
                session=session
            )
            account.status = AccountStatus.ACTIVE.value if not status else status.value

            session.commit()
        except WorkSpaceNotAllowedCreateError:
            session.rollback()
            logging.exception("Register failed")
            raise AccountRegisterError("Workspace is not allowed to create.")
        except AccountRegisterError as are:
            session.rollback()
            logging.exception("Register failed")
            raise are
        except Exception as e:
            session.rollback()
            logging.exception("Register failed")
            raise AccountRegisterError(f"Registration failed: {e}") from e

        return account


    @classmethod
    def is_valid_invite_token(cls, token: str, redis_client: aioredis.Redis) -> bool:
        data = redis_client.get(cls._get_invitation_token_key(token))
        return data is not None

    @classmethod
    def revoke_token(cls, workspace_id: str, email: str, token: str, redis_client: aioredis.Redis):
        if workspace_id and email:
            email_hash = sha256(email.encode()).hexdigest()
            cache_key = f"member_invite_token:{workspace_id}, {email_hash}:{token}"
            redis_client.delete(cache_key)
        else:
            redis_client.delete(cls._get_invitation_token_key(token))

    @classmethod
    def _get_invitation_by_token(
        cls, token: str, redis_client: aioredis.Redis, workspace_id: Optional[str] = None, email: Optional[str] = None
    ) -> Optional[dict[str, str]]:
        if workspace_id is not None and email is not None:
            email_hash = sha256(email.encode()).hexdigest()
            cache_key = f"member_invite_token:{workspace_id}, {email_hash}:{token}"
            account_id = redis_client.get(cache_key)

            if not account_id:
                return None

            return {
                "account_id": account_id.decode("utf-8"),
                "email": email,
                "workspace_id": workspace_id,
            }
        else:
            data = redis_client.get(cls._get_invitation_token_key(token))
            if not data:
                return None

            invitation: dict = json.loads(data)
            return invitation


def _generate_refresh_token(length: int = 64):
    token = secrets.token_hex(length)
    return token
