import unittest
from unittest.mock import patch

import sync


def issue(number, *dependencies, feature=False):
    return {
        "id": number,
        "number": number,
        "repo": "katl",
        "assignees": {"totalCount": 0},
        "blocking": {"nodes": []},
        "closedByPullRequestsReferences": {"nodes": []},
        "milestone": {"title": "next-release"},
        "labels": {"nodes": [{"name": "feature"}] if feature else []},
        "blockedBy": {
            "nodes": [
                {
                    "id": abs(k),
                    "number": abs(k),
                    "closed": k < 0,
                    "stateReason": "COMPLETED" if k < 0 else None,
                    "repository": {"nameWithOwner": "katl-dev/katl"},
                }
                for k in dependencies
            ]
        },
    }


class FeatureTest(unittest.TestCase):
    def setUp(self):
        self.history = self.enterContext(
            patch.object(sync, "blocked_by", return_value=[])
        )

    def test_completed_prerequisites_survive_closure_and_reopen(self):
        root = issue(1, -2, feature=True)
        closed = issue(2, -3, 4, -5)
        closed["blockedBy"]["nodes"][-1]["stateReason"] = "NOT_PLANNED"
        self.history.side_effect = lambda k: {2: closed, 3: issue(3)}[k]["blockedBy"][
            "nodes"
        ]
        with patch.object(sync, "children", return_value=[]):
            (f,) = sync.features({1: root, 4: issue(4)})
            self.assertEqual(f.scope, {1})
            self.assertEqual(f.impact, {})
            self.assertEqual(
                sync.memberships([f]),
                {
                    1: {"Delivery for": ["katl-1"], "Scope of": ["katl-1"]},
                    2: {"Delivery for": ["katl-1"]},
                    3: {"Delivery for": ["katl-1"]},
                },
            )
            (reopened,) = sync.features({1: issue(1, 2, feature=True), 2: issue(2, -3)})
            self.assertEqual(reopened.impact, {2: 1})
            self.assertEqual(reopened.completed, {3})
            self.assertEqual(
                sync.memberships([reopened])[2]["Blocks feature"], ["katl-1"]
            )

    def test_shared_and_indirect_blockers(self):
        items = {
            1: issue(1, 3, 4, -6, feature=True),
            2: issue(2, 5, feature=True),
            3: issue(3, 5),
            4: issue(4, 5),
            5: issue(5),
            7: issue(7, 5),
        }
        with patch.object(sync, "children", return_value=[]):
            first, second = sync.features(items)
            self.assertEqual(first.impact, {3: 1, 4: 1, 5: 3})
            self.assertEqual(second.impact, {5: 1})
            self.assertEqual(
                sync.memberships([first, second])[5]["Blocks feature"],
                ["katl-1", "katl-2"],
            )
            items[1] = issue(1, -3, -4, feature=True)
            self.assertEqual(
                sync.memberships(sync.features(items))[5]["Delivery for"], ["katl-2"]
            )

    def test_nested_scope_includes_closed_children_and_their_open_siblings(self):
        def child(k, count):
            return {
                "id": k,
                "subIssues": {"totalCount": count},
                "repository": {"nameWithOwner": "katl-dev/extensions"},
            }

        root = issue(1, feature=True)
        with patch.object(
            sync,
            "children",
            side_effect=lambda k: {1: [child(2, 1)], 2: [child(3, 0)]}[k],
        ):
            (f,) = sync.features({1: root, 2: issue(2, 4), 4: issue(4)})
            self.assertEqual(f.scope, {1, 2, 3})
            self.assertEqual(f.impact, {4: 1})

    def test_only_planned_milestones_extend_scope(self):
        root = issue(1, feature=True)
        with (
            patch.object(sync, "children", return_value=[]),
            patch.object(sync, "pages", return_value=[{"id": 8}]),
        ):
            self.assertEqual(sync.scope_of(root), {1})
            root["milestone"] = {"id": "M", "title": "Planned: chrony"}
            self.assertEqual(sync.scope_of(root), {1, 8})

    def test_ready_in_release_or_feature(self):
        root = issue(1, 2, feature=True)
        prerequisite = issue(2)
        items = {1: root, 2: prerequisite}
        with patch.object(sync, "children", return_value=[]):
            membership = sync.memberships(sync.features(items))

        self.assertEqual(
            sync.desired(root, items, {}, "v1", membership)["Status"], "Blocked"
        )
        ready = sync.desired(prerequisite, items, {}, "v1", membership)
        self.assertEqual(ready["Status"], "Ready")
        self.assertIsNone(ready["Focus"])
        claimed = sync.desired(
            prerequisite, items, {"Active role": "Engineer"}, "v1", membership
        )
        self.assertEqual(claimed["Status"], "In progress")
        self.assertEqual(
            sync.desired(prerequisite, items, ready, "v1", {})["Status"], "Backlog"
        )
        release = sync.desired(prerequisite, items, {}, "next-release", {})
        self.assertEqual((release["Status"], release["Focus"]), ("Ready", "Release"))
