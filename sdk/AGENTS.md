# sdk: Solumia plugin SDK

Everything a person or an LLM needs to write a plugin (ARCHITECTURE §9). Find a feature in
`llms.txt` / `CATALOG.md` before reading code.

## Map

- `contracts/contracts.json`: single source of the types (manifest, declarative UI, Platform API,
  events, index entry). `contracts/generate.py` writes `python/solumia_sdk/contracts.py`,
  `dart/lib/src/contracts.g.dart` and `kotlin/.../Contracts.kt`; `--check` fails on drift (a backend
  test runs it).
- `python/solumia_sdk/`: Platform API client (`client.py`) and plugin HTTP server (`server.py`),
  standard library only. The host puts this folder on the plugin's PYTHONPATH.
- `dart/`: contract types for Dart (`solumia_ui`). The declarative UI renderer is
  `plataforma/app_core/lib/src/ui_declarativa.dart`.
- `kotlin/`: contract types for Android/Wear helpers.
- `templates/community-python/`: working community plugin (route + llm.chat + storage + screen).
- `templates/official-module/`: skeleton of an official module (backend plugin, worker plugin, app
  plugin).
- `index/`: format of a plugin index (catalogue) and an example.
- `catalog/*.toml` → `catalog/build.py` → `CATALOG.md`, `llms.txt`.

## Rules

- Community plugins use only `sdk/` and the Platform API (`/plugin-api/v1`); they never import the
  platform. Official ones use `shared.plugins` (in-process) and never import other modules: they
  share data through hooks (`provide`/`collect`) and app services (`ContextoPlugin.oferecer`).
- New type or field: edit `contracts/contracts.json`, run `contracts/generate.py`.
- New feature for others: add `catalog/<slug>.toml`, run `catalog/build.py`.
- Permissions (manifest `permissions`): `llm.chat`, `storage`, `notes.read[:Folder/]`,
  `notes.write[:Folder/]`, `events.publish[:glob]`, `events.subscribe[:glob]`, `worker:<task>`,
  `net:<host>`. Ask for the narrowest scope.
- Publish: `infra/scripts/solumia plugin pack <folder> <base-url>` prints the archive, its SHA-256 and
  the index entry.
