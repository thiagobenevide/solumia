import asyncio
import logging
import shutil
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from backend import __version__
from backend.api.health import router as health_router
from backend.api.llm import router as llm_router
from backend.api.updates import router as atualizacoes_router
from backend.api.v1.router import router as v1_router
from backend.api.ws.worker import router as ws_router
from backend.auth.api import Attempts
from backend.auth.api import router as auth_router
from backend.core.config import Settings, get_settings
from backend.core.llm_model import ModelLLM
from backend.core.logging import configure_logging
from backend.core.worker_registry import (
    WorkerDisconnected,
    WorkerRegistry,
    WorkerRespondedWithError,
)
from backend.files.api import router as arquivos_router
from backend.files.library import Collection
from backend.files.literature import router as literatura_router
from backend.files.mapping import router as mapeamento_router
from backend.files.rewrite import Rewrite
from backend.files.rewrite import router as reescrita_router
from backend.files.wopi import router as wopi_router
from backend.internet import Internet
from backend.middleware.headers import HeadersSecurityMiddleware
from backend.middleware.request_id import RequestIdMiddleware
from backend.notes.api import router as notas_router
from backend.notes.vault import Vault
from backend.plugin_runtime import Runtime
from backend.plugin_runtime import api_router as plugin_api_router
from backend.plugin_runtime import proxy_router as plugin_proxy_router
from backend.plugin_store import Store
from backend.plugin_store import router as plugin_store_router
from backend.plugins import BackendHost, load_plugins, start_background
from shared.claude_code import rewrite

logger = logging.getLogger("gateway")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings: Settings = app.state.settings
    registry: WorkerRegistry = app.state.worker_registry
    logger.info(
        "%s v%s iniciado (environment=%s, debug=%s)",
        settings.app_name,
        __version__,
        settings.environment,
        settings.debug,
    )
    sweeper_task = asyncio.create_task(
        registry.run_staleness_sweeper(
            interval=settings.worker_heartbeat_interval_seconds,
            stale_after=settings.worker_stale_after_seconds,
        )
    )
    tasks = [sweeper_task, *start_background(app)]
    runtime: Runtime = app.state.plugin_runtime
    await runtime.start_all()
    yield
    await runtime.stop_all()
    for task in tasks:
        task.cancel()
    logger.info("%s finalizado", settings.app_name)


def _rewrite_files(registry: WorkerRegistry, host: BackendHost) -> Rewrite:
    """Rewrite through Claude Code (worker task `reescrever`, with the PC subscription); without a
    worker, this computer's `claude`. Never the Anthropic API."""

    def disponivel() -> str | None:
        if registry.pick_worker(None) is None and shutil.which("claude") is None:
            return "Nenhum worker conectado. Ligue o Worker no PC (com o Claude Code logado)."
        return None

    async def executar(request: dict[str, object]) -> dict[str, object]:
        worker = registry.pick_worker(None)
        if worker is None:
            return await rewrite(request)
        try:
            return await registry.send_chat_request(
                worker, str(uuid4()), {**request, "task": "reescrever"}, 295, "Arquivos (reescrita)"
            )
        except TimeoutError as e:
            raise RuntimeError("O worker não respondeu a tempo.") from e
        except (WorkerDisconnected, WorkerRespondedWithError) as e:
            raise RuntimeError(str(e)) from e

    return Rewrite(executar, disponivel, host.claude_json("Arquivos (tradução)"))


def _fetch_on_pc(registry: WorkerRegistry) -> Any:
    """Web search through the worker (home IP, which search engines do not block like the VPS one).
    None if there is no worker or it fails: then the VPS tries on its own."""

    async def buscar(query: str) -> dict[str, Any] | None:
        worker = registry.pick_worker(None)
        if worker is None:
            return None
        try:
            r = await registry.send_chat_request(
                worker, str(uuid4()), {"task": "buscar_web", "consulta": query}, 40, "Busca"
            )
        except (TimeoutError, WorkerDisconnected, WorkerRespondedWithError) as e:
            logger.info("Busca pelo PC falhou (%s); tentando pela VPS", e)
            return None
        return r if r.get("resultados") else None

    return buscar


