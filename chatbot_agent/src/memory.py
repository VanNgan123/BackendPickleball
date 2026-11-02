"""
memory.py — Quản lý lịch sử hội thoại theo session_id
"""
from collections import defaultdict
from typing import Any
from src.config import MAX_HISTORY_TURNS


class ConversationMemory:
    """
    Lưu lịch sử hội thoại trong bộ nhớ (in-memory).
    Mỗi session_id giữ tối đa MAX_HISTORY_TURNS lượt hội thoại.
    
    Format mỗi lượt (turn):
        {"role": "user" | "model", "parts": [{"text": "..."}]}
    """

    def __init__(self) -> None:
        # key: session_id (str), value: list of turns
        self._store: dict[str, list[dict[str, Any]]] = defaultdict(list)
        self._owners: dict[str, str] = {}
        self._pending_actions: dict[str, dict[str, Any]] = {}

    def get_history(self, session_id: str, owner_key: str) -> list[dict[str, Any]]:
        """Trả về toàn bộ lịch sử của session."""
        self._check_owner(session_id, owner_key)
        return list(self._store[session_id])

    def add_user_turn(self, session_id: str, owner_key: str, text: str) -> None:
        """Thêm lượt của user vào lịch sử."""
        self._claim(session_id, owner_key)
        self._store[session_id].append({
            "role": "user",
            "parts": [{"text": text}]
        })
        self._trim(session_id)

    def add_model_turn(self, session_id: str, owner_key: str, text: str) -> None:
        """Thêm lượt trả lời của model vào lịch sử."""
        self._claim(session_id, owner_key)
        self._store[session_id].append({
            "role": "model",
            "parts": [{"text": text}]
        })
        self._trim(session_id)

    def _trim(self, session_id: str) -> None:
        """Giữ tối đa MAX_HISTORY_TURNS lượt gần nhất."""
        history = self._store[session_id]
        if len(history) > MAX_HISTORY_TURNS:
            # Cắt từ đầu, giữ các lượt gần nhất
            self._store[session_id] = history[-MAX_HISTORY_TURNS:]

    def clear(self, session_id: str, owner_key: str) -> None:
        """Xóa toàn bộ lịch sử của session."""
        self._check_owner(session_id, owner_key)
        if session_id in self._store:
            del self._store[session_id]
        self._owners.pop(session_id, None)
        self._pending_actions.pop(session_id, None)

    def _claim(self, session_id: str, owner_key: str) -> None:
        owner = self._owners.get(session_id)
        if owner is not None and owner != owner_key:
            raise PermissionError("Session không thuộc người dùng hiện tại.")
        self._owners[session_id] = owner_key

    def _check_owner(self, session_id: str, owner_key: str) -> None:
        owner = self._owners.get(session_id)
        if owner is not None and owner != owner_key:
            raise PermissionError("Session không thuộc người dùng hiện tại.")

    def session_count(self) -> int:
        """Số session đang được lưu."""
        return len(self._store)

    def set_pending_action(
        self,
        session_id: str,
        owner_key: str,
        action: dict[str, Any],
    ) -> None:
        """Lưu thao tác nhạy cảm chờ người dùng xác nhận."""
        self._claim(session_id, owner_key)
        self._pending_actions[session_id] = {
            "owner_key": owner_key,
            "action": action,
        }

    def get_pending_action(
        self,
        session_id: str,
        owner_key: str,
    ) -> dict[str, Any] | None:
        """Lấy thao tác đang chờ xác nhận nếu thuộc đúng chủ sở hữu."""
        pending = self._pending_actions.get(session_id)
        if not pending:
            return None
        if pending.get("owner_key") != owner_key:
            raise PermissionError("Session không thuộc người dùng hiện tại.")
        return pending.get("action")

    def clear_pending_action(self, session_id: str, owner_key: str) -> None:
        """Xóa thao tác chờ xác nhận của session."""
        self._check_owner(session_id, owner_key)
        pending = self._pending_actions.get(session_id)
        if pending and pending.get("owner_key") != owner_key:
            raise PermissionError("Session không thuộc người dùng hiện tại.")
        self._pending_actions.pop(session_id, None)


# Singleton instance — dùng chung cho toàn bộ ứng dụng
memory_store = ConversationMemory()
