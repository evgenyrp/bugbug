"""Apply-side repo action: back out a landed commit."""

from __future__ import annotations

import logging
import re
from functools import lru_cache
from typing import Any

from lando_client import LandoClient, LandoUnavailableError

from app.action_handlers.base import ActionResult, ApplyContext

log = logging.getLogger(__name__)


_TASK_TYPE_RE = re.compile(r"[A-Za-z0-9_\-() ]{1,64}")
_TEST_PATH_RE = re.compile(r"[A-Za-z0-9_.+\-/]{1,200}")


def backout_reason(params: dict[str, Any]) -> str | None:
    """The reason Lando appends to the revert's subject, or None for Lando's default.

    Built only from a fixed template and the values that match a strict pattern, so
    nothing a model or a commit author wrote can reach the commit message.
    """
    task_type = params.get("task_type")
    if not isinstance(task_type, str) or not _TASK_TYPE_RE.fullmatch(task_type):
        return None
    reason = f"for causing {task_type} failures"
    test_path = params.get("test_path")
    if isinstance(test_path, str) and _TEST_PATH_RE.fullmatch(test_path):
        reason += f" in {test_path}"
    return reason


@lru_cache(maxsize=1)
def _client() -> LandoClient:
    return LandoClient()


class BackoutHandler:
    """Applies ``repo.backout``: Lando reverts the commit on the repo's head."""

    async def apply(self, params: dict[str, Any], ctx: ApplyContext) -> ActionResult:
        repo_name = params["repo_name"]
        commit = params["commit"]
        try:
            client = _client()
            job_id = await client.revert_commit(
                repo_name, commit, reason=backout_reason(params)
            )
        except LandoUnavailableError as exc:
            log.warning("Lando unavailable backing out %s: %s", commit, exc)
            return ActionResult.failed(f"Lando is unavailable, retry later: {exc}")
        except Exception as exc:
            log.exception("Failed to back out %s from %s", commit, repo_name)
            return ActionResult.failed(str(exc))

        return ActionResult.ok(
            {"job_id": job_id, "url": client.automation_job_url(job_id)}
        )
