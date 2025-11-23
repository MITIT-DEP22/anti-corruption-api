from uuid import UUID
from sqlalchemy.orm import Session
from app.db.models import Employee
from app.schemas.employee import EmployeeCreate, EmployeeUpdate, EmployeeLinkDeclaration
from datetime import datetime


class EmployeeService:
    def __init__(self, db: Session):
        self.db = db

    def get_employee(self, employee_id: UUID) -> Employee | None:
        return self.db.query(Employee).filter(Employee.id == employee_id).first()

    def get_employees(self, skip: int = 0, limit: int = 100) -> list[Employee]:
        return self.db.query(Employee).offset(skip).limit(limit).all()

    def create_employee(self, employee: EmployeeCreate) -> Employee:
        db_employee = Employee(
            surname=employee.surname,
            name=employee.name,
            patronymic=employee.patronymic,
            position=employee.position
        )
        self.db.add(db_employee)
        self.db.commit()
        self.db.refresh(db_employee)
        return db_employee

    def update_declaration_status(self, employee_id: UUID, count: int) -> Employee | None:
        """Оновлює інформацію про кількість знайдених декларацій."""
        db_employee = self.get_employee(employee_id)
        if not db_employee:
            return None

        db_employee.declaration_count = count
        db_employee.last_check_date = datetime.now()  # або datetime.utcnow()

        self.db.commit()
        self.db.refresh(db_employee)
        return db_employee

    def delete_employee(self, employee_id: UUID) -> Employee | None:
        db_employee = self.get_employee(employee_id)
        if not db_employee:
            return None
            
        self.db.delete(db_employee)
        self.db.commit()
        return db_employee

    def link_declaration(self, employee_id: UUID, data: EmployeeLinkDeclaration) -> Employee | None:
        """Закріплює конкретну декларацію за співробітником."""
        db_employee = self.get_employee(employee_id)
        if not db_employee:
            return None

        db_employee.selected_declaration_id = data.declaration_id
        db_employee.selected_declaration_year = data.declaration_year
        db_employee.selected_declaration_link = data.declaration_link
        db_employee.last_check_date = datetime.now()

        # Також можемо вважати, що якщо ми обрали одну, то count = 1 (або не чіпати count)
        # db_employee.declaration_count = 1

        self.db.commit()
        self.db.refresh(db_employee)
        return db_employee

def get_employee_service(db: Session) -> EmployeeService:
    return EmployeeService(db)


