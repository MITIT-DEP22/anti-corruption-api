from uuid import UUID
from typing import List
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.schemas.employee import Employee, EmployeeCreate, EmployeeUpdate
from app.services.employee_service import EmployeeService

router = APIRouter()


def get_employee_service(db: Session = Depends(get_db)) -> EmployeeService:
    return EmployeeService(db)


@router.post("/", response_model=Employee, status_code=status.HTTP_201_CREATED)
def create_employee(
    employee_in: EmployeeCreate,
    service: EmployeeService = Depends(get_employee_service)
):
    """Створити нового співробітника."""
    return service.create_employee(employee=employee_in)


@router.get("/", response_model=List[Employee])
def read_employees(
    skip: int = 0,
    limit: int = 100,
    service: EmployeeService = Depends(get_employee_service)
):
    """Отримати список співробітників."""
    return service.get_employees(skip=skip, limit=limit)


@router.get("/{employee_id}", response_model=Employee)
def read_employee(
    employee_id: UUID,
    service: EmployeeService = Depends(get_employee_service)
):
    """Отримати співробітника за ID."""
    employee = service.get_employee(employee_id=employee_id)
    if not employee:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Employee not found")
    return employee


@router.put("/{employee_id}", response_model=Employee)
def update_employee(
    employee_id: UUID,
    employee_in: EmployeeUpdate,
    service: EmployeeService = Depends(get_employee_service)
):
    """Оновити інформацію про співробітника."""
    employee = service.update_employee(employee_id=employee_id, employee_update=employee_in)
    if not employee:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Employee not found")
    return employee


@router.delete("/{employee_id}", response_model=Employee)
def delete_employee(
    employee_id: UUID,
    service: EmployeeService = Depends(get_employee_service)
):
    """Видалити співробітника."""
    employee = service.delete_employee(employee_id=employee_id)
    if not employee:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Employee not found")
    return employee
