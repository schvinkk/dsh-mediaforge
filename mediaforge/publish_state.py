"""发布状态机（领域层）。

规范化状态::

    draft_saved   草稿已保存，尚未提交平台
    submitted     已向平台提交（请求已发出）
    under_review  平台已受理，处于审核中
    published     平台确认公开可见（终态）
    rejected      平台拒绝 / 未通过审核
    failed        提交失败（可排查后重试）
    unknown_outcome  结果不确定（超时、断连、未拿到平台回执）

硬规则：

- 只允许 ``ALLOWED_TRANSITIONS`` 内的状态迁移；非法迁移抛 ``InvalidTransition``。
- **未知结果不能盲目重投**：``unknown_outcome`` 不允许直接回到 ``submitted``。必须先到平台
  核对真实结果，凭平台回执落位到 ``published`` / ``rejected`` / ``failed``，或回到
  ``draft_saved`` 重新整理后再走提交流程。
- 本状态机是领域层独立实现，不改动既有数据库里的 submission 状态取值。
"""
from __future__ import annotations

from typing import Any

# 规范化状态
DRAFT_SAVED = "draft_saved"
SUBMITTED = "submitted"
UNDER_REVIEW = "under_review"
PUBLISHED = "published"
REJECTED = "rejected"
FAILED = "failed"
UNKNOWN_OUTCOME = "unknown_outcome"

ALL_STATES = (
    DRAFT_SAVED,
    SUBMITTED,
    UNDER_REVIEW,
    PUBLISHED,
    REJECTED,
    FAILED,
    UNKNOWN_OUTCOME,
)

# 合法迁移表。
ALLOWED_TRANSITIONS: dict[str, frozenset[str]] = {
    DRAFT_SAVED: frozenset({SUBMITTED}),
    SUBMITTED: frozenset({UNDER_REVIEW, FAILED, UNKNOWN_OUTCOME}),
    UNDER_REVIEW: frozenset({PUBLISHED, REJECTED, FAILED, UNKNOWN_OUTCOME}),
    PUBLISHED: frozenset(),  # 终态
    REJECTED: frozenset({DRAFT_SAVED}),
    FAILED: frozenset({DRAFT_SAVED, SUBMITTED}),
    # 注意：unknown_outcome 不在目标里包含 submitted —— 禁止结果不明时直接重投。
    UNKNOWN_OUTCOME: frozenset({PUBLISHED, REJECTED, FAILED, DRAFT_SAVED}),
}

# 这些状态不允许直接重投到 submitted，必须先人工核查。
NO_DIRECT_RESUBMIT = frozenset({UNKNOWN_OUTCOME})

_TERMINAL = frozenset({PUBLISHED})


class InvalidTransition(ValueError):
    """非法的发布状态迁移。"""


def can_transition(current: str, target: str) -> bool:
    """判断 ``current -> target`` 是否为合法迁移。"""
    if current not in ALLOWED_TRANSITIONS or target not in ALLOWED_TRANSITIONS:
        return False
    return target in ALLOWED_TRANSITIONS[current]


def transition(current: str, target: str) -> str:
    """执行一次状态迁移；非法时抛 :class:`InvalidTransition`，成功返回新状态。"""
    if current not in ALLOWED_TRANSITIONS:
        raise InvalidTransition(f"未知的当前发布状态：{current}")
    if target not in ALLOWED_TRANSITIONS:
        raise InvalidTransition(f"未知的目标发布状态：{target}")
    if target not in ALLOWED_TRANSITIONS[current]:
        if current in NO_DIRECT_RESUBMIT and target == SUBMITTED:
            raise InvalidTransition(
                f"状态 {current} 结果不确定，不允许直接重投到 {target}；"
                "请先到平台核对真实结果，凭回执落位或回到草稿重新整理。"
            )
        raise InvalidTransition(f"不允许的发布状态迁移：{current} -> {target}")
    return target


def is_terminal(state: str) -> bool:
    return state in _TERMINAL


def describe(state: str) -> str:
    """返回状态的中文说明，供 UI / 清单展示。"""
    return {
        DRAFT_SAVED: "草稿已保存，尚未提交平台",
        SUBMITTED: "已向平台提交，等待受理",
        UNDER_REVIEW: "平台已受理，审核中",
        PUBLISHED: "平台确认公开可见",
        REJECTED: "平台拒绝或未通过审核",
        FAILED: "提交失败，可排查后重试",
        UNKNOWN_OUTCOME: "结果不确定，需到平台核对",
    }.get(state, "未知状态")


def transition_plan(current: str, target: str) -> dict[str, Any]:
    """返回一次迁移的结构化判定结果（供 API / 清单层使用）。"""
    legal = can_transition(current, target)
    return {
        "current": current,
        "target": target,
        "allowed": legal,
        "requires_manual_check": current in NO_DIRECT_RESUBMIT,
        "message": "允许迁移" if legal else f"非法迁移：{current} -> {target}",
    }
