from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional

from .models import SupplierPartSearchResult


@dataclass
class SupplierError(Exception):
    supplier: str
    message: str
    status_code: Optional[int] = None

    def __str__(self) -> str:
        extra = f" (status={self.status_code})" if self.status_code else ""
        return f"{self.supplier}: {self.message}{extra}"


class SupplierClient:
    """Abstract supplier client."""

    supplier: str = "unknown"

    def search_mpn(self, mpn: str, *, currency: str = "EUR", language: str = "en") -> List[SupplierPartSearchResult]:
        raise NotImplementedError
