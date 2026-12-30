from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db import get_db
from app.schemas import AiAssistantChatRequest, AiAssistantChatResponse, AiAssistantConfigResponse, AiAssistantConfigUpdate
from app.services.ai_assistant import AiAssistantError, AiAssistantService

router = APIRouter(prefix="/api/ai-assistant", tags=["ai-assistant"])


@router.get("", response_model=AiAssistantConfigResponse)
def get_config(db: Session = Depends(get_db), settings: Settings = Depends(get_settings)):
    return AiAssistantService(db, settings).response()


@router.put("", response_model=AiAssistantConfigResponse)
def update_config(payload: AiAssistantConfigUpdate, db: Session = Depends(get_db), settings: Settings = Depends(get_settings)):
    try:
        record = AiAssistantService(db, settings).save(base_url=payload.base_url, api_key=payload.api_key, model=payload.model)
        return AiAssistantService(db, settings).response(record)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/chat", response_model=AiAssistantChatResponse)
async def chat(payload: AiAssistantChatRequest, db: Session = Depends(get_db), settings: Settings = Depends(get_settings)):
    service = AiAssistantService(db, settings)
    record = service.record()
    try:
        answer = await service.chat(question=payload.question, title=payload.context_title, text=payload.context_text, source=payload.context_source)
        return AiAssistantChatResponse(answer=answer, model=record.model if record else "")
    except AiAssistantError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
