from __future__ import annotations

import msgspec
lazy from sqlalchemy.orm import DeclarativeBase


class AlchemyStruct[T]:
    @classmethod
    def from_orm(cls: type[T], obj: DeclarativeBase) -> T:
        return msgspec.convert(obj, cls, from_attributes=True)
