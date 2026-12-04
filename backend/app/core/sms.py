"""短信验证码发送：阿里云号码认证服务·短信认证（RPC + HMAC-SHA1，纯标准库）+ 演示模式兜底。

关键：这套「赠送签名 + 纯数字模板 CODE（如 100001）」属于号码认证服务（Dypnsapi），
必须调 dypnsapi.aliyuncs.com 的 SendSmsVerifyCode；
不是标准短信服务 dysmsapi 的 SendSms（后者报 isv.SMS_TEMPLATE_ILLEGAL）。
官方示例签名即「恒创联众」、模板 CODE 即 100001。

配置在 .env / config.py：
- AccessKeyId / AccessKeySecret / SignName / TemplateCode 四项全填 → 真实下发；
- 任一缺失 → 演示模式：固定验证码（SMS_DEMO_CODE），不打真实短信，接口返回 demo=true。

模板变量：${code} 验证码、${min} 有效分钟数（与 TemplateParam 的 key 一致）。
验证码由本系统生成并直接下发（TemplateParam 传具体值），校验走本地 PhoneCode 表；
这种模式下阿里云接口不做核验（官方支持该用法）。
"""
import json
import uuid
import base64
import hashlib
import hmac
import urllib.parse
import urllib.request
from datetime import datetime, timezone

from .calllog import log_call
from ..config import settings

_ENDPOINT = "dypnsapi.aliyuncs.com"   # 号码认证服务（短信认证），非 dysmsapi
_VERSION = "2017-05-25"
_ACTION = "SendSmsVerifyCode"        # 官方接口：发送短信验证码（配套赠送签名/模板）


def is_demo_mode() -> bool:
    """强制演示码开关优先；否则凭证齐全才走真实短信，缺任一即演示模式"""
    if settings.FORCE_DEMO_CODE:
        return True
    return not all([
        settings.ALIYUN_SMS_ACCESS_KEY_ID,
        settings.ALIYUN_SMS_ACCESS_KEY_SECRET,
        settings.ALIYUN_SMS_SIGN_NAME,
        settings.ALIYUN_SMS_TEMPLATE_CODE,
    ])


def _percent_encode(s: str) -> str:
    """阿里云 RFC3986 编码：空格 %20（不是 +），保留 -_.~，其余 %XY 大写"""
    return urllib.parse.quote(str(s), safe="~")


def _sign(params: dict, secret: str) -> str:
    """阿里云 RPC 签名：排序参数 → 规范化查询串 → GET&/&串 → HMAC-SHA1(secret&) → base64"""
    canonical = "&".join(
        f"{_percent_encode(k)}={_percent_encode(v)}"
        for k, v in sorted(params.items(), key=lambda kv: kv[0])
    )
    string_to_sign = "GET&" + _percent_encode("/") + "&" + _percent_encode(canonical)
    digest = hmac.new(
        (secret + "&").encode("utf-8"),
        string_to_sign.encode("utf-8"),
        hashlib.sha1,
    ).digest()
    return base64.b64encode(digest).decode("utf-8")


def _send_aliyun(phone: str, code: str, ttl_min: int) -> dict:
    """真实下发：调用号码认证服务 SendSmsVerifyCode（RPC + GET）。返回 {ok, provider, ...}"""
    params = {
        "SignatureMethod": "HMAC-SHA1",
        "SignatureNonce": uuid.uuid4().hex,
        "AccessKeyId": settings.ALIYUN_SMS_ACCESS_KEY_ID,
        "SignatureVersion": "1.0",
        "Timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "Action": _ACTION,
        "Version": _VERSION,
        "RegionId": settings.ALIYUN_SMS_REGION_ID or "cn-hangzhou",
        # 号码认证服务字段名是 PhoneNumber（单数），不是标准短信服务的 PhoneNumbers
        "PhoneNumber": phone,
        "SignName": settings.ALIYUN_SMS_SIGN_NAME,
        "TemplateCode": settings.ALIYUN_SMS_TEMPLATE_CODE,
        "TemplateParam": json.dumps(
            {"code": str(code), "min": str(ttl_min)},
            ensure_ascii=False, separators=(",", ":"),
        ),
        "ValidTime": str(ttl_min * 60),   # 秒，网关侧有效期（本地 PhoneCode 仍按 ttl_min 校验）
        "CodeLength": str(len(str(code))),  # 验证码位数 4~8
        "Format": "JSON",
    }
    params["Signature"] = _sign(params, settings.ALIYUN_SMS_ACCESS_KEY_SECRET)
    # 请求串同样用 RFC3986 编码，与签名规范化一致（含 Signature 的 base64 字符）
    query = "&".join(f"{_percent_encode(k)}={_percent_encode(v)}" for k, v in params.items())
    url = f"https://{_ENDPOINT}/?{query}"
    try:
        with urllib.request.urlopen(url, timeout=12) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        ok = data.get("Code") == "OK"
        log_call("SMS.Aliyun", f"{phone} 下发 {'成功' if ok else '失败'} · {data.get('Code', '')}")
        return {
            "ok": ok, "provider": "aliyun",
            "code_desc": data.get("Message", ""),
            "raw": {k: data.get(k) for k in ("Code", "Message", "RequestId", "BizId")},
        }
    except Exception as e:
        # 绝不把异常详情（可能含签名 URL / AccessKey 相关串）返回给接口层
        log_call("SMS.Aliyun", f"{phone} 下发异常 {type(e).__name__}")
        return {"ok": False, "provider": "aliyun", "err_kind": "network", "error": "网络异常，请稍后重试"}


def send_code(phone: str, code: str, ttl_min: int = 5) -> dict:
    """统一入口：按配置走阿里云真实短信或演示模式。"""
    if is_demo_mode():
        log_call("SMS.Demo", f"{phone} 演示模式验证码 {code}（未真实下发）")
        return {"ok": True, "provider": "demo", "demo": True, "code": code}
    return _send_aliyun(phone, code, ttl_min)
