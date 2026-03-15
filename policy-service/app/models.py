from pydantic import BaseModel, field_validator
from typing import Literal


VALID_FIELDS = {"source_ip", "destination_ip", "destination_port", "protocol"}
VALID_OPERATORS = {"==", "!=", ">", "<", ">=", "<=", "in", "not_in"}
VALID_ACTIONS = {"allow", "alert", "block"}


class PolicyCondition(BaseModel):
    field: str
    operator: str
    value: str

    @field_validator("field")
    @classmethod
    def validate_field(cls, v: str) -> str:
        if v not in VALID_FIELDS:
            raise ValueError(f"field must be one of {VALID_FIELDS}")
        return v

    @field_validator("operator")
    @classmethod
    def validate_operator(cls, v: str) -> str:
        if v not in VALID_OPERATORS:
            raise ValueError(f"operator must be one of {VALID_OPERATORS}")
        return v


class PolicyCreate(BaseModel):
    policy_id: str
    conditions: list[PolicyCondition]
    action: Literal["allow", "alert", "block"]


class PolicyUpdate(BaseModel):
    conditions: list[PolicyCondition]
    action: Literal["allow", "alert", "block"]
