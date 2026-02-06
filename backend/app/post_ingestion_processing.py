"""
Post-ingestion processing functions for inserting data into the database.
"""
from __future__ import annotations

import uuid
from datetime import datetime
from io import StringIO
from pathlib import Path
from typing import TYPE_CHECKING, Union

import pandas as pd
from sqlalchemy.orm import Session

from app.csv_ingestion import ingest_csv
from app.models import Movie, MovieFormat, MovieRating, Showtime, Theater

if TYPE_CHECKING:
    from sqlalchemy.orm import Session


# Mapping from normalized format strings to MovieFormat enum
FORMAT_TO_ENUM = {
    "2D": MovieFormat.TWO_D,
    "3D": MovieFormat.THREE_D,
    "IMAX": MovieFormat.IMAX,
    "IMAX 3D": MovieFormat.IMAX,
    "DOLBY": MovieFormat.TWO_D,
    "4DX": MovieFormat.TWO_D,
    "SCREENX": MovieFormat.TWO_D,
    "D-BOX": MovieFormat.TWO_D,
    "RPX": MovieFormat.TWO_D,
    "PRIME": MovieFormat.TWO_D,
}

# Mapping from normalized rating strings to MovieRating enum
RATING_TO_ENUM = {
    "G": MovieRating.PG,
    "PG": MovieRating.PG,
    "PG-13": MovieRating.PG_13,
    "R": MovieRating.R,
    "NC-17": MovieRating.R,
    "NR": MovieRating.PG,
    "UR": MovieRating.PG,
}


def get_movie_format_enum(format_str: str) -> MovieFormat:
    """
    Convert a format string to MovieFormat enum.
    
    Args:
        format_str: Normalized format string (e.g., "2D", "3D", "IMAX").
        
    Returns:
        MovieFormat enum value.
    """
    return FORMAT_TO_ENUM.get(format_str, MovieFormat.TWO_D)


def get_movie_rating_enum(rating_str: str) -> MovieRating:
    """
    Convert a rating string to MovieRating enum.
    
    Args:
        rating_str: Normalized rating string (e.g., "PG", "PG-13", "R").
        
    Returns:
        MovieRating enum value.
    """
    return RATING_TO_ENUM.get(rating_str, MovieRating.PG)


def insert_movies_from_dataframe(df: pd.DataFrame, session: Session) -> list[Movie]:
    """
    Insert unique movies from a DataFrame into the database.
    
    This function extracts movie information from the DataFrame (typically
    returned by ingest_csv) and inserts new movies into the database.
    Before inserting, each movie name is checked against the database
    to prevent duplicates. New movies are assigned a generated UUID.
    
    Args:
        df: DataFrame containing at least 'movie_title' column.
            Optionally includes 'language', 'format', and 'rating' columns.
        session: SQLAlchemy database session.
        
    Returns:
        List of Movie objects that were newly inserted.
        
    Note:
        - Each movie name is checked against the database before insertion.
        - A new UUID is generated for each brand new movie.
        - Movie titles are compared case-sensitively for uniqueness.
        - If multiple rows have the same movie_title, the first occurrence's
          metadata (language, format, rating) is used.
    """
    if df.empty:
        return []
    
    # Get unique movies with their first occurrence metadata
    # Group by movie_title and take the first row for each movie
    unique_movies_df = df.drop_duplicates(subset=["movie_title"], keep="first")
    
    # Query existing movie names from the database
    existing_movie_names = {
        movie.name for movie in session.query(Movie.name).all()
    }
    
    inserted_movies = []
    
    for _, row in unique_movies_df.iterrows():
        movie_title = row["movie_title"]
        
        # Skip if movie_title is empty
        if not movie_title:
            continue
        
        # Check database for existing movie with this name
        existing_movie = session.query(Movie).filter(Movie.name == movie_title).first()
        
        # Skip if movie already exists in database
        if existing_movie is not None:
            continue
        
        # Also skip if we've already processed this title in this batch
        if movie_title in existing_movie_names:
            continue
        
        # Extract metadata with defaults
        language = row.get("language", "EN") if "language" in df.columns else "EN"
        format_str = row.get("format", "2D") if "format" in df.columns else "2D"
        rating_str = row.get("rating", "PG") if "rating" in df.columns else "PG"
        
        # Handle NaN values
        if pd.isna(language):
            language = "EN"
        if pd.isna(format_str):
            format_str = "2D"
        if pd.isna(rating_str):
            rating_str = "PG"
        
        # Generate a new UUID for this brand new movie
        movie_id = uuid.uuid4()
        
        # Create new movie with generated UUID
        movie = Movie(
            id=movie_id,
            name=movie_title,
            language=str(language),
            format=get_movie_format_enum(str(format_str)),
            rating=get_movie_rating_enum(str(rating_str)),
        )
        
        session.add(movie)
        inserted_movies.append(movie)
        
        # Add to existing names set to prevent duplicates within the same batch
        existing_movie_names.add(movie_title)
    
    # Commit all insertions
    session.commit()
    
    return inserted_movies


