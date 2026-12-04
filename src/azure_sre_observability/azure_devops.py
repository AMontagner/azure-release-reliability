"""Render Azure DevOps logging commands for a deployment gate."""

from __future__ import annotations

import re

from .health import DeploymentVerdict


def _safe_message(value: str) -> str:
    """Keep evidence text on one logging-command line."""
    return re.sub(r"[\r\n\]]+", " ", value).strip()[:500]


def pipeline_commands(verdict: DeploymentVerdict) -> tuple[str, ...]:
    """Convert a health verdict into Azure DevOps variables and task status."""
    if verdict.healthy:
        decision = "continue"
        rollback = "false"
        result = "Succeeded"
        message = "deployment health gate passed"
    else:
        decision = "rollback"
        rollback = "true"
        result = "Failed"
        detail = "; ".join(verdict.reasons) or "deployment health policy failed"
        message = f"rollback recommended: {_safe_message(detail)}"

    return (
        f"##vso[task.setvariable variable=deploymentHealth;isOutput=true]{decision}",
        f"##vso[task.setvariable variable=rollbackRecommended;isOutput=true]{rollback}",
        f"##vso[task.complete result={result};]{message}",
    )
