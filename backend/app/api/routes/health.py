from fastapi import APIRouter

from app.services.llm import is_llm_configured

router = APIRouter()


@router.get("/health")
def health_check():
    return {
        "status": "ok",
        "llm_configured": is_llm_configured(),
    }
