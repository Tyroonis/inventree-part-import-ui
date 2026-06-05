from __future__ import annotations

from typing import Any, Dict
from urllib.parse import urljoin

URL_FIELDS = ("datasheet_url", "product_url", "image_url", "link")


def normalize_url(value: Any, *, base_url: str | None = None) -> str:
    """Return a browser / Django compatible absolute URL where possible."""
    url = str(value or "").strip()
    if not url:
        return ""

    if url.startswith("//"):
        return f"https:{url}"

    lower = url.lower()
    if lower.startswith(("http://", "https://")):
        return url

    if base_url:
        return urljoin(base_url, url)

    return url


def normalize_url_fields(data: Dict[str, Any], *, base_url: str | None = None) -> Dict[str, Any]:
    """Normalize known URL fields on a result dictionary in-place."""
    if not isinstance(data, dict):
        return data

    local_base = base_url or data.get("product_url") or None
    for field in URL_FIELDS:
        if data.get(field):
            data[field] = normalize_url(data.get(field), base_url=local_base)

    offers = data.get("variation_offers")
    if isinstance(offers, list):
        for offer in offers:
            if isinstance(offer, dict):
                offer_base = offer.get("product_url") or local_base
                for field in URL_FIELDS:
                    if offer.get(field):
                        offer[field] = normalize_url(offer.get(field), base_url=offer_base)

    return data
