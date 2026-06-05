/* PartImporterUI custom panel. */

function _getReact() {
  return (globalThis && (globalThis.React || globalThis.react)) || null;
}

function _el(tag, props, ...children) {
  const React = _getReact();
  if (!React) return `React not found - cannot render panel`;
  return React.createElement(tag, props, ...children);
}

function _jsonBox(obj) {
  return _el(
    "pre",
    {
      style: {
        background: "var(--mantine-color-gray-1, #f5f5f5)",
        padding: "0.75rem",
        borderRadius: "8px",
        overflowX: "auto",
        fontSize: "0.85rem",
      },
    },
    JSON.stringify(obj, null, 2)
  );
}

function _getCookie(name) {
  try {
    const v = document.cookie.split(";").map((s) => s.trim()).find((s) => s.startsWith(name + "="));
    if (!v) return null;
    return decodeURIComponent(v.split("=").slice(1).join("="));
  } catch (e) {
    return null;
  }
}

async function _apiFetch(url, options) {
  const res = await fetch(url, {
    credentials: "include",
    headers: {
      "Content-Type": "application/json",
      "X-CSRFToken": _getCookie("csrftoken") || "",
      "X-Requested-With": "XMLHttpRequest",
    },
    ...options,
  });
  const text = await res.text();
  let data = null;
  try {
    data = JSON.parse(text);
  } catch (e) {
    data = { _raw: text };
  }
  return { ok: res.ok, status: res.status, data };
}

function _safeText(v) {
  if (v === null || v === undefined) return "";
  if (typeof v === "string") return v;
  if (typeof v === "object") {
    if (typeof v.ProductDescription === "string") return v.ProductDescription;
    if (typeof v.DetailedDescription === "string") return v.DetailedDescription;
    if (typeof v.Value === "string") return v.Value;
    try { return JSON.stringify(v); } catch (e) { return String(v); }
  }
  return String(v);
}

function _uidFor(r, idx) {
  return `${r.supplier || ""}|${r.supplier_sku || ""}|${r.product_url || ""}|${r.mpn || ""}|${idx}`;
}

function _selectionFromAutoDecision(query, autoDecision, nextResults) {
  const list = nextResults[query] || [];
  const primaryIndex = autoDecision?.primary_index;
  if (primaryIndex === null || primaryIndex === undefined || !list[primaryIndex]) {
    return null;
  }

  const primaryUid = list[primaryIndex].uid;
  const perSupplier = {};

  list.forEach((it) => {
    const sup = it.r.supplier || "unknown";
    if (!(sup in perSupplier)) perSupplier[sup] = [];
  });

  (autoDecision?.supplier_indices || []).forEach((idx) => {
    const it = list[idx];
    if (!it) return;
    const sup = it.r.supplier || "unknown";
    if (!(sup in perSupplier)) perSupplier[sup] = [];
    perSupplier[sup] = [...perSupplier[sup], it.uid];
  });

  return {
    primaryUid,
    perSupplier,
    unresolvedSuppliers: Array.isArray(autoDecision?.unresolved_suppliers) ? autoDecision.unresolved_suppliers : [],
    primaryReady: !!autoDecision?.primary_ready,
  };
}

function _ZoomImg({ url }) {
  if (!url) return null;
  return _el(
    "div",
    { style: { width: "72px", height: "72px", position: "relative" } },
    _el("img", {
      src: url,
      alt: "preview",
      style: {
        width: "72px",
        height: "72px",
        objectFit: "contain",
        borderRadius: "8px",
        border: "1px solid rgba(0,0,0,0.08)",
        transition: "transform 120ms ease, box-shadow 120ms ease",
        background: "rgba(255,255,255,0.6)",
      },
      onMouseEnter: (e) => {
        try {
          e.currentTarget.style.transform = "scale(2.6)";
          e.currentTarget.style.transformOrigin = "top left";
          e.currentTarget.style.zIndex = "9999";
          e.currentTarget.style.position = "relative";
          e.currentTarget.style.boxShadow = "0 10px 30px rgba(0,0,0,0.25)";
        } catch (_) {}
      },
      onMouseLeave: (e) => {
        try {
          e.currentTarget.style.transform = "scale(1)";
          e.currentTarget.style.boxShadow = "none";
          e.currentTarget.style.zIndex = "auto";
        } catch (_) {}
      },
    })
  );
}

