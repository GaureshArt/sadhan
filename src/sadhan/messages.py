from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field

from .images import ImageBlock

TRUNCATED_RESPONSE = "The previous response was truncated."
INVALID_TOOL_ARGUMENTS = "The tool arguments were not a valid JSON object."


class TextBlock(BaseModel):
    type: Literal["text"] = "text"
    text: str


class ToolUseBlock(BaseModel):
    type: Literal["tool_use"] = "tool_use"
    id: str
    name: str
    input: dict[str, Any]


class ToolResultBlock(BaseModel):
    type: Literal["tool_result"] = "tool_result"
    tool_use_id: str
    content: str
    is_error: bool = False
    exit_code: int | None = Field(default=None, exclude_if=lambda value: value is None)


Block = Annotated[TextBlock | ImageBlock | ToolResultBlock | ToolUseBlock, Field(discriminator="type")]


class Message(BaseModel):
    role: Literal["user", "assistant"]
    content: list[Block]
    # Keep the editable request when a skill or file reference expanded it.
    original_prompt: str | None = Field(default=None, exclude_if=lambda value: value is None)
    # Invalid provider replies are discarded before entering session history.
    response_error: str | None = Field(default=None, exclude=True)

    @classmethod
    def user(cls, text: str, images: tuple[ImageBlock, ...] = ()) -> "Message":
        return cls(role="user", content=[TextBlock(text=text), *images])

    @property
    def images(self) -> list[ImageBlock]:
        return [b for b in self.content if isinstance(b, ImageBlock)]

    @property
    def text(self) -> str:
        return "".join(b.text for b in self.content if isinstance(b, TextBlock))

    @property
    def tool_uses(self) -> list[ToolUseBlock]:
        return [b for b in self.content if isinstance(b, ToolUseBlock)]
