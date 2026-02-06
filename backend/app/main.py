from __future__ import annotations

import tempfile
from datetime import datetime
from typing import Literal
from uuid import UUID

from fastapi import Depends, FastAPI, File, Header, HTTPException, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import MovieStatus, Showtime, User
from app.post_ingestion_processing import upload_csv as process_csv_upload

Status = Literal["active", "inactive", "archived"]
MovieStatusLiteral = Literal["approved", "draft", "flagged", "needs_review"]


def require_admin(user_id: UUID, db: Session) -> User:
    """
    Check if a user exists and has admin privileges.
    
    Args:
        user_id: UUID of the user to check.
        db: Database session.
        
    Returns:
        The User object if they are an admin.
        
    Raises:
        HTTPException 404: If the user is not found.
        HTTPException 403: If the user is not an admin.
    """
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    
    if not user.admin:
        raise HTTPException(
            status_code=403,
            detail="Permission denied. Admin privileges required."
        )
    
    return user


class HealthResponse(BaseModel):
    status: str = "ok"
    timestamp: datetime


class ShowtimeStatusUpdate(BaseModel):
    showtime_id: str = Field(..., min_length=1)
    status: Status


class MovieStatusUpdate(BaseModel):
    movie_status: MovieStatusLiteral


class CSVUploadResponse(BaseModel):
    movies_inserted: int
    theaters_inserted: int
    showtimes_inserted: int


class ShowtimeWithTheater(BaseModel):
    id: UUID
    movie_id: UUID
    theater_id: UUID
    theater_name: str
    auditorium: str
    start_time: datetime
    end_time: datetime
    last_updated: datetime | None

    class Config:
        from_attributes = True


app = FastAPI(
    title="Scope Backend Assessment API",
    version="0.1.0",
    description="Minimal FastAPI scaffold for the backend assessment.",
)


@app.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    return HealthResponse(timestamp=datetime.utcnow())


@app.post("/upload_csv", response_model=CSVUploadResponse)
def upload_csv(
    file: UploadFile = File(...),
    user_id: UUID = Header(..., alias="X-User-ID"),
    db: Session = Depends(get_db),
) -> CSVUploadResponse:
    """
    Upload a CSV file containing showtime data.
    
    Requires admin privileges. Pass the user ID in the X-User-ID header.
    
    The CSV must contain the following columns:
    - theater_name
    - movie_title
    - auditorium
    - start_time
    - end_time
    - language
    - format
    - rating
    - last_updated
    
    Raises:
        403: If the user is not an admin.
        404: If the user is not found.
    """
    # Check admin privileges
    require_admin(user_id, db)
    
    # Save uploaded file to a temporary location
    with tempfile.NamedTemporaryFile(mode="wb", suffix=".csv", delete=False) as tmp:
        content = file.file.read()
        tmp.write(content)
        tmp_path = tmp.name
    
    try:
        result = process_csv_upload(tmp_path, db, normalize=True)
        return CSVUploadResponse(**result)
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.get("/users/{user_id}/showtimes", response_model=list[ShowtimeWithTheater])
def get_relevant_theater_showtimes(
    user_id: UUID,
    db: Session = Depends(get_db),
) -> list[ShowtimeWithTheater]:
    """
    Get all showtimes for theaters associated with a user.
    
    Returns showtimes with the theater name appended to each record.
    """
    # Get the user
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    
    # Get theaters associated with the user
    theaters = user.theaters
    if not theaters:
        return []
    
    # Get theater IDs
    theater_ids = [theater.id for theater in theaters]
    
    # Query all showtimes for these theaters
    showtimes = db.query(Showtime).filter(Showtime.theater_id.in_(theater_ids)).all()
    
    # Build response with theater name appended
    result = []
    theater_name_lookup = {theater.id: theater.name for theater in theaters}
    
    for showtime in showtimes:
        result.append(
            ShowtimeWithTheater(
                id=showtime.id,
                movie_id=showtime.movie_id,
                theater_id=showtime.theater_id,
                theater_name=theater_name_lookup[showtime.theater_id],
                auditorium=showtime.auditorium,
                start_time=showtime.start_time,
                end_time=showtime.end_time,
                last_updated=showtime.last_updated,
            )
        )
    
    return result


# Mapping from string values to MovieStatus enum
MOVIE_STATUS_MAPPING = {
    "approved": MovieStatus.APPROVED,
    "draft": MovieStatus.DRAFT,
    "flagged": MovieStatus.FLAGGED,
    "needs_review": MovieStatus.NEEDS_REVIEW,
}


class ShowtimeResponse(BaseModel):
    id: UUID
    movie_id: UUID
    theater_id: UUID
    auditorium: str
    start_time: datetime
    end_time: datetime
    last_updated: datetime | None
    movie_status: str

    class Config:
        from_attributes = True


@app.patch("/showtimes/{showtime_id}/movie_status", response_model=ShowtimeResponse)
def update_showtime_movie_status(
    showtime_id: UUID,
    update: MovieStatusUpdate,
    user_id: UUID = Header(..., alias="X-User-ID"),
    db: Session = Depends(get_db),
) -> ShowtimeResponse:
    """
    Update the movie_status of a showtime.
    
    Requires admin privileges. Pass the user ID in the X-User-ID header.
    
    Args:
        showtime_id: UUID of the showtime to update.
        update: Request body containing the new movie_status value.
        
    Returns:
        The updated showtime record.
        
    Raises:
        403: If the user is not an admin.
        404: If the showtime or user is not found.
        400: If the movie_status value is invalid.
    """
    # Check admin privileges
    require_admin(user_id, db)
    
    # Find the showtime
    showtime = db.query(Showtime).filter(Showtime.id == showtime_id).first()
    if not showtime:
        raise HTTPException(status_code=404, detail="Showtime not found")
    
    # Get the MovieStatus enum value
    new_status = MOVIE_STATUS_MAPPING.get(update.movie_status)
    if new_status is None:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid movie_status. Must be one of: {list(MOVIE_STATUS_MAPPING.keys())}"
        )
    
    # Update the showtime
    showtime.movie_status = new_status
    showtime.last_updated = datetime.utcnow()
    
    db.commit()
    db.refresh(showtime)
    
    return ShowtimeResponse(
        id=showtime.id,
        movie_id=showtime.movie_id,
        theater_id=showtime.theater_id,
        auditorium=showtime.auditorium,
        start_time=showtime.start_time,
        end_time=showtime.end_time,
        last_updated=showtime.last_updated,
        movie_status=showtime.movie_status.value,
    )
