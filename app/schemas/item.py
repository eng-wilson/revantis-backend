from pydantic import BaseModel, ConfigDict, Field


class ItemBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=100, description="Nome do item")
    description: str | None = Field(None, max_length=500, description="Descrição opcional")
    price: float = Field(..., gt=0, description="Preço do item (maior que zero)")


class ItemCreate(ItemBase):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [{"name": "Notebook", "description": "16GB RAM", "price": 4999.90}]
        }
    )


class ItemUpdate(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=100)
    description: str | None = Field(None, max_length=500)
    price: float | None = Field(None, gt=0)


class Item(ItemBase):
    id: int = Field(..., description="Identificador único do item")
