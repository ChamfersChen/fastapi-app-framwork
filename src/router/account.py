# src/backend/routes/account.py

from fastapi import APIRouter, Depends, HTTPException, Request
from redis import asyncio as aioredis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session

from src.db.engine import get_db_session
from src.db.redis import get_redis
from src.models.account import Account, AccountModel
from src.services.account_service import AccountService, RegisterService

# 创建路由实例
router = APIRouter(
    prefix="/account",  # 可选：为所有account路由添加前缀
    tags=["accounts"]  # 为API文档添加标签
)


@router.post("/regist")
async def create_user(
    account: AccountModel, 
    db_session: Session = Depends(get_db_session)
):
    """
    创建新用户
    
    :param account: 账户信息
    :param db_session: 数据库会话
    :return: 创建的账户响应
    """
    try:
        account = await RegisterService.register(account.email, account.name, session=db_session, password=account.password)
        return {"success": True, "message": "Account created successfully"}
    except Exception as e:
        await db_session.rollback()
        raise HTTPException(
            status_code=500,
            detail=f"Failed to create account: {str(e)}"
        )

@router.post("/login")
async def login_account(
    account: AccountModel, 
    db_session: AsyncSession = Depends(get_db_session), 
    redis_client: aioredis.Redis = Depends(get_redis)
):
    """
    创建新用户
    
    :param account: 账户信息
    :param db_session: 数据库会话
    :return: 创建的账户响应
    """
    try:
        account_authed = await AccountService.authenticate(account.email, account.password, session=db_session)
        token_pair = await AccountService.login(account_authed, session=db_session, redis_client=redis_client)
        return {"result": "success", "data": token_pair.model_dump()}
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Failed to create account: {str(e)}"
        )

@router.post("/logout")
async def logout_account(
    request: Request,
    db_session: AsyncSession = Depends(get_db_session), 
    redis_client: aioredis.Redis = Depends(get_redis)
):
    current_account_id = getattr(request.state, "account_id", None)
    if not current_account_id:
        raise HTTPException(status_code=401, detail="Not authenticated")
    try:
        # account_authed = await AccountService.authenticate(account.email, account.password, session=db_session)
        account = await AccountService.load_logged_in_account(account_id=current_account_id, session=db_session)
        if not account:
            raise HTTPException(status_code=401, detail="Not authenticated")
        
        _ = await AccountService.logout(account=account, redis_client=redis_client)
        return {"result": "success", "data": "logout successful"}
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Failed to logout account: {str(e)}"
        )


@router.post("/refresh_token/{refresh_token}")
async def refresh_token(
    refresh_token: str, 
    db_session: AsyncSession = Depends(get_db_session), 
    redis_client: aioredis.Redis = Depends(get_redis)
):
    try:
        token_pair = await AccountService.refresh_token(refresh_token, session=db_session, redis_client=redis_client)
        return {"result": "success", "data": token_pair.model_dump()}
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Failed to create account: {str(e)}"
        )

@router.delete("/clear")
async def clear_accounts(
    db_session: AsyncSession = Depends(get_db_session), 
):
    """
    清空account数据库表
    
    :param db_session: 数据库会话
    :return: 操作结果
    """
    try:
        # 删除所有account记录
        await db_session.execute(Account.__table__.delete())
        await db_session.commit()
        
        return {
            "message": "Account table cleared successfully",
            "success": True
        }
    except Exception as e:
        await db_session.rollback()
        raise HTTPException(
            status_code=500,
            detail=f"Failed to clear account table: {str(e)}"
        )

@router.get("/username/{username}")
async def get_account_by_username(
    username: str, 
    db_session: AsyncSession = Depends(get_db_session),
):
    """
    根据用户名精确查找账户
    
    :param username: 用户名
    :param db_session: 数据库会话
    :return: 账户信息列表
    """
    try:
        # 精确查找指定用户名的账户
        result = await db_session.execute(
            select(Account).where(Account.name == username)
        )
        accounts = result.scalars().all()
        
        if not accounts:
            raise HTTPException(
                status_code=404,
                detail=f"Account with username '{username}' not found"
            )
        
        return [
            {"name": account.name, "email": account.email} for account in accounts
        ]
    except HTTPException as e:
        raise HTTPException(
            status_code=500,
            detail=f"Failed to fetch account: {str(e)}"
        )
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Failed to fetch account: {str(e)}"
        )