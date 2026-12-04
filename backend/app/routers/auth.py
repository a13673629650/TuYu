"""手机号验证：发码（60秒重发冷却/5分钟有效）+ 校验绑定。
敏感操作（建局/发起赴约投票/审核到达）由 core.auth.require_verified 拦截。"""
import re
import uuid
import random
from datetime import datetime, timedelta
from fastapi import APIRouter, Depends, HTTPException, Header
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from ..database import get_session
from ..models import PhoneCode, User
from ..core.auth import lookup_actor
from ..core.sms import send_code, is_demo_mode
from ..core.calllog import log_call
from ..config import settings

router = APIRouter(prefix="/api/auth", tags=["auth"])

CODE_TTL_MIN = 5
RESEND_COOLDOWN_SEC = 60
MAX_ATTEMPTS = 5
PHONE_RE = re.compile(r"^1[3-9]\d{9}$")


class SendCodeIn(BaseModel):
    phone: str


class VerifyCodeIn(BaseModel):
    phone: str
    code: str


def _mask(phone: str) -> str:
    return phone[:3] + "****" + phone[-4:] if len(phone) == 11 else phone


def _friendly_sms_error(result: dict) -> str:
    """把短信下发失败映射为可操作的友好提示，不暴露服务商原始文案/URL/错误码。"""
    if result.get("err_kind") == "network":
        return "短信服务暂时不可用，请稍后重试"
    raw = result.get("raw", {}) or {}
    ali_code = str(raw.get("Code", "")).upper()
    if "FREQUENCY" in ali_code or "LIMIT" in ali_code:
        return "发送过于频繁，请 60 秒后再试"
    if "SIGN" in ali_code:
        return "短信签名未生效，请联系管理员"
    if "TEMPLATE" in ali_code:
        return "短信模板未生效，请联系管理员"
    return "短信发送失败，请稍后重试"


@router.post("/send-code")
async def api_send_code(payload: SendCodeIn, session: AsyncSession = Depends(get_session)):
    phone = (payload.phone or "").strip()
    if not PHONE_RE.match(phone):
        raise HTTPException(400, "请输入有效的 11 位手机号")

    now = datetime.now()
    last = (await session.execute(
        select(PhoneCode).where(PhoneCode.phone == phone).order_by(PhoneCode.created_at.desc())
    )).scalars().first()
    if last and last.created_at:
        elapsed = (now - last.created_at).total_seconds()
        if elapsed < RESEND_COOLDOWN_SEC:
            raise HTTPException(429, f"验证码发送过于频繁，请 {int(RESEND_COOLDOWN_SEC - elapsed)} 秒后重试")

    code = settings.SMS_DEMO_CODE if is_demo_mode() else f"{random.randint(0, 999999):06d}"
    result = send_code(phone, code, CODE_TTL_MIN)
    if not result.get("ok"):
        # 错误脱敏：只按错误类别返回友好中文，绝不透传短信服务商原始文案/URL/错误码
        raise HTTPException(502, _friendly_sms_error(result))

    pc = PhoneCode(
        id=uuid.uuid4().hex, phone=phone, code=code,
        expires_at=now + timedelta(minutes=CODE_TTL_MIN), attempts=0, used=False,
    )
    session.add(pc)
    await session.commit()
    log_call("Auth.SendCode", f"{_mask(phone)} 发码成功")
    out = {
        "ok": True, "phone_masked": _mask(phone),
        "expires_in": CODE_TTL_MIN * 60, "demo": bool(result.get("demo")),
    }
    # 演示模式返回验证码，界面直接显示，方便无凭证时演示完整流程
    if result.get("demo"):
        out["demo_code"] = code
    return out


@router.post("/verify-code")
async def api_verify_code(
    payload: VerifyCodeIn,
    x_token: str = Header("", alias="X-User-Token"),
    session: AsyncSession = Depends(get_session),
):
    phone = (payload.phone or "").strip()
    code = (payload.code or "").strip()
    # 取该手机号最近一条未使用、未过期的验证码
    pc = (await session.execute(
        select(PhoneCode).where(
            PhoneCode.phone == phone, PhoneCode.used == False,
            PhoneCode.expires_at > datetime.now(),
        ).order_by(PhoneCode.created_at.desc())
    )).scalars().first()
    if not pc:
        raise HTTPException(400, "验证码已过期或不存在，请重新获取")

    if code != pc.code:
        pc.attempts = (pc.attempts or 0) + 1
        if pc.attempts >= MAX_ATTEMPTS:
            pc.used = True  # 锁定该码
            await session.commit()
            raise HTTPException(429, "错误次数过多，验证码已失效，请重新获取")
        await session.commit()
        raise HTTPException(400, f"验证码错误，还可尝试 {MAX_ATTEMPTS - pc.attempts} 次")

    # 校验通过：验证码作废
    pc.used = True
    await session.commit()

    from ..schemas import UserSelf

    # 手机号 = 账号主键：该号已绑定过账号则恢复同一身份（信誉/画像/身份标签随号入库），
    # 否则把当前游客身份绑定为该手机号的新账号。前端据此重建 me 与会话令牌。
    existing = (await session.execute(
        select(User).where(User.phone == phone, User.phone_verified == True)
    )).scalars().first()
    restored = existing is not None
    if existing:
        target = existing
    else:
        actor = await lookup_actor(x_token, session)
        if not actor:
            raise HTTPException(401, "会话令牌无效，请刷新页面后重试")
        target = actor
        target.phone = phone
        target.phone_verified = True
        if not target.identity:
            target.identity = "passersby"
    await session.commit()
    await session.refresh(target)
    log_call("Auth.Verify", f"{_mask(phone)} 验证通过，{'恢复账号' if restored else '绑定新账号'} {target.id[:8]}")
    return {
        "ok": True, "phone_masked": _mask(phone), "phone_verified": True,
        "restored": restored, "token": target.token,
        "user": UserSelf.model_validate(target).model_dump(),
    }


@router.get("/status")
async def auth_status(
    x_token: str = Header("", alias="X-User-Token"),
    session: AsyncSession = Depends(get_session),
):
    """查当前用户手机验证状态（前端启动时决定是否拦截敏感操作）"""
    actor = await lookup_actor(x_token, session)
    demo = is_demo_mode()
    if not actor:
        return {"phone_verified": False, "phone_masked": "", "demo_mode": demo,
                "demo_code": settings.SMS_DEMO_CODE if demo else "", "user": None}
    from ..schemas import UserSelf
    phone = actor.phone or ""
    return {
        "phone_verified": bool(actor.phone_verified),
        "phone_masked": _mask(phone) if phone else "",
        "demo_mode": demo,
        "demo_code": settings.SMS_DEMO_CODE if demo else "",
        "user": UserSelf.model_validate(actor).model_dump(),
    }
