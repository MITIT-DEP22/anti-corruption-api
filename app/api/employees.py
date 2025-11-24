from uuid import UUID
from typing import List
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.schemas.employee import Employee, EmployeeCreate, EmployeeUpdate, EmployeeLinkDeclaration
from app.services.employee_service import EmployeeService
from app.services.nazk_service import NazkService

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


@router.post("/{employee_id}/check-declaration", response_model=Employee)
async def check_declaration(
        employee_id: UUID,
        emp_service: EmployeeService = Depends(get_employee_service),
        # nazk_service: NazkService = Depends(get_nazk_service) # Розкоментуй, якщо є DI
):
    """
    Виконує пошук в НАЗК для конкретного співробітника та зберігає кількість знайдених документів.
    """
    employee = emp_service.get_employee(employee_id)
    if not employee:
        raise HTTPException(status_code=404, detail="Employee not found")

    # Формуємо запит: Прізвище Ім'я По-батькові
    query = f"{employee.surname} {employee.name} {employee.patronymic or ''}".strip()

    try:
        # Тут припускаю, що в NazkService є метод search_documents або схожий.
        # Тобі треба використати той самий метод, що і в "Аналізі конфліктів".
        # Наприклад:
        nazk_service = NazkService()  # Ініціалізація (якщо не через Depends)
        search_result = await nazk_service.search(query=query)

        # Дивимось структуру відповіді НАЗК. Зазвичай це ['page']['totalItems'] або просто кількість елементів
        # Адаптуй цей рядок під реальну відповідь твого NazkService
        total_items = search_result.get('page', {}).get('totalItems', 0) if isinstance(search_result, dict) else 0

        # Оновлюємо базу
        updated_employee = emp_service.update_declaration_status(employee_id, total_items)
        return updated_employee

    except Exception as e:
        print(f"Error checking NAZK: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to check NAZK: {str(e)}")

@router.post("/{employee_id}/link-declaration", response_model=Employee)
def link_declaration_to_employee(
    employee_id: UUID,
    link_data: EmployeeLinkDeclaration,
    service: EmployeeService = Depends(get_employee_service)
):
    """Зберегти обрану декларацію за співробітником."""
    employee = service.link_declaration(employee_id=employee_id, data=link_data)
    if not employee:
        raise HTTPException(status_code=404, detail="Employee not found")
    return employee