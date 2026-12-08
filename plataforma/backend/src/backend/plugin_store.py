"""Plugins module (the store, ARCHITECTURE §9.5): lists, installs, updates, enables/disables and
removes the official plugins (in-process, compiled into the app) and the community ones
(out-of-process, declarative UI).

- Official: "install" = enable. Disabling hides the module and answers 404 on its routes; its data
  stays where it is.
- Community: installed from an index entry (Ed25519-signed when the index has a key), a URL
  (zip/tar.gz with SHA-256) or a local folder into
  `<plugins_dir>/installed/<id>/`; enabled only after its permissions are accepted (again on an
  update that asks for new ones). Removing keeps `<plugins_dir>/data/<id>/` unless asked.
- First run: without `official.json` all official plugins are on (installs from before the store);
  a clean install writes `[]` there and starts with only this module.
"""

import asyncio
import hashlib
import io
import json
import logging
import shutil
import tarfile
import tempfile
import zipfile
from pathlib import Path
from typing import Annotated, Any

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from backend.api.deps import require_client_api_key
from backend.plugin_runtime import ID, Manifest, ManifestInvalid, Runtime, read_manifest
from backend.plugin_signing import SignatureError, public_key, verify

logger = logging.getLogger("plugins.store")

MAX_ARCHIVE = 100 * 1024 * 1024


class InstallError(ValueError):
    pass


