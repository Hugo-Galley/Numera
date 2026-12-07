from typing import Literal

from pydantic import BaseModel, Field

OnboardingStatus = Literal["pending", "done", "skipped"]
OnboardingFocus = Literal["budget", "investments", "loans", "savings"]
CategoryPresetId = Literal["essentiel", "detaille", "minimal"]


class CategoryPresetRead(BaseModel):
    id: CategoryPresetId
    count: int


class OnboardingRead(BaseModel):
    status: OnboardingStatus
    # Sections que l'utilisateur veut suivre (toutes par défaut)
    focus: list[OnboardingFocus]
    # Vrai seulement au premier lancement : jamais si un compte existe déjà
    show_on_start: bool
    has_accounts: bool
    category_presets: list[CategoryPresetRead]


class OnboardingUpdate(BaseModel):
    status: OnboardingStatus | None = None
    focus: list[OnboardingFocus] | None = Field(default=None, min_length=1)


class CategoryPresetApply(BaseModel):
    preset: CategoryPresetId


class CategoryPresetResult(BaseModel):
    created: int
