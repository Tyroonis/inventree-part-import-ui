from __future__ import annotations

from typing import Any, Dict, List, Optional
from urllib.parse import urljoin
import html
import re

import requests

from .base import SupplierClient, SupplierError
from .models import PriceBreak, SupplierPartSearchResult


def _pick(d: Any, *keys: str) -> Any:
    """Safely pick first non-null key from a dict-like object."""
    if not isinstance(d, dict):
        return None
    for k in keys:
        if k in d and d[k] is not None:
            return d[k]
    return None


def _to_str(v: Any) -> str:
    if v is None:
        return ""
    if isinstance(v, str):
        return v
    if isinstance(v, dict):
        for k in ("ProductDescription", "DetailedDescription", "ValueText", "Text", "Name", "Value"):
            if isinstance(v.get(k), str):
                return v[k]
        try:
            return " | ".join([str(x) for x in v.values() if x is not None])[:500]
        except Exception:
            return str(v)
    if isinstance(v, (list, tuple)):
        return ", ".join(_to_str(x) for x in v)
    return str(v)


def _to_float(v: Any) -> float:
    if v is None:
        return 0.0
    if isinstance(v, (int, float)):
        return float(v)
    if isinstance(v, str):
        s = v.strip().replace(",", ".")
        num = "".join(c for c in s if c.isdigit() or c == ".")
        try:
            return float(num) if num else 0.0
        except Exception:
            return 0.0
    if isinstance(v, dict):
        for k in ("UnitPrice", "unitPrice", "Price", "price", "Value", "value"):
            if k in v:
                return _to_float(v[k])
    return 0.0


def _parse_price_breaks(container: Dict[str, Any]) -> List[PriceBreak]:
    out: List[PriceBreak] = []
    # potential containers
    lists = []
    for key in ("StandardPricing", "standardPricing", "Pricing", "pricing", "PriceBreaks", "priceBreaks"):
        if isinstance(container.get(key), list):
            lists.append(container[key])
    # also sometimes nested
    if isinstance(container.get("Prices"), list):
        lists.append(container["Prices"])

    for lst in lists:
        for pr in lst:
            try:
                if not isinstance(pr, dict):
                    continue
                qty = _pick(pr, "BreakQuantity", "breakQuantity", "Quantity", "quantity", "Qty", "qty")
                qty_i = int(str(qty).strip()) if qty is not None else 0
                unit = _to_float(_pick(pr, "UnitPrice", "unitPrice", "Price", "price", "Value", "value"))
                if qty_i > 0 and unit > 0:
                    out.append(PriceBreak(quantity=qty_i, unit_price=unit))
            except Exception:
                continue
    # dedup by qty
    dedup = {}
    for pb in out:
        dedup[pb.quantity] = pb
    return [dedup[k] for k in sorted(dedup.keys())]


def _parse_stock(v: Any) -> Optional[int]:
    """Parse stock / availability count from DigiKey responses.

    DigiKey sometimes returns stock as a plain number in certain contexts.
    Be defensive and accept dict / int / float / str.
    """
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return int(v)
    if isinstance(v, str):
        s = "".join(c for c in v if c.isdigit())
        return int(s) if s else None
    if not isinstance(v, dict):
        return None

    for k in (
        "QuantityAvailableforPackageType",
        "QuantityAvailable",
        "quantityAvailableforPackageType",
        "quantityAvailable",
    ):
        if k not in v or v[k] is None:
            continue
        val = v[k]
        try:
            if isinstance(val, (int, float)):
                return int(val)
            if isinstance(val, str):
                s = "".join(c for c in val if c.isdigit())
                return int(s) if s else None
        except Exception:
            continue
    return None


def _norm_token(value: Any) -> str:
    return "".join(ch for ch in str(value or "").strip().upper() if ch.isalnum())


def _extract_category_path(category: Any) -> List[str]:
    out: List[str] = []
    current = category if isinstance(category, dict) else None
    seen = set()
    while isinstance(current, dict):
        name = _to_str(current.get("Name") or current.get("name")).strip()
        if name:
            out.append(name)
        ident = id(current)
        if ident in seen:
            break
        seen.add(ident)
        children = current.get("ChildCategories") or current.get("childCategories") or []
        next_child = children[0] if isinstance(children, list) and children else None
        if not isinstance(next_child, dict):
            break
        current = next_child
    return out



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
        if "digikey" in low or "mouser" in low or "rohm" in low:
            score += 1
        scored.append((score, url))
    if not scored:
        return ""
    scored.sort(key=lambda x: x[0], reverse=True)
    return scored[0][1]

