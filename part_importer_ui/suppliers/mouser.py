from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urljoin
import html
import re

import requests

from .base import SupplierClient, SupplierError
from .models import PriceBreak, SupplierPartSearchResult


def _price_to_float(s: str) -> float:
    s = (s or "").strip()
    if not s:
        return 0.0
    s = s.replace(",", ".")
    num = "".join(c for c in s if c.isdigit() or c == ".")
    try:
        return float(num) if num else 0.0
    except Exception:
        return 0.0


def _parse_stock(p: Dict[str, Any]) -> Optional[int]:
    for k in ("AvailabilityInStock", "QuantityAvailable", "InStock"):
        if p.get(k) is not None:
            try:
                return int(str(p.get(k)).strip())
            except Exception:
                pass
    availability = (p.get("Availability") or "").strip()
    if availability:
        try:
            digits = "".join([c if c.isdigit() else " " for c in availability]).split()
            return int(digits[0]) if digits else None
        except Exception:
            return None
    return None


def _parse_price_breaks(p: Dict[str, Any]) -> List[PriceBreak]:
    out: List[PriceBreak] = []
    for pr in (p.get("PriceBreaks") or []):
        try:
            qty = int(pr.get("Quantity") or 0)
            unit = _price_to_float(str(pr.get("Price") or ""))
            if qty > 0 and unit > 0:
                out.append(PriceBreak(quantity=qty, unit_price=unit))
        except Exception:
            continue
    return out


def _norm_token(value: Any) -> str:
    return "".join(ch for ch in str(value or "").strip().upper() if ch.isalnum())


def _first_break_qty(price_breaks: List[PriceBreak]) -> Optional[int]:
    if not price_breaks:
        return None
    try:
        return sorted(pb.quantity for pb in price_breaks if getattr(pb, "quantity", None) is not None)[0]
    except Exception:
        return None




def _extract_category_path(value: Any) -> List[str]:
    if isinstance(value, list):
        return [str(v).strip() for v in value if str(v).strip()]
    s = str(value or '').strip()
    if not s:
        return []
    for sep in (' > ', ' / ', '|', '>', '/', '\\'):
        if sep in s:
            parts = [part.strip() for part in s.split(sep) if part.strip()]
            if parts:
                return parts
    return [s] if s else []


def _find_url_recursive(value: Any, *needles: str) -> str:
    needles_l = [n.lower() for n in needles if n]
    seen = set()

    def is_url(text: str) -> bool:
        return text.startswith(("http://", "https://"))

    def looks_relevant_url(text: str) -> bool:
        low = text.lower()
        return (
            not needles_l
            or any(n in low for n in needles_l)
            or ".pdf" in low
            or "datasheet" in low
            or "data-sheet" in low
            or "data_sheet" in low
        )

    def walk(v: Any, *, key_matched: bool = False) -> str:
        ident = id(v)
        if ident in seen:
            return ""
        if isinstance(v, (dict, list, tuple)):
            seen.add(ident)

        if isinstance(v, str):
            text = v.strip()
            if is_url(text) and (key_matched or looks_relevant_url(text)):
                return text
            return ""

        if isinstance(v, dict):
            preferred = []
            rest = []
            for k, val in v.items():
                key = str(k).lower()
                match = any(n in key for n in needles_l)
                (preferred if match else rest).append((val, match))
            for val, match in preferred + rest:
                found = walk(val, key_matched=key_matched or match)
                if found:
                    return found
        elif isinstance(v, (list, tuple)):
            for val in v:
                found = walk(val, key_matched=key_matched)
                if found:
                    return found
        return ""

    return walk(value)

def _find_datasheet_in_html(page_url: str, *, timeout_s: int = 15) -> str:
    page_url = (page_url or "").strip()
    if not page_url:
        return ""
    try:
        r = requests.get(
            page_url,
            timeout=timeout_s,
            headers={
                "User-Agent": "Mozilla/5.0 InvenTree-PartImporterUI",
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            },
            allow_redirects=True,
        )
        if not r.ok or not r.text:
            return ""
    except Exception:
        return ""

    text = html.unescape(r.text)
    candidates = re.findall(r'href=["\']([^"\']+)["\']', text, flags=re.IGNORECASE)
    candidates += re.findall(r'(https?://[^\s"\'<>]+\.pdf(?:\?[^\s"\'<>]*)?)', text, flags=re.IGNORECASE)

    scored = []
    for href in candidates:
        href = href.strip()
        low = href.lower()
        if not href or (".pdf" not in low and "datasheet" not in low and "data-sheet" not in low):
            continue
        url = urljoin(page_url, href)
        score = 0
        if ".pdf" in low:
            score += 10
        if "datasheet" in low or "data-sheet" in low or "data_sheet" in low:
            score += 20
        scored.append((score, url))
    if not scored:
        return ""
    scored.sort(key=lambda x: x[0], reverse=True)
    return scored[0][1]