def insert_theaters_from_dataframe(df: pd.DataFrame, session: Session) -> list[Theater]:
    """
    Insert unique theaters from a DataFrame into the database.
    
    This function extracts theater information from the DataFrame (typically
    returned by ingest_csv) and inserts new theaters into the database.
    Before inserting, each theater name is checked against the database
    to prevent duplicates. New theaters are assigned a generated UUID.
    
    Args:
        df: DataFrame containing at least 'theater_name' column.
        session: SQLAlchemy database session.
        
    Returns:
        List of Theater objects that were newly inserted.
        
    Note:
        - Each theater name is checked against the database before insertion.
        - A new UUID is generated for each brand new theater.
        - Theater names are compared case-sensitively for uniqueness.
    """
    if df.empty:
        return []
    
    # Get unique theater names
    unique_theaters_df = df.drop_duplicates(subset=["theater_name"], keep="first")
    
    # Query existing theater names from the database
    existing_theater_names = {
        theater.name for theater in session.query(Theater.name).all()
    }
    
    inserted_theaters = []
    
    for _, row in unique_theaters_df.iterrows():
        theater_name = row["theater_name"]
        
        # Skip if theater_name is empty
        if not theater_name:
            continue
        
        # Check database for existing theater with this name
        existing_theater = session.query(Theater).filter(Theater.name == theater_name).first()
        
        # Skip if theater already exists in database
        if existing_theater is not None:
            continue
        
        # Also skip if we've already processed this name in this batch
        if theater_name in existing_theater_names:
            continue
        
        # Generate a new UUID for this brand new theater
        theater_id = uuid.uuid4()
        
        # Create new theater with generated UUID
        theater = Theater(
            id=theater_id,
            name=theater_name,
        )
        
        session.add(theater)
        inserted_theaters.append(theater)
        
        # Add to existing names set to prevent duplicates within the same batch
        existing_theater_names.add(theater_name)
    
    # Commit all insertions
    session.commit()
    
    return inserted_theaters


def insert_showtimes_from_dataframe(df: pd.DataFrame, session: Session) -> list[Showtime]:
    """
    Insert showtimes from a DataFrame into the database.
    
    This function first ensures all movies and theaters from the DataFrame
    exist in the database by calling their respective insertion functions.
    Then it creates showtime records linking movies to theaters with
    scheduling information.
    
    Args:
        df: DataFrame containing columns: 'movie_title', 'theater_name',
            'auditorium', 'start_time', 'end_time'.
        session: SQLAlchemy database session.
        
    Returns:
        List of Showtime objects that were inserted.
        
    Note:
        - Movies and theaters are inserted first if they don't exist.
        - last_updated is set to the current datetime for all showtimes.
        - Each row in the DataFrame creates a new showtime record.
    """
    if df.empty:
        return []
    
    # First, insert any new movies and theaters
    insert_movies_from_dataframe(df, session)
    insert_theaters_from_dataframe(df, session)
    
    # Build lookup dictionaries for movie and theater IDs
    movie_id_lookup = {
        movie.name: movie.id
        for movie in session.query(Movie).all()
    }
    
    theater_id_lookup = {
        theater.name: theater.id
        for theater in session.query(Theater).all()
    }
    
    inserted_showtimes = []
    
    for _, row in df.iterrows():
        movie_title = row["movie_title"]
        theater_name = row["theater_name"]
        
        # Skip if movie or theater name is empty
        if not movie_title or not theater_name:
            continue
        
        # Get movie and theater IDs
        movie_id = movie_id_lookup.get(movie_title)
        theater_id = theater_id_lookup.get(theater_name)
        
        # Skip if we couldn't find the movie or theater
        if movie_id is None or theater_id is None:
            continue
        
        # Extract showtime fields
        auditorium = row.get("auditorium", "") if "auditorium" in df.columns else ""
        start_time = row.get("start_time") if "start_time" in df.columns else None
        end_time = row.get("end_time") if "end_time" in df.columns else None
        
        # Skip if required time fields are missing
        if pd.isna(start_time) or pd.isna(end_time):
            continue
        
        # Generate a new UUID for this showtime
        showtime_id = uuid.uuid4()
        
        # Create new showtime with last_updated set to now
        showtime = Showtime(
            id=showtime_id,
            movie_id=movie_id,
            theater_id=theater_id,
            auditorium=str(auditorium) if not pd.isna(auditorium) else "",
            start_time=start_time,
            end_time=end_time,
            last_updated=datetime.now(),
        )
        
        session.add(showtime)
        inserted_showtimes.append(showtime)
    
    # Commit all insertions
    session.commit()
    
    return inserted_showtimes


def upload_csv(file_path: Union[str, Path], session: Session, normalize: bool = True) -> dict:
    """
    Upload and process a CSV file, inserting movies, theaters, and showtimes.
    
    This is a convenience function that combines CSV ingestion with database
    insertion. It reads the CSV file, optionally normalizes the data, and
    inserts all records into the database.
    
    Args:
        file_path: Path to the CSV file to process.
        session: SQLAlchemy database session.
        normalize: If True, apply normalization to CSV data before insertion.
        
    Returns:
        Dictionary containing counts of inserted records:
        - movies_inserted: Number of new movies inserted
        - theaters_inserted: Number of new theaters inserted
        - showtimes_inserted: Number of new showtimes inserted
        
    Raises:
        FileNotFoundError: If the CSV file does not exist.
        ValueError: If the CSV is missing required columns.
    """
    # Ingest and optionally normalize the CSV data
    df = ingest_csv(file_path, normalize=normalize)
    
    # Insert movies and theaters first
    inserted_movies = insert_movies_from_dataframe(df, session)
    inserted_theaters = insert_theaters_from_dataframe(df, session)
    
    # Insert showtimes (this also handles any movies/theaters that might have been missed)
    inserted_showtimes = insert_showtimes_from_dataframe(df, session)
    
    return {
        "movies_inserted": len(inserted_movies),
        "theaters_inserted": len(inserted_theaters),
        "showtimes_inserted": len(inserted_showtimes),
    }
