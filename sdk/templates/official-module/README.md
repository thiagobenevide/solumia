# Official module template

Copy to `modulos/<m>/`, rename `example` and `solumia.example`, then:

1. `backend/pyproject.toml`: add the package to the root `pyproject.toml` workspace members, run
   `uv sync` (registers the `solumia.plugins` and `solumia.worker_plugins` entry points).
2. `app/`: add the package to the root `pubspec.yaml` workspace and to `plataforma/app/pubspec.yaml`,
   then `infra/scripts/plugins_app` (regenerates `plugins.g.dart`).
3. Settings the module needs (e.g. `example_dir`) go to `plataforma/backend/src/backend/core/config.py`.

Nothing in `main.py`, `main.dart` or `ws_client.py` changes.
