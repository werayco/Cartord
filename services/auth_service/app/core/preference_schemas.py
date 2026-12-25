from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

ShortText = Annotated[str, StringConstraints(strip_whitespace=True, max_length=80)]
Category = Literal["electronics", "fashion", "home", "beauty", "groceries", "sports", "books", "toys", "automotive", "health"]
Priority = Literal["price", "quality", "brand", "reviews", "durability", "sustainability"]
Recommendation = Literal["interests", "budget", "trending", "highly_rated", "new_arrivals", "favorite_brands"]


class Preferences(BaseModel):
    model_config = ConfigDict(extra="forbid")
    categories: list[Category] = Field(default_factory=list, max_length=10)
    frequent_products: list[ShortText] = Field(default_factory=list, max_length=20)
    favorite_brands: list[ShortText] = Field(default_factory=list, max_length=20)
    priorities: list[Priority] = Field(default_factory=list, max_length=6)
    shopping_style: Literal["budget", "value", "premium", "no_preference"] = "no_preference"
    discover_trending: bool | None = None
    recommendations: list[Recommendation] = Field(default_factory=list, max_length=6)
    budget_min: float | None = Field(default=None, ge=0, le=1e12, allow_inf_nan=False)
    budget_max: float | None = Field(default=None, ge=0, le=1e12, allow_inf_nan=False)

    @model_validator(mode="after")
    def validate_budget(self):
        if self.budget_min is not None and self.budget_max is not None and self.budget_min > self.budget_max:
            raise ValueError("Minimum budget must not exceed maximum budget")
        return self


class PreferenceUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    preferred_name: ShortText = ""
    country: ShortText = ""
    currency: Annotated[str, StringConstraints(pattern=r"^([A-Z]{3})?$")] = ""
    preferences: Preferences = Field(default_factory=Preferences)
    current_step: int = Field(default=0, ge=0, le=4)
    onboarding_status: Literal["in_progress", "skipped", "completed"] = "in_progress"
    expected_revision: int = Field(ge=0)

    @model_validator(mode="after")
    def budget_needs_currency(self):
        if not self.currency and (self.preferences.budget_min is not None or self.preferences.budget_max is not None):
            raise ValueError("Choose a currency for your budget")
        return self


class PreferenceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    preferred_name: str = ""
    country: str = ""
    currency: str = ""
    preferences: Preferences = Field(default_factory=Preferences)
    onboarding_status: Literal["not_started", "in_progress", "skipped", "completed"] = "skipped"
    current_step: int = 0
    schema_version: int = 1
    revision: int = 0
    completed_at: datetime | None = None
