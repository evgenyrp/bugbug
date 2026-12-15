"""Repo-domain recordable actions.

Agent code records a backout of a landed commit via :func:`record_backout`; the
apply side reverts it on the landing repo (see ``action_handlers/repo_handler.py``).
"""

from __future__ import annotations

from hackbot_runtime.actions.recorder import ActionsRecorder

BACKOUT_ACTION_TYPE = "repo.backout"


def record_backout(
    recorder: ActionsRecorder,
    *,
    repo_name: str,
    commit: str,
    task_type: str | None = None,
    test_path: str | None = None,
    reasoning: str | None = None,
) -> dict:
    """Record a backout of ``commit`` (a full git sha) from ``repo_name``.

    ``repo_name`` is the repo's name in Lando and Phabricator, e.g. ``firefox-autoland``.
    ``task_type`` and ``test_path`` name the failure the commit caused; the apply side
    builds the backout's commit message from them, never from ``reasoning``.
    """
    params = {"repo_name": repo_name, "commit": commit}
    if task_type:
        params["task_type"] = task_type
    if test_path:
        params["test_path"] = test_path
    return recorder.record(BACKOUT_ACTION_TYPE, params, reasoning=reasoning)
