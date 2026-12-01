import json

import httpx
from app import taskcluster

DECISION = "JAfynVmyQUSOJ1xXIdCuFg"


def _task(parent=DECISION, group=DECISION):
    extra = {"parent": parent} if parent is not None else {}
    return {"taskGroupId": group, "extra": extra}


def test_decision_scheduled_task_is_not_action_scheduled():
    # Everything the push itself schedules is parented to the decision task,
    # which is also the task group.
    assert taskcluster.is_action_scheduled(_task()) is False


def test_backfilled_task_is_action_scheduled():
    # Real shape from bug 6395: the failing build points at the backfill
    # action-callback task while its group is still the original decision task.
    task = _task(parent="Fg-IZvVBTwGr22Fx81om4A")
    assert taskcluster.is_action_scheduled(task) is True


def test_missing_parent_is_not_action_scheduled():
    assert taskcluster.is_action_scheduled(_task(parent=None)) is False
    assert taskcluster.is_action_scheduled({"taskGroupId": DECISION}) is False
    assert taskcluster.is_action_scheduled({}) is False


def test_get_hg_revision_reads_gecko_head_rev():
    task = {"payload": {"env": {"GECKO_HEAD_REV": "abc123"}}}
    assert taskcluster.get_hg_revision(task) == "abc123"
    assert taskcluster.get_hg_revision({"payload": {"env": {}}}) is None
    assert taskcluster.get_hg_revision({}) is None


def test_get_hg_revision_maps_github_checkout_to_hg(monkeypatch):
    monkeypatch.setattr(taskcluster.lando, "git_to_hg", {"cf70795": "39b0141"}.get)
    task = {
        "payload": {
            "env": {
                "GECKO_HEAD_REV": "cf70795",
                "GECKO_HEAD_REPOSITORY": "https://github.com/mozilla-firefox/firefox",
            }
        }
    }
    assert taskcluster.get_hg_revision(task) == "39b0141"


def test_errorsummary_groups_reads_group_results(monkeypatch):
    logs = {
        "public/test_info/a_errorsummary.log": [
            {"action": "test_groups", "groups": ["a.toml", "b.toml", "c.toml"]},
            {"action": "group_result", "group": "a.toml", "status": "OK"},
            {"action": "group_result", "group": "b.toml", "status": "ERROR"},
            {"action": "group_result", "group": "c.toml", "status": "SKIP"},
        ],
        "public/test_info/b_errorsummary.log": [
            {"action": "group_result", "group": "a.toml", "status": "TIMEOUT"},
        ],
    }

    class Queue:
        def listLatestArtifacts(self, task_id):
            names = [*logs, "public/logs/live_backing.log"]
            return {"artifacts": [{"name": name} for name in names]}

        def buildUrl(self, method, task_id, name):
            return name

    def get(url, **kwargs):
        text = "\n".join(json.dumps(line) for line in logs[url]) + "\nnot json"
        return httpx.Response(200, text=text, request=httpx.Request("GET", url))

    monkeypatch.setattr(taskcluster, "_get_queue", Queue)
    monkeypatch.setattr(taskcluster.httpx, "get", get)
    assert taskcluster.errorsummary_groups("TASK-A") == {
        "a.toml": False,
        "b.toml": False,
    }
