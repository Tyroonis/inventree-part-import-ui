# Installation

## Install from PyPI

```bash
pip install inventree-part-import-ui
```

Restart InvenTree after installation.

## Upgrade

```bash
pip install --upgrade inventree-part-import-ui
```

Restart InvenTree after upgrading.

## Enable the Plugin

1. Open the InvenTree admin interface.
2. Navigate to **Settings → Plugins**.
3. Enable **PartImporterUI**.
4. Configure supplier credentials.
5. Save the settings.

## Required Plugin Integrations

PartImporterUI requires the following InvenTree plugin integrations to be enabled:

### Enable Event Integration

Required for plugin event handling.

```text
Enable plugins to respond to internal events
```

### Enable Interface Integration

Required to integrate the importer into the InvenTree user interface.

```text
Enable plugins to integrate into the user interface
```

### Enable URL Integration

Required for the plugin API endpoints.

```text
Enable plugins to add URL routes
```

### Enable Navigation Integration

Required to add the Supplier Import entry to the navigation menu.

```text
Enable plugins to integrate into the navigation menu
```

After changing any of these settings, restart InvenTree.

## Static Files

Most InvenTree installations automatically handle plugin static files.

If your deployment requires manual static collection, run the normal InvenTree static collection step after installing or updating the plugin.
