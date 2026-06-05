# Settings

Configure the plugin in the InvenTree plugin settings page.

## Supplier credentials

| Setting | Description |
| --- | --- |
| `DIGIKEY_CLIENT_ID` | DigiKey API client ID. |
| `DIGIKEY_CLIENT_SECRET` | DigiKey API client secret. |
| `DIGIKEY_API_KEY` | Optional DigiKey API key if required by your auth flow. |
| `MOUSER_API_KEY` | Mouser Search API key. |

## Search defaults

| Setting | Description |
| --- | --- |
| `DEFAULT_CURRENCY` | Default currency for supplier requests, for example `EUR` or `USD`. |
| `DEFAULT_LANGUAGE` | Preferred language code for supplier requests, for example `en` or `de`. |

## Import behavior

| Setting | Description |
| --- | --- |
| `PRIMARY_SUPPLIER` | Preferred supplier for main part data. Supported values: `digikey`, `mouser`. |
| `DOWNLOAD_IMAGES` | Download product images and store them as Part images. If disabled, the image URL is stored as an attachment link. |
| `DATASHEET_AS_FILE` | Download datasheets as files. If disabled, only the datasheet URL is stored. If enabled and the download fails, the URL is stored as fallback and a warning is shown. |
| `CATEGORY_MAPPINGS` | JSON object used to store supplier-category to InvenTree-category mappings. Usually managed by the UI. |
| `SHOW_DEBUG_OUTPUT` | Show raw search/import responses in the UI for troubleshooting. |

## Legacy / reserved settings

| Setting | Description |
| --- | --- |
| `DEFAULT_LOCATION` | Reserved for future stock-location handling. |
| `DEFAULT_CATEGORY` | Reserved fallback category setting. |
| `PREFER_CATEGORY_CONTEXT` | Reserved setting for category-page context handling. |
