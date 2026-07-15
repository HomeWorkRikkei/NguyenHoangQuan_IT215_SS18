from fastapi import FastAPI, Depends, HTTPException, status
from sqlalchemy import create_engine, Column, Integer, String, ForeignKey
from sqlalchemy.orm import declarative_base, sessionmaker, Session, relationship

DATABASE_URL = "mysql+pymysql://user:password@localhost:3306/db_name"
engine = create_engine(DATABASE_URL)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

class Student(Base):
    __tablename__ = "students"
    id = Column(Integer, primary_key=True, index=True)
    full_name = Column(String(100), nullable=False)
    email = Column(String(100), unique=True, nullable=False)
    status = Column(String(20), default="ACTIVE")  # ACTIVE hoặc INACTIVE
    enrollments = relationship("Enrollment", back_populates="student")

class Course(Base):
    __tablename__ = "courses"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), nullable=False)
    status = Column(String(20), default="OPEN")  # OPEN hoặc CLOSED
    enrollments = relationship("Enrollment", back_populates="course")

class Enrollment(Base):
    __tablename__ = "enrollments"
    id = Column(Integer, primary_key=True, index=True)
    student_id = Column(Integer, ForeignKey("students.id"), nullable=False)
    course_id = Column(Integer, ForeignKey("courses.id"), nullable=False)
    status = Column(String(20), default="STUDYING")  # STUDYING, COMPLETED, CANCELLED

    student = relationship("Student", back_populates="enrollments")
    course = relationship("Course", back_populates="enrollments")

app = FastAPI()

@app.get("/courses/{course_id}/students")
def get_students_by_course(course_id: int, db: Session = Depends(get_db)):
    # Bước 1: Kiểm tra khóa học có tồn tại hay không
    course = db.query(Course).filter(Course.id == course_id).first()
    if not course:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, 
            detail="Khóa học không tồn tại"
        )
    
    students = (
        db.query(Student)
        .join(Enrollment, Student.id == Enrollment.student_id)
        .filter(
            Enrollment.course_id == course_id,
            Enrollment.status.in_(["STUDYING", "COMPLETED"]),
            Student.status == "ACTIVE"
        )
        .distinct()  # Loại bỏ sinh viên trùng lặp
        .order_by(Student.full_name.asc())
        .all()
    )
    
    return {
        "course_id": course.id,
        "course_name": course.name,
        "total_students": len(students),
        "students": [
            {
                "id": s.id,
                "full_name": s.full_name,
                "email": s.email
            } for s in students
        ]
    }