"""Fail-closed source licensing gate for LongPan V2.1 ingestion."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class SourcePermission:
    source_id: str
    license_status: str
    permits_automated_access: bool | None
    permits_model_training: bool | None
    permits_commercial_use: bool | None
    permits_redistribution: bool | None
    attribution_required: bool | None = None
    evidence_url: str | None = None


class SourcePermissionError(RuntimeError):
    pass


def validate_source_permission(
    permission: SourcePermission,
    *,
    intended_use: str = "automated_model_training",
) -> None:
    """Reject unknown or explicitly prohibited permissions.

    intended_use: automated_model_training, automated_analysis,
    commercial_analysis, or redistribution.
    """
    fields = {
        "automated_model_training": (
            "permits_automated_access", "permits_model_training"
        ),
        "automated_analysis": ("permits_automated_access",),
        "commercial_analysis": (
            "permits_automated_access", "permits_commercial_use"
        ),
        "redistribution": (
            "permits_redistribution",
        ),
    }
    if intended_use not in fields:
        raise ValueError(f"unsupported intended_use: {intended_use}")
    if permission.license_status != "verified":
        raise SourcePermissionError(
            f"{permission.source_id}: license status is not verified"
        )
    for field in fields[intended_use]:
        value = getattr(permission, field)
        if value is not True:
            state = "unknown" if value is None else "prohibited"
            raise SourcePermissionError(
                f"{permission.source_id}: {field} is {state}; ingestion blocked"
            )


FOOTBALL_DATA_CO_UK_PUBLIC = SourcePermission(
    source_id="football-data.co.uk",
    license_status="verified",
    permits_automated_access=False,
    permits_model_training=False,
    permits_commercial_use=False,
    permits_redistribution=None,
    attribution_required=True,
    evidence_url="https://www.football-data.co.uk/data.php",
)


def validate_source_for_longpan(permission: SourcePermission) -> None:
    validate_source_permission(
        permission, intended_use="automated_model_training"
    )
