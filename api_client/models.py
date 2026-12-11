from pydantic import BaseModel, ConfigDict


class ApiResponse(BaseModel):
    """Adapt this contract to the API being called."""

    model_config = ConfigDict(strict=True, extra="allow")
    data: dict | list
    message: str | None = None


class ClientError(Exception):
    pass


class ChatMessage(BaseModel):
    model_config = ConfigDict(strict=True)
    role: str
    content: str | None


class ChatChoice(BaseModel):
    model_config = ConfigDict(strict=True)
    index: int
    message: ChatMessage


class ChatResponse(BaseModel):
    model_config = ConfigDict(strict=True, extra="allow")
    id: str
    choices: list[ChatChoice]
