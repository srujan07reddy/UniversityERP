import re
from dataclasses import dataclass
from typing import Optional, Type, TypeVar
from urllib.parse import quote

from starlette.datastructures import UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import Response
from pydantic import BaseModel, ValidationError

from app.core.exceptions import BadRequestException

MAX_ON_DUTY_PROOF_SIZE = 1024 * 1024
ModelT = TypeVar("ModelT", bound=BaseModel)


@dataclass(frozen=True)
class OnDutyProof:
    file_name: str
    content_type: str
    size_bytes: int
    data: bytes


def _detect_content_type(data: bytes) -> Optional[tuple[str, str]]:
    if data.startswith(b"%PDF-"):
        return "application/pdf", ".pdf"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg", ".jpg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png", ".png"
    if data.startswith((b"GIF87a", b"GIF89a")):
        return "image/gif", ".gif"
    if data.startswith(b"RIFF") and data[8:12] == b"WEBP":
        return "image/webp", ".webp"
    if data.startswith(b"BM"):
        return "image/bmp", ".bmp"
    if data.startswith((b"II*\x00", b"MM\x00*")):
        return "image/tiff", ".tif"
    return None


async def read_on_duty_proof(upload: UploadFile) -> OnDutyProof:
    data = await upload.read(MAX_ON_DUTY_PROOF_SIZE + 1)
    if not data:
        raise BadRequestException("The proof file cannot be empty.")
    if len(data) > MAX_ON_DUTY_PROOF_SIZE:
        raise BadRequestException("The proof file must be 1 MB or smaller.")

    detected = _detect_content_type(data)
    if not detected:
        raise BadRequestException("Proof must be a PDF or a supported image.")
    content_type, expected_extension = detected

    file_name = (upload.filename or "").replace("\\", "/").rsplit("/", 1)[-1]
    file_name = re.sub(r"[\r\n\x00]", "", file_name).strip()
    if not file_name:
        file_name = f"on-duty-proof{expected_extension}"
    if len(file_name) > 255:
        raise BadRequestException("The proof file name must be 255 characters or fewer.")
    extension = file_name.rsplit(".", 1)[-1].lower() if "." in file_name else ""
    if content_type == "image/jpeg":
        allowed_extensions = {".jpg", ".jpeg"}
    elif content_type == "image/tiff":
        allowed_extensions = {".tif", ".tiff"}
    else:
        allowed_extensions = {expected_extension}
    if extension and f".{extension}" not in allowed_extensions:
        raise BadRequestException("The proof file extension does not match its content.")

    return OnDutyProof(
        file_name=file_name,
        content_type=content_type,
        size_bytes=len(data),
        data=data,
    )


def parse_multipart_model(model: Type[ModelT], payload: str) -> ModelT:
    try:
        return model.model_validate_json(payload)
    except ValidationError as exc:
        raise RequestValidationError(exc.errors()) from exc


def parse_json_model(model: Type[ModelT], payload: object) -> ModelT:
    try:
        return model.model_validate(payload)
    except ValidationError as exc:
        raise RequestValidationError(exc.errors()) from exc


def on_duty_proof_response(proof: OnDutyProof) -> Response:
    return Response(
        content=proof.data,
        media_type=proof.content_type,
        headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{quote(proof.file_name, safe='')}",
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )
