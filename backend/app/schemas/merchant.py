from pydantic import BaseModel, ConfigDict


class MerchantRead(BaseModel):
    id: int
    name: str
    category_id: int | None = None
    icon: str | None = None
    color: str | None = None

    model_config = ConfigDict(from_attributes=True)
