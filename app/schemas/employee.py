# app/schemas/employee.py
import uuid
from pydantic import BaseModel
from datetime import datetime


class EmployeeBase(BaseModel):
    surname: str
    name: str
    patronymic: str | None = None
    position: str


class EmployeeCreate(EmployeeBase):
    pass


class EmployeeUpdate(EmployeeBase):
    pass


# Схема для запиту на закріплення декларації
class EmployeeLinkDeclaration(BaseModel):
    declaration_id: str
    declaration_year: int | None = None
    declaration_link: str | None = None


class EmployeeInDBBase(EmployeeBase):
    id: uuid.UUID
    created_at: datetime
    updated_at: datetime | None = None

    declaration_count: int | None = None
    last_check_date: datetime | None = None

    # Нові поля у відповіді
    selected_declaration_id: str | None = None
    selected_declaration_year: int | None = None
    selected_declaration_link: str | None = None

    class Config:
        orm_mode = True


class Employee(EmployeeInDBBase):
    pass