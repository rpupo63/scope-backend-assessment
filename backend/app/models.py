from __future__ import annotations

import enum
import uuid

from sqlalchemy import Boolean, Column, DateTime, Enum, ForeignKey, String, Table
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import DeclarativeBase, relationship


class MovieFormat(enum.Enum):
    TWO_D = "2D"
    THREE_D = "3D"
    IMAX = "IMAX"


class MovieRating(enum.Enum):
    PG = "PG"
    PG_13 = "PG-13"
    R = "R"


class MovieStatus(enum.Enum):
    APPROVED = "approved"
    DRAFT = "draft"
    FLAGGED = "flagged"
    NEEDS_REVIEW = "needs_review"


class Base(DeclarativeBase):
    pass


user_theater = Table(
    "user_theater",
    Base.metadata,
    Column("id", UUID(as_uuid=True), primary_key=True, default=uuid.uuid4),
    Column("user_id", UUID(as_uuid=True), ForeignKey("users.id"), nullable=False),
    Column("theater_id", UUID(as_uuid=True), ForeignKey("theaters.id"), nullable=False),
)


class User(Base):
    __tablename__ = "users"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    admin = Column(Boolean, default=False, nullable=False)
    name = Column(String, nullable=False)

    theaters = relationship("Theater", secondary=user_theater, back_populates="users")


class Theater(Base):
    __tablename__ = "theaters"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name = Column(String, nullable=False)

    users = relationship("User", secondary=user_theater, back_populates="theaters")
    showtimes = relationship("Showtime", back_populates="theater")


class Movie(Base):
    __tablename__ = "movies"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name = Column(String, nullable=False)
    language = Column(String, default="EN", nullable=False)
    format = Column(Enum(MovieFormat), nullable=False)
    rating = Column(Enum(MovieRating), nullable=False)

    showtimes = relationship("Showtime", back_populates="movie")


class Showtime(Base):
    __tablename__ = "showtimes"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    movie_id = Column(UUID(as_uuid=True), ForeignKey("movies.id"), nullable=False)
    theater_id = Column(UUID(as_uuid=True), ForeignKey("theaters.id"), nullable=False)
    auditorium = Column(String, nullable=False)
    last_updated = Column(DateTime, nullable=True)
    start_time = Column(DateTime, nullable=False)
    end_time = Column(DateTime, nullable=False)
    movie_status = Column(Enum(MovieStatus), default=MovieStatus.NEEDS_REVIEW, nullable=False)

    movie = relationship("Movie", back_populates="showtimes")
    theater = relationship("Theater", back_populates="showtimes")