def _variation_offer_dict(base_attrs: Dict[str, str], *, mpn_out: str, manufacturer: str, desc: str, datasheet: str, prod_url: str, image_url: str, currency: str, category_hint: str, category_path: List[str], supplier_sku: str, packaging: str, stock: Optional[int], min_order: Optional[int], order_multiple: Optional[int], pack_quantity: Optional[int], digireel_fee: Optional[float], price_breaks: List[PriceBreak]) -> Dict[str, Any]:
    return {
        "supplier": "digikey",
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
        "digireel_fee": digireel_fee,
        "price_breaks": [{"quantity": p.quantity, "unit_price": p.unit_price} for p in (price_breaks or [])],
        "category_hint": category_hint,
        "category_path": list(category_path or []),
        "attributes": {**base_attrs, "digikey_part_number": supplier_sku},
    }


class DigiKeyClient(SupplierClient):
    supplier = "digikey"

    def __init__(self, client_id: str, client_secret: str, *, site: str = "DE", timeout_s: int = 25):
        self.client_id = (client_id or "").strip()
        self.client_secret = (client_secret or "").strip()
        self.site = site
        self.timeout_s = timeout_s

    def _get_token(self) -> str:
        if not self.client_id or not self.client_secret:
            raise SupplierError(self.supplier, "Missing DigiKey client id/secret (DIGIKEY_CLIENT_ID / DIGIKEY_CLIENT_SECRET)")
        r = requests.post(
            "https://api.digikey.com/v1/oauth2/token",
            data={"grant_type": "client_credentials", "client_id": self.client_id, "client_secret": self.client_secret},
            timeout=self.timeout_s,
            headers={"Accept": "application/json"},
        )
        if not r.ok:
            raise SupplierError(self.supplier, "HTTP error from DigiKey token endpoint", status_code=r.status_code)
        token = (r.json() or {}).get("access_token")
        if not token:
            raise SupplierError(self.supplier, "DigiKey token response missing access_token")
        return token

    def _headers(self, token: str, *, language: str, currency: str) -> Dict[str, str]:
        return {
            "Authorization": f"Bearer {token}",
            "X-DIGIKEY-Client-Id": self.client_id,
            "X-DIGIKEY-Locale-Site": self.site,
            "X-DIGIKEY-Locale-Language": language or "en",
            "X-DIGIKEY-Locale-Currency": currency or "EUR",
            "Accept": "application/json",
        }

    def _product_details(self, token: str, digikey_part_number: str, *, language: str, currency: str) -> Dict[str, Any]:
        pn = (digikey_part_number or "").strip()
        if not pn:
            return {}
        url = f"https://api.digikey.com/products/v4/search/{pn}/productdetails"
        r = requests.get(url, timeout=self.timeout_s, headers=self._headers(token, language=language, currency=currency), allow_redirects=True)
        if not r.ok:
            return {}
        data = r.json() if r.content else {}
        product = data.get("Product") or {}
        out: Dict[str, Any] = {}

        out["datasheet_url"] = (_find_url_recursive(product, "datasheet", "data sheet", "document") or _to_str(_pick(product, "PrimaryDatasheet", "PrimaryDatasheetUrl", "DatasheetUrl", "DataSheetUrl", "DatasheetURL")).strip())
        out["image_url"] = _to_str(product.get("PhotoUrl")).strip()
        out["product_url"] = _to_str(_pick(product, "ProductUrl", "ProductURL", "productUrl")).strip()
        if not out["datasheet_url"] and out["product_url"]:
            out["datasheet_url"] = _find_datasheet_in_html(out["product_url"], timeout_s=min(self.timeout_s, 15))

        attrs: Dict[str, str] = {}
        for prm in (product.get("Parameters") or []):
            name = _to_str(_pick(prm, "Parameter", "Name", "ParameterText")).strip()
            val = _to_str(_pick(prm, "Value", "ValueText", "Text")).strip()
            if name and val:
                attrs[name] = val
        out["attributes"] = attrs

        variations = product.get("ProductVariations") or []
        out["variations"] = variations
        price_breaks: List[PriceBreak] = []
        stock: Optional[int] = None
        for v in variations:
            if isinstance(v, dict):
                if not price_breaks:
                    price_breaks = _parse_price_breaks(v)
                if stock is None:
                    stock = _parse_stock(v)
            if price_breaks and stock is not None:
                break
        if not price_breaks:
            price_breaks = _parse_price_breaks(product)
        if stock is None:
            stock = _parse_stock(product)

        out["price_breaks"] = price_breaks
        out["stock"] = stock
        out["category_path"] = _extract_category_path(product.get("Category"))
        return out

    def search_mpn(self, mpn: str, *, currency: str = "EUR", language: str = "en") -> List[SupplierPartSearchResult]:
        token = self._get_token()
        r = requests.post(
            "https://api.digikey.com/products/v4/search/keyword",
            json={"Keywords": mpn, "Limit": 10, "Offset": 0},
            timeout=self.timeout_s,
            headers={**self._headers(token, language=language, currency=currency), "Content-Type": "application/json"},
        )
        if not r.ok:
            raise SupplierError(self.supplier, "HTTP error from DigiKey keyword search", status_code=r.status_code)

        data = r.json() if r.content else {}
        products = data.get("Products") or []
        norm_query = _norm_token(mpn)
        grouped: Dict[tuple[str, str], Dict[str, Any]] = {}

        def _to_int(v: Any) -> Optional[int]:
            if isinstance(v, (int, float)):
                return int(v)
            if isinstance(v, str) and v.strip().isdigit():
                return int(v.strip())
            return None

        for idx, p in enumerate(products):
            dk_pn = _to_str(_pick(p,
                                 "DigiKeyPartNumber", "digikeyPartNumber", "Digi-KeyPartNumber",
                                 "DigiKeyPartNumberText", "Digi-Key Part Number")).strip()
            mpn_out = _to_str(_pick(p, "ManufacturerPartNumber", "manufacturerPartNumber") or mpn).strip()

            manuf = _pick(p, "Manufacturer", "manufacturer")
            manufacturer = _to_str(manuf.get("Name") if isinstance(manuf, dict) else manuf).strip()

            desc_obj = _pick(p, "Description", "description") or {}
            desc = _to_str(desc_obj.get("ProductDescription") if isinstance(desc_obj, dict) else desc_obj).strip()

            datasheet = (_find_url_recursive(p, "datasheet", "data sheet", "document") or _to_str(_pick(p, "PrimaryDatasheet", "primaryDatasheet", "PrimaryDatasheetUrl", "DatasheetUrl", "DataSheetUrl", "DatasheetURL")).strip())
            prod_url = _to_str(_pick(p, "ProductUrl", "productUrl")).strip()
            image_url = _to_str(_pick(p, "PhotoUrl", "photoUrl")).strip()

            stock = None
            try:
                if _pick(p, "QuantityAvailable", "quantityAvailable") is not None:
                    stock = int(str(_pick(p, "QuantityAvailable", "quantityAvailable")).strip())
            except Exception:
                stock = None

            cat = _pick(p, "Category", "category")
            category_path = _extract_category_path(cat)
            category_hint = " / ".join(category_path) if category_path else _to_str(cat.get("Name") if isinstance(cat, dict) else cat).strip()

            price_breaks = _parse_price_breaks(p if isinstance(p, dict) else {})
            attrs: Dict[str, str] = {}
            extra: Dict[str, Any] = {}

            if idx < 5:
                extra = self._product_details(token, dk_pn or mpn_out, language=language, currency=currency)
                datasheet = datasheet or (extra.get("datasheet_url") or "")
                prod_url = prod_url or (extra.get("product_url") or "")
                image_url = image_url or (extra.get("image_url") or "")
                if not datasheet and prod_url:
                    datasheet = _find_datasheet_in_html(prod_url, timeout_s=min(self.timeout_s, 15))
                if isinstance(extra.get("attributes"), dict):
                    attrs.update(extra["attributes"])
                if extra.get("category_path"):
                    category_path = list(extra.get("category_path") or [])
                    if category_path:
                        category_hint = " / ".join(category_path)
                if extra.get("price_breaks"):
                    price_breaks = list(extra["price_breaks"])
                if extra.get("stock") is not None:
                    stock = extra["stock"]

            supplier_sku = dk_pn or mpn_out
            raw_variations = extra.get("variations") or [] if isinstance(extra, dict) else []
            variation_offers: List[Dict[str, Any]] = []

            if raw_variations:
                for v in raw_variations:
                    if not isinstance(v, dict):
                        continue
                    v_sku = _to_str(_pick(v, "DigiKeyProductNumber")).strip() or supplier_sku
                    pkg = _pick(v, "PackageType") or {}
                    packaging = _to_str(_pick(pkg, "Name")).strip()
                    moq_i = _to_int(_pick(v, "MinimumOrderQuantity"))
                    std_pkg_i = _to_int(_pick(v, "StandardPackage"))
                    v_stock_i = _parse_stock(_pick(v, "QuantityAvailableforPackageType"))
                    fee_f = _to_float(_pick(v, "DigiReelFee")) if _pick(v, "DigiReelFee") is not None else None
                    v_breaks = _parse_price_breaks({"StandardPricing": _pick(v, "StandardPricing") or []})
                    variation_offers.append(
                        _variation_offer_dict(
                            attrs,
                            mpn_out=mpn_out,
                            manufacturer=manufacturer,
                            desc=desc,
                            datasheet=datasheet,
                            prod_url=prod_url,
                            image_url=image_url,
                            currency=str(currency or ""),
                            category_hint=category_hint,
                            category_path=category_path,
                            supplier_sku=v_sku,
                            packaging=packaging,
                            stock=v_stock_i,
                            min_order=moq_i,
                            order_multiple=std_pkg_i,
                            pack_quantity=std_pkg_i,
                            digireel_fee=fee_f,
                            price_breaks=v_breaks,
                        )
                    )
            else:
                variation_offers.append(
                    _variation_offer_dict(
                        attrs,
                        mpn_out=mpn_out,
                        manufacturer=manufacturer,
                        desc=desc,
                        datasheet=datasheet,
                        prod_url=prod_url,
                        image_url=image_url,
                        currency=str(currency or ""),
                        category_hint=category_hint,
                        category_path=category_path,
                        supplier_sku=supplier_sku,
                        packaging="",
                        stock=stock,
                        min_order=None,
                        order_multiple=None,
                        pack_quantity=None,
                        digireel_fee=None,
                        price_breaks=price_breaks,
                    )
                )

            key = (_norm_token(manufacturer), _norm_token(mpn_out) or _norm_token(supplier_sku))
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

            if not bucket.get("description") and desc:
                bucket["description"] = desc
            if not bucket.get("datasheet_url") and datasheet:
                bucket["datasheet_url"] = datasheet
            if not bucket.get("product_url") and prod_url:
                bucket["product_url"] = prod_url
            if not bucket.get("image_url") and image_url:
                bucket["image_url"] = image_url
            if category_path and not bucket.get("category_path"):
                bucket["category_path"] = list(category_path)
                bucket["category_hint"] = category_hint
            for k, v in attrs.items():
                bucket["attributes"].setdefault(k, v)

            for offer in variation_offers:
                offer_key = ((offer.get("supplier_sku") or "").strip(), (offer.get("product_url") or "").strip())
                existing = None
                for ex in bucket["offers"]:
                    ex_key = ((ex.get("supplier_sku") or "").strip(), (ex.get("product_url") or "").strip())
                    if ex_key == offer_key:
                        existing = ex
                        break
                if existing is None:
                    bucket["offers"].append(offer)
                else:
                    if (existing.get("stock") in (None, 0)) and offer.get("stock") not in (None, 0):
                        existing["stock"] = offer.get("stock")
                    if not (existing.get("price_breaks") or []) and (offer.get("price_breaks") or []):
                        existing["price_breaks"] = offer.get("price_breaks")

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
                chosen_offer = sorted(
                    offers,
                    key=lambda o: (
                        o.get("min_order") if o.get("min_order") is not None else 999999999,
                        o.get("pack_quantity") if o.get("pack_quantity") is not None else 999999999,
                        o.get("supplier_sku") or "~",
                    ),
                )[0]

            packaging_summary = ", ".join([
                str(o.get("packaging") or o.get("supplier_sku") or "")
                for o in offers[:5]
                if (o.get("packaging") or o.get("supplier_sku"))
            ])

            result = SupplierPartSearchResult(
                supplier="digikey",
                supplier_sku=chosen_offer.get("supplier_sku") or (bucket.get("mpn") or mpn),
                mpn=bucket.get("mpn") or mpn,
                manufacturer=bucket.get("manufacturer") or "",
                description=bucket.get("description") or "",
                datasheet_url=bucket.get("datasheet_url") or "",
                product_url=chosen_offer.get("product_url") or bucket.get("product_url") or "",
                image_url=bucket.get("image_url") or "",
                currency=str(bucket.get("currency") or currency or ""),
                stock=chosen_offer.get("stock"),
                min_order=chosen_offer.get("min_order"),
                order_multiple=chosen_offer.get("order_multiple"),
                pack_quantity=chosen_offer.get("pack_quantity"),
                packaging=chosen_offer.get("packaging") or "",
                digireel_fee=chosen_offer.get("digireel_fee"),
                price_breaks=[PriceBreak(quantity=int(pb.get("quantity")), unit_price=float(pb.get("unit_price"))) for pb in (chosen_offer.get("price_breaks") or []) if pb.get("quantity") is not None and pb.get("unit_price") is not None],
                category_hint=bucket.get("category_hint") or "",
                category_path=bucket.get("category_path") or [],
                attributes={**bucket.get("attributes", {}), "digikey_part_number": chosen_offer.get("supplier_sku") or (bucket.get("mpn") or mpn), "variation_count": len(offers), "packaging_summary": packaging_summary},
            )
            data = result.to_dict()
            data["variation_offers"] = offers
            results.append(data)

        return results
