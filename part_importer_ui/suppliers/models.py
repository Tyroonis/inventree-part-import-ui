from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from part_importer_ui.url_utils import normalize_url, normalize_url_fields


@dataclass
class PriceBreak:
    quantity: int
    unit_price: float


@dataclass
class SupplierPartSearchResult:
    supplier: str  # 'digikey' | 'mouser'
    supplier_sku: str  # DigiKey part number / Mouser part number
    mpn: str
    manufacturer: str
    description: str = ""
    detailed_description: str = ""
    datasheet_url: str = ""
    product_url: str = ""
    image_url: str = ""
    currency: str = ""
    stock: Optional[int] = None  # supplier availability
    min_order: Optional[int] = None  # MOQ
    order_multiple: Optional[int] = None
    pack_quantity: Optional[int] = None  # standard package quantity
    packaging: str = ""  # e.g. "Cut Tape (CT)" / "Tape & Reel (TR)" / "Digi-Reel®"
    digireel_fee: Optional[float] = None
    price_breaks: List[PriceBreak] = field(default_factory=list)
    category_hint: str = ""  # supplier category path / string
    category_path: List[str] = field(default_factory=list)

    attributes: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        data = {
            "supplier": self.supplier,
            "supplier_sku": self.supplier_sku,
            "mpn": self.mpn,
            "manufacturer": self.manufacturer,
            "description": self.description,
            "detailed_description": self.detailed_description,
            "datasheet_url": normalize_url(self.datasheet_url),
            "product_url": normalize_url(self.product_url),
            "image_url": normalize_url(self.image_url),
            "currency": self.currency,
            "stock": self.stock,
            "min_order": self.min_order,
            "order_multiple": self.order_multiple,
            "pack_quantity": self.pack_quantity,
            "packaging": self.packaging,
            "digireel_fee": self.digireel_fee,
            "price_breaks": [{"quantity": p.quantity, "unit_price": p.unit_price} for p in self.price_breaks],
            "category_hint": self.category_hint,
            "category_path": list(self.category_path or []),
            "attributes": self.attributes,
        }
        return normalize_url_fields(data)
