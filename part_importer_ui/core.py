from plugin import InvenTreePlugin
from plugin.mixins import SettingsMixin, UrlsMixin, UserInterfaceMixin

from . import PLUGIN_VERSION


class PartImporterUI(SettingsMixin, UrlsMixin, UserInterfaceMixin, InvenTreePlugin):
    """PartImporterUI - custom InvenTree plugin."""

    # Plugin metadata
    TITLE = "Part Importer UI"
    NAME = "PartImporterUI"
    SLUG = "part-importer-ui"
    DESCRIPTION = "Search and import parts from suppliers (DigiKey / Mouser) into InvenTree"
    VERSION = PLUGIN_VERSION

    # Additional project information
    AUTHOR = "Tyroonis"
    WEBSITE = "https://tyroonis.de"
    LICENSE = "MIT"

    # Optionally specify supported InvenTree versions
    # MIN_VERSION = "1.2.0"
    # MAX_VERSION = "2.0.0"

    # Plugin settings (from SettingsMixin)
    # Ref: https://docs.inventree.org/en/stable/plugins/mixins/settings/
    SETTINGS = {
    # DigiKey
    "DIGIKEY_CLIENT_ID": {
        "name": "DigiKey Client ID",
        "description": "DigiKey API Client ID",
        "default": "",
    },
    "DIGIKEY_CLIENT_SECRET": {
        "name": "DigiKey Client Secret",
        "description": "DigiKey API Client Secret",
        "default": "",
    },
    "DIGIKEY_API_KEY": {
        "name": "DigiKey API Key",
        "description": "Optional DigiKey API key (if required by your auth flow)",
        "default": "",
    },

    # Mouser
    "MOUSER_API_KEY": {
        "name": "Mouser API Key",
        "description": "Mouser Search API key",
        "default": "",
    },

    # Search defaults
    "DEFAULT_CURRENCY": {
        "name": "Default Currency",
        "description": "Fallback currency code (e.g. EUR, USD)",
        "default": "EUR",
    },
    "DEFAULT_LANGUAGE": {
        "name": "Default Language",
        "description": "Preferred language code (e.g. en, de)",
        "default": "en",
    },

    # Import behavior
    "DOWNLOAD_IMAGES": {
        "name": "Download product images",
        "description": "If enabled, download the primary offer image and set it as the Part image (stored in media volume). If disabled, store image link as an Attachment.",
        "default": True,
    },
    "DATASHEET_AS_FILE": {
        "name": "Download datasheets as files",
        "description": "Datasheets are downloaded as Attachment files. If a download fails, the URL is stored as fallback and a warning is shown.",
        "default": True,
    },
    "PRIMARY_SUPPLIER": {
        "name": "Primary Supplier",
        "description": "Preferred primary supplier for auto-selection and auto-import (digikey or mouser)",
        "default": "digikey",
    },
    "CATEGORY_MAPPINGS": {
        "name": "Category Mappings (JSON)",
        "description": "Saved supplier-category to InvenTree-category mappings as JSON",
        "default": "{}",
    },
    "SHOW_DEBUG_OUTPUT": {
        "name": "Show Debug Output",
        "description": "Show raw search, import, and debug responses in the UI",
        "default": False,
        "validator": bool,
    },

    # Future defaults
    "DEFAULT_LOCATION": {
        "name": "Default Stock Location",
        "description": "Optional default stock location name/path to use during import (MVP: stored for later use)",
        "default": "",
    },
    "DEFAULT_CATEGORY": {
        "name": "Default Part Category",
        "description": "Fallback category name/path if mapping fails (MVP: stored for later use)",
        "default": "",
    },
    "PREFER_CATEGORY_CONTEXT": {
        "name": "Prefer Category Context",
        "description": "If the panel is opened from a category page, preselect that category for import",
        "validator": bool,
        "default": True,
    },
}

    # Custom URL endpoints (from UrlsMixin)
    # We only expose JSON API endpoints used by the embedded UI panel.
    # No standalone UI pages are registered here.
    def setup_urls(self):
        """Configure custom URL endpoints for this plugin."""
        from django.urls import path

        from .views import CategoryCreatePathView, CategoryListView, CategoryMapView, ImportView, SearchView, UiConfigView

        return [
            path("api/search/", SearchView.as_view(), name="part-importer-ui-search"),
            path("api/import/", ImportView.as_view(), name="part-importer-ui-import"),
            path("api/categories/", CategoryListView.as_view(), name="part-importer-ui-categories"),
            path("api/category/map/", CategoryMapView.as_view(), name="part-importer-ui-category-map"),
            path("api/category/create-path/", CategoryCreatePathView.as_view(), name="part-importer-ui-category-create-path"),
            path("api/ui-config/", UiConfigView.as_view(), name="part-importer-ui-ui-config"),
        ]

    def get_ui_panels(self, request, context: dict, **kwargs):
        """Inject a custom panel into the InvenTree UI.

        We target the Part Category detail page (Parts -> Categories -> <Category>).

        The frontend expects a function named `renderPanel` in the referenced JS file.
        Ref: https://docs.inventree.org/en/stable/plugins/mixins/ui/
        """
        panels = []

        # Only show in "Parts" area - category detail view is the primary MVP target
        if context.get("target_model") in ["partcategory"]:
            panels.append(
                {
                    "key": "part-importer-ui-panel",
                    "title": "Supplier Import",
                    "description": "Search suppliers and import parts into this category",
                    "feature_type": "panel",
                    "source": self.plugin_static_file("part_importer_ui/part_importer_panel.js:renderPanel"),
                    "options": {
                        # Icon is optional; omit if you are unsure about identifiers
                        # "icon": "mdi-database-import",
                    },
                }
            )

        return panels
