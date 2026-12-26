from uuid import UUID

from fastapi import APIRouter, File, Form, Header, HTTPException, UploadFile, status
from fastapi.responses import JSONResponse

from learn_partner.api.dependencies import KnowledgeUploadCoordinatorDep
from learn_partner.api.schemas.knowledge import KnowledgeUploadResponse
from learn_partner.infrastructure.storage.file_storage import (
    FileStorageError,
    FileTooLargeError,
)
from learn_partner.services.knowledge.knowledge_upload_coordinator import (
    UploadCommitError,
    UploadCommitOutcomeUnknownError,
    UploadConflictError,
    UploadFileChangedError,
    UploadLeaseLostError,
    UploadOutcome,
    UploadRejectedError,
    UploadResourceNotFoundError,
)


knowledge_route = APIRouter(prefix="/knowledge", tags=["Knowledge"])


@knowledge_route.post(
    "/documents/{document_id}/versions",
    response_model=KnowledgeUploadResponse,
    summary="上传知识文档新版本",
)
async def upload_document_version(
    document_id: UUID,
    coordinator: KnowledgeUploadCoordinatorDep,
    file: UploadFile = File(...),
    user_id: str = Form(..., min_length=1, max_length=128),
    idempotency_key: str = Header(
        ...,
        alias="Idempotency-Key",
        min_length=1,
        max_length=128,
    ),
):
    """接收文件并委托 Coordinator；API 不直接操作 Repository 或 OSS。"""
    try:
        outcome: UploadOutcome = await coordinator.upload_document_version(
            user_id=user_id,
            document_id=document_id,
            upload_file=file,
            idempotency_key=idempotency_key,
        )
    except FileTooLargeError as exc:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=str(exc),
        ) from exc
    except UploadResourceNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    except UploadConflictError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc
    except UploadLeaseLostError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="上传任务所有权已变化，请查询上传状态后再决定是否重试",
        ) from exc
    except UploadFileChangedError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc
    except UploadRejectedError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc
    except UploadCommitOutcomeUnknownError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "message": str(exc),
                "upload_intent_id": str(exc.upload_intent_id),
            },
        ) from exc
    except UploadCommitError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    except FileStorageError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="对象存储操作失败，上传补偿已安排或将在租约过期后接管",
        ) from exc
    finally:
        await file.close()

    response = KnowledgeUploadResponse(
        upload_intent_id=outcome.upload_intent_id,
        status=outcome.status,
        document_version_id=outcome.document_version_id,
        version=outcome.version,
    )
    return JSONResponse(
        status_code=outcome.http_status,
        content=response.model_dump(mode="json"),
    )
