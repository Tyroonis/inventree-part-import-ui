from __future__ import annotations

from rest_framework import permissions
from rest_framework.response import Response
from rest_framework.views import APIView

from part.models import PartCategory

from .category_mapping import ensure_category_path, resolve_category_mapping, save_category_mapping
from .serializers import (
    CategorySerializer,
    ImportRequestSerializer,
    ImportResponseSerializer,
    SearchRequestSerializer,
    SearchResponseSerializer,
)
from .suppliers.base import SupplierError
from .suppliers.digikey import DigiKeyClient
from .suppliers.mouser import MouserClient
from .url_utils import normalize_url_fields


def _norm_mpn(value):
    value = str(value or "").strip().upper()
    return "".join(ch for ch in value if ch.isalnum())


def _is_exact_mpn_match(query, result):
    q = _norm_mpn(query)
    if not q:
        return False

    attributes = result.get("attributes") or {}
    candidates = [
        result.get("mpn"),
        result.get("supplier_sku"),
        attributes.get("manufacturer_part_number"),
        attributes.get("ManufacturerPartNumber"),
    ]

    return any(_norm_mpn(v) == q for v in candidates if v)


def _choose_primary_index(selected_indices, results, preferred_supplier=None):
    if not selected_indices:
        return None

    by_supplier = {}
    for idx in selected_indices:
        supplier = (results[idx].get("supplier") or "").lower()
        by_supplier[supplier] = idx

    preferred_supplier = (preferred_supplier or "").strip().lower()
    preferred_order = []
    if preferred_supplier in ("digikey", "mouser"):
        preferred_order.append(preferred_supplier)
    preferred_order.extend([s for s in ("digikey", "mouser") if s not in preferred_order])

    for preferred in preferred_order:
        if preferred in by_supplier:
            return by_supplier[preferred]

    return selected_indices[0]


def _build_auto_import_decision(query, results, preferred_supplier=None):
    grouped = {}
    exact_grouped = {}

    for idx, result in enumerate(results):
        supplier = (result.get("supplier") or "unknown").lower()
        grouped.setdefault(supplier, []).append(idx)
        if _is_exact_mpn_match(query, result):
            exact_grouped.setdefault(supplier, []).append(idx)

    suppliers_with_results = [supplier for supplier, idxs in grouped.items() if idxs]
    if not suppliers_with_results:
        return {
            "can_auto_import": False,
            "primary_ready": False,
            "reason": "no_results",
            "primary_index": None,
            "supplier_indices": [],
            "selected_indices": [],
            "unresolved_suppliers": [],
            "supplier_decisions": {},
            "primary_supplier": None,
        }

    def _resolve_supplier(supplier):
        exact = exact_grouped.get(supplier, [])
        all_results = grouped.get(supplier, [])
        if len(exact) == 1:
            return {"resolved": True, "index": exact[0], "reason": "exact_mpn_match"}
        if len(all_results) == 1:
            return {"resolved": True, "index": all_results[0], "reason": "single_result"}
        return {"resolved": False, "index": None, "reason": "selection_required"}

    supplier_decisions = {supplier: _resolve_supplier(supplier) for supplier in suppliers_with_results}

    preferred_supplier = (preferred_supplier or "").strip().lower()
    supplier_priority = []
    if preferred_supplier in suppliers_with_results:
        supplier_priority.append(preferred_supplier)
    supplier_priority.extend([s for s in ("digikey", "mouser") if s in suppliers_with_results and s not in supplier_priority])
    supplier_priority.extend([s for s in suppliers_with_results if s not in supplier_priority])

    primary_supplier = supplier_priority[0] if supplier_priority else suppliers_with_results[0]
    primary_index = supplier_decisions.get(primary_supplier, {}).get("index")

    preferred_has_results = preferred_supplier in suppliers_with_results
    if primary_index is None and not preferred_has_results:
        for supplier in supplier_priority[1:]:
            candidate = supplier_decisions.get(supplier, {}).get("index")
            if candidate is not None:
                primary_supplier = supplier
                primary_index = candidate
                break

    selected = []
    unresolved_suppliers = []
    for supplier in suppliers_with_results:
        decision = supplier_decisions[supplier]
        if decision.get("resolved") and decision.get("index") is not None:
            selected.append(decision["index"])
        else:
            unresolved_suppliers.append(supplier)

    if primary_index is not None and primary_index not in selected:
        selected.insert(0, primary_index)

    # When the primary supplier is already resolved, never surface it again as an
    # unresolved secondary selection in the UI. This avoids duplicate primary
    # supplier rows when only non-primary suppliers still need user input.
    if primary_index is not None and primary_supplier:
        unresolved_suppliers = [s for s in unresolved_suppliers if s != primary_supplier]

    supplier_indices = [idx for idx in selected if idx != primary_index]

    if primary_index is None:
        can_auto_import = False
        reason = "primary_selection_required"
    elif unresolved_suppliers:
        can_auto_import = False
        reason = "secondary_selection_required"
    else:
        can_auto_import = True
        reasons = {supplier_decisions[s].get("reason") for s in suppliers_with_results}
        reason = "exact_mpn_match" if reasons == {"exact_mpn_match"} else "single_result_per_supplier"

    return {
        "can_auto_import": can_auto_import,
        "primary_ready": primary_index is not None,
        "reason": reason,
        "primary_index": primary_index,
        "supplier_indices": supplier_indices,
        "primary_supplier": primary_supplier,
        "selected_indices": selected,
        "unresolved_suppliers": unresolved_suppliers,
        "supplier_decisions": supplier_decisions,
    }


