"""Shared types and pagination metadata for MCP tool schemas."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel

DietType = Literal["veg", "nonveg", "jain", "eggetarian"]


class PaginationInfo(BaseModel):
    page: int
    page_size: int
    total_items: int
    total_pages: int


class ValidationInfo(BaseModel):
    passed: bool
    status: str
    details: str
