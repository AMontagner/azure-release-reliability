"""Azure SRE deployment evidence evaluation."""

from .health import DeploymentVerdict, ProbeResult, evaluate_deployment

__all__ = ["DeploymentVerdict", "ProbeResult", "evaluate_deployment"]
