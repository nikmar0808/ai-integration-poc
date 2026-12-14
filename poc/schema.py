"""The contract: what a valid answer from the model must look like.

Two layers, like a WSDL's XSD plus server-side business validation:
- RESPONSE_SCHEMA is sent to the provider so the model is steered to the shape.
  It uses only simple JSON Schema features that every provider accepts.
- WorkOrderRequest (Pydantic) is our own check. It is stricter (patterns,
  lengths) and is the real gate: nothing leaves this service unless it passes.
"""
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

FailureCode = Literal[
    "BEARING", "SEAL_LEAK", "ELECTRICAL", "OVERHEAT",
    "VIBRATION", "INSTRUMENT", "OTHER",
]


class WorkOrderRequest(BaseModel):
    """One work-order request extracted from a free-text fault report."""

    model_config = ConfigDict(extra="forbid")  # reject unknown fields

    asset_id: str = Field(pattern=r"^[A-Z]{1,3}-\d{2,5}$")  # e.g. P-104
    failure_code: FailureCode
    priority: int = Field(ge=1, le=4)  # 1 = urgent ... 4 = routine
    shutdown_required: bool
    summary: str = Field(min_length=10, max_length=160)


# The same contract in plain JSON Schema, sent with every request.
RESPONSE_SCHEMA = {
    "type": "object",
    "properties": {
        "asset_id": {"type": "string"},
        "failure_code": {"type": "string", "enum": list(FailureCode.__args__)},
        "priority": {"type": "integer", "enum": [1, 2, 3, 4]},
        "shutdown_required": {"type": "boolean"},
        "summary": {"type": "string"},
    },
    "required": ["asset_id", "failure_code", "priority",
                 "shutdown_required", "summary"],
    "additionalProperties": False,
}
