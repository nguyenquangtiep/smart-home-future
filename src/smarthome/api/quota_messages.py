"""HTTP answers for the AI quota (V5.0.2): fixed codes, Vietnamese messages and a retry delay."""

from fastapi import HTTPException, status

from smarthome.agent.quota import QuotaExceededError, QuotaScope

_MESSAGES = {
    QuotaScope.CONCURRENCY: "Yêu cầu AI trước của bạn vẫn đang chạy. Đợi nó xong rồi thử lại.",
    QuotaScope.VISITOR_MINUTE: "Bạn đã gửi quá nhiều yêu cầu AI trong một phút.",
    QuotaScope.NETWORK_MINUTE: "Mạng của bạn đã gửi quá nhiều yêu cầu AI trong một phút.",
    QuotaScope.VISITOR_DAY: "Bạn đã dùng hết lượt AI dùng thử của hôm nay.",
    QuotaScope.NETWORK_DAY: "Mạng của bạn đã dùng hết lượt AI dùng thử của hôm nay.",
    QuotaScope.POOL_DAY: "Đã hết ngân sách AI hôm nay cho nhóm tài khoản này.",
    QuotaScope.GLOBAL_MINUTE: "Hệ thống đang nhận quá nhiều yêu cầu AI. Thử lại sau ít phút.",
    QuotaScope.GLOBAL_DAY: "Hệ thống đã dùng hết ngân sách AI của hôm nay.",
    QuotaScope.TOKENS_MINUTE: "Hệ thống đã dùng hết hạn mức token AI của phút này.",
}


def _wait_text(seconds: int) -> str:
    if seconds < 60:
        return f"{seconds} giây"
    minutes = -(-seconds // 60)
    if minutes < 120:
        return f"{minutes} phút"
    return f"{-(-minutes // 60)} giờ"


def quota_exceeded(denied: QuotaExceededError) -> HTTPException:
    wait = denied.retry_after_s
    return HTTPException(
        status.HTTP_429_TOO_MANY_REQUESTS,
        detail={
            "code": "AI_QUOTA_EXCEEDED",
            "message": f"{_MESSAGES[denied.scope]} Thử lại sau khoảng {_wait_text(wait)}.",
            "scope": denied.scope.value,
            "retry_after_s": wait,
        },
        headers={"Retry-After": str(wait)},
    )


def quota_unavailable() -> HTTPException:
    return HTTPException(
        status.HTTP_503_SERVICE_UNAVAILABLE,
        detail={
            "code": "AI_QUOTA_UNAVAILABLE",
            "message": "Không kiểm tra được hạn mức AI, nên chưa gửi yêu cầu. Thử lại sau.",
        },
        headers={"Retry-After": "30"},
    )


def request_too_large() -> HTTPException:
    return HTTPException(
        413,
        detail={
            "code": "AI_REQUEST_TOO_LARGE",
            "message": "Dữ liệu gửi cho AI quá lớn. Hãy rút gọn yêu cầu.",
        },
    )
