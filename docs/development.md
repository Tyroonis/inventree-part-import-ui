# Development

## Clone Repository

```bash
git clone https://github.com/<your-account>/inventree-part-import-ui.git
cd inventree-part-import-ui
```

## Editable Installation

```bash
pip install -e .
```

Restart InvenTree after installation.

## Verify Active Source Path

```bash
python -c "import part_importer_ui, inspect; print(part_importer_ui.PLUGIN_VERSION); print(inspect.getfile(part_importer_ui))"
```

The reported path should point to your local source checkout.

## Running in Docker

After updating the source code:

```bash
docker compose restart inventree-server
```

or restart the container running InvenTree.

## Code Style

* Keep changes minimal and focused.
* Preserve existing functionality.
* Avoid unnecessary refactoring.
* Keep supplier integrations independent.
