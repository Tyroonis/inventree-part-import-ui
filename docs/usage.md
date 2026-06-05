# Usage

## Basic import

1. Open an InvenTree part category page.
2. Use the `Supplier Import` panel.
3. Enter one or more MPNs, one per line.
4. Start the search.
5. Exact matches are imported automatically when possible.
6. Ambiguous matches are shown one after another for manual selection.

## Primary supplier

The primary supplier provides the main part data:

- description
- parameters
- datasheet
- image
- category

Other matching suppliers are still imported as SupplierParts with their own pricing and stock.

## Category mapping

Supplier categories are mapped to InvenTree categories. If no mapping is found, the UI can ask for a target category or create the missing category path.

When a category mapping is selected or created, matching open items in the same import run can reuse that mapping.

## Datasheets and images

Datasheet behavior depends on `DATASHEET_AS_FILE`:

- enabled: try to download the datasheet as a file
- disabled: store only the datasheet URL

If a datasheet download fails while enabled, the URL is stored as fallback and a warning is shown.

Image downloads are validated before being stored. HTML error pages or invalid files are rejected.

## Debug output

Enable `SHOW_DEBUG_OUTPUT` only when troubleshooting. It shows raw supplier and import responses in the UI.