function _ResultRow({ q, sup, it, primaryUid, isOfferSelected, onSelectPrimary, onToggleOffer }) {
  const r = it.r;
  const uid = it.uid;
  const hasVariations = Array.isArray(r.variation_offers) && r.variation_offers.length > 0;
  const title = `${String(r.supplier || "").toUpperCase()} — ${_safeText(r.mpn)}${(!hasVariations && r.supplier_sku) ? " (" + _safeText(r.supplier_sku) + ")" : ""}`;
  const isPrimary = primaryUid === uid;

  return _el(
    "div",
    {
      style: {
        border: isPrimary ? "2px solid rgba(0,0,0,0.55)" : "1px solid rgba(0,0,0,0.12)",
        borderRadius: "10px",
        padding: "0.6rem",
        marginBottom: "0.5rem",
      },
    },
    _el(
      "div",
      { style: { display: "flex", gap: "0.75rem", alignItems: "flex-start" } },
      _el(_ZoomImg, { url: r.image_url }),
      _el(
        "div",
        { style: { flex: 1 } },
        _el(
          "div",
          { style: { display: "flex", gap: "1rem", alignItems: "center", flexWrap: "wrap" } },
          _el(
            "label",
            { style: { display: "flex", gap: "0.4rem", alignItems: "center", cursor: "pointer" } },
            _el("input", { type: "radio", name: `primary-${q}`, checked: !!isPrimary, onChange: onSelectPrimary }),
            _el("span", { style: { fontWeight: 650 } }, title),
            isPrimary ? _el("span", { style: { fontSize: "0.8rem", opacity: 0.8 } }, "(Primary)") : null
          ),
          _el(
            "label",
            { style: { display: "flex", gap: "0.4rem", alignItems: "center", cursor: "pointer" } },
            _el("input", { type: "checkbox", checked: !!isOfferSelected, onChange: onToggleOffer }),
            _el("span", { style: { fontSize: "0.9rem" } }, "Create supplier offer")
          )
        ),
        _el("div", { style: { opacity: 0.85, marginTop: "0.15rem" } }, _safeText(r.manufacturer)),
        _safeText(r.description) ? _el("div", { style: { marginTop: "0.25rem" } }, _safeText(r.description)) : null,
        _el(
          "div",
          { style: { marginTop: "0.25rem", fontSize: "0.85rem", opacity: 0.85 } },
          (() => {
            const bits = [];
            if (r.packaging) bits.push(`${hasVariations ? "Default" : "Pkg"}: ${r.packaging}`);
            if (r.min_order != null) bits.push(`MOQ: ${r.min_order}`);
            if (r.pack_quantity != null) bits.push(`Pack: ${r.pack_quantity}`);
            if (r.stock != null) bits.push(`Stock: ${r.stock}`);
            if (Array.isArray(r.price_breaks) && r.price_breaks.length) {
              const min = r.price_breaks.reduce((a, b) => (a.unit_price < b.unit_price ? a : b));
              bits.push(`From: ${min.unit_price} ${r.currency || ""} @${min.quantity}`);
            }
            if (r.digireel_fee != null) bits.push(`Fee: ${r.digireel_fee}`);
            if (hasVariations) bits.push(`${r.variation_offers.length} packaging options`);
            return bits.join(" | ");
          })()
        ),
        hasVariations
          ? _el(
              "div",
              { style: { marginTop: "0.35rem", fontSize: "0.85rem", opacity: 0.92, background: "rgba(0,0,0,0.03)", padding: "0.45rem 0.55rem", borderRadius: "8px" } },
              _el("div", { style: { fontWeight: 600, marginBottom: "0.2rem" } }, "Packaging variations"),
              (r.variation_offers || []).map((v, i) => {
                const bits = [];
                if (v.packaging) bits.push(v.packaging);
                if (v.supplier_sku) bits.push(v.supplier_sku);
                if (v.min_order != null) bits.push(`MOQ ${v.min_order}`);
                if (v.pack_quantity != null) bits.push(`Pack ${v.pack_quantity}`);
                if (v.stock != null) bits.push(`Stock ${v.stock}`);
                if (Array.isArray(v.price_breaks) && v.price_breaks.length) {
                  const min = v.price_breaks.reduce((a, b) => (a.unit_price < b.unit_price ? a : b));
                  bits.push(`From ${min.unit_price} ${v.currency || ""} @${min.quantity}`);
                }
                return _el("div", { key: `${uid}-var-${i}`, style: { marginTop: i ? "0.2rem" : 0 } }, `• ${bits.join(" | ")}`);
              })
            )
          : null,

        _el(
          "div",
          { style: { marginTop: "0.35rem", fontSize: "0.85rem", opacity: 0.9, display: "flex", gap: "0.75rem", flexWrap: "wrap" } },
          r.stock !== null && r.stock !== undefined ? _el("span", null, `Stock: ${r.stock}`) : null,
          r.currency ? _el("span", null, `Currency: ${_safeText(r.currency)}`) : null
        ),
        _el(
          "div",
          { style: { marginTop: "0.35rem", display: "flex", gap: "0.75rem", flexWrap: "wrap" } },
          r.product_url ? _el("a", { href: r.product_url, target: "_blank", rel: "noreferrer" }, "Product") : null,
          r.datasheet_url ? _el("a", { href: r.datasheet_url, target: "_blank", rel: "noreferrer" }, "Datasheet") : null
        )
      )
    )
  );
}

