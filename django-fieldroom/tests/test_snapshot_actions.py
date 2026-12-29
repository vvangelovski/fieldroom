from types import SimpleNamespace
from unittest import TestCase

from fieldroom import Resource


class Restricted(Resource):
    @classmethod
    def get_actions(cls):
        return [SimpleNamespace(key="inspect")]

    def has_action_permission(self, request, record, action):
        return request.user == record.owner


class SnapshotActions(TestCase):
    def test_batch_preserves_individual_policy(self):
        request = SimpleNamespace(user=1)
        records = [SimpleNamespace(pk=i, owner=i) for i in (1, 2)]
        self.assertEqual(Restricted().snapshot_actions(request, records), {1: ["inspect"], 2: []})
