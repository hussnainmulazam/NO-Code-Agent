from dataclasses import dataclass
from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, Field


class ToolRiskLevel(str, Enum):
    read = "read"
    write = "write"
    external = "external"


class GmailReadInput(BaseModel):
    query: str = ""
    max_results: int = Field(default=10, ge=1, le=50)


class SendEmailInput(BaseModel):
    to: str = Field(min_length=3)
    subject: str = Field(min_length=1)
    body: str = Field(min_length=1)


class SheetsReadInput(BaseModel):
    spreadsheet_id: str = Field(min_length=1)
    range: str = Field(min_length=1)


class SheetsAppendInput(BaseModel):
    spreadsheet_id: str = Field(min_length=1)
    range: str = Field(min_length=1)
    values: list[list[str]] = Field(min_length=1)


class HttpRequestInput(BaseModel):
    method: Literal["GET", "POST"] = "GET"
    url: str = Field(min_length=8)
    headers: dict[str, str] = Field(default_factory=dict)
    body: dict[str, Any] | str | None = None


@dataclass(frozen=True)
class RegisteredTool:
    name: str
    risk_level: ToolRiskLevel
    has_side_effect: bool
    description: str
    input_model: type[BaseModel]

    @property
    def json_schema(self) -> dict[str, Any]:
        return self.input_model.model_json_schema()


TOOL_REGISTRY: dict[str, RegisteredTool] = {
    "gmail_read": RegisteredTool(
        name="gmail_read",
        risk_level=ToolRiskLevel.read,
        has_side_effect=False,
        description="Read matching emails from Gmail.",
        input_model=GmailReadInput,
    ),
    "send_email": RegisteredTool(
        name="send_email",
        risk_level=ToolRiskLevel.external,
        has_side_effect=True,
        description="Send an email outside the workspace.",
        input_model=SendEmailInput,
    ),
    "email_send": RegisteredTool(
        name="email_send",
        risk_level=ToolRiskLevel.external,
        has_side_effect=True,
        description="Send an email outside the workspace.",
        input_model=SendEmailInput,
    ),
    "sheets_read": RegisteredTool(
        name="sheets_read",
        risk_level=ToolRiskLevel.read,
        has_side_effect=False,
        description="Read rows from a Google Sheet.",
        input_model=SheetsReadInput,
    ),
    "sheets_append": RegisteredTool(
        name="sheets_append",
        risk_level=ToolRiskLevel.write,
        has_side_effect=True,
        description="Append rows to a Google Sheet.",
        input_model=SheetsAppendInput,
    ),
    "http_request": RegisteredTool(
        name="http_request",
        risk_level=ToolRiskLevel.external,
        has_side_effect=True,
        description="Send an allowlisted HTTP request.",
        input_model=HttpRequestInput,
    ),
    "http_post": RegisteredTool(
        name="http_post",
        risk_level=ToolRiskLevel.external,
        has_side_effect=True,
        description="Send an allowlisted HTTP POST request.",
        input_model=HttpRequestInput,
    ),
    "http_get": RegisteredTool(
        name="http_get",
        risk_level=ToolRiskLevel.read,
        has_side_effect=False,
        description="Send an allowlisted HTTP GET request.",
        input_model=HttpRequestInput,
    ),
}