class Store:
    def __init__(self, settings: Any, runtime: Runtime, official: list[Any]) -> None:
        self.settings = settings
        self.runtime = runtime
        self.official = official
        self.root = runtime.root
        self._on = self._first_run()

    # official plugins

    def _first_run(self) -> set[str]:
        """Without `official.json` every official plugin is on (installs from before the store);
        a clean install starts with `[]` (`solumia plugin init-clean`)."""
        file = self.root / "official.json"
        if file.is_file():
            return set(json.loads(file.read_text()))
        ids: set[str] = set()
        for plugin in self.official:
            ids.add(plugin.id)
        return ids

    def _save_official(self, ids: set[str]) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        (self.root / "official.json").write_text(json.dumps(sorted(ids)))

    def official_on(self, plugin_id: str) -> bool:
        return plugin_id in self._on

    def set_official(self, plugin_id: str, on: bool) -> None:
        if on:
            self._on.add(plugin_id)
        else:
            self._on.discard(plugin_id)
        self._save_official(self._on)

    def is_official(self, plugin_id: str) -> bool:
        return any(plugin.id == plugin_id for plugin in self.official)

    # listing

    def describe(self) -> dict[str, Any]:
        official: list[dict[str, Any]] = []
        for plugin in self.official:
            official.append(
                {
                    "id": plugin.id,
                    "nome": plugin.name,
                    "ligado": self.official_on(plugin.id),
                    "verificado": True,
                }
            )
        community: list[dict[str, Any]] = []
        enabled = self.runtime.enabled()
        lock = self.lock()
        for manifest in self.runtime.scan():
            running = self.runtime.plugins.get(manifest.id)
            entry = lock.get(manifest.id, {})
            community.append(
                {
                    "id": manifest.id,
                    "nome": manifest.name,
                    "versao": manifest.version,
                    "descricao": manifest.description,
                    "permissoes": list(manifest.permissions),
                    "permissoes_aceitas": entry.get("permissoes_aceitas", []),
                    "ligado": manifest.id in enabled,
                    "rodando": running is not None and running.process is not None,
                    "ui": manifest.ui_kind,
                    "origem": entry.get("origem", ""),
                }
            )
        return {"oficiais": official, "comunidade": community, "indices": self.indices()}

    # lock file: installed versions, checksums, origin and accepted permissions

    def lock(self) -> dict[str, Any]:
        file = self.root / "plugins.lock"
        if not file.is_file():
            return {}
        data: dict[str, Any] = json.loads(file.read_text())
        return data

    def _save_lock(self, data: dict[str, Any]) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        (self.root / "plugins.lock").write_text(json.dumps(data, indent=2, sort_keys=True))

    # indices (catalogue)

    def indices(self) -> list[dict[str, str]]:
        """Indices with their Ed25519 public key (`chave`, empty = entries are not signed)."""
        settings = self.settings
        found: list[dict[str, str]] = []
        if settings.plugins_indice_oficial:
            found.append(
                {
                    "nome": "oficial",
                    "url": settings.plugins_indice_oficial,
                    "chave": settings.plugins_chave_oficial,
                }
            )
        if settings.plugins_indice_comunidade:
            found.append(
                {
                    "nome": "comunidade",
                    "url": settings.plugins_indice_comunidade,
                    "chave": settings.plugins_chave_comunidade,
                }
            )
        file = self.root / "indices.json"
        if file.is_file():
            for item in json.loads(file.read_text()):
                found.append(
                    {
                        "nome": str(item["nome"]),
                        "url": str(item["url"]),
                        "chave": str(item.get("chave") or ""),
                    }
                )
        return found

    def index(self, name: str) -> dict[str, str]:
        for index in self.indices():
            if index["nome"] == name:
                return index
        raise InstallError(f"Índice desconhecido: {name}")

    def add_index(self, name: str, url: str, key: str = "") -> None:
        if key:
            try:
                public_key(key)
            except SignatureError as e:
                raise InstallError(str(e)) from e
        file = self.root / "indices.json"
        items = json.loads(file.read_text()) if file.is_file() else []
        kept = []
        for item in items:
            if item["nome"] != name:
                kept.append(item)
        kept.append({"nome": name, "url": url, "chave": key})
        self.root.mkdir(parents=True, exist_ok=True)
        file.write_text(json.dumps(kept, indent=2))

    async def catalogue(self) -> list[dict[str, Any]]:
        """Entries of every index (`{"plugins": [{id, nome, versao, url, sha256, ...}]}`); an
        index that fails is reported, not fatal."""
        entries: list[dict[str, Any]] = []
        async with httpx.AsyncClient(timeout=20, follow_redirects=True) as client:
            for index in self.indices():
                try:
                    answer = await client.get(index["url"])
                    answer.raise_for_status()
                    plugins = answer.json().get("plugins", [])
                except (httpx.HTTPError, ValueError, AttributeError) as e:
                    entries.append({"indice": index["nome"], "erro": str(e)})
                    continue
                for plugin in plugins:
                    entry = dict(plugin)
                    entry["indice"] = index["nome"]
                    entry["assinado"] = bool(index["chave"])
                    # the badge needs the official key: its entries are checked on install
                    entry["verificado"] = index["nome"] == "oficial" and bool(index["chave"])
                    entries.append(entry)
        return entries

    # install / update / remove (community)

    async def install(
        self, source: str, sha256: str = "", signature: str = "", index_name: str = ""
    ) -> Manifest:
        """Installs (or updates) from a URL (zip/tar.gz, checksum required) or a local folder.
        From an index with a key, the archive must carry a valid Ed25519 signature. The plugin
        stays off until its permissions are accepted."""
        key = self.index(index_name)["chave"] if index_name else ""
        staging = Path(tempfile.mkdtemp(prefix="plugin-", dir=self._staging_root()))
        try:
            if source.startswith(("http://", "https://")):
                if not sha256:
                    raise InstallError("Instalar por URL exige o SHA-256 do arquivo")
                data = await _download(source)
                digest = hashlib.sha256(data).hexdigest()
                if digest != sha256.lower():
                    raise InstallError(f"SHA-256 não confere (recebido {digest})")
                if key:
                    if not signature:
                        raise InstallError(f"O índice {index_name} exige pacote assinado")
                    try:
                        verify(key, data, signature)
                    except SignatureError as e:
                        raise InstallError(str(e)) from e
                folder = _extract(data, staging)
            elif key:
                raise InstallError("Plugin de índice com chave só se instala pela URL assinada")
            else:
                folder, digest = await asyncio.to_thread(_copy_local, source, staging)
            try:
                manifest = read_manifest(folder)
            except ManifestInvalid as e:
                raise InstallError(str(e)) from e
            if manifest.worker_tasks:
                raise InstallError(
                    "Plugins da comunidade com tarefas no worker ainda não são aceitos"
                )
            if self.is_official(manifest.id):
                raise InstallError("Esse id é de um plugin oficial")
            origin = {"origem": source, "indice": index_name, "assinado": bool(key)}
            await self._replace(manifest, folder, origin, digest)
            return manifest
        finally:
            shutil.rmtree(staging, ignore_errors=True)

    def _staging_root(self) -> Path:
        folder = self.root / "staging"
        folder.mkdir(parents=True, exist_ok=True)
        return folder

    async def _replace(
        self, manifest: Manifest, folder: Path, origin: dict[str, Any], digest: str
    ) -> None:
        target = self.runtime.installed_dir / manifest.id
        was_on = manifest.id in self.runtime.enabled()
        await self.runtime.stop(manifest.id)
        if target.exists():
            shutil.rmtree(target)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(folder), str(target))
        lock = self.lock()
        accepted = list(lock.get(manifest.id, {}).get("permissoes_aceitas", []))
        lock[manifest.id] = {
            "versao": manifest.version,
            "sha256": digest,
            "permissoes_aceitas": accepted,
            **origin,
        }
        self._save_lock(lock)
        # an update that asks for new permissions waits for consent again
        if was_on and set(manifest.permissions) <= set(accepted):
            await self.runtime.start(manifest)
        else:
            self.runtime.set_enabled(manifest.id, False)

    async def enable(self, plugin_id: str, accepted: list[str]) -> None:
        if self.is_official(plugin_id):
            self.set_official(plugin_id, True)
            return
        manifest = self._manifest(plugin_id)
        missing = set(manifest.permissions) - set(accepted)
        if missing:
            raise InstallError(f"Permissões não aceitas: {sorted(missing)}")
        lock = self.lock()
        entry = lock.setdefault(plugin_id, {})
        entry["permissoes_aceitas"] = sorted(manifest.permissions)
        self._save_lock(lock)
        self.runtime.set_enabled(plugin_id, True)
        await self.runtime.start(manifest)

    async def disable(self, plugin_id: str) -> None:
        if self.is_official(plugin_id):
            self.set_official(plugin_id, False)
            return
        self._manifest(plugin_id)
        self.runtime.set_enabled(plugin_id, False)
        await self.runtime.stop(plugin_id)

    async def update(self, plugin_id: str, sha256: str = "") -> Manifest:
        """From an index: its current entry (new URL, checksum and signature); otherwise the same
        origin again (a local folder, or a URL with the new SHA-256)."""
        entry = self.lock().get(plugin_id)
        if not entry or not entry.get("origem"):
            raise InstallError("Origem desconhecida: instale de novo pela URL ou pasta")
        index_name = str(entry.get("indice") or "")
        if index_name:
            for item in await self.catalogue():
                if item.get("id") == plugin_id and item.get("indice") == index_name:
                    return await self.install(
                        str(item["url"]),
                        str(item["sha256"]),
                        str(item.get("assinatura") or ""),
                        index_name,
                    )
            raise InstallError(f"{plugin_id} não está mais no índice {index_name}")
        return await self.install(entry["origem"], sha256 or entry.get("sha256", ""))

    async def remove(self, plugin_id: str, keep_data: bool = True) -> None:
        if self.is_official(plugin_id):
            # official ones ship with the app: removing = disabling, data kept
            self.set_official(plugin_id, False)
            return
        self._manifest(plugin_id)
        await self.runtime.stop(plugin_id)
        self.runtime.set_enabled(plugin_id, False)
        shutil.rmtree(self.runtime.installed_dir / plugin_id, ignore_errors=True)
        if not keep_data:
            shutil.rmtree(self.runtime.data_root / plugin_id, ignore_errors=True)
        lock = self.lock()
        lock.pop(plugin_id, None)
        self._save_lock(lock)

    def _manifest(self, plugin_id: str) -> Manifest:
        if not ID.match(plugin_id):
            raise InstallError("id inválido")
        folder = self.runtime.installed_dir / plugin_id
        if not folder.is_dir():
            raise LookupError(plugin_id)
        return read_manifest(folder)