def _variation_offer_dict(*, mpn_out: str, manufacturer: str, desc: str, datasheet: str, prod_url: str, image_url: str, currency: str, category_hint: str, category_path: List[str], supplier_sku: str, packaging: str, stock: Optional[int], min_order: Optional[int], order_multiple: Optional[int], pack_quantity: Optional[int], price_breaks: List[PriceBreak], attributes: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "supplier": "mouser",
        "supplier_sku": supplier_sku,
        "mpn": mpn_out,
        "manufacturer": manufacturer,
        "description": desc,
        "datasheet_url": datasheet,
        "product_url": prod_url,
        "image_url": image_url,
        "currency": str(currency or ""),
        "stock": stock,
        "min_order": min_order,
        "order_multiple": order_multiple,
        "pack_quantity": pack_quantity,
        "packaging": packaging,
        "price_breaks": [{"quantity": p.quantity, "unit_price": p.unit_price} for p in (price_breaks or [])],
        "category_hint": category_hint,
        "category_path": list(category_path or []),
        "attributes": dict(attributes or {}),
    }


class MouserClient(SupplierClient):
    supplier = "mouser"

    def __init__(self, api_key: str, *, timeout_s: int = 25):
        self.api_key = (api_key or "").strip()
        self.timeout_s = timeout_s

    def _post(self, endpoint: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        if not self.api_key:
            raise SupplierError(self.supplier, "Missing Mouser API key (MOUSER_API_KEY)")
        url = f"https://api.mouser.com/api/v1/{endpoint}?apiKey={self.api_key}"
        r = requests.post(url, json=payload, timeout=self.timeout_s, headers={"Accept": "application/json"})
        if not r.ok:
            raise SupplierError(self.supplier, f"HTTP error from Mouser endpoint {endpoint}", status_code=r.status_code)
        return r.json() if r.content else {}

    def _parts_from(self, data: Dict[str, Any]) -> List[Dict[str, Any]]:
        return (((data or {}).get("SearchResults") or {}).get("Parts") or [])

    def _search_partnumber(self, s: str) -> List[Dict[str, Any]]:
        return self._parts_from(self._post("search/partnumber", {"SearchByPartRequest": {"mouserPartNumber": s, "partSearchOptions": "string"}}))

    def _search_keyword(self, s: str) -> List[Dict[str, Any]]:
        return self._parts_from(self._post("search/keyword", {"SearchByKeywordRequest": {"keyword": s, "records": 10, "startingRecord": 0, "searchOptions": "string"}}))

    def search_mpn(self, mpn: str, *, currency: str = "EUR", language: str = "en") -> List[SupplierPartSearchResult]:
        parts = self._search_partnumber(mpn)
        if not parts:
            parts = self._search_keyword(mpn)

        grouped: Dict[Tuple[str, str], Dict[str, Any]] = {}
        norm_query = _norm_token(mpn)

        for p in parts:
            sku = (p.get("MouserPartNumber") or "").strip()
            mpn_out = (p.get("ManufacturerPartNumber") or mpn).strip()
            manufacturer = (p.get("Manufacturer") or "").strip()
            desc = (p.get("Description") or "").strip()
            datasheet = (_find_url_recursive(p, "datasheet", "data sheet", "document") or str(p.get("DataSheetUrl") or p.get("DatasheetUrl") or p.get("DataSheetURL") or p.get("DatasheetURL") or "").strip())
            prod_url = (p.get("ProductDetailUrl") or "").strip()
            image_url = (p.get("ImagePath") or "").strip()
            if not datasheet and prod_url:
                datasheet = _find_datasheet_in_html(prod_url, timeout_s=min(self.timeout_s, 15))

            stock = _parse_stock(p)
            price_breaks = _parse_price_breaks(p)

            if sku and not price_breaks:
                try:
                    more = self._search_keyword(mpn_out or mpn)
                    for pp in more:
                        if (pp.get("MouserPartNumber") or "").strip() == sku:
                            pb2 = _parse_price_breaks(pp)
                            if pb2:
                                price_breaks = pb2
                            if stock is None:
                                stock = _parse_stock(pp)
                            break
                except Exception:
                    pass

            attrs: Dict[str, Any] = {"mouser_part_number": sku}
            if p.get("Availability"):
                attrs["availability_raw"] = str(p.get("Availability"))
            for a in (p.get("ProductAttributes") or []):
                n = a.get("AttributeName") or a.get("Name")
                v = a.get("AttributeValue") or a.get("Value")
                if n and v:
                    attrs[str(n)] = str(v)

            category_hint = (p.get("Category") or p.get("CategoryPath") or "").strip()
            category_path = _extract_category_path(category_hint)
            if category_path:
                category_hint = " / ".join(category_path)
            packaging = str(attrs.get("Packaging") or attrs.get("Package Type") or "").strip()
            min_order = _first_break_qty(price_breaks)

            offer = _variation_offer_dict(
                mpn_out=mpn_out,
                manufacturer=manufacturer,
                desc=desc,
                datasheet=datasheet,
                prod_url=prod_url,
                image_url=image_url,
                currency=str(currency or ""),
                category_hint=category_hint,
                category_path=category_path,
                supplier_sku=sku,
                packaging=packaging,
                stock=stock,
                min_order=min_order,
                order_multiple=None,
                pack_quantity=None,
                price_breaks=price_breaks,
                attributes=attrs,
            )

            key = (_norm_token(manufacturer), _norm_token(mpn_out) or _norm_token(sku))
            bucket = grouped.setdefault(key, {
                "manufacturer": manufacturer,
                "mpn": mpn_out,
                "description": desc,
                "datasheet_url": datasheet,
                "product_url": prod_url,
                "image_url": image_url,
                "currency": str(currency or ""),
                "category_hint": category_hint,
                "category_path": list(category_path or []),
                "attributes": dict(attrs),
                "offers": [],
            })

            if sku and any((o.get("supplier_sku") or "") == sku for o in bucket["offers"]):
                continue

            if not bucket.get("description") and desc:
                bucket["description"] = desc
            if not bucket.get("datasheet_url") and datasheet:
                bucket["datasheet_url"] = datasheet
            if not bucket.get("product_url") and prod_url:
                bucket["product_url"] = prod_url
            if not bucket.get("image_url") and image_url:
                bucket["image_url"] = image_url
            for k, v in attrs.items():
                bucket["attributes"].setdefault(k, v)

            bucket["offers"].append(offer)

        results: List[SupplierPartSearchResult] = []
        for bucket in grouped.values():
            offers = bucket.get("offers") or []
            if not offers:
                continue

            chosen_offer = None
            for offer in offers:
                if _norm_token(offer.get("supplier_sku")) == norm_query:
                    chosen_offer = offer
                    break
            if chosen_offer is None:
                for offer in offers:
                    if _norm_token(offer.get("mpn")) == norm_query:
                        chosen_offer = offer
                        break
            if chosen_offer is None:
                chosen_offer = sorted(offers, key=lambda o: (o.get("min_order") if o.get("min_order") is not None else 999999999, o.get("supplier_sku") or "~"))[0]

            packaging_summary = ", ".join([str(o.get("packaging") or o.get("supplier_sku") or "") for o in offers[:5] if (o.get("packaging") or o.get("supplier_sku"))])

            result = SupplierPartSearchResult(
                supplier="mouser",
                supplier_sku=chosen_offer.get("supplier_sku") or "",
                mpn=bucket.get("mpn") or mpn,
                manufacturer=bucket.get("manufacturer") or "",
                description=bucket.get("description") or "",
                datasheet_url=bucket.get("datasheet_url") or "",
                product_url=bucket.get("product_url") or "",
                image_url=bucket.get("image_url") or "",
                currency=str(bucket.get("currency") or currency or ""),
                stock=chosen_offer.get("stock"),
                min_order=chosen_offer.get("min_order"),
                order_multiple=chosen_offer.get("order_multiple"),
                pack_quantity=chosen_offer.get("pack_quantity"),
                packaging=chosen_offer.get("packaging") or "",
                price_breaks=[PriceBreak(quantity=int(pb.get("quantity")), unit_price=float(pb.get("unit_price"))) for pb in (chosen_offer.get("price_breaks") or []) if pb.get("quantity") is not None and pb.get("unit_price") is not None],
                category_hint=bucket.get("category_hint") or "",
                category_path=list(bucket.get("category_path") or []),
                attributes={**(bucket.get("attributes") or {}), "variation_count": len(offers), "packaging_summary": packaging_summary},
            )
            if len(offers) == 1:
                results.append(result)
            else:
                data = result.to_dict()
                data["variation_offers"] = offers
                results.append(data)

        return results
