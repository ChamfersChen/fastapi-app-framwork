from datetime import datetime
from enum import Enum, StrEnum
from typing import Optional

import sqlalchemy as sa
from pydantic import BaseModel
from sqlalchemy import DateTime, String, func
from sqlalchemy.orm import Mapped, mapped_column

# from src.models import Base
from src.db.engine import Base
from src.models.types import StringUUID


class AccountStatus(StrEnum):
    PENDING = "pending"
    UNINITIALIZED = "uninitialized"
    ACTIVE = "active"
    BANNED = "banned"
    CLOSED = "closed"

class AccountRoles(Enum):
    USER = "user"
    ADMIN = "admin"

class Account(Base):
    __tablename__ = "account"
    id: Mapped[str] = mapped_column(StringUUID, server_default=sa.text("uuid_generate_v4()"), primary_key=True)
    name: Mapped[str] = mapped_column(String(255))
    email: Mapped[str] = mapped_column(String(255))
    password: Mapped[Optional[str]] = mapped_column(String(255))
    password_salt: Mapped[Optional[str]] = mapped_column(String(255))
    role: Mapped[AccountRoles] = mapped_column(String(255), nullable=False, default=AccountRoles.USER.value)
    status: Mapped[str] = mapped_column(String(16), server_default=sa.text("'active'::character varying"))
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.current_timestamp(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.current_timestamp(), nullable=False)


class AccountModel(BaseModel):
    name: str
    password: str
    email: str

class AccountLoginModel(BaseModel):
    email: str
    password: str
