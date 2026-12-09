"""Shapes of the platform endpoints (feature flags)."""

from pydantic import BaseModel, Field


class Features(BaseModel):
    features: dict[str, bool] = Field(
        description="Every feature flag and whether it is on for the caller. A flag not listed "
        "is off."
    )
