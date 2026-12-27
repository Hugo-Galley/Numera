from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.schemas.types import not_null

GroupName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=32)]
GroupColor = Annotated[str, StringConstraints(pattern=r"^#[0-9a-fA-F]{6}$")]


class CategoryGroupCreate(BaseModel):
    name: GroupName
    color: GroupColor | None = None


class CategoryGroupUpdate(BaseModel):
    name: GroupName | None = None
    color: GroupColor | None = None
    position: int | None = Field(default=None, ge=1, description="Rang voulu, à partir de 1 : les autres groupes sont renumérotés")

    _required = not_null("name", "position")


class CategoryGroupRead(BaseModel):
    id: int
    name: str
    color: str | None
    position: int = Field(description="0 tant qu'aucun ordre n'est choisi : le Sankey trie alors par total")

    model_config = ConfigDict(from_attributes=True)
