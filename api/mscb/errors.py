"""誤りの形 {"code": "…", "message": "…"}（詳細設計書 7.1）。言葉は詳細仕様書 15章の調子に合わせる。"""

from __future__ import annotations

MESSAGES = {
    "unauthenticated": "ログインを確かめられませんでした。もう一度開いてください。",
    "not_registered": "利用の登録がありません。管理者にお知らせください。",
    "forbidden": "この操作は、あなたの役割ではできません。",
    "consent_required": "はじめに、使い道と約束を確かめて、同意してください。",
    "csrf": "画面からの操作として確かめられませんでした。画面を開き直してください。",
    "not_found": "見つかりませんでした。",
    "conflict": "ほかの操作と重なりました。画面を開き直してください。",
    "invalid": "入力を確かめてください。",
    "already_lit": "この結晶の灯は、すでに認められています。",
    "not_next_light": "この灯は、まだ申請できません。灯は1つめから順にともします。",
    "battle_locked": "この戦いには、まだ挑めません。",
    "self_certify": "自分の申請は、自分では認められません。",
    "agent_forbidden": "エージェントのアカウントでは、この操作はできません。",
}


class AppError(Exception):
    def __init__(self, status: int, code: str, message: str | None = None) -> None:
        super().__init__(code)
        self.status = status
        self.code = code
        self.message = message or MESSAGES.get(code, code)

    def body(self) -> dict[str, str]:
        return {"code": self.code, "message": self.message}


def forbidden(code: str = "forbidden") -> AppError:
    return AppError(403, code)


def not_found() -> AppError:
    return AppError(404, "not_found")


def invalid(message: str | None = None) -> AppError:
    return AppError(422, "invalid", message)


def conflict(code: str = "conflict", message: str | None = None) -> AppError:
    return AppError(409, code, message)
