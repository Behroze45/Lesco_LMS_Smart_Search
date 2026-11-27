
from sqlalchemy import Column, Date, ForeignKey, Integer, String
from sqlalchemy.orm import relationship

from app.database.connection import Base


class Case(Base):
    __tablename__ = "cases"

    id = Column(Integer, primary_key=True, index=True)
    case_number = Column(String, unique=True, index=True)
    title = Column(String, index=True)
    category = Column(String)
    status = Column(String, index=True)
    court_name = Column(String)
    filing_date = Column(Date)
    next_hearing = Column(Date)
    advocate_id = Column(Integer, ForeignKey("advocates.id"))

    advocate = relationship("Advocate", back_populates="cases")


class Advocate(Base):
    __tablename__ = "advocates"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, index=True)
    enrollment_number = Column(String, unique=True)
    contact = Column(String)

    cases = relationship("Case", back_populates="advocate")


class Consumer(Base):
    __tablename__ = "consumers"

    id = Column(Integer, primary_key=True, index=True)
    reference_number = Column(String, unique=True, index=True)
    consumer_name = Column(String, index=True)
    billing_status = Column(String)
    outstanding_amount = Column(Integer)
    meter_reading = Column(Integer)
