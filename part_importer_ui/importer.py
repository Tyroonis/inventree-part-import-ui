from __future__ import annotations

import json
from decimal import Decimal
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urljoin, urlparse, parse_qs
import html
import re

import requests
from django.contrib.contenttypes.models import ContentType
from django.core.files.base import ContentFile
from django.db import transaction
from django.utils.text import Truncator
from django.utils import timezone

from common.models import Attachment, Parameter, ParameterTemplate
from company.models import Company, ManufacturerPart, SupplierPart
from part.models import Part, PartCategory

from .url_utils import normalize_url, normalize_url_fields

try:
    from company.models import SupplierPriceBreak  # type: ignore
except Exception:
    SupplierPriceBreak = None  # type: ignore


HTTP_CONNECT_TIMEOUT = 5
HTTP_READ_TIMEOUT = 10
MAX_DOWNLOAD_BYTES = 25 * 1024 * 1024


def _http_timeout(timeout_s: int = HTTP_READ_TIMEOUT):
    return (HTTP_CONNECT_TIMEOUT, max(3, int(timeout_s or HTTP_READ_TIMEOUT)))


def _looks_like_pdf(content: bytes) -> bool:
    return bool(content and content[:4] == b"%PDF")


def _looks_like_image(content: bytes, content_type: str = "") -> bool:
    if not content:
        return False
    head = content[:16]
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return True
    if head.startswith(b"\xff\xd8\xff"):
        return True
    if head.startswith(b"RIFF") and b"WEBP" in head:
        return True
    return (content_type or "").lower().split(";")[0].strip() in {"image/png", "image/jpeg", "image/webp", "image/gif"}


@dataclass
class ImportResult:
    part_id: int
    manufacturer_part_id: Optional[int] = None
    supplier_part_ids: List[int] = None
    pricing_debug: Optional[dict] = None
    warnings: Optional[List[str]] = None


def _norm(s: str, max_len: int) -> str:
    s = (s or "").strip()
    return str(Truncator(s).chars(max_len)) if s else ""


def _supplier_display_name(supplier: str) -> str:
    s = (supplier or "").strip().lower()
    if s == "digikey":
        return "DigiKey"
    if s == "mouser":
        return "Mouser"
    return supplier or "Unknown"


def _get_plugin_setting(key: str, default: Any) -> Any:
    try:
        from plugin.registry import registry  # type: ignore
        inst = registry.get_plugin("part-importer-ui", active=True)
        if inst:
            v = inst.get_setting(key)
            return default if v is None else v
    except Exception:
        return default
    return default


def _get_or_create_company(name: str, *, is_supplier: bool = False, is_manufacturer: bool = False) -> Company:
    name = (name or "").strip() or "Unknown"
    comp = Company.objects.filter(name__iexact=name).first()
    if comp:
        changed = False
        if is_supplier and not comp.is_supplier:
            comp.is_supplier = True
            changed = True
        if is_manufacturer and not comp.is_manufacturer:
            comp.is_manufacturer = True
            changed = True
        if changed:
            comp.save()
        return comp
    comp = Company(name=name, is_supplier=is_supplier, is_manufacturer=is_manufacturer)
    comp.save()
    return comp




def _model_class_for_attachment(model_type: str):
    key = (model_type or "").strip().lower()
    if key == "part":
        return Part
    if key in {"manufacturerpart", "manufacturer_part"}:
        return ManufacturerPart
    if key in {"supplierpart", "supplier_part"}:
        return SupplierPart
    return Part


def _content_type_value_for_model(model_cls):
    try:
        field = Attachment._meta.get_field("model_type")
        if getattr(field, "related_model", None) is ContentType:
            return ContentType.objects.get_for_model(model_cls)
    except Exception:
        pass
    name = (getattr(model_cls, "__name__", "") or "").lower()
    if name == "manufacturerpart":
        return "manufacturerpart"
    if name == "supplierpart":
        return "supplierpart"
    return "part"


def _attachment_target_kwargs(model_type: str, model_id: int) -> Dict[str, Any]:
    model_cls = _model_class_for_attachment(model_type)
    return {"model_type": _content_type_value_for_model(model_cls), "model_id": int(model_id)}


