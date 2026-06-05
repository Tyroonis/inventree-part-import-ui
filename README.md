# PartImporterUI

PartImporterUI is an InvenTree plugin for importing electronic components from DigiKey and Mouser directly from the InvenTree user interface.

The plugin is designed for fast BOM imports: search multiple MPNs, auto-import exact matches, map supplier categories to InvenTree categories and keep pricing, stock, datasheets, images and parameters together.

## Features

- DigiKey and Mouser search from the InvenTree UI
- Bulk MPN search with real progress display
- Smart auto-import for exact or unambiguous matches
- Primary supplier for main part data
- Secondary suppliers for additional SupplierParts, pricing and stock
- ManufacturerPart and SupplierPart creation
- Price break and availability import
- Datasheet and image handling with safe fallbacks
- Parameter import from the primary supplier
- Category mapping with optional recursive category creation
- Packaging / variation grouping for supplier offers
- Optional debug output for troubleshooting

## Documentation

- [Installation](docs/installation.md)
- [Settings](docs/settings.md)
- [Usage](docs/usage.md)
- [Development](docs/development.md)

## Requirements

- InvenTree 1.3.x
- Python 3.9+
- DigiKey API credentials for DigiKey search
- Mouser API key for Mouser search

## Status

Current development version: `0.3.3`

This plugin is under active development. Test imports on a staging InvenTree instance before using it with production data.

## License

This project is licensed under the GNU GPL v3.

You may use, modify and redistribute this software,
including commercial use, provided that derivative
works remain open source under the GPL v3.