export function renderPanel(context) {
  const React = _getReact();
  if (!React || !React.useState) {
    return _el("div", { style: { padding: "0.75rem" } }, "React hooks not available - cannot render panel");
  }

  const { useEffect, useMemo, useState } = React;

  function Panel() {
    const [input, setInput] = useState("");
    const [suppliers] = useState(["digikey", "mouser"]);
    const [searchResp, setSearchResp] = useState(null);
    const [catResp, setCatResp] = useState(null);
    const [importResp, setImportResp] = useState(null);
    const [importWarnings, setImportWarnings] = useState([]);
    const [updateExisting, setUpdateExisting] = useState(false);
    const [busy, setBusy] = useState(false);

    const [primaryUidByQuery, setPrimaryUidByQuery] = useState({});
    // selectedOfferUidsByQuery[q][supplier] = uid (one per supplier) OR null
    const [selectedOfferUidsByQuery, setSelectedOfferUidByQuery] = useState({});
    const [resultsWithUidByQuery, setResultsWithUidByQuery] = useState({});
    const [queryOrder, setQueryOrder] = useState([]);
    const [completedQueries, setCompletedQueries] = useState({});
    const [categoryByQuery, setCategoryByQuery] = useState({});
    const [categoryMetaByQuery, setCategoryMetaByQuery] = useState({});
    const [categoryDraftByQuery, setCategoryDraftByQuery] = useState({});
    const [saveCategoryMappingByQuery, setSaveCategoryMappingByQuery] = useState({});
    const [searchSummary, setSearchSummary] = useState(null);
    const [autoCreateMissingCategories, setAutoCreateMissingCategories] = useState(false);
    const [searchProgress, setSearchProgress] = useState(null);
    const [showDebugOutput, setShowDebugOutput] = useState(false);

    const apiBase = useMemo(() => {
      const fromCtx = (context && (context.baseUrl || context.plugin_base_url || context.pluginBaseUrl || context.plugin_url || context.pluginUrl)) || "";
      if (fromCtx) return fromCtx.endsWith("/") ? fromCtx : (fromCtx + "/");
      return "/plugin/part-importer-ui/";
    }, []);

    async function loadUiConfig() {
      const resp = await _apiFetch(`${apiBase}api/ui-config/`, { method: "GET" });
      if (resp?.ok && resp?.data?.ok) {
        setShowDebugOutput(!!resp.data.show_debug_output);
      }
      return resp;
    }

    function effectiveCategoryIdForQuery(query) {
      return categoryByQuery[query] || null;
    }

    function categoryPathToParts(value) {
      if (!value) return [];
      if (Array.isArray(value)) return value.map((x) => String(x || "").trim()).filter((x) => !!x);
      return String(value)
        .replace(/>/g, "/")
        .replace(/\|/g, "/")
        .split("/")
        .map((x) => String(x || "").trim())
        .filter((x) => !!x);
    }


    function categoryMatchKey(meta) {
      if (!meta) return "";
      const supplier = String(meta.supplier || "").trim().toLowerCase();
      const sourceKey = String(meta.source_key || "").trim().toLowerCase();
      const display = String(meta.source_path_display || "").trim().toLowerCase();
      return `${supplier}|${sourceKey || display}`;
    }

    async function propagateResolvedCategory(query, category, matchType) {
      const meta = categoryMetaByQuery[query] || {};
      const matchKey = categoryMatchKey(meta);
      if (!matchKey || !category?.id) return [];

      const affectedQueries = Object.keys(resultsWithUidByQuery || {}).filter((otherQuery) => {
        if (completedQueries[otherQuery]) return false;
        const otherMeta = categoryMetaByQuery[otherQuery] || {};
        return categoryMatchKey(otherMeta) === matchKey;
      });

      if (!affectedQueries.length) return [];

      setCategoryByQuery((prev) => {
        const next = { ...prev };
        affectedQueries.forEach((otherQuery) => {
          next[otherQuery] = Number(category.id);
        });
        return next;
      });

      setCategoryMetaByQuery((prev) => {
        const next = { ...prev };
        affectedQueries.forEach((otherQuery) => {
          next[otherQuery] = {
            ...(next[otherQuery] || {}),
            matched: true,
            match_type: matchType || (next[otherQuery] || {}).match_type || 'manual_selection',
            category: { id: Number(category.id), name: category.name, path: category.path },
          };
        });
        return next;
      });

      return affectedQueries;
    }

    async function applySelectedCategory(query) {
      const selectedCategoryId = categoryByQuery[query];
      if (!selectedCategoryId) {
        setImportResp({ ok: false, status: 0, data: { message: "Please select a category first" } });
        return null;
      }

      const meta = categoryMetaByQuery[query] || {};
      if (saveCategoryMappingByQuery[query] && meta?.supplier && Array.isArray(meta?.source_path) && meta.source_path.length) {
        const resp = await _apiFetch(`${apiBase}api/category/map/`, {
          method: "POST",
          body: JSON.stringify({
            supplier: meta.supplier,
            source_path: meta.source_path,
            category_id: Number(selectedCategoryId),
          }),
        });
        if (!(resp?.ok && resp?.data?.ok)) {
          setImportResp(resp || { ok: false, data: { message: "Failed to save category mapping" } });
          return null;
        }
      }

      const selectedCat = categories.find((c) => Number(c.id) === Number(selectedCategoryId));
      const resolvedCategory = selectedCat ? { id: Number(selectedCat.id), name: selectedCat.name, path: selectedCat.path } : { id: Number(selectedCategoryId) };
      const affectedQueries = await propagateResolvedCategory(query, resolvedCategory, (categoryMetaByQuery[query] || {}).match_type || "manual_selection");

      const importTargets = affectedQueries.filter((otherQuery) => searchResp?.data?.meta?.auto_import?.[otherQuery]?.can_auto_import);
      for (const otherQuery of importTargets) {
        await doImportWithSelection(otherQuery, null, null, null, Number(selectedCategoryId));
      }

      const autoDecision = searchResp?.data?.meta?.auto_import?.[query];
      if (!importTargets.includes(query) && autoDecision?.can_auto_import) {
        return doImportWithSelection(query, null, null, null, Number(selectedCategoryId));
      }
      return true;
    }

    async function createCategoryPathForQuery(query) {
      const pathParts = categoryPathToParts(categoryDraftByQuery[query] || categoryMetaByQuery?.[query]?.source_path || []);
      if (!pathParts.length) {
        setImportResp({ ok: false, status: 0, data: { message: "Please enter a category path first" } });
        return null;
      }

      const meta = categoryMetaByQuery[query] || {};
      const resp = await _apiFetch(`${apiBase}api/category/create-path/`, {
        method: "POST",
        body: JSON.stringify({
          path: pathParts,
          supplier: meta.supplier,
          source_path: meta.source_path || [],
          save_mapping: !!saveCategoryMappingByQuery[query],
        }),
      });

      if (!(resp?.ok && resp?.data?.ok && resp?.data?.category?.id)) {
        setImportResp(resp || { ok: false, data: { message: "Failed to create category path" } });
        return null;
      }

      const created = resp.data.category;
      const affectedQueries = await propagateResolvedCategory(query, created, "created_path");

      const importTargets = affectedQueries.filter((otherQuery) => searchResp?.data?.meta?.auto_import?.[otherQuery]?.can_auto_import);
      for (const otherQuery of importTargets) {
        await doImportWithSelection(otherQuery, null, null, null, Number(created.id));
      }

      const autoDecision = searchResp?.data?.meta?.auto_import?.[query];
      if (!importTargets.includes(query) && autoDecision?.can_auto_import) {
        return doImportWithSelection(query, null, null, null, Number(created.id));
      }
      return resp;
    }

    async function doImportWithSelection(query, primaryUidOverride, selectedOffersOverride, resultsOverride, categoryIdOverride) {
      const resultMap = resultsOverride || resultsWithUidByQuery;
      const findResultByUid = (q, uid) => {
        if (!uid) return null;
        const list = resultMap[q] || [];
        const it = list.find((x) => x.uid === uid);
        return it ? it.r : null;
      };

      const effectiveCategoryId = categoryIdOverride || effectiveCategoryIdForQuery(query);
      const primaryUid = primaryUidOverride || primaryUidByQuery[query];
      if (!primaryUid) {
        setImportResp({ ok: false, status: 0, data: { message: "Please select a PRIMARY result first" } });
        return;
      }
      const primary = findResultByUid(query, primaryUid);
      if (!primary) return;

      if (!effectiveCategoryId) {
        setImportResp({ ok: false, status: 0, data: { message: "Please select a category first" } });
        return;
      }

      const perSupplier = selectedOffersOverride || selectedOfferUidsByQuery[query] || {};
      const suppliersChosen = Object.keys(perSupplier)
        .flatMap((s) => ((perSupplier[s] || [])).map((uid) => findResultByUid(query, uid)))
        .filter((x) => !!x);

      setBusy(true);
      setImportResp(null);
      try {
        const url = `${apiBase}api/import/`;
        const resp = await _apiFetch(url, {
          method: "POST",
          body: JSON.stringify({
            primary,
            suppliers: suppliersChosen,
            category_id: Number(effectiveCategoryId),
            options: { update_existing: !!updateExisting },
          }),
        });
        setImportResp(resp);
        if (Array.isArray(resp?.data?.warnings) && resp.data.warnings.length) {
          setImportWarnings((prev) => Array.from(new Set([...(prev || []), ...resp.data.warnings])));
        }
        if (resp?.ok && resp?.data?.ok) {
          setCompletedQueries((prev) => ({ ...prev, [query]: true }));
          setResultsWithUidByQuery((prev) => {
            const next = { ...prev };
            delete next[query];
            return next;
          });
          setPrimaryUidByQuery((prev) => {
            const next = { ...prev };
            delete next[query];
            return next;
          });
          setSelectedOfferUidByQuery((prev) => {
            const next = { ...prev };
            delete next[query];
            return next;
          });
          setQueryOrder((prev) => prev.filter((q) => q !== query));
          setCategoryByQuery((prev) => { const next = { ...prev }; delete next[query]; return next; });
          setCategoryMetaByQuery((prev) => { const next = { ...prev }; delete next[query]; return next; });
          setCategoryDraftByQuery((prev) => { const next = { ...prev }; delete next[query]; return next; });
          setSaveCategoryMappingByQuery((prev) => { const next = { ...prev }; delete next[query]; return next; });
          setSearchSummary((prev) => {
            if (!prev) return prev;
            const isAuto = !!prev.autoImportQueries[query];
            return {
              ...prev,
              completedQueries: { ...(prev.completedQueries || {}), [query]: true },
              autoImportedSuccess: prev.autoImportedSuccess + (isAuto ? 1 : 0),
              manualCompleted: prev.manualCompleted + (isAuto ? 0 : 1),
            };
          });
        } else {
          const message = resp?.data?.message || resp?.data?.detail || `Import failed with status ${resp?.status || "unknown"}`;
          setSearchSummary((prev) => {
            if (!prev || !prev.autoImportQueries[query]) return prev;
            const details = Array.isArray(prev.autoImportFailedDetails) ? prev.autoImportFailedDetails : [];
            return {
              ...prev,
              autoImportedFailed: prev.autoImportedFailed + 1,
              autoImportFailedDetails: [
                ...details,
                {
                  query,
                  message,
                  status: resp?.status || null,
                  primary_supplier: primary?.supplier || null,
                  primary_sku: primary?.supplier_sku || null,
                  primary_mpn: primary?.mpn || null,
                },
              ],
            };
          });
        }
        return resp;
      } catch (err) {
        const message = err?.message || "Import failed";
        const failedResp = { ok: false, status: 0, data: { ok: false, message } };
        setImportResp(failedResp);
        setSearchSummary((prev) => {
          if (!prev || !prev.autoImportQueries[query]) return prev;
          const details = Array.isArray(prev.autoImportFailedDetails) ? prev.autoImportFailedDetails : [];
          return {
            ...prev,
            autoImportedFailed: prev.autoImportedFailed + 1,
            autoImportFailedDetails: [
              ...details,
              {
                query,
                message,
                status: 0,
                primary_supplier: primary?.supplier || null,
                primary_sku: primary?.supplier_sku || null,
                primary_mpn: primary?.mpn || null,
              },
            ],
          };
        });
        return failedResp;
      } finally {
        setBusy(false);
      }
    }

    async function doSearch() {
      const queryList = input
        .split(/\r?\n/)
        .map((x) => String(x || "").trim())
        .filter((x) => !!x);

      const requestedQueries = queryList.length;

      setBusy(true);
      setSearchResp(null);
      setImportResp(null);
      setImportWarnings([]);
      setResultsWithUidByQuery({});
      setQueryOrder([]);
      setCompletedQueries({});
      setPrimaryUidByQuery({});
      setSelectedOfferUidByQuery({});
      setCategoryByQuery({});
      setCategoryMetaByQuery({});
      setCategoryDraftByQuery({});
      setSaveCategoryMappingByQuery({});
      setSearchSummary(null);

      if (!requestedQueries) {
        setSearchProgress(null);
        setBusy(false);
        return;
      }

      setSearchProgress({
        active: true,
        phase: "searching",
        requested: requestedQueries,
        found: 0,
        processed: 0,
        percent: 0,
        message: `Searching 0 of ${requestedQueries} item${requestedQueries === 1 ? "" : "s"}...`,
      });

      try {
        if (!categories.length) {
          await loadCategories();
        }

        const aggregatedResp = { ok: true, status: 200, data: { ok: true, results: {}, errors: {}, meta: { query_count: requestedQueries, suppliers, auto_import: {}, category_resolution: {}, preferred_primary_index: {}, preferred_primary_supplier: null } } };

        let searchedCount = 0;
        let foundQueries = 0;

        for (const q of queryList) {
          const resp = await _apiFetch(`${apiBase}api/search/`, {
            method: "POST",
            body: JSON.stringify({ partnumbers: q, suppliers }),
          });

          if (!resp?.ok || !resp?.data?.ok) {
            const detail = resp?.data?.message || resp?.data?.detail || resp?.data?.error || resp?.data?._raw || `HTTP ${resp?.status || "unknown"}`;
            throw new Error(`Search failed for ${q}: ${detail}`);
          }

          aggregatedResp.status = resp.status || aggregatedResp.status;
          aggregatedResp.data.currency = resp?.data?.meta?.currency || aggregatedResp.data.currency;
          aggregatedResp.data.language = resp?.data?.meta?.language || aggregatedResp.data.language;
          aggregatedResp.data.meta.currency = resp?.data?.meta?.currency || aggregatedResp.data.meta.currency;
          aggregatedResp.data.meta.language = resp?.data?.meta?.language || aggregatedResp.data.meta.language;
          aggregatedResp.data.meta.suppliers = resp?.data?.meta?.suppliers || suppliers;
          aggregatedResp.data.meta.preferred_primary_supplier = resp?.data?.meta?.preferred_primary_supplier || aggregatedResp.data.meta.preferred_primary_supplier;

          const oneResults = resp?.data?.results || {};
          const oneErrors = resp?.data?.errors || {};
          const oneMeta = resp?.data?.meta || {};

          Object.keys(oneResults).forEach((key) => { aggregatedResp.data.results[key] = oneResults[key]; });
          Object.keys(oneMeta.auto_import || {}).forEach((key) => { aggregatedResp.data.meta.auto_import[key] = oneMeta.auto_import[key]; });
          Object.keys(oneMeta.category_resolution || {}).forEach((key) => { aggregatedResp.data.meta.category_resolution[key] = oneMeta.category_resolution[key]; });
          Object.keys(oneMeta.preferred_primary_index || {}).forEach((key) => { aggregatedResp.data.meta.preferred_primary_index[key] = oneMeta.preferred_primary_index[key]; });
          Object.keys(oneErrors).forEach((supplierKey) => {
            aggregatedResp.data.errors[supplierKey] = [
              ...(aggregatedResp.data.errors[supplierKey] || []),
              ...((oneErrors[supplierKey] || []).map((msg) => String(msg))),
            ];
          });

          searchedCount += 1;
          if (Array.isArray(oneResults[q]) && oneResults[q].length > 0) {
            foundQueries += 1;
          }

          setSearchProgress({
            active: true,
            phase: "searching",
            requested: requestedQueries,
            found: foundQueries,
            processed: searchedCount,
            percent: Math.round((searchedCount / requestedQueries) * 100),
            message: `Searching ${searchedCount} of ${requestedQueries} item${requestedQueries === 1 ? "" : "s"}...`,
          });
        }

        const resp = aggregatedResp;
        setSearchResp(resp);

        const rawResults = resp?.data?.results || {};
        const autoImportMeta = resp?.data?.meta?.auto_import || {};
        const preferredPrimaryIndexMeta = resp?.data?.meta?.preferred_primary_index || {};
        const categoryResolutionMeta = resp?.data?.meta?.category_resolution || {};
        const nextResults = {};
        const nextPrimary = {};
        const nextOffers = {};
        const nextCategoryByQuery = {};
        const nextCategoryMeta = {};
        const nextCategoryDraft = {};
        const nextSaveCategoryMapping = {};
        const autoImportQueue = [];
        const allQueries = Object.keys(rawResults);
        const summary = {
          searched: allQueries.length,
          autoImportCandidates: 0,
          autoImportedSuccess: 0,
          autoImportedFailed: 0,
          manualRequired: 0,
          manualCompleted: 0,
          noResults: 0,
          noResultQueries: [],
          completedQueries: {},
          autoImportQueries: {},
          autoImportFailedDetails: [],
        };

        allQueries.forEach((q) => {
          const list = rawResults[q] || [];
          nextResults[q] = list.map((r, idx) => ({ uid: _uidFor(r, idx), r, idx }));

          nextPrimary[q] = null;

          const perSupplier = {};
          nextResults[q].forEach((it) => {
            const sup = it.r.supplier || "unknown";
            if (!(sup in perSupplier)) perSupplier[sup] = [];
          });
          nextOffers[q] = perSupplier;

          const preferredPrimaryIndex = preferredPrimaryIndexMeta[q];
          if (preferredPrimaryIndex !== null && preferredPrimaryIndex !== undefined && nextResults[q][preferredPrimaryIndex]) {
            nextPrimary[q] = nextResults[q][preferredPrimaryIndex].uid;
          }

          const categoryResolution = categoryResolutionMeta[q] || null;
          nextCategoryMeta[q] = categoryResolution;
          nextCategoryDraft[q] = categoryResolution?.source_path_display || "";
          nextSaveCategoryMapping[q] = true;
          if (categoryResolution?.matched && categoryResolution?.category?.id) {
            nextCategoryByQuery[q] = Number(categoryResolution.category.id);
          }

          const autoDecision = autoImportMeta[q];
          if (!list.length) {
            summary.noResults += 1;
            summary.noResultQueries.push(q);
            summary.completedQueries[q] = true;
            return;
          }

          if (autoDecision?.primary_ready) {
            const selection = _selectionFromAutoDecision(q, autoDecision, nextResults);
            if (selection) {
              nextPrimary[q] = selection.primaryUid;
              nextOffers[q] = selection.perSupplier;
              if (autoDecision?.can_auto_import) {
                summary.autoImportCandidates += 1;
                summary.autoImportQueries[q] = true;
                if (nextCategoryByQuery[q]) {
                  autoImportQueue.push({ query: q, primaryUid: selection.primaryUid, perSupplier: selection.perSupplier });
                } else {
                  summary.manualRequired += 1;
                }
              } else {
                summary.manualRequired += 1;
              }
            } else {
              summary.manualRequired += 1;
            }
          } else {
            summary.manualRequired += 1;
          }
        });

        if (autoCreateMissingCategories) {
          for (const q of allQueries) {
            const resolution = nextCategoryMeta[q] || {};
            if (nextCategoryByQuery[q] || !Array.isArray(resolution.source_path) || !resolution.source_path.length) continue;
            const createResp = await _apiFetch(`${apiBase}api/category/create-path/`, {
              method: "POST",
              body: JSON.stringify({
                path: resolution.source_path,
                supplier: resolution.supplier,
                source_path: resolution.source_path,
                save_mapping: true,
              }),
            });
            if (createResp?.ok && createResp?.data?.ok && createResp?.data?.category?.id) {
              const created = createResp.data.category;
              nextCategoryByQuery[q] = Number(created.id);
              nextCategoryMeta[q] = { ...resolution, matched: true, match_type: "created_path", category: created };
            }
          }
        }

        const initialVisibleQueries = allQueries.filter((q) => !summary.completedQueries[q]);
        setResultsWithUidByQuery(nextResults);
        setQueryOrder(initialVisibleQueries);
        setCompletedQueries(summary.completedQueries);
        setPrimaryUidByQuery(nextPrimary);
        setSelectedOfferUidByQuery(nextOffers);
        setCategoryByQuery(nextCategoryByQuery);
        setCategoryMetaByQuery(nextCategoryMeta);
        setCategoryDraftByQuery(nextCategoryDraft);
        setSaveCategoryMappingByQuery(nextSaveCategoryMapping);
        setSearchSummary(summary);

        if (autoImportQueue.length) {
          let done = 0;
          for (const item of autoImportQueue) {
            done += 1;
            setSearchProgress({
              active: true,
              phase: "auto-import",
              requested: requestedQueries,
              found: foundQueries,
              processed: requestedQueries,
              percent: Math.round((done / autoImportQueue.length) * 100),
              message: `Auto-importing ${done} of ${autoImportQueue.length} item${autoImportQueue.length === 1 ? "" : "s"}...`,
            });
            await doImportWithSelection(item.query, item.primaryUid, item.perSupplier, nextResults, nextCategoryByQuery[item.query]);
          }
        }

        setSearchProgress({
          active: false,
          phase: "done",
          requested: requestedQueries,
          found: foundQueries,
          processed: requestedQueries,
          percent: 100,
          message: `Search complete. ${foundQueries} of ${requestedQueries} item${requestedQueries === 1 ? "" : "s"} found.`,
        });
      } catch (err) {
        setImportResp({ ok: false, status: 0, data: { message: err?.message || "Search failed" } });
        setSearchProgress(null);
      } finally {
        setBusy(false);
      }
    }

    async function loadCategories() {
      const url = `${apiBase}api/categories/`;
      const resp = await _apiFetch(url, { method: "GET" });
      if (resp?.ok) setCatResp(resp);
      return resp;
    }

    useEffect(() => {
      if (!catResp) {
        loadCategories();
      }
      loadUiConfig();
    }, []);

    function _findResultByUid(query, uid) {
      if (!uid) return null;
      const list = resultsWithUidByQuery[query] || [];
      const it = list.find((x) => x.uid === uid);
      return it ? it.r : null;
    }

    async function doImport(query) {
      return doImportWithSelection(query);
    }

    const categories = (catResp && catResp.ok && Array.isArray(catResp.data)) ? catResp.data : [];

    let resultsUi = null;


    const unresolvedQueries = queryOrder.filter((q) => !!resultsWithUidByQuery[q] && !completedQueries[q]);
    const unresolvedActionQueries = unresolvedQueries.filter((q) => {
      const primaryReady = !!(searchResp?.data?.meta?.auto_import?.[q]?.primary_ready);
      const autoReady = !!(searchResp?.data?.meta?.auto_import?.[q]?.can_auto_import);
      const hasCategory = !!effectiveCategoryIdForQuery(q);
      return !primaryReady || !autoReady || !hasCategory;
    });
    const hasPendingSelections = unresolvedActionQueries.length > 0;
    const isAllDone = !!searchSummary && !hasPendingSelections;

    if (resultsWithUidByQuery && Object.keys(resultsWithUidByQuery).length) {
      const visibleQueries = unresolvedActionQueries.length ? [unresolvedActionQueries[0]] : [];

      const blocks = visibleQueries.map((q) => {
        const list = resultsWithUidByQuery[q] || [];
        const primaryUid = primaryUidByQuery[q] || null;
        const perSupplier = selectedOfferUidsByQuery[q] || {};
        const categoryMeta = categoryMetaByQuery[q] || {};
        const effectiveCategoryId = effectiveCategoryIdForQuery(q);
        const queryCategoryId = categoryByQuery[q] || null;
        const categoryDraft = categoryDraftByQuery[q] || categoryMeta?.source_path_display || "";
        const saveMapping = saveCategoryMappingByQuery[q] !== false;
        const autoDecision = searchResp?.data?.meta?.auto_import?.[q] || null;
        const unresolvedSuppliers = Array.isArray(autoDecision?.unresolved_suppliers) ? autoDecision.unresolved_suppliers : [];
        const primaryReady = !!autoDecision?.primary_ready;
        const needsManualResultSelection = !primaryReady || unresolvedSuppliers.length > 0;

        // group by supplier
        const groups = {};
        list.forEach((it) => {
          const sup = it.r.supplier || "unknown";
          if (!groups[sup]) groups[sup] = [];
          groups[sup].push(it);
        });

        const visibleSuppliers = needsManualResultSelection
          ? (() => {
              const all = Object.keys(groups);
              if (!primaryReady) return all;
              const primarySupplier = (autoDecision?.primary_supplier || "").toLowerCase();
              return all.filter((sup) => unresolvedSuppliers.includes(sup) && String(sup || "").toLowerCase() !== primarySupplier);
            })()
          : [];

        const groupUi = visibleSuppliers.map((sup) =>
          _el(
            "div",
            { key: sup, style: { marginTop: "0.5rem" } },
            _el("div", { style: { fontWeight: 650, opacity: 0.9, marginBottom: "0.25rem" } }, sup.toUpperCase()),
            (groups[sup] || []).filter((it, idx, arr) => {
              const sig = `${it?.r?.supplier || ""}|${it?.r?.supplier_sku || ""}|${it?.r?.product_url || ""}|${it?.r?.mpn || ""}`;
              return arr.findIndex((x) => `${x?.r?.supplier || ""}|${x?.r?.supplier_sku || ""}|${x?.r?.product_url || ""}|${x?.r?.mpn || ""}` === sig) === idx;
            }).map((it) =>
              _ResultRow({
                q,
                sup,
                it,
                primaryUid,
                isOfferSelected: ((perSupplier[sup] || [])).includes(it.uid),
                onSelectPrimary: () => setPrimaryUidByQuery((prev) => ({ ...prev, [q]: it.uid })),
                onToggleOffer: () =>
                  setSelectedOfferUidByQuery((prev) => ({
                    ...prev,
                    [q]: {
                      ...(prev[q] || {}),
                      // checkbox toggle: allow multiple selections per supplier (variations etc.)
                      [sup]: (() => { const cur = ((prev[q] || {})[sup] || []); return cur.includes(it.uid) ? cur.filter((u) => u !== it.uid) : [...cur, it.uid]; })(),
                    },
                  })),
              })
            )
          )
        );

        return _el(
          "div",
          { key: q, style: { marginTop: "0.75rem" } },
          _el("div", { style: { fontWeight: 700, marginBottom: "0.25rem" } }, q),
          _el("div", { style: { fontSize: "0.85rem", opacity: 0.8, marginBottom: "0.35rem" } },
            needsManualResultSelection
              ? (primaryReady
                  ? "Primary is fixed from the preferred supplier. Only unresolved supplier matches are shown below."
                  : (primaryUid ? "Primary selected." : "Select PRIMARY (radio). Supplier offers are optional (checkbox)."))
              : (effectiveCategoryId ? "Exact match ready for import." : "Exact match found. Resolve category to continue.")
          ),
          _el(
            "div",
            { style: { marginBottom: "0.6rem", padding: "0.55rem 0.65rem", borderRadius: "8px", background: "rgba(0,0,0,0.04)" } },
            _el("div", { style: { fontWeight: 650, marginBottom: "0.25rem" } }, "Category"),
            categoryMeta?.source_path_display
              ? _el("div", { style: { fontSize: "0.9rem", marginBottom: "0.25rem" } }, `Supplier: ${categoryMeta.source_path_display}`)
              : _el("div", { style: { fontSize: "0.9rem", marginBottom: "0.25rem", opacity: 0.8 } }, "No supplier category available"),
            categoryMeta?.matched && categoryMeta?.category
              ? _el("div", { style: { fontSize: "0.9rem", marginBottom: "0.3rem" } }, `Mapped: ${categoryMeta.category.path || categoryMeta.category.name} (${categoryMeta.match_type || "match"})`)
              : _el("div", { style: { fontSize: "0.9rem", marginBottom: "0.3rem", opacity: 0.85 } }, "No saved/automatic category mapping found."),
            _el(
              "div",
              { style: { display: "flex", gap: "0.5rem", flexWrap: "wrap", alignItems: "center" } },
              _el("select", {
                value: queryCategoryId ?? "",
                onChange: (e) => setCategoryByQuery((prev) => ({ ...prev, [q]: e.target.value ? Number(e.target.value) : null })),
                style: { minWidth: "320px", padding: "0.4rem", borderRadius: "8px" },
              },
                _el("option", { value: "" }, "— Select query category —"),
                categories.map((c) => _el("option", { key: c.id, value: c.id }, c.path ? `${c.path}` : c.name))
              ),
              _el("button", { disabled: busy || !queryCategoryId, onClick: () => applySelectedCategory(q) }, busy ? "Working..." : "Use selected category")
            ),
            _el(
              "div",
              { style: { display: "flex", gap: "0.5rem", flexWrap: "wrap", alignItems: "center", marginTop: "0.4rem" } },
              _el("input", {
                type: "text",
                value: categoryDraft,
                placeholder: "New category path, e.g. Electronics / Resistors / Chip Resistors",
                onChange: (e) => setCategoryDraftByQuery((prev) => ({ ...prev, [q]: e.target.value })),
                style: { minWidth: "420px", padding: "0.4rem", borderRadius: "8px", flex: 1 },
              }),
              _el("button", { disabled: busy || !categoryDraft.trim(), onClick: () => createCategoryPathForQuery(q) }, busy ? "Working..." : "Create path")
            ),
            _el(
              "label",
              { style: { display: "flex", gap: "0.4rem", alignItems: "center", cursor: "pointer", marginTop: "0.4rem" } },
              _el("input", { type: "checkbox", checked: !!saveMapping, onChange: (e) => setSaveCategoryMappingByQuery((prev) => ({ ...prev, [q]: e.target.checked })) }),
              _el("span", null, "Save mapping for future imports")
            )
          ),
          needsManualResultSelection ? (list.length ? _el("div", null, groupUi) : _el("div", { style: { opacity: 0.75 } }, "No results")) : null,
          _el(
            "button",
            { disabled: busy || !effectiveCategoryId || !primaryUid, onClick: () => doImport(q) },
            busy ? "Working..." : (needsManualResultSelection ? "Import" : "Import exact match")
          )
        );
      });

      const errs = searchResp?.data?.errors;
      resultsUi = _el(
        "div",
        { style: { marginTop: "0.75rem" } },
        errs && Object.keys(errs).length
          ? _el("details", { open: false, style: { marginBottom: "0.75rem" } },
              _el("summary", null, "Errors / warnings"),
              _jsonBox(errs)
            )
          : null,
        searchSummary
          ? _el("div", { style: { fontSize: "0.9rem", marginBottom: "0.6rem", padding: "0.55rem 0.7rem", borderRadius: "8px", background: "rgba(0, 128, 0, 0.06)" } },
              `${searchSummary.searched} Part gesucht | ${searchSummary.autoImportedSuccess} Auto-Import erfolgreich${searchSummary.autoImportedFailed ? ` | ${searchSummary.autoImportedFailed} Auto-Import fehlgeschlagen` : ""} | ${Math.max(searchSummary.manualRequired - searchSummary.manualCompleted, 0)} Auswahl offen | ${searchSummary.noResults} kein Treffer`
            )
          : null,
        unresolvedActionQueries.length > 1
          ? _el("div", { style: { fontSize: "0.85rem", marginBottom: "0.6rem", padding: "0.45rem 0.6rem", borderRadius: "8px", background: "rgba(0, 0, 0, 0.04)" } },
              `Open items: ${unresolvedActionQueries.length}. Showing them one after another.`
            )
          : null,
        blocks
      );
    }

    return _el(
      "div",
      { style: { padding: "0.75rem" } },
      _el(
        "div",
        { style: { marginBottom: "0.75rem" } },
        _el("div", { style: { fontWeight: 650, marginBottom: "0.25rem" } }, "Supplier Import"),
        _el("div", { style: { marginTop: "0.75rem", display: "flex", gap: "0.6rem", alignItems: "center", flexWrap: "wrap" } },
  _el("label", { style: { display: "flex", gap: "0.4rem", alignItems: "center", cursor: "pointer" } },
    _el("input", { type: "checkbox", checked: !!updateExisting, onChange: (e) => setUpdateExisting(e.target.checked) }),
    _el("span", null, "Update existing part if found (MPN match)")
  ),
  _el("label", { style: { display: "flex", gap: "0.4rem", alignItems: "center", cursor: "pointer" } },
    _el("input", { type: "checkbox", checked: !!autoCreateMissingCategories, onChange: (e) => setAutoCreateMissingCategories(e.target.checked) }),
    _el("span", null, "Create missing categories")
  )
),
_el("div", { style: { marginTop: "0.75rem", fontWeight: 600, marginBottom: "0.25rem" } }, "Part numbers"),
        searchProgress && (searchProgress.active || searchProgress.phase === "done")
          ? _el("div", { style: { marginTop: "0.35rem", marginBottom: "0.5rem", padding: "0.55rem 0.7rem", borderRadius: "8px", background: "rgba(0, 0, 0, 0.04)" } },
              _el("div", { style: { display: "flex", justifyContent: "space-between", gap: "0.75rem", alignItems: "center", marginBottom: "0.35rem", fontSize: "0.9rem" } },
                _el("span", null, searchProgress.message || ""),
                searchProgress.requested
                  ? _el("span", { style: { opacity: 0.8 } }, `${Math.round(searchProgress.percent || 0)}%`)
                  : null
              ),
              _el("div", { style: { width: "100%", height: "10px", borderRadius: "999px", overflow: "hidden", background: "rgba(0, 0, 0, 0.08)" } },
                _el("div", {
                  style: {
                    width: `${Math.max(0, Math.min(100, searchProgress.percent || 0))}%`,
                    height: "100%",
                    borderRadius: "999px",
                    background: "var(--mantine-primary-color-filled, #228be6)",
                    transition: searchProgress.active ? "width 160ms ease" : "width 220ms ease",
                  }
                })
              ),
              searchProgress.requested
                ? _el("div", { style: { marginTop: "0.35rem", fontSize: "0.85rem", opacity: 0.8 } },
                    `${searchProgress.found} found / ${searchProgress.requested} searched${searchProgress.processed ? ` | ${searchProgress.processed} prepared` : ""}`
                  )
                : null
            )
          : null,
        _el("textarea", {
          value: input,
          placeholder: "Enter one MPN per line\nExample:\nTXU0104PWR\nMP26124GR-Z",
          onChange: (e) => setInput(e.target.value),
          rows: 4,
          style: { width: "100%", padding: "0.5rem", borderRadius: "8px" },
        }),
        _el("div", { style: { marginTop: "0.5rem", display: "flex", gap: "0.5rem", flexWrap: "wrap" } },
          _el("button", { disabled: busy || !input.trim(), onClick: doSearch }, busy ? "Searching..." : "Search")
        )
      ),
      isAllDone
        ? _el("div", { style: { marginTop: "0.75rem", padding: "0.6rem 0.75rem", borderRadius: "8px", background: "rgba(0, 128, 0, 0.08)" } },
            _el("div", { style: { fontWeight: 650, marginBottom: "0.2rem" } }, "Import success"),
            _el("div", null, `${searchSummary.searched} Part gesucht`),
            _el("div", null, `${searchSummary.autoImportedSuccess} Auto-Import erfolgreich`),
            _el("div", null, `${searchSummary.manualCompleted} Auswahl importiert`),
            _el("div", null, `${searchSummary.noResults} kein Treffer`),
            searchSummary.noResultQueries && searchSummary.noResultQueries.length
              ? _el("div", { style: { marginTop: "0.35rem", fontSize: "0.9rem" } }, `Kein Treffer für: ${searchSummary.noResultQueries.join(", ")}`)
              : null,
            searchSummary.autoImportedFailed ? _el("div", null, `${searchSummary.autoImportedFailed} Auto-Import fehlgeschlagen`) : null,
            searchSummary.autoImportFailedDetails && searchSummary.autoImportFailedDetails.length
              ? _el("div", { style: { marginTop: "0.5rem", padding: "0.45rem 0.6rem", borderRadius: "6px", background: "rgba(220, 53, 69, 0.10)" } },
                  _el("div", { style: { fontWeight: 650, marginBottom: "0.2rem" } }, "Failed auto-imports"),
                  _el("ul", { style: { margin: "0.25rem 0 0 1rem", padding: 0 } }, searchSummary.autoImportFailedDetails.map((f, i) =>
                    _el("li", { key: i },
                      _el("strong", null, f.query || f.primary_mpn || "Unknown part"),
                      _el("span", null, `: ${f.message || "Import failed"}`),
                      f.primary_supplier || f.primary_sku
                        ? _el("span", { style: { opacity: 0.75 } }, ` (${[f.primary_supplier, f.primary_sku].filter(Boolean).join(" / ")})`)
                        : null
                    )
                  ))
                )
              : null,
            importWarnings && importWarnings.length
              ? _el("div", { style: { marginTop: "0.5rem", padding: "0.45rem 0.6rem", borderRadius: "6px", background: "rgba(255, 193, 7, 0.16)" } },
                  _el("div", { style: { fontWeight: 650, marginBottom: "0.2rem" } }, "Warnings"),
                  _el("ul", { style: { margin: "0.25rem 0 0 1rem", padding: 0 } }, importWarnings.map((w, i) => _el("li", { key: i }, w)))
                )
              : null
          )
        : importResp
          ? _el("div", { style: { marginTop: "0.75rem", padding: "0.6rem 0.75rem", borderRadius: "8px", background: importResp?.ok ? "rgba(0, 128, 0, 0.08)" : "rgba(255, 0, 0, 0.06)" } },
              _el("div", { style: { fontWeight: 650, marginBottom: "0.25rem" } }, importResp?.ok ? "Import result" : "Import failed"),
              showDebugOutput
                ? _jsonBox(importResp)
                : _el("div", null, importResp?.data?.message || "Import failed"),
              importResp?.data?.warnings && importResp.data.warnings.length
                ? _el("div", { style: { marginTop: "0.5rem", padding: "0.45rem 0.6rem", borderRadius: "6px", background: "rgba(255, 193, 7, 0.16)" } },
                    _el("div", { style: { fontWeight: 650, marginBottom: "0.2rem" } }, "Warnings"),
                    _el("ul", { style: { margin: "0.25rem 0 0 1rem", padding: 0 } }, importResp.data.warnings.map((w, i) => _el("li", { key: i }, w)))
                  )
                : null
            )
          : null,
      resultsUi,
      showDebugOutput
        ? _el("details", { style: { marginTop: "0.75rem" }, open: false },
            _el("summary", null, "Debug: raw responses"),
            _el("div", null,
              searchResp ? _el("div", null, _el("div", { style: { fontWeight: 600 } }, "Search response"), _jsonBox(searchResp)) : null,
              catResp ? _el("div", { style: { marginTop: "0.75rem" } }, _el("div", { style: { fontWeight: 600 } }, "Categories response"), _jsonBox(catResp)) : null
            )
          )
        : null
    );
  }

  return _el(Panel, null);
}
