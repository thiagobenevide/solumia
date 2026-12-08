from typing import Any

from fastapi import APIRouter, Request

router = APIRouter(tags=["example"])


@router.get("/ola")
async def hello(request: Request) -> Any:
    chat = request.app.state.example_llm
    return {"texto": await chat([{"role": "user", "content": "Say hello in one sentence."}])}
