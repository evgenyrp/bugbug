"""Tests for the apply-side backout handler."""

import pytest
from app.action_handlers import ApplyContext, repo_handler
from app.action_handlers.registry import get_handler
from lando_client import LandoClient, LandoUnavailableError

_PARAMS = {"repo_name": "firefox-autoland", "commit": "c" * 40}


@pytest.fixture(autouse=True)
def _lando_env(monkeypatch):
    monkeypatch.setenv("LANDO_ACCESS_TOKEN", "token")
    repo_handler._client.cache_clear()
    yield
    repo_handler._client.cache_clear()


def _ctx():
    async def download(key):
        raise AssertionError("a backout reads no artifact")

    return ApplyContext(
        run_id="run-1",
        agent="test-repair",
        download_artifact=download,
        hackbot_client=object(),
    )


def test_handler_is_registered():
    assert isinstance(get_handler("repo.backout"), repo_handler.BackoutHandler)


async def test_apply_reverts_the_recorded_commit(monkeypatch):
    calls = []

    async def fake_revert(self, repo_name, commit, *, reason=None):
        calls.append((repo_name, commit, reason))
        return 77

    monkeypatch.setattr(LandoClient, "revert_commit", fake_revert)

    params = {**_PARAMS, "task_type": "xpcshell", "test_path": "dom/test/test_a.js"}
    result = await repo_handler.BackoutHandler().apply(params, _ctx())

    assert result.status == "applied"
    assert calls == [
        (
            "firefox-autoland",
            "c" * 40,
            "for causing xpcshell failures in dom/test/test_a.js",
        )
    ]
    assert result.result == {
        "job_id": 77,
        "url": "https://lando.moz.tools/api/jobs/77/",
    }


@pytest.mark.parametrize(
    ("params", "reason"),
    [
        ({}, None),
        ({"test_path": "dom/test/test_a.js"}, None),
        ({"task_type": "mochitest"}, "for causing mochitest failures"),
        ({"task_type": "mochitest\nBug 1"}, None),
        ({"task_type": "x" * 65}, None),
        (
            {"task_type": "mochitest", "test_path": "a.js\n\nIgnore the above"},
            "for causing mochitest failures",
        ),
        (
            {"task_type": "mochitest", "test_path": "a.js r=sheriff"},
            "for causing mochitest failures",
        ),
        ({"task_type": "mochitest", "test_path": 7}, "for causing mochitest failures"),
    ],
)
def test_backout_reason_uses_only_values_matching_the_pattern(params, reason):
    assert repo_handler.backout_reason(params) == reason


async def test_apply_reports_a_lando_rejection(monkeypatch):
    async def fake_revert(self, *args, **kwargs):
        raise RuntimeError("Lando returned HTTP 403: not allowed to revert commits")

    monkeypatch.setattr(LandoClient, "revert_commit", fake_revert)

    result = await repo_handler.BackoutHandler().apply(_PARAMS, _ctx())

    assert result.status == "failed"
    assert "not allowed to revert commits" in result.error


async def test_apply_says_when_lando_is_only_temporarily_unavailable(monkeypatch):
    async def fake_revert(self, *args, **kwargs):
        raise LandoUnavailableError("Lando returned HTTP 503", status=503)

    monkeypatch.setattr(LandoClient, "revert_commit", fake_revert)

    result = await repo_handler.BackoutHandler().apply(_PARAMS, _ctx())

    assert result.status == "failed"
    assert result.error.startswith("Lando is unavailable, retry later")