def _preferred_primary_index(results, preferred_supplier=None):
    if not results:
        return None

    preferred_supplier = (preferred_supplier or "").strip().lower()
    if preferred_supplier in ("digikey", "mouser"):
        for idx, result in enumerate(results):
            if (result.get("supplier") or "").strip().lower() == preferred_supplier:
                return idx

    for fallback in ("digikey", "mouser"):
        for idx, result in enumerate(results):
            if (result.get("supplier") or "").strip().lower() == fallback:
                return idx

    return 0


def _result_category_path(result):
    if not isinstance(result, dict):
        return []
    path = result.get("category_path") or []
    if isinstance(path, list) and path:
        return [str(p).strip() for p in path if str(p).strip()]
    hint = result.get("category_hint") or ""
    if isinstance(hint, str) and hint.strip():
        parts = [p.strip() for p in hint.replace(">", "/").replace("|", "/").split("/") if p.strip()]
        return parts
    return []


def _build_category_resolution(query, results, auto_decision, preferred_supplier=None):
    idx = None
    if auto_decision and auto_decision.get("can_auto_import") and auto_decision.get("primary_index") is not None:
        idx = auto_decision.get("primary_index")
    else:
        idx = _preferred_primary_index(results, preferred_supplier=preferred_supplier)

    if idx is None or idx >= len(results):
        return {"matched": False, "match_type": "no_results", "category": None, "source_path": [], "source_path_display": "", "supplier": None}

    result = results[idx]
    supplier = (result.get("supplier") or "").strip().lower()
    source_path = _result_category_path(result)
    resolved = resolve_category_mapping(supplier=supplier, source_path=source_path)
    resolved["query"] = query
    resolved["result_index"] = idx
    resolved["result_supplier_sku"] = result.get("supplier_sku") or ""
    resolved["supplier"] = supplier
    return resolved




def _dedupe_results(results):
    grouped = {}
    ordered = []
    for result in (results or []):
        if not isinstance(result, dict):
            ordered.append(result)
            continue
        supplier = str(result.get('supplier') or '').strip().lower()
        manufacturer = _norm_mpn(str(result.get('manufacturer') or ''))
        mpn = _norm_mpn(str(result.get('mpn') or result.get('supplier_sku') or ''))
        key = (supplier, manufacturer, mpn)
        if not supplier or not mpn:
            ordered.append(result)
            continue
        if key not in grouped:
            clone = dict(result)
            offers = list(clone.get('variation_offers') or [])
            if not offers:
                offers = [dict(result)]
            clone['variation_offers'] = offers
            grouped[key] = clone
            ordered.append(clone)
            continue
        bucket = grouped[key]
        existing_offers = list(bucket.get('variation_offers') or [])
        candidates = list(result.get('variation_offers') or []) or [dict(result)]
        for offer in candidates:
            sig = (
                str(offer.get('supplier_sku') or ''),
                str(offer.get('product_url') or ''),
                str(offer.get('packaging') or ''),
            )
            if not any((str(o.get('supplier_sku') or ''), str(o.get('product_url') or ''), str(o.get('packaging') or '')) == sig for o in existing_offers):
                existing_offers.append(dict(offer))
        bucket['variation_offers'] = existing_offers
        if len(existing_offers) == 1:
            only = existing_offers[0]
            for field in ('supplier_sku','product_url','stock','min_order','order_multiple','pack_quantity','packaging','digireel_fee','price_breaks'):
                if field in only and (not bucket.get(field) or bucket.get(field) in (None,'',[],0)):
                    bucket[field] = only.get(field)
        else:
            bucket.setdefault('attributes', {})['variation_count'] = len(existing_offers)
            if not bucket.get('packaging'):
                names = [str(o.get('packaging') or o.get('supplier_sku') or '').strip() for o in existing_offers]
                names = [n for n in names if n]
                if names:
                    bucket['attributes']['packaging_summary'] = ', '.join(names[:5])
        if (bucket.get('stock') in (None, 0)) and result.get('stock') not in (None, 0):
            bucket['stock'] = result.get('stock')
            bucket['supplier_sku'] = result.get('supplier_sku') or bucket.get('supplier_sku')
            bucket['product_url'] = result.get('product_url') or bucket.get('product_url')
    return ordered

