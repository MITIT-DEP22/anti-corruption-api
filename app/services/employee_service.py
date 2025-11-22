from uuid import UUID
from sqlalchemy.orm import Session
from app.db.models import Employee
from app.schemas.employee import EmployeeCreate, EmployeeUpdate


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

    def update_employee(self, employee_id: UUID, employee_update: EmployeeUpdate) -> Employee | None:
        db_employee = self.get_employee(employee_id)
        if not db_employee:
            return None
        
        db_employee.surname = employee_update.surname
        db_employee.name = employee_update.name
        db_employee.patronymic = employee_update.patronymic
        db_employee.position = employee_update.position
        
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

def get_employee_service(db: Session) -> EmployeeService:
    return EmployeeService(db)
