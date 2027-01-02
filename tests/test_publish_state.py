"""发布状态机测试（P0-F）。

覆盖合法/非法迁移、未知结果禁止盲目重投、终态判定，以及 publishing.py 的封装。
"""
from __future__ import annotations

import unittest

from mediaforge import publish_state, publishing
from mediaforge.publish_state import (
    ALLOWED_TRANSITIONS,
    DRAFT_SAVED,
    FAILED,
    PUBLISHED,
    REJECTED,
    SUBMITTED,
    UNDER_REVIEW,
    UNKNOWN_OUTCOME,
    InvalidTransition,
    can_transition,
    transition,
)


class PublishStateMachineTests(unittest.TestCase):
    def test_all_states_are_registered(self):
        self.assertEqual(
            set(publish_state.ALL_STATES),
            {DRAFT_SAVED, SUBMITTED, UNDER_REVIEW, PUBLISHED, REJECTED, FAILED, UNKNOWN_OUTCOME},
        )

    def test_legal_transitions(self):
        legal = [
            (DRAFT_SAVED, SUBMITTED),
            (SUBMITTED, UNDER_REVIEW),
            (SUBMITTED, FAILED),
            (SUBMITTED, UNKNOWN_OUTCOME),
            (UNDER_REVIEW, PUBLISHED),
            (UNDER_REVIEW, REJECTED),
            (UNDER_REVIEW, FAILED),
            (UNDER_REVIEW, UNKNOWN_OUTCOME),
            (REJECTED, DRAFT_SAVED),
            (FAILED, DRAFT_SAVED),
            (FAILED, SUBMITTED),
            (UNKNOWN_OUTCOME, PUBLISHED),
            (UNKNOWN_OUTCOME, REJECTED),
            (UNKNOWN_OUTCOME, FAILED),
            (UNKNOWN_OUTCOME, DRAFT_SAVED),
        ]
        for current, target in legal:
            self.assertTrue(can_transition(current, target), f"{current} -> {target}")
            self.assertEqual(transition(current, target), target)

    def test_illegal_transitions_rejected(self):
        illegal = [
            (DRAFT_SAVED, PUBLISHED),
            (DRAFT_SAVED, UNKNOWN_OUTCOME),
            (PUBLISHED, SUBMITTED),
            (PUBLISHED, DRAFT_SAVED),
            (REJECTED, SUBMITTED),
            (SUBMITTED, PUBLISHED),
        ]
        for current, target in illegal:
            self.assertFalse(can_transition(current, target), f"{current} -> {target} 不应合法")
            with self.assertRaises(InvalidTransition):
                transition(current, target)

    def test_unknown_outcome_cannot_resubmit_directly(self):
        self.assertNotIn(SUBMITTED, ALLOWED_TRANSITIONS[UNKNOWN_OUTCOME])
        self.assertFalse(can_transition(UNKNOWN_OUTCOME, SUBMITTED))
        with self.assertRaises(InvalidTransition) as ctx:
            transition(UNKNOWN_OUTCOME, SUBMITTED)
        self.assertIn("不确定", str(ctx.exception))

    def test_unknown_outcome_can_settle_after_check(self):
        # 到平台核对后，可以凭回执落位到 published / rejected / failed，或回草稿。
        for target in (PUBLISHED, REJECTED, FAILED, DRAFT_SAVED):
            self.assertTrue(can_transition(UNKNOWN_OUTCOME, target))

    def test_published_is_terminal(self):
        self.assertTrue(publish_state.is_terminal(PUBLISHED))
        self.assertEqual(ALLOWED_TRANSITIONS[PUBLISHED], frozenset())
        for target in publish_state.ALL_STATES:
            if target != PUBLISHED:
                self.assertFalse(can_transition(PUBLISHED, target))

    def test_transition_plan_structure(self):
        plan = publish_state.transition_plan(UNKNOWN_OUTCOME, SUBMITTED)
        self.assertFalse(plan["allowed"])
        self.assertTrue(plan["requires_manual_check"])
        plan_ok = publish_state.transition_plan(FAILED, SUBMITTED)
        self.assertTrue(plan_ok["allowed"])
        self.assertFalse(plan_ok["requires_manual_check"])

    def test_unknown_state_rejected(self):
        with self.assertRaises(InvalidTransition):
            transition("bogus", SUBMITTED)
        with self.assertRaises(InvalidTransition):
            transition(DRAFT_SAVED, "bogus")

    def test_publishing_wrapper(self):
        self.assertEqual(publishing.assert_publish_transition(FAILED, SUBMITTED), SUBMITTED)
        with self.assertRaises(InvalidTransition):
            publishing.assert_publish_transition(UNKNOWN_OUTCOME, SUBMITTED)
        summary = publishing.publication_state_summary()
        states = {item["state"] for item in summary}
        self.assertEqual(states, set(publish_state.ALL_STATES))
        self.assertTrue(any(item["terminal"] for item in summary))

    def test_descriptions_are_present(self):
        for state in publish_state.ALL_STATES:
            self.assertTrue(publish_state.describe(state))


if __name__ == "__main__":
    unittest.main()
