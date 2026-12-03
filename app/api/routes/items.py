from fastapi import APIRouter, HTTPException, status

from app.schemas.item import Item, ItemCreate, ItemUpdate

router = APIRouter(prefix="/items", tags=["items"])

# Armazenamento em memória (exemplo). Substitua por um banco de dados real.
_items: dict[int, Item] = {}
_next_id = 1


def _get_or_404(item_id: int) -> Item:
    item = _items.get(item_id)
    if item is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Item não encontrado")
    return item


@router.get("", response_model=list[Item], summary="Lista todos os itens")
async def list_items() -> list[Item]:
    return list(_items.values())


@router.get(
    "/{item_id}",
    response_model=Item,
    summary="Busca um item pelo ID",
    responses={404: {"description": "Item não encontrado"}},
)
async def get_item(item_id: int) -> Item:
    return _get_or_404(item_id)


@router.post(
    "",
    response_model=Item,
    status_code=status.HTTP_201_CREATED,
    summary="Cria um novo item",
)
async def create_item(payload: ItemCreate) -> Item:
    global _next_id
    item = Item(id=_next_id, **payload.model_dump())
    _items[item.id] = item
    _next_id += 1
    return item


@router.patch(
    "/{item_id}",
    response_model=Item,
    summary="Atualiza parcialmente um item",
    responses={404: {"description": "Item não encontrado"}},
)
async def update_item(item_id: int, payload: ItemUpdate) -> Item:
    item = _get_or_404(item_id)
    updated = item.model_copy(update=payload.model_dump(exclude_unset=True))
    _items[item_id] = updated
    return updated


@router.delete(
    "/{item_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Remove um item",
    responses={404: {"description": "Item não encontrado"}},
)
async def delete_item(item_id: int) -> None:
    _get_or_404(item_id)
    del _items[item_id]
