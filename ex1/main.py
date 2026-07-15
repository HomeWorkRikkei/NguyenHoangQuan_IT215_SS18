from datetime import datetime
from enum import Enum as PyEnum
from fastapi import FastAPI, Depends, HTTPException, status
from pydantic import BaseModel, EmailStr
from sqlalchemy import create_engine, Column, Integer, String, ForeignKey, DateTime, Enum
from sqlalchemy.orm import declarative_base, sessionmaker, Session, relationship


DATABASE_URL = "mysql+pymysql://root:password@localhost:3306/workshop_db"
engine = create_engine(DATABASE_URL)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

class StudentStatus(str, PyEnum):
    ACTIVE = "ACTIVE"
    INACTIVE = "INACTIVE"

class WorkshopStatus(str, PyEnum):
    OPEN = "OPEN"
    CLOSED = "CLOSED"

class RegistrationStatus(str, PyEnum):
    REGISTERED = "REGISTERED"
    CANCELLED = "CANCELLED"

class Student(Base):
    __tablename__ = "students"
    id = Column(Integer, primary_key=True, index=True)
    student_code = Column(String(50), unique=True, nullable=False, index=True)
    full_name = Column(String(100), nullable=False)
    email = Column(String(100), unique=True, nullable=False)
    status = Column(Enum(StudentStatus), default=StudentStatus.ACTIVE)
    registrations = relationship("Registration", back_populates="student")

class Workshop(Base):
    __tablename__ = "workshops"
    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(150), nullable=False)
    description = Column(String(255))
    maximum_participants = Column(Integer, nullable=False)
    status = Column(Enum(WorkshopStatus), default=WorkshopStatus.OPEN)
    start_time = Column(DateTime, nullable=False)
    registrations = relationship("Registration", back_populates="workshop")

class Registration(Base):
    __tablename__ = "registrations"
    id = Column(Integer, primary_key=True, index=True)
    student_id = Column(Integer, ForeignKey("students.id"), nullable=False)
    workshop_id = Column(Integer, ForeignKey("workshops.id"), nullable=False)
    registered_at = Column(DateTime, default=datetime.utcnow)
    status = Column(Enum(RegistrationStatus), default=RegistrationStatus.REGISTERED)

    student = relationship("Student", back_populates="registrations")
    workshop = relationship("Workshop", back_populates="registrations")


Base.metadata.create_all(bind=engine)


class StudentCreate(BaseModel):
    student_code: str
    full_name: str
    email: EmailStr

class WorkshopCreate(BaseModel):
    title: str
    description: str | None = None
    maximum_participants: int
    start_time: datetime

class RegistrationCreate(BaseModel):
    student_id: int
    workshop_id: int


app = FastAPI(title="Workshop Registration System")

@app.post("/students", status_code=status.HTTP_201_CREATED)
def create_student(student: StudentCreate, db: Session = Depends(get_db)):

    if db.query(Student).filter((Student.student_code == student.student_code) | (Student.email == student.email)).first():
        raise HTTPException(status_code=400, detail="Mã sinh viên hoặc Email đã tồn tại")
    db_student = Student(**student.dict())
    db.add(db_student)
    db.commit()
    db.refresh(db_student)
    return db_student

@app.get("/students")
def get_students(db: Session = Depends(get_db)):
    return db.query(Student).all()

@app.post("/workshops", status_code=status.HTTP_201_CREATED)
def create_workshop(workshop: WorkshopCreate, db: Session = Depends(get_db)):
    db_workshop = Workshop(**workshop.dict())
    db.add(db_workshop)
    db.commit()
    db.refresh(db_workshop)
    return db_workshop

@app.get("/workshops")
def get_workshops(db: Session = Depends(get_db)):
    return db.query(Workshop).all()

@app.get("/workshops/{id}")
def get_workshop_detail(id: int, db: Session = Depends(get_db)):
    workshop = db.query(Workshop).filter(Workshop.id == id).first()
    if not workshop:
        raise HTTPException(status_code=404, detail="Không tìm thấy workshop")
    return workshop

@app.post("/registrations", status_code=status.HTTP_201_CREATED)
def register_workshop(reg: RegistrationCreate, db: Session = Depends(get_db)):

    student = db.query(Student).filter(Student.id == reg.student_id).first()
    if not student:
        raise HTTPException(status_code=404, detail="Sinh viên không tồn tại")
    if student.status == StudentStatus.INACTIVE:
        raise HTTPException(status_code=400, detail="Sinh viên không còn hoạt động")


    workshop = db.query(Workshop).filter(Workshop.id == reg.workshop_id).first()
    if not workshop:
        raise HTTPException(status_code=404, detail="Workshop không tồn tại")
    if workshop.status == WorkshopStatus.CLOSED:
        raise HTTPException(status_code=400, detail="Workshop đã đóng nhận đăng ký")
    if workshop.start_time <= datetime.utcnow():
         raise HTTPException(status_code=400, detail="Workshop đã bắt đầu, không thể đăng ký")


    dup = db.query(Registration).filter(
        Registration.student_id == reg.student_id,
        Registration.workshop_id == reg.workshop_id,
        Registration.status == RegistrationStatus.REGISTERED
    ).first()
    if dup:
        raise HTTPException(status_code=400, detail="Sinh viên đã đăng ký workshop này rồi")


    current_count = db.query(Registration).filter(
        Registration.workshop_id == reg.workshop_id,
        Registration.status == RegistrationStatus.REGISTERED
    ).count()
    if current_count >= workshop.maximum_participants:
        raise HTTPException(status_code=400, detail="Workshop đã đủ số lượng người đăng ký")


    db_reg = Registration(student_id=reg.student_id, workshop_id=reg.workshop_id)
    db.add(db_reg)
    db.commit()
    db.refresh(db_reg)
    return db_reg

@app.get("/students/{id}/workshops")
def get_workshops_by_student(id: int, db: Session = Depends(get_db)):
    student = db.query(Student).filter(Student.id == id).first()
    if not student:
        raise HTTPException(status_code=404, detail="Sinh viên không tồn tại")
    
    workshops = db.query(Workshop).join(Registration).filter(
        Registration.student_id == id,
        Registration.status == RegistrationStatus.REGISTERED
    ).all()
    return workshops

@app.get("/workshops/{id}/students")
def get_students_by_workshop(id: int, db: Session = Depends(get_db)):
    workshop = db.query(Workshop).filter(Workshop.id == id).first()
    if not workshop:
        raise HTTPException(status_code=404, detail="Workshop không tồn tại")
        
    students = db.query(Student).join(Registration).filter(
        Registration.workshop_id == id,
        Registration.status == RegistrationStatus.REGISTERED
    ).all()
    return students

@app.put("/registrations/{id}/cancel")
def cancel_registration(id: int, db: Session = Depends(get_db)):
    reg = db.query(Registration).filter(Registration.id == id).first()
    if not reg:
        raise HTTPException(status_code=404, detail="Lượt đăng ký không tồn tại")
    if reg.status == RegistrationStatus.CANCELLED:
        raise HTTPException(status_code=400, detail="Lượt đăng ký này đã được hủy trước đó")
    
    reg.status = RegistrationStatus.CANCELLED
    db.commit()
    db.refresh(reg)
    return {"message": "Hủy đăng ký thành công", "registration_id": reg.id}