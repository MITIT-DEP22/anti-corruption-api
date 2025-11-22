import uuid
from pydantic import BaseModel
from datetime import datetime


# --- Base Schemas ---
class EmployeeBase(BaseModel):
    surname: str
    name: str
    patronymic: str | None = None
    position: str


# --- Schemas for API Operations ---
class EmployeeCreate(EmployeeBase):
    pass


class EmployeeUpdate(EmployeeBase):
    pass


class EmployeeInDBBase(EmployeeBase):
    id: uuid.UUID
    created_at: datetime
    updated_at: datetime | None = None

    class Config:
        orm_mode = True


# --- Schema for API Response ---
class Employee(EmployeeInDBBase):
    pass
