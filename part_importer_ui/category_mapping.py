from __future__ import annotations

import json
from typing import Any, Dict, List, Optional, Tuple

from part.models import PartCategory


SEPARATORS = ["/", ">", "|", "\\"]


def _norm_token(value: Any) -> str:
    return "".join(ch for ch in str(value or "").strip().lower() if ch.isalnum())


def _split_path_string(value: str) -> List[str]:
    raw = str(value or "").strip()
    if not raw:
        return []
    parts = [raw]
    for sep in SEPARATORS:
        next_parts: List[str] = []
        for part in parts:
            next_parts.extend(part.split(sep))
        parts = next_parts
    return [p.strip() for p in parts if str(p or "").strip()]


def normalize_category_path(value: Any) -> List[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return _split_path_string(value)
    if isinstance(value, (list, tuple)):
        out: List[str] = []
        for item in value:
            if isinstance(item, str):
                item = item.strip()
                if item:
                    out.append(item)
            elif item is not None:
                out.append(str(item).strip())
        return [p for p in out if p]
    return _split_path_string(str(value))


def category_path_key(path: Any) -> str:
    parts = normalize_category_path(path)
    return "/".join(_norm_token(p) for p in parts if _norm_token(p))


def category_path_display(path: Any) -> str:
    return " / ".join(normalize_category_path(path))


def get_plugin() -> Any:
    try:
        from plugin.registry import registry  # type: ignore

        return registry.get_plugin("part-importer-ui", active=True)
    except Exception:
        return None


def load_category_mappings() -> Dict[str, Dict[str, Dict[str, Any]]]:
    inst = get_plugin()
    raw = ""
    if inst:
        raw = (inst.get_setting("CATEGORY_MAPPINGS") or "").strip()
    if not raw:
        return {"digikey": {}, "mouser": {}}
    try:
        data = json.loads(raw)
        if not isinstance(data, dict):
            raise ValueError("CATEGORY_MAPPINGS must be a JSON object")
    except Exception:
        return {"digikey": {}, "mouser": {}}

    out = {"digikey": {}, "mouser": {}}
    for supplier, items in data.items():
        supplier_key = str(supplier or "").strip().lower()
        if supplier_key not in out or not isinstance(items, dict):
            continue
        for source_key, mapping in items.items():
            if isinstance(mapping, dict):
                out[supplier_key][str(source_key)] = mapping
    return out


def save_category_mapping(*, supplier: str, source_path: Any, target_category: PartCategory) -> Dict[str, Any]:
    supplier_key = (supplier or "").strip().lower()
    if supplier_key not in ("digikey", "mouser"):
        raise ValueError("Invalid supplier for category mapping")

    source_parts = normalize_category_path(source_path)
    source_key = category_path_key(source_parts)
    if not source_key:
        raise ValueError("source_path is required")

    mappings = load_category_mappings()
    mappings.setdefault(supplier_key, {})[source_key] = {
        "source_path": source_parts,
        "target_category_id": int(target_category.pk),
        "target_category_path": getattr(target_category, "pathstring", None) or target_category.name,
        "target_category_name": target_category.name,
    }

    inst = get_plugin()
    if inst:
        inst.set_setting("CATEGORY_MAPPINGS", json.dumps(mappings, ensure_ascii=False, indent=2))

    return mappings[supplier_key][source_key]


def _build_category_indexes() -> Tuple[Dict[str, PartCategory], Dict[str, List[PartCategory]], Dict[str, List[PartCategory]]]:
    by_full: Dict[str, PartCategory] = {}
    by_leaf: Dict[str, List[PartCategory]] = {}
    by_suffix: Dict[str, List[PartCategory]] = {}

    for cat in PartCategory.objects.all().order_by("pathstring", "name")[:5000]:
        path = getattr(cat, "pathstring", None) or cat.name
        path_parts = normalize_category_path(path)
        full_key = category_path_key(path_parts)
        if full_key:
            by_full[full_key] = cat
        if path_parts:
            leaf_key = _norm_token(path_parts[-1])
            if leaf_key:
                by_leaf.setdefault(leaf_key, []).append(cat)
            if len(path_parts) >= 2:
                suffix_key = "/".join([_norm_token(path_parts[-2]), _norm_token(path_parts[-1])])
                if suffix_key.replace("/", ""):
                    by_suffix.setdefault(suffix_key, []).append(cat)
    return by_full, by_leaf, by_suffix


def _serialize_category(cat: Optional[PartCategory]) -> Optional[Dict[str, Any]]:
    if not cat:
        return None
    return {
        "id": int(cat.pk),
        "name": cat.name,
        "path": getattr(cat, "pathstring", None) or cat.name,
    }


def _suggest_categories(path_parts: List[str], by_leaf: Dict[str, List[PartCategory]], by_suffix: Dict[str, List[PartCategory]]) -> List[Dict[str, Any]]:
    suggestions: List[PartCategory] = []
    if path_parts:
        leaf_key = _norm_token(path_parts[-1])
        suggestions.extend(by_leaf.get(leaf_key, []))
    if len(path_parts) >= 2:
        suffix_key = "/".join([_norm_token(path_parts[-2]), _norm_token(path_parts[-1])])
        suggestions = by_suffix.get(suffix_key, []) + suggestions

    seen = set()
    out: List[Dict[str, Any]] = []
    for cat in suggestions:
        if cat.pk in seen:
            continue
        seen.add(cat.pk)
        out.append(_serialize_category(cat))
        if len(out) >= 10:
            break
    return [x for x in out if x]


def _build_saved_mapping_indexes(supplier_key: str) -> Tuple[Dict[str, List[Dict[str, Any]]], Dict[str, List[Dict[str, Any]]]]:
    mappings = load_category_mappings().get(supplier_key, {})
    by_leaf: Dict[str, List[Dict[str, Any]]] = {}
    by_suffix: Dict[str, List[Dict[str, Any]]] = {}

    for mapping in mappings.values():
        if not isinstance(mapping, dict):
            continue
        src_parts = normalize_category_path(mapping.get("source_path") or [])
        if not src_parts:
            continue
        target_id = mapping.get("target_category_id")
        if not target_id:
            continue
        leaf_key = _norm_token(src_parts[-1])
        if leaf_key:
            by_leaf.setdefault(leaf_key, []).append(mapping)
        if len(src_parts) >= 2:
            suffix_key = "/".join([_norm_token(src_parts[-2]), _norm_token(src_parts[-1])])
            if suffix_key.replace("/", ""):
                by_suffix.setdefault(suffix_key, []).append(mapping)

    return by_leaf, by_suffix


def resolve_category_mapping(*, supplier: str, source_path: Any) -> Dict[str, Any]:
    supplier_key = (supplier or "").strip().lower()
    path_parts = normalize_category_path(source_path)
    source_key = category_path_key(path_parts)
    by_full, by_leaf, by_suffix = _build_category_indexes()
    saved_leaf, saved_suffix = _build_saved_mapping_indexes(supplier_key)

    base = {
        "supplier": supplier_key,
        "source_path": path_parts,
        "source_path_display": category_path_display(path_parts),
        "source_key": source_key,
        "matched": False,
        "match_type": None,
        "category": None,
        "suggestions": _suggest_categories(path_parts, by_leaf, by_suffix),
    }

    if not path_parts:
        base["match_type"] = "missing_source_category"
        return base

    mappings = load_category_mappings()
    mapped = mappings.get(supplier_key, {}).get(source_key)
    if isinstance(mapped, dict):
        target_id = mapped.get("target_category_id")
        cat = PartCategory.objects.filter(pk=target_id).first() if target_id else None
        if cat:
            base["matched"] = True
            base["match_type"] = "saved_mapping"
            base["category"] = _serialize_category(cat)
            return base

    if source_key and source_key in by_full:
        base["matched"] = True
        base["match_type"] = "exact_path"
        base["category"] = _serialize_category(by_full[source_key])
        return base


    if len(path_parts) >= 2:
        suffix_key = "/".join([_norm_token(path_parts[-2]), _norm_token(path_parts[-1])])
        saved_suffix_matches = saved_suffix.get(suffix_key, [])
        saved_suffix_ids = {m.get("target_category_id") for m in saved_suffix_matches if m.get("target_category_id")}
        if len(saved_suffix_ids) == 1:
            cat = PartCategory.objects.filter(pk=next(iter(saved_suffix_ids))).first()
            if cat:
                base["matched"] = True
                base["match_type"] = "saved_unique_suffix"
                base["category"] = _serialize_category(cat)
                return base

    leaf_key = _norm_token(path_parts[-1])
    saved_leaf_matches = saved_leaf.get(leaf_key, [])
    saved_leaf_ids = {m.get("target_category_id") for m in saved_leaf_matches if m.get("target_category_id")}
    if len(saved_leaf_ids) == 1:
        cat = PartCategory.objects.filter(pk=next(iter(saved_leaf_ids))).first()
        if cat:
            base["matched"] = True
            base["match_type"] = "saved_unique_leaf"
            base["category"] = _serialize_category(cat)
            return base

    if len(path_parts) >= 2:
        suffix_key = "/".join([_norm_token(path_parts[-2]), _norm_token(path_parts[-1])])
        suffix_matches = by_suffix.get(suffix_key, [])
        if len(suffix_matches) == 1:
            base["matched"] = True
            base["match_type"] = "unique_suffix"
            base["category"] = _serialize_category(suffix_matches[0])
            return base

    leaf_key = _norm_token(path_parts[-1])
    leaf_matches = by_leaf.get(leaf_key, [])
    if len(leaf_matches) == 1:
        base["matched"] = True
        base["match_type"] = "unique_leaf"
        base["category"] = _serialize_category(leaf_matches[0])
        return base

    base["match_type"] = "selection_required"
    return base


def ensure_category_path(path: Any) -> PartCategory:
    parts = normalize_category_path(path)
    if not parts:
        raise ValueError("Category path is required")

    parent = None
    current = None
    traversed: List[str] = []
    for name in parts:
        traversed.append(name)
        current = PartCategory.objects.filter(name__iexact=name, parent=parent).first()
        if not current:
            current = PartCategory(name=name, parent=parent, structural=False)
            current.full_clean()
            current.save()
        parent = current
    if not current:
        raise ValueError("Failed to resolve category path")
    return current