class SearchView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, *args, **kwargs):
        serializer = SearchRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        raw = serializer.validated_data["partnumbers"]
        suppliers = serializer.validated_data.get("suppliers") or ["digikey", "mouser"]

        queries = [q.strip() for q in raw.replace(",", "\n").splitlines()]
        queries = [q for q in queries if q]

        currency = "EUR"
        language = "en"
        digikey_client_id = ""
        digikey_client_secret = ""
        mouser_key = ""
        preferred_primary_supplier = "digikey"

        try:
            from plugin.registry import registry

            inst = registry.get_plugin("part-importer-ui", active=True)
            if inst:
                currency = inst.get_setting("DEFAULT_CURRENCY") or currency
                language = inst.get_setting("DEFAULT_LANGUAGE") or language
                digikey_client_id = inst.get_setting("DIGIKEY_CLIENT_ID") or ""
                digikey_client_secret = inst.get_setting("DIGIKEY_CLIENT_SECRET") or ""
                mouser_key = inst.get_setting("MOUSER_API_KEY") or ""
                preferred_primary_supplier = (inst.get_setting("PRIMARY_SUPPLIER") or preferred_primary_supplier or "digikey")
        except Exception:
            pass

        preferred_primary_supplier = (preferred_primary_supplier or "digikey").strip().lower()
        if preferred_primary_supplier not in ["digikey", "mouser"]:
            preferred_primary_supplier = "digikey"

        results_map = {q: [] for q in queries}
        auto_import_map = {}
        category_resolution_map = {}
        errors = {}

        for q in queries:
            if "digikey" in suppliers:
                try:
                    dk = DigiKeyClient(digikey_client_id, digikey_client_secret, site="DE")
                    dk_results = dk.search_mpn(q, currency=currency, language=language)
                    results_map[q].extend([r.to_dict() if hasattr(r, "to_dict") else r for r in dk_results])
                except SupplierError as e:
                    errors.setdefault("digikey", []).append(str(e))
                except Exception as e:
                    errors.setdefault("digikey", []).append(f"digikey: unexpected error: {e}")

            if "mouser" in suppliers:
                try:
                    mo = MouserClient(mouser_key)
                    mo_results = mo.search_mpn(q, currency=currency, language=language)
                    results_map[q].extend([r.to_dict() if hasattr(r, "to_dict") else r for r in mo_results])
                except SupplierError as e:
                    errors.setdefault("mouser", []).append(str(e))
                except Exception as e:
                    errors.setdefault("mouser", []).append(f"mouser: unexpected error: {e}")

        for q in queries:
            results_map[q] = [normalize_url_fields(r) if isinstance(r, dict) else r for r in (results_map.get(q) or [])]
            results_map[q] = _dedupe_results(results_map.get(q) or [])
            results_map[q] = [normalize_url_fields(r) if isinstance(r, dict) else r for r in (results_map.get(q) or [])]

        for q in queries:
            auto_import_map[q] = _build_auto_import_decision(
                q,
                results_map[q],
                preferred_supplier=preferred_primary_supplier,
            )
            category_resolution_map[q] = _build_category_resolution(
                q,
                results_map[q],
                auto_import_map[q],
                preferred_supplier=preferred_primary_supplier,
            )

        payload = {
            "ok": True,
            "results": results_map,
            "errors": errors,
            "meta": {
                "query_count": len(queries),
                "suppliers": suppliers,
                "currency": currency,
                "language": language,
                "auto_import": auto_import_map,
                "preferred_primary_supplier": preferred_primary_supplier,
                "category_resolution": category_resolution_map,
                "preferred_primary_index": {
                    q: _preferred_primary_index(results_map.get(q) or [], preferred_supplier=preferred_primary_supplier)
                    for q in queries
                },
            },
        }
        return Response(SearchResponseSerializer(payload).data)


