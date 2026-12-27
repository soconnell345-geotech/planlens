"""What the HOST decides about its drawing sheets, not the description: the
stamp's words, the sheet size used when a description names none, and the
title-block fields the host fills itself (its project name, for example)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, Mapping

from planlens.draw.description import (
    MAX_FIELD, SHEETS, DrawingError, TitleBlock,
)

#: The stamp when the host names none.
DEFAULT_STAMP = "DRAFT - NOT FOR CONSTRUCTION"

#: Characters in a stamp, at most.
MAX_STAMP = 60


@dataclass(frozen=True)
class SheetStyle:
    """One host's sheets.

    ``stamp``: printed top left on every sheet, boxed; it may not be empty,
    since a CAD sheet looks more settled than a draft is. ``sheet``: the
    size of a description that names none (:data:`~planlens.draw.
    description.SHEETS`). ``title_fields``: title-block fields the host
    fills; they win over the description's."""

    stamp: str = DEFAULT_STAMP
    sheet: str = "letter"
    title_fields: Mapping[str, str] = field(default_factory=dict)

    KEYS = ("stamp", "sheet", "title_fields")

    def __post_init__(self):
        stamp = " ".join(str(self.stamp or "").split())
        if not stamp:
            raise DrawingError("SheetStyle.stamp: may not be empty.")
        if len(stamp) > MAX_STAMP:
            raise DrawingError(f"SheetStyle.stamp: at most {MAX_STAMP} "
                               f"characters, got {len(stamp)}.")
        object.__setattr__(self, "stamp", stamp)
        size = str(self.sheet or "").strip().lower()
        if size not in SHEETS:
            raise DrawingError(f"SheetStyle.sheet: must be one of "
                               f"{list(SHEETS)}, got {self.sheet!r}.")
        object.__setattr__(self, "sheet", size)
        fields = dict(self.title_fields or {})
        unknown = sorted(set(fields) - set(TitleBlock.KEYS))
        if unknown:
            raise DrawingError(f"SheetStyle.title_fields: unknown field(s) "
                               f"{unknown}; the fields are "
                               f"{list(TitleBlock.KEYS)}.")
        for key, value in fields.items():
            if not isinstance(value, str) or len(value) > MAX_FIELD:
                raise DrawingError(f"SheetStyle.title_fields.{key}: text of "
                                   f"at most {MAX_FIELD} characters.")
        object.__setattr__(self, "title_fields", fields)

    @classmethod
    def from_option(cls, value: Any) -> "SheetStyle":
        """A host's setting: ``True`` (the defaults), a mapping of the
        fields above, or a :class:`SheetStyle`."""
        if isinstance(value, SheetStyle):
            return value
        if value is True or value is None:
            return cls()
        if not isinstance(value, Mapping):
            raise DrawingError("the drawing option takes True, a SheetStyle "
                               f"or a mapping of {list(cls.KEYS)}, got "
                               f"{value!r}.")
        unknown = sorted(set(value) - set(cls.KEYS))
        if unknown:
            raise DrawingError(f"the drawing option: unknown key(s) "
                               f"{unknown}; the keys are {list(cls.KEYS)}.")
        return cls(**dict(value))

    def applied(self, description: Any) -> Any:
        """``description`` (a dict) with this host's sheet size where it
        names none and this host's title-block fields; anything else as it
        is, for the description's own checks to refuse."""
        if not isinstance(description, dict):
            return description
        out: Dict[str, Any] = dict(description)
        sheet = out.get("sheet")
        if sheet is None:
            out["sheet"] = {"size": self.sheet}
        elif isinstance(sheet, dict) and "size" not in sheet:
            out["sheet"] = {**sheet, "size": self.sheet}
        if self.title_fields:
            block = out.get("title_block")
            if block is None or isinstance(block, dict):
                out["title_block"] = {**(block or {}), **self.title_fields}
        return out


__all__ = ["SheetStyle", "DEFAULT_STAMP", "MAX_STAMP"]
