
import uuid
from datetime import date, datetime, time

from pydantic import EmailStr, Field, model_validator

from app.schemas.base import APIBaseSchema
from app.schemas.enums import EmploymentStatus, Gender


class EmployeeCreate(APIBaseSchema):
    user_id: uuid.UUID | None = None
    employee_code: str = Field(min_length=2, max_length=30)
    first_name: str = Field(min_length=1, max_length=100)
    last_name: str | None = Field(default=None, max_length=100)
    email: EmailStr
    phone_number: str | None = Field(default=None, max_length=20)
    department: str = Field(min_length=2, max_length=100)
    nationality: str = Field(min_length=2, max_length=100)
    gender: Gender
    contract_start_date: date
    contract_end_date: date | None = None
    shift_start_time: time | None = None
    shift_end_time: time | None = None
    employment_status: EmploymentStatus = EmploymentStatus.ACTIVE

    @model_validator(mode="after")
    def validate_contract_dates(self):
        if (
            self.contract_end_date is not None
            and self.contract_end_date < self.contract_start_date
        ):
            raise ValueError(
                "Contract end date cannot be before contract start date."
            )
        return self


class EmployeeUpdate(APIBaseSchema):
    user_id: uuid.UUID | None = None
    first_name: str | None = Field(default=None, min_length=1, max_length=100)
    last_name: str | None = Field(default=None, max_length=100)
    email: EmailStr | None = None
    phone_number: str | None = Field(default=None, max_length=20)
    department: str | None = Field(default=None, min_length=2, max_length=100)
    nationality: str | None = Field(default=None, min_length=2, max_length=100)
    gender: Gender | None = None
    contract_start_date: date | None = None
    contract_end_date: date | None = None
    shift_start_time: time | None = None
    shift_end_time: time | None = None
    employment_status: EmploymentStatus | None = None

    @model_validator(mode="after")
    def validate_contract_dates(self):
        if (
            self.contract_start_date is not None
            and self.contract_end_date is not None
            and self.contract_end_date < self.contract_start_date
        ):
            raise ValueError(
                "Contract end date cannot be before contract start date."
            )
        return self


class EmployeeResponse(APIBaseSchema):
    id: uuid.UUID
    user_id: uuid.UUID | None
    employee_code: str
    first_name: str
    last_name: str | None
    email: EmailStr
    phone_number: str | None
    department: str
    nationality: str
    gender: Gender
    contract_start_date: date
    contract_end_date: date | None
    shift_start_time: time | None
    shift_end_time: time | None
    employment_status: EmploymentStatus
    created_at: datetime
    updated_at: datetime
