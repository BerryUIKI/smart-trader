"""协议层异常与错误格式化。"""
from __future__ import annotations


class ConfigError(Exception):
    """配置或输入不合法。"""


class TransportError(Exception):
    """网络层失败（连接失败、超时、连接中断），重试耗尽后抛出。"""


class ApiError(Exception):
    """HTTP 非 2xx，或响应不是预期 JSON。"""

    def __init__(self, status, code=None, message=None, description=None, raw="", content_type="",
                 retry_after: float | None = None):
        self.status = status
        self.code = code
        self.message = message
        self.description = description
        self.raw = raw
        self.content_type = content_type
        self.retry_after = retry_after
        super().__init__(f"HTTP {status} code={code} {message}")


ERROR_HINTS = {
    1000: "检查 EXN_API_KEY 是否正确/过期，以及能否访问该账户",
    1001: "签名不匹配：检查私钥格式、系统时钟，以及 EXN-DATA/EXN-SIGN 是否为无 padding 的 base64url",
    1002: "权限不足：检查 Key 的 scope、账户授权和 IP 白名单",
    2000: "账户不存在，或该 Key 无权访问该账户",
    3001: "请求参数不合法：签名里的 path 必须与实际发送的路径（含 query 编码）完全一致",
    3015: "触发了端点限流，稍后再试",
    4000: "品种不存在：换一个可用品种（可先查 GET .../instruments）",
    4003: "市场休市：稍后再试或换品种",
    4004: "当前没有报价（可能休市）",
}


def format_api_error(error: ApiError) -> str:
    line = f"HTTP {error.status}"
    if error.code is not None:
        line += f" / code {error.code}"
    if error.message:
        line += f" / {error.message}"
    if error.description:
        line += f" — {error.description}"
    lines = [line]
    hint = ERROR_HINTS.get(error.code) if error.code is not None else None
    if hint:
        lines.append(f"  提示: {hint}")
    if error.raw and error.code is None:
        snippet = " ".join(error.raw.split())[:200]
        lines.append(f"  响应片段（{error.content_type or '未知 Content-Type'}）: {snippet}")
        if "html" in (error.content_type or "").lower():
            lines.append("  提示: 非 JSON 的 403/HTML 多来自边缘层：确认 EXN_DISCOVERY_BASE_URL 是 DNS widget 里的 Gateway 主机、User-Agent 非空、账号有访问权限")
    return "\n".join(lines)
