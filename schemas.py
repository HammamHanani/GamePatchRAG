import re
from datetime import date
from enum import StrEnum

from pydantic import BaseModel, Field, field_validator


class Category(StrEnum):
    weapons = "weapons"
    maps = "maps"
    mechanics = "mechanics"


class IngestRequest(BaseModel):
    game: str = Field(min_length=2, max_length=32)
    patch_version: str
    release_date: date
    category: Category
    content: str = Field(min_length=20)

    @field_validator("game")
    @classmethod
    def normalize_game(cls, v: str) -> str:
        return v.strip().lower()

    @field_validator("patch_version")
    @classmethod
    def check_version(cls, v: str) -> str:
        if not re.fullmatch(r"\d+(\.\d+){1,3}", v):
            raise ValueError("patch_version must look like 1.40 or 1.40.2")
        return v


class IngestResponse(BaseModel):
    game: str
    patch_version: str
    category: Category
    chunks_ingested: int

class AskRequest(BaseModel):
    question: str = Field(min_length=3, max_length=500)
    game: str = Field(min_length=2, max_length=32)
    patch_version: str | None = None  # exact patch; wins over last_n_patches
    # How many of the newest patches to search. Omitted = 1 (latest only),
    # N = the N newest, null = all patches.
    last_n_patches: int | None = Field(default=1, ge=1, le=100)
    category: Category | None = None
    top_k: int = Field(default=3, ge=1, le=10)

    @field_validator("game")
    @classmethod
    def normalize_game(cls, v: str) -> str:
        return v.strip().lower()

    @field_validator("patch_version")
    @classmethod
    def check_version(cls, v: str | None) -> str | None:
        if v is not None and not re.fullmatch(r"\d+(\.\d+){1,3}", v):
            raise ValueError("patch_version must look like 1.40 or 1.40.2")
        return v


class Source(BaseModel):
    text: str
    category: str
    patch_version: str
    score: float


class QueryResponse(BaseModel):
    answer: str
    game: str
    searched_patches: list[str]  # newest first; shows exactly what was searched
    sources: list[Source]