class ImportView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, *args, **kwargs):
        serializer = ImportRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        primary = serializer.validated_data.get("primary") or {}
        suppliers = serializer.validated_data.get("suppliers") or []
        category_id = serializer.validated_data.get("category_id")
        options = serializer.validated_data.get("options") or {}

        # Validate category
        try:
            category_id_int = int(category_id)
        except Exception:
            return Response(
                ImportResponseSerializer({"ok": False, "message": "category_id is required", "created_part_id": None}).data,
                status=400,
            )

        if not PartCategory.objects.filter(pk=category_id_int).exists():
            return Response(
                ImportResponseSerializer({"ok": False, "message": f"Invalid category_id={category_id_int}", "created_part_id": None}).data,
                status=400,
            )

        if not request.user.has_perm("part.add_part"):
            return Response(
                ImportResponseSerializer({"ok": False, "message": "Permission denied: missing part.add_part", "created_part_id": None}).data,
                status=403,
            )

        try:
            from .importer import import_primary_and_suppliers

            res = import_primary_and_suppliers(
                primary=primary,
                suppliers=suppliers,
                category_id=category_id_int,
                user=request.user,
                options=options,
            )
        except Exception as e:
            return Response(
                ImportResponseSerializer({"ok": False, "message": f"Import failed: {e}", "created_part_id": None}).data,
                status=400,
            )

        resp = {"ok": True, "message": "Imported part successfully", "created_part_id": int(res.part_id)}
        if getattr(res, "warnings", None):
            resp["warnings"] = list(res.warnings or [])
        return Response(ImportResponseSerializer(resp).data)


class CategoryMapView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, *args, **kwargs):
        if not request.user.has_perm("part.change_partcategory") and not request.user.has_perm("part.add_part"):
            return Response({"ok": False, "message": "Permission denied"}, status=403)

        supplier = (request.data.get("supplier") or "").strip().lower()
        source_path = request.data.get("source_path") or []
        category_id = request.data.get("category_id")

        if supplier not in ["digikey", "mouser"]:
            return Response({"ok": False, "message": "Invalid supplier"}, status=400)

        try:
            category = PartCategory.objects.get(pk=int(category_id))
        except Exception:
            return Response({"ok": False, "message": "Invalid category_id"}, status=400)

        try:
            mapping = save_category_mapping(supplier=supplier, source_path=source_path, target_category=category)
        except Exception as e:
            return Response({"ok": False, "message": str(e)}, status=400)

        return Response({"ok": True, "mapping": mapping, "category": {"id": int(category.pk), "name": category.name, "path": getattr(category, "pathstring", "") or category.name}})


class CategoryCreatePathView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, *args, **kwargs):
        if not request.user.has_perm("part.change_partcategory") and not request.user.has_perm("part.add_part"):
            return Response({"ok": False, "message": "Permission denied"}, status=403)

        path = request.data.get("path") or []
        supplier = (request.data.get("supplier") or "").strip().lower()
        source_path = request.data.get("source_path") or []
        save_mapping_flag = bool(request.data.get("save_mapping", False))

        try:
            category = ensure_category_path(path)
        except Exception as e:
            return Response({"ok": False, "message": str(e)}, status=400)

        mapping = None
        if save_mapping_flag and supplier in ["digikey", "mouser"] and source_path:
            try:
                mapping = save_category_mapping(supplier=supplier, source_path=source_path, target_category=category)
            except Exception as e:
                return Response({"ok": False, "message": str(e)}, status=400)

        return Response({
            "ok": True,
            "category": {"id": int(category.pk), "name": category.name, "path": getattr(category, "pathstring", "") or category.name},
            "mapping": mapping,
        })


class UiConfigView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, *args, **kwargs):
        show_debug_output = False
        preferred_primary_supplier = "digikey"
        try:
            from plugin.registry import registry

            inst = registry.get_plugin("part-importer-ui", active=True)
            if inst:
                show_debug_output = bool(inst.get_setting("SHOW_DEBUG_OUTPUT") or False)
                preferred_primary_supplier = (inst.get_setting("PRIMARY_SUPPLIER") or preferred_primary_supplier or "digikey")
        except Exception:
            pass

        return Response({
            "ok": True,
            "show_debug_output": show_debug_output,
            "preferred_primary_supplier": preferred_primary_supplier,
        })


class CategoryListView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, *args, **kwargs):
        qs = PartCategory.objects.all().order_by("pathstring", "name")[:2000]
        data = []
        for cat in qs:
            path = getattr(cat, "pathstring", "") or ""
            data.append({"id": cat.pk, "name": cat.name, "path": path})
        return Response(CategorySerializer(data, many=True).data)