async def _download(url: str) -> bytes:
    async with (
        httpx.AsyncClient(timeout=120, follow_redirects=True) as client,
        client.stream("GET", url) as answer,
    ):
        answer.raise_for_status()
        chunks: list[bytes] = []
        size = 0
        async for chunk in answer.aiter_bytes():
            size += len(chunk)
            if size > MAX_ARCHIVE:
                raise InstallError("Arquivo grande demais")
            chunks.append(chunk)
    return b"".join(chunks)


def _extract(data: bytes, staging: Path) -> Path:
    """Unpacks a zip or tar.gz refusing paths outside the folder and links; the plugin root is the
    folder with plugin.toml (the archive root or its single top folder)."""
    target = staging / "unpacked"
    target.mkdir()
    if data[:2] == b"PK":
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            for name in archive.namelist():
                _check_member(target, name)
            archive.extractall(target)
    else:
        try:
            with tarfile.open(fileobj=io.BytesIO(data), mode="r:*") as archive:
                for member in archive.getmembers():
                    if member.issym() or member.islnk() or member.isdev():
                        raise InstallError(f"Arquivo não permitido no pacote: {member.name}")
                    _check_member(target, member.name)
                archive.extractall(target, filter="data")
        except tarfile.TarError as e:
            raise InstallError(f"Pacote inválido: {e}") from e
    if (target / "plugin.toml").is_file():
        return target
    folders: list[Path] = []
    for path in target.iterdir():
        if path.is_dir():
            folders.append(path)
    if len(folders) == 1 and (folders[0] / "plugin.toml").is_file():
        return folders[0]
    raise InstallError("O pacote não tem plugin.toml")