def _extract_pdf_candidates_from_html(base_url: str, text: str) -> List[str]:
    text = html.unescape(text or "")
    candidates: List[str] = []

    for href in re.findall(r'''(?:href|src)=["']([^"']+)["']''', text, flags=re.I):
        value = href.strip()
        low = value.lower()
        if ".pdf" in low or "datasheet" in low or "data-sheet" in low or "data_sheet" in low:
            candidates.append(urljoin(base_url, value))

    for url in re.findall(r'''(https?://[^\s"'<>]+\.pdf(?:\?[^\s"'<>]*)?)''', text, flags=re.IGNORECASE):
        candidates.append(url)

    scored = []
    seen = set()
    for url in candidates:
        url = (url or "").strip()
        if not url or url in seen:
            continue
        seen.add(url)
        low = url.lower()
        score = 0
        if ".pdf" in low:
            score += 10
        if "datasheet" in low or "data-sheet" in low or "data_sheet" in low:
            score += 20
        scored.append((score, url))

    scored.sort(key=lambda x: x[0], reverse=True)
    return [url for _, url in scored]


def _find_datasheet_in_html(page_url: str, *, timeout_s: int = 8) -> str:
    page_url = (page_url or "").strip()
    if not page_url:
        return ""
    try:
        r = requests.get(
            page_url,
            timeout=_http_timeout(timeout_s),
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

    candidates = _extract_pdf_candidates_from_html(r.url or page_url, r.text)
    return candidates[0] if candidates else ""

def _ensure_attachment_link(model_type: str, model_id: int, link: str, comment: str, user) -> None:
    link = (link or "").strip()
    if not link:
        return
    target = _attachment_target_kwargs(model_type, model_id)
    if Attachment.objects.filter(**target, link=link).exists():
        return
    att = Attachment(**target, link=link[:2000], comment=_norm(comment, 250), upload_user=user)
    att.full_clean()
    att.save()


def _rohm_pdf_guess(url: str) -> str:
    parsed = urlparse(url or "")
    host = (parsed.netloc or "").lower()
    if "rohm." not in host:
        return ""

    query = parse_qs(parsed.query or "")
    part = ""
    for key in ("p", "part", "name"):
        values = query.get(key) or []
        if values:
            part = values[0]
            break

    part = re.sub(r"[^A-Za-z0-9_-]", "", part or "").strip()
    if not part:
        return ""

    return f"https://fscdn.rohm.com/en/products/databook/datasheet/discrete/sic/mosfet/{part.lower()}-e.pdf"


def _download_pdf_content(url: str, *, timeout_s: int = 10, depth: int = 0) -> Tuple[bool, bytes, str, str]:
    url = (url or "").strip()
    if not url:
        return False, b"", "empty URL", ""
    if depth > 1:
        return False, b"", "datasheet resolver depth exceeded", url

    try:
        r = requests.get(
            url,
            timeout=_http_timeout(timeout_s),
            headers={
                "User-Agent": "Mozilla/5.0 (compatible; InvenTree-PartImporterUI)",
                "Accept": "application/pdf,application/octet-stream,text/html,*/*;q=0.8",
            },
            allow_redirects=True,
        )
    except Exception as exc:
        return False, b"", str(exc), url

    content_type = (r.headers.get("Content-Type") or "").lower()
    content = r.content or b""
    final_url = r.url or url

    if not r.ok:
        return False, b"", f"HTTP {getattr(r, 'status_code', 'unknown')}", final_url

    if len(content) > MAX_DOWNLOAD_BYTES:
        return False, b"", "datasheet file too large", final_url

    if _looks_like_pdf(content) or "application/pdf" in content_type:
        return True, content, "", final_url

    is_html = "text/html" in content_type or b"<html" in content[:1000].lower() or b"<!doctype html" in content[:1000].lower()
    if is_html:
        candidates: List[str] = []

        guess = _rohm_pdf_guess(final_url)
        if guess:
            candidates.append(guess)

        try:
            candidates.extend(_extract_pdf_candidates_from_html(final_url, r.text or ""))
        except Exception:
            pass

        seen = set()
        for candidate in candidates[:5]:
            candidate = (candidate or "").strip()
            if not candidate or candidate in seen:
                continue
            seen.add(candidate)
            ok, data, reason, resolved_url = _download_pdf_content(candidate, timeout_s=timeout_s, depth=depth + 1)
            if ok:
                return True, data, "", resolved_url or candidate

        return False, b"", f"HTML page did not contain a downloadable PDF ({content_type or 'unknown content type'})", final_url

    return False, b"", f"unexpected content type: {content_type or 'unknown'}", final_url

def _ensure_attachment_file_or_link(model_type: str, model_id: int, url: str, filename: str, comment: str, user, *, as_file: bool, timeout_s: int = 10, fallback_urls: Optional[List[str]] = None) -> Dict[str, Any]:
    url = (url or "").strip()
    if not url:
        return {"ok": False, "mode": "none", "warning": "No datasheet URL provided"}

    if as_file:
        candidates = [url] + [u.strip() for u in (fallback_urls or []) if u and u.strip() and u.strip() != url]
        last_reason = ""

        for candidate in candidates:
            ok, content, reason, final_url = _download_pdf_content(candidate, timeout_s=timeout_s)
            if ok and content:
                safe = (filename or "attachment").replace("/", "_").replace("\\", "_").strip()
                if len(safe) > 120:
                    safe = safe[-120:]
                target = _attachment_target_kwargs(model_type, model_id)
                att = Attachment(**target, comment=_norm(comment, 250), upload_user=user)
                att.attachment.save(safe, ContentFile(content), save=False)
                att.full_clean()
                att.save()
                return {"ok": True, "mode": "file", "warning": "", "final_url": final_url or candidate}
            if reason:
                last_reason = reason

        _ensure_attachment_link(model_type, model_id, url, comment, user)
        return {
            "ok": False,
            "mode": "link",
            "warning": f"Could not download {comment}: {last_reason or 'unknown error'}. Stored URL as link instead.",
        }

    _ensure_attachment_link(model_type, model_id, url, comment, user)
    return {"ok": True, "mode": "link", "warning": ""}

def _is_technical_param_key(key: str) -> bool:
    k = (key or "").strip().lower()
    if not k:
        return False
    deny = [
        "stock", "availability", "price", "pricing", "lead time", "moq", "minimum",
        "order multiple", "multiple", "packaging", "standard pack", "standardpack",
        "supplier", "part number", "sku", "auf lager", "in stock",
        "digikey part number", "mouser part number", "digikey_part_number", "mouser_part_number",
        "availability_raw", "standardpackungsmenge",
    ]
    return not any(d in k for d in deny)




def _generic_model_type_value(model_cls, owner_model) -> Any:
    try:
        field = owner_model._meta.get_field("model_type")
        if getattr(field, "related_model", None) is ContentType:
            return ContentType.objects.get_for_model(model_cls)
    except Exception:
        pass
    if model_cls is Part:
        return "part"
    return (getattr(model_cls, "__name__", "") or "").lower()

def _ensure_part_parameters(part: Part, attributes: Dict[str, Any], user) -> None:
    if not isinstance(attributes, dict) or not attributes:
        return
    template_model_type = _generic_model_type_value(Part, ParameterTemplate)
    parameter_model_type = _generic_model_type_value(Part, Parameter)
    items = [(k, v) for k, v in attributes.items() if _is_technical_param_key(str(k))]
    items = items[:150]
    for k, v in items:
        key = _norm(str(k), 100)
        if not key:
            continue
        if isinstance(v, (dict, list, tuple)):
            try:
                val = json.dumps(v, ensure_ascii=False)
            except Exception:
                val = str(v)
        else:
            val = str(v)
        val = _norm(val, 250)
        if not val:
            continue
        tpl = ParameterTemplate.objects.filter(name__iexact=key).first()
        if not tpl:
            tpl = ParameterTemplate(name=key, description="", model_type=template_model_type, units="", checkbox=False, choices="", enabled=True)
            tpl.full_clean()
            tpl.save()
        else:
            if not getattr(tpl, "model_type", None):
                tpl.model_type = template_model_type
                tpl.save()
        param = Parameter.objects.filter(model_type=parameter_model_type, model_id=part.id, template=tpl).first()
        if not param:
            param = Parameter(model_type=parameter_model_type, model_id=part.id, template=tpl, data=val, note="", updated_by=user)
        else:
            param.data = val
            param.updated_by = user
        param.full_clean()
        param.save()


def _download_part_image(part: Part, image_url: str, *, timeout_s: int = 8) -> bool:
    image_url = normalize_url(image_url)
    if not image_url:
        return False
    try:
        r = requests.get(
            image_url,
            timeout=_http_timeout(timeout_s),
            headers={
                "User-Agent": "Mozilla/5.0 (compatible; InvenTree-PartImporterUI)",
                "Accept": "image/png,image/jpeg,image/webp,image/*;q=0.8,*/*;q=0.2",
            },
            allow_redirects=True,
        )
        if not r.ok or not r.content:
            return False

        ct = (r.headers.get("Content-Type") or "").split(";")[0].strip().lower()
        content = r.content or b""
        if len(content) > MAX_DOWNLOAD_BYTES or not _looks_like_image(content, ct):
            return False

        if content.startswith(b"\x89PNG\r\n\x1a\n") or ct == "image/png":
            ext = ".png"
        elif (content.startswith(b"RIFF") and b"WEBP" in content[:16]) or ct == "image/webp":
            ext = ".webp"
        else:
            ext = ".jpg"

        fname = f"part_{part.id}{ext}"
        part.image.save(fname, ContentFile(content), save=True)
        return True
    except Exception:
        return False

def _to_decimal(v: Any) -> Optional[Decimal]:
    if v is None:
        return None
    try:
        if isinstance(v, Decimal):
            return v
        if isinstance(v, (int, float)):
            return Decimal(str(v))
        if isinstance(v, str):
            s = v.strip().replace(",", ".")
            num = "".join(c for c in s if (c.isdigit() or c == "." or c == "-"))
            return Decimal(num) if num else None
        return Decimal(str(v))
    except Exception:
        return None


def _set_first_existing_attr(obj, candidates: List[str], value: Any) -> None:
    for name in candidates:
        if hasattr(obj, name):
            setattr(obj, name, value)
            return


def _apply_supplier_pricing(sp: SupplierPart, offer: Dict[str, Any], *, default_currency: str) -> Dict[str, Any]:
    debug: Dict[str, Any] = {
        "supplier": offer.get("supplier"),
        "sku": offer.get("supplier_sku"),
        "stock_in": offer.get("stock"),
        "breaks_in": 0,
        "breaks_created": 0,
        "errors": [],
        "stock_field_set": None,
    }

    # stock
    if offer.get("stock") is not None:
        try:
            dec = _to_decimal(offer["stock"])
            if dec is not None:
                _set_first_existing_attr(sp, ["available", "available_stock", "availability", "in_stock"], dec)
    
                # IMPORTANT: InvenTree UI only shows "available" if "availability_updated" is set
                if hasattr(sp, "availability_updated"):
                    sp.availability_updated = timezone.now()
                    debug["availability_updated_set"] = True
        except Exception as e:
            debug["errors"].append(f"set stock failed: {e!r}")

    # multiple
    if offer.get("order_multiple") is not None:
        try:
            dec = _to_decimal(offer["order_multiple"])
            if dec is not None:
                _set_first_existing_attr(sp, ["multiple", "order_multiple"], int(dec))
        except Exception as e:
            debug["errors"].append(f"set multiple failed: {e!r}")

    try:
        sp.save()
    except Exception as e:
        debug["errors"].append(f"SupplierPart.save failed: {e!r}")

    # price breaks
    if SupplierPriceBreak is None:
        debug["errors"].append("SupplierPriceBreak model not available (import cannot store price tiers)")
        return debug

    # introspect FK field to SupplierPart
    fk_field = None
    try:
        for f in SupplierPriceBreak._meta.fields:  # type: ignore
            if getattr(f, "related_model", None) is SupplierPart:
                fk_field = f.name
                break
    except Exception as e:
        debug["errors"].append(f"FK introspection failed: {e!r}")
    if not fk_field:
        fk_field = "part"

    # introspect price field
    price_field = None
    try:
        if any(f.name == "price" for f in SupplierPriceBreak._meta.fields):  # type: ignore
            price_field = "price"
        else:
            for cand in ["unit_price", "cost", "value"]:
                if any(f.name == cand for f in SupplierPriceBreak._meta.fields):  # type: ignore
                    price_field = cand
                    break
    except Exception as e:
        debug["errors"].append(f"price field introspection failed: {e!r}")
    if not price_field:
        debug["errors"].append("No suitable price field found on SupplierPriceBreak")
        return debug

    currency_field = "price_currency" if any(getattr(f, "name", "") == "price_currency" for f in SupplierPriceBreak._meta.fields) else None  # type: ignore

    try:
        SupplierPriceBreak.objects.filter(**{fk_field: sp}).delete()  # type: ignore
    except Exception as e:
        debug["errors"].append(f"delete existing breaks failed: {e!r}")

    pbs = offer.get("price_breaks") or []
    try:
        debug["breaks_in"] = len(pbs)
    except Exception:
        debug["breaks_in"] = "unknown"

    for pb in pbs:
        try:
            if isinstance(pb, dict):
                qty = _to_decimal(pb.get("quantity") or 0) or Decimal(0)
                unit = _to_decimal(pb.get("unit_price") or 0.0) or Decimal(0)
            else:
                qty = _to_decimal(getattr(pb, "quantity", None)) or Decimal(0)
                unit = _to_decimal(getattr(pb, "unit_price", None)) or Decimal(0)
            if qty <= 0 or unit <= 0:
                continue
            kwargs = {fk_field: sp, "quantity": qty, price_field: unit}
            if currency_field:
                kwargs[currency_field] = (offer.get("currency") or default_currency or "EUR")
            obj = SupplierPriceBreak(**kwargs)  # type: ignore
            obj.save()
            debug["breaks_created"] += 1
        except Exception as e:
            debug["errors"].append(f"create break failed: {e!r}")

    return debug


def _derive_sku(offer: Dict[str, Any]) -> str:
    sku = (offer.get("supplier_sku") or "").strip()
    if sku:
        return sku
    attrs = offer.get("attributes") if isinstance(offer.get("attributes"), dict) else {}
    for k in ["digikey_part_number", "mouser_part_number", "supplier_part_number", "sku"]:
        v = attrs.get(k)
        if isinstance(v, str) and v.strip():
            return v.strip()
    return (offer.get("mpn") or "").strip()


def _find_existing_part(mpn: str) -> Optional[Part]:
    mp = ManufacturerPart.objects.filter(MPN__iexact=mpn).select_related("part").first()
    if mp and mp.part:
        return mp.part
    return Part.objects.filter(name__iexact=mpn).first()


def _create_or_update_supplier_part(part: Part, mp: ManufacturerPart, offer: Dict[str, Any], *, user, default_currency: str) -> Tuple[Optional[int], Dict[str, Any]]:
    normalize_url_fields(offer)
    supplier_key = (offer.get("supplier") or "").strip()
    supplier_company = _get_or_create_company(_supplier_display_name(supplier_key), is_supplier=True)

    sku = _derive_sku(offer)
    if not sku:
        return None, {"supplier": supplier_key, "errors": ["missing SKU"]}

    sp = SupplierPart.objects.filter(part=part, supplier=supplier_company, SKU=sku).first()
    if not sp:
        sp = SupplierPart(
            part=part,
            supplier=supplier_company,
            SKU=sku,
            active=True,
            manufacturer_part=mp,
            link=(offer.get("product_url") or None),
            description=_norm((offer.get("description") or ""), 250),
        )
        # Optional packaging / variation info (e.g. DigiKey CT/TR/DKR)
        pack_quantity = _to_decimal(offer.get("pack_quantity"))
        if hasattr(sp, "pack_quantity") and pack_quantity is not None and pack_quantity > 0:
            try:
                sp.pack_quantity = str(int(pack_quantity))
            except Exception:
                sp.pack_quantity = str(pack_quantity)
        if hasattr(sp, "packaging") and offer.get("packaging"):
            sp.packaging = _norm(str(offer.get("packaging")), 100)
        if hasattr(sp, "notes") and offer.get("digireel_fee") is not None:
            sp.notes = _norm((sp.notes or "") + f"\nDigi-Reel fee: {offer.get('digireel_fee')}", 1000).strip()

        sp.full_clean()
        sp.save()
    else:
        # update link / desc
        if offer.get("product_url"):
            sp.link = offer["product_url"]
        if offer.get("description"):
            sp.description = _norm(offer["description"], 250)
        pack_quantity = _to_decimal(offer.get("pack_quantity"))
        if hasattr(sp, "pack_quantity") and pack_quantity is not None and pack_quantity > 0:
            try:
                sp.pack_quantity = str(int(pack_quantity))
            except Exception:
                sp.pack_quantity = str(pack_quantity)
        if hasattr(sp, "packaging") and offer.get("packaging"):
            sp.packaging = _norm(str(offer.get("packaging")), 100)
        sp.save()

    dbg = _apply_supplier_pricing(sp, offer, default_currency=default_currency)
    dbg["supplierpart_id"] = sp.id
    return sp.id, dbg


@transaction.atomic
def import_primary_and_suppliers(
    *,
    primary: Dict[str, Any],
    suppliers: List[Dict[str, Any]],
    category_id: int,
    user,
    options: Optional[Dict[str, Any]] = None,
) -> ImportResult:
    options = options or {}
    update_existing = bool(options.get("update_existing", False))

    download_images = bool(_get_plugin_setting("DOWNLOAD_IMAGES", True))
    datasheet_as_file = bool(_get_plugin_setting("DATASHEET_AS_FILE", True))
    default_currency = str(_get_plugin_setting("DEFAULT_CURRENCY", "EUR") or "EUR")

    category = PartCategory.objects.get(pk=int(category_id))

    mpn = (primary.get("mpn") or "").strip()
    if not mpn:
        raise ValueError("Primary MPN is required")

    manufacturer = (primary.get("manufacturer") or "Unknown").strip()
    description = (primary.get("description") or "").strip()

    normalize_url_fields(primary)
    for offer in suppliers or []:
        if isinstance(offer, dict):
            normalize_url_fields(offer)

    product_url = normalize_url(primary.get("product_url"))
    datasheet_url = normalize_url(primary.get("datasheet_url"), base_url=product_url or None)
    image_url = normalize_url(primary.get("image_url"), base_url=product_url or None)
    if not datasheet_url and product_url:
        datasheet_url = _find_datasheet_in_html(product_url)

    existing = _find_existing_part(mpn)
    if existing and not update_existing:
        raise ValueError(f"Part already exists for MPN '{mpn}'. Enable 'Update existing' to update it.")

    if existing:
        part = existing
        if description:
            part.description = _norm(description, 250)
        part.category = category
        if product_url:
            part.link = product_url[:2000]
        part.save()
    else:
        part = Part(
            name=_norm(mpn, 100),
            description=_norm(description, 250),
            category=category,
            purchaseable=True,
            active=True,
            link=product_url[:2000] if product_url else None,
        )
        part.full_clean()
        part.save()

    # image
    if image_url:
        if download_images:
            ok = _download_part_image(part, image_url)
            if not ok:
                _ensure_attachment_link("part", part.id, image_url, "Image (primary)", user)
        else:
            _ensure_attachment_link("part", part.id, image_url, "Image (primary)", user)

    # manufacturer part
    manuf_company = _get_or_create_company(manufacturer, is_manufacturer=True)
    mp = ManufacturerPart.objects.filter(part=part, manufacturer=manuf_company, MPN__iexact=mpn).first()
    if not mp:
        mp = ManufacturerPart.create(part=part, manufacturer=manuf_company, mpn=mpn, description=_norm(description, 250), link=product_url or None)
    else:
        if description:
            mp.description = _norm(description, 250)
        if product_url:
            mp.link = product_url
        mp.save()

    warnings: List[str] = []

    # datasheet
    if datasheet_url:
        for model_type, model_id, label in [
            ("part", part.id, "Part datasheet"),
            ("manufacturerpart", mp.id, "ManufacturerPart datasheet"),
        ]:
            result = _ensure_attachment_file_or_link(
                model_type,
                model_id,
                datasheet_url,
                f"{_norm(mpn, 60)}_datasheet.pdf",
                label,
                user,
                as_file=datasheet_as_file,
                fallback_urls=[product_url] if product_url else None,
            )
            if result.get("warning"):
                warnings.append(result["warning"])

    # parameters
    attrs = primary.get("attributes") if isinstance(primary.get("attributes"), dict) else {}
    _ensure_part_parameters(part, attrs, user)

    # offers: include primary + selected suppliers (dedup by supplier+sku+url)
    def sig(o: Dict[str, Any]) -> Tuple[str, str, str]:
        return (str(o.get("supplier") or "").lower().strip(), str(o.get("supplier_sku") or "").strip(), str(o.get("product_url") or "").strip())

    offers: List[Dict[str, Any]] = []
    seen = set()
    for o in [primary] + (suppliers or []):
        s = sig(o)
        if s in seen:
            continue
        seen.add(s)
        offers.append(o)

    supplier_part_ids: List[int] = []
    debug_offers: List[Dict[str, Any]] = []
    for offer in offers:
        spid, dbg = _create_or_update_supplier_part(part, mp, offer, user=user, default_currency=default_currency)
        debug_offers.append(dbg)
        if spid:
            supplier_part_ids.append(spid)

    return ImportResult(
        part_id=part.id,
        manufacturer_part_id=mp.id,
        supplier_part_ids=supplier_part_ids,
        pricing_debug={"offers": debug_offers},
        warnings=warnings,
    )