def create_app(settings: Settings | None = None) -> FastAPI:
    """Gateway application factory.

    Takes `settings` explicitly to make testing easier; in production the
    default through `get_settings()` (read from the environment/.env) is enough.
    """
    settings = settings or get_settings()
    configure_logging(settings)

    app = FastAPI(
        title=settings.app_name,
        version=__version__,
        debug=settings.debug,
        lifespan=lifespan,
        # In production the API does not publish the endpoint map.
        docs_url=None if settings.environment == "production" else "/docs",
        redoc_url=None if settings.environment == "production" else "/redoc",
        openapi_url=None if settings.environment == "production" else "/openapi.json",
    )
    app.state.settings = settings
    app.state.worker_registry = WorkerRegistry()
    app.state.tentativas_login = Attempts()
    # session jti → time of the last confirmed Authenticator code (Code module).
    app.state.totp_confirmacoes = {}
    app.state.cofre = Vault(settings.notas_dir)
    app.state.collection = Collection(
        settings.arquivos_dir, settings.soffice_bin, settings.pdftoppm_bin
    )
    app.state.modelo_llm = ModelLLM(settings.llm_config, settings.rotinas_modelo)
    host = BackendHost(app)
    app.state.reescrita = _rewrite_files(app.state.worker_registry, host)
    app.state.reescrita.traducao_json = host.json_local(
        host.chat("Arquivos (tradução)", 600, think=False)
    )
    # Real-time data (FIPE, currencies, stocks, central bank, search) for the modules' local AI.
    app.state.internet = Internet(buscar_no_pc=_fetch_on_pc(app.state.worker_registry))

    app.add_middleware(RequestIdMiddleware)
    app.add_middleware(HeadersSecurityMiddleware, hsts=settings.environment == "production")
    # Authentication is by Bearer header, not cookie: no credentials in CORS.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.exception_handler(HTTPException)
    async def http_exception_handler(request: Request, exc: HTTPException) -> JSONResponse:
        detail = exc.detail
        error_body = (
            detail if isinstance(detail, dict) else {"message": str(detail), "type": "error"}
        )
        return JSONResponse(status_code=exc.status_code, content={"error": error_body})

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        logger.exception("Erro não tratado em %s %s", request.method, request.url.path)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"error": {"message": "Internal server error", "type": "internal_error"}},
        )

    app.include_router(health_router)
    app.include_router(atualizacoes_router)
    app.include_router(llm_router)
    app.include_router(auth_router)
    app.include_router(v1_router)
    app.include_router(ws_router)
    app.include_router(notas_router)
    app.include_router(reescrita_router)  # first: /reescrita must not fall into /{id_}
    app.include_router(mapeamento_router)  # reading project document → citations
    app.include_router(literatura_router)  # before arquivos: /literatura is not a file id
    app.include_router(arquivos_router)
    app.include_router(wopi_router)
    # domain modules: discovered as plugins (ARCHITECTURE §9), mounted after the core routes
    load_plugins(app, host)
    # third-party plugins: separate processes behind /api/p/<id> and the Platform API
    app.state.plugin_runtime = Runtime(
        settings.plugins_dir, f"http://127.0.0.1:{settings.port}", host
    )
    app.state.plugin_store = Store(settings, app.state.plugin_runtime, app.state.plugins)
    app.include_router(plugin_store_router)
    app.include_router(plugin_proxy_router)
    app.include_router(plugin_api_router)

    return app


app = create_app()


def run() -> None:
    """Entry point used by `python -m backend.main` / the development script."""
    import uvicorn

    settings = get_settings()
    uvicorn.run(
        "backend.main:app",
        host=settings.host,
        port=settings.port,
        reload=settings.debug,
        log_config=None,
    )


if __name__ == "__main__":
    run()