def _check_member(target: Path, name: str) -> None:
    resolved = (target / name).resolve()
    if not resolved.is_relative_to(target.resolve()):
        raise InstallError(f"Caminho fora do pacote: {name}")


def _copy_local(source: str, staging: Path) -> tuple[Path, str]:
    origin = Path(source).expanduser()
    if not (origin / "plugin.toml").is_file():
        raise InstallError("A pasta não tem plugin.toml")
    folder = staging / "plugin"
    shutil.copytree(origin, folder, ignore=shutil.ignore_patterns("__pycache__", ".git"))
    return folder, _folder_digest(folder)


def _folder_digest(folder: Path) -> str:
    digest = hashlib.sha256()
    for file in sorted(folder.rglob("*")):
        if file.is_file():
            digest.update(file.relative_to(folder).as_posix().encode())
            digest.update(file.read_bytes())
    return digest.hexdigest()


class OfficialOn:
    """Route dependency of an official plugin: 404 while it is disabled in the store."""

    def __init__(self, plugin_id: str) -> None:
        self.plugin_id = plugin_id

    def __call__(self, request: Request) -> None:
        store: Store | None = getattr(request.app.state, "plugin_store", None)
        if store is not None and not store.official_on(self.plugin_id):
            raise HTTPException(404, "Plugin desligado: ligue-o na tela Plugins")


def get_store(request: Request) -> Store:
    store: Store = request.app.state.plugin_store
    return store


StoreDep = Annotated[Store, Depends(get_store)]

router = APIRouter(
    prefix="/api/plugins", tags=["plugins"], dependencies=[Depends(require_client_api_key)]
)


@router.get("")
def list_plugins(store: StoreDep) -> Any:
    return store.describe()


@router.get("/catalogo")
async def catalogue(store: StoreDep) -> Any:
    return await store.catalogue()


class IndexInput(BaseModel):
    nome: str = Field(min_length=1, max_length=60)
    url: str = Field(pattern=r"^https://", max_length=500)
    # Ed25519 public key of the index (base64 of 32 bytes); empty: entries are not signed
    chave: str = Field("", max_length=60)


@router.post("/indices")
def add_index(body: IndexInput, store: StoreDep) -> Any:
    try:
        store.add_index(body.nome, body.url, body.chave)
    except InstallError as e:
        raise HTTPException(422, str(e)) from e
    return store.indices()


class InstallInput(BaseModel):
    origem: str = Field(min_length=1, max_length=1000)
    sha256: str = Field("", max_length=64)
    assinatura: str = Field("", max_length=200)
    indice: str = Field("", max_length=60)


@router.post("/instalar")
async def install(body: InstallInput, store: StoreDep) -> Any:
    try:
        manifest = await store.install(body.origem, body.sha256, body.assinatura, body.indice)
    except (InstallError, httpx.HTTPError, OSError) as e:
        raise HTTPException(422, str(e)) from e
    return {"id": manifest.id, "nome": manifest.name, "permissoes": list(manifest.permissions)}


class EnableInput(BaseModel):
    permissoes_aceitas: list[str] = []


@router.post("/{plugin_id}/ligar")
async def enable(plugin_id: str, body: EnableInput, store: StoreDep) -> Any:
    await _run(store.enable(plugin_id, body.permissoes_aceitas))
    return store.describe()


@router.post("/{plugin_id}/desligar")
async def disable(plugin_id: str, store: StoreDep) -> Any:
    await _run(store.disable(plugin_id))
    return store.describe()


@router.post("/{plugin_id}/atualizar")
async def update(plugin_id: str, store: StoreDep, body: InstallInput | None = None) -> Any:
    sha = body.sha256 if body else ""
    await _run(store.update(plugin_id, sha))
    return store.describe()


@router.delete("/{plugin_id}")
async def remove(plugin_id: str, store: StoreDep, manter_dados: bool = True) -> Any:
    await _run(store.remove(plugin_id, manter_dados))
    return store.describe()


async def _run(work: Any) -> None:
    try:
        await work
    except LookupError as e:
        raise HTTPException(404, "Plugin não instalado") from e
    except (InstallError, httpx.HTTPError, OSError) as e:
        raise HTTPException(422, str(e)) from e
