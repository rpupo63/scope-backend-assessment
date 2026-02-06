import pandas as pd
import re
from datetime import datetime
from pathlib import Path
from typing import Optional, Union


EXPECTED_COLUMNS = [
    "theater_name",
    "movie_title",
    "auditorium",
    "start_time",
    "end_time",
    "language",
    "format",
    "rating",
    "last_updated",
]

# Mapping of language variations to normalized codes
LANGUAGE_MAPPING = {
    "en": "EN",
    "eng": "EN",
    "english": "EN",
    "es": "ES",
    "esp": "ES",
    "spanish": "ES",
    "español": "ES",
    "fr": "FR",
    "fra": "FR",
    "french": "FR",
    "français": "FR",
    "de": "DE",
    "deu": "DE",
    "german": "DE",
    "deutsch": "DE",
    "ja": "JA",
    "jpn": "JA",
    "japanese": "JA",
    "ko": "KO",
    "kor": "KO",
    "korean": "KO",
    "zh": "ZH",
    "chi": "ZH",
    "chinese": "ZH",
    "pt": "PT",
    "por": "PT",
    "portuguese": "PT",
    "it": "IT",
    "ita": "IT",
    "italian": "IT",
}

# Mapping of format variations to normalized formats
FORMAT_MAPPING = {
    "2d": "2D",
    "standard": "2D",
    "digital": "2D",
    "3d": "3D",
    "reald": "3D",
    "reald 3d": "3D",
    "imax": "IMAX",
    "imax 2d": "IMAX",
    "imax 3d": "IMAX 3D",
    "dolby": "DOLBY",
    "dolby cinema": "DOLBY",
    "dolby atmos": "DOLBY",
    "4dx": "4DX",
    "screenx": "SCREENX",
    "dbox": "D-BOX",
    "d-box": "D-BOX",
    "rpx": "RPX",
    "prime": "PRIME",
}

# Valid MPAA ratings
VALID_RATINGS = {"G", "PG", "PG-13", "R", "NC-17", "NR", "UR"}

# Mapping of auditorium word numbers to digits
AUDITORIUM_WORD_TO_NUM = {
    "one": "1",
    "two": "2",
    "three": "3",
    "four": "4",
    "five": "5",
    "six": "6",
    "seven": "7",
    "eight": "8",
    "nine": "9",
    "ten": "10",
}


def normalize_theater_name(value: str) -> str:
    """
    Normalize theater name by stripping whitespace and normalizing internal spacing.

    Args:
        value: Raw theater name string.

    Returns:
        Normalized theater name with consistent spacing.
    """
    if pd.isna(value):
        return ""
    
    # Strip leading/trailing whitespace
    value = str(value).strip()
    
    # Normalize multiple internal spaces to single space
    value = re.sub(r"\s+", " ", value)
    
    return value


def normalize_movie_title(value: str) -> str:
    """
    Normalize movie title by removing special characters, removing spaces,
    and converting numbers 1-10 to their word form.

    Args:
        value: Raw movie title string.

    Returns:
        Normalized movie title.
    """
    if pd.isna(value):
        return ""
    
    value = str(value).strip()
    
    # Mapping of numbers 1-10 to their word form
    number_to_word = {
        "1": "one",
        "2": "two",
        "3": "three",
        "4": "four",
        "5": "five",
        "6": "six",
        "7": "seven",
        "8": "eight",
        "9": "nine",
        "10": "ten",
    }
    
    # Convert numbers 1-10 to word form (process 10 first to avoid partial matches)
    for num, word in sorted(number_to_word.items(), key=lambda x: -len(x[0])):
        value = value.replace(num, word)
    
    # Remove all special characters (keep only letters and numbers)
    value = re.sub(r"[^a-zA-Z0-9]", "", value)
    
    return value


def normalize_auditorium(value: str) -> str:
    """
    Normalize auditorium names to a consistent format: "Auditorium N".
    Handles variations like "Aud 1", "Auditorium One", "Auditorium 1 (Laser)", etc.

    Args:
        value: Raw auditorium string.

    Returns:
        Normalized auditorium string in format "Auditorium N" or 
        "Auditorium N (suffix)" if extra info present.
    """
    if pd.isna(value):
        return ""
    
    value = str(value).strip()
    
    # Extract any parenthetical suffix (e.g., "(Laser)")
    suffix_match = re.search(r"\(([^)]+)\)", value)
    suffix = f" ({suffix_match.group(1)})" if suffix_match else ""
    
    # Remove parenthetical content for processing
    base_value = re.sub(r"\([^)]+\)", "", value).strip()
    
    # Normalize "Aud" to "Auditorium"
    base_value = re.sub(r"^Aud\b", "Auditorium", base_value, flags=re.IGNORECASE)
    
    # Convert word numbers to digits
    for word, digit in AUDITORIUM_WORD_TO_NUM.items():
        pattern = rf"\b{word}\b"
        base_value = re.sub(pattern, digit, base_value, flags=re.IGNORECASE)
    
    # Extract the number
    num_match = re.search(r"\d+", base_value)
    if num_match:
        number = num_match.group()
        return f"Auditorium {number}{suffix}"
    
    # If no number found, return cleaned value
    return base_value + suffix


def normalize_datetime(value: str) -> Optional[datetime]:
    """
    Normalize datetime strings from various formats to a datetime object.
    Handles ISO 8601, common US/EU date formats, and timestamps.

    Args:
        value: Raw datetime string.

    Returns:
        datetime object or None if parsing fails.
    """
    if pd.isna(value) or not value:
        return None
    
    value = str(value).strip()
    
    # List of common datetime formats to try
    formats = [
        "%Y-%m-%dT%H:%M:%SZ",       # ISO 8601 with Z
        "%Y-%m-%dT%H:%M:%S%z",      # ISO 8601 with timezone
        "%Y-%m-%dT%H:%M:%S",        # ISO 8601 without timezone
        "%Y-%m-%d %H:%M:%S",        # Standard datetime
        "%Y-%m-%d",                  # Date only
        "%m/%d/%Y %H:%M:%S",        # US format with time
        "%m/%d/%Y %I:%M:%S %p",     # US format with 12-hour time
        "%m/%d/%Y %H:%M",           # US format with time (no seconds)
        "%m/%d/%Y",                  # US date only
        "%d/%m/%Y %H:%M:%S",        # EU format with time
        "%d/%m/%Y",                  # EU date only
        "%m-%d-%Y %H:%M:%S",        # US format with dashes
        "%m-%d-%Y",                  # US date with dashes
        "%d-%m-%Y %H:%M:%S",        # EU format with dashes
        "%d-%m-%Y",                  # EU date with dashes
    ]
    
    for fmt in formats:
        try:
            return datetime.strptime(value, fmt)
        except ValueError:
            continue
    
    # Try pandas as a fallback for more exotic formats
    try:
        return pd.to_datetime(value).to_pydatetime()
    except Exception:
        return None


def normalize_start_time(value: str) -> Optional[datetime]:
    """
    Normalize start time to a datetime object.

    Args:
        value: Raw start time string.

    Returns:
        datetime object or None if parsing fails.
    """
    return normalize_datetime(value)


def normalize_end_time(value: str) -> Optional[datetime]:
    """
    Normalize end time to a datetime object.

    Args:
        value: Raw end time string.

    Returns:
        datetime object or None if parsing fails.
    """
    return normalize_datetime(value)


def normalize_language(value: str) -> str:
    """
    Normalize language codes to standard ISO 639-1 uppercase format.
    Handles variations like "English", "en", "ENG", etc.

    Args:
        value: Raw language string.

    Returns:
        Normalized two-letter uppercase language code.
    """
    if pd.isna(value):
        return ""
    
    value = str(value).strip().lower()
    
    # Look up in mapping, or uppercase the original if not found
    return LANGUAGE_MAPPING.get(value, value.upper()[:2])


def normalize_format(value: str) -> str:
    """
    Normalize movie format to standard uppercase format.
    Handles variations like "imax", "3d", "dolby cinema", etc.

    Args:
        value: Raw format string.

    Returns:
        Normalized format string (e.g., "2D", "3D", "IMAX").
    """
    if pd.isna(value):
        return "2D"  # Default to standard 2D
    
    value = str(value).strip().lower()
    
    # Look up in mapping, or uppercase the original if not found
    return FORMAT_MAPPING.get(value, value.upper())


def normalize_rating(value: str) -> str:
    """
    Normalize movie rating to standard MPAA format.
    Handles variations in spacing and casing.

    Args:
        value: Raw rating string.

    Returns:
        Normalized MPAA rating (e.g., "PG-13", "R", "PG").
    """
    if pd.isna(value):
        return "NR"  # Not Rated
    
    value = str(value).strip().upper()
    
    # Remove spaces (e.g., "PG 13" -> "PG13")
    value = value.replace(" ", "")
    
    # Add hyphen if missing (e.g., "PG13" -> "PG-13", "NC17" -> "NC-17")
    if value == "PG13":
        value = "PG-13"
    elif value == "NC17":
        value = "NC-17"
    
    # Validate against known ratings
    if value in VALID_RATINGS:
        return value
    
    # Return as-is if not recognized (could be international rating)
    return value


def normalize_last_updated(value: str) -> Optional[datetime]:
    """
    Normalize last_updated timestamp to a datetime object.

    Args:
        value: Raw timestamp string.

    Returns:
        datetime object or None if parsing fails.
    """
    return normalize_datetime(value)


def normalize_dataframe(df: pd.DataFrame) -> pd.DataFrame:
    """
    Apply all normalization functions to a DataFrame.

    Args:
        df: DataFrame with raw CSV data.

    Returns:
        DataFrame with all columns normalized.
    """
    df = df.copy()
    
    df["theater_name"] = df["theater_name"].apply(normalize_theater_name)
    df["movie_title"] = df["movie_title"].apply(normalize_movie_title)
    df["auditorium"] = df["auditorium"].apply(normalize_auditorium)
    df["start_time"] = df["start_time"].apply(normalize_start_time)
    df["end_time"] = df["end_time"].apply(normalize_end_time)
    df["language"] = df["language"].apply(normalize_language)
    df["format"] = df["format"].apply(normalize_format)
    df["rating"] = df["rating"].apply(normalize_rating)
    df["last_updated"] = df["last_updated"].apply(normalize_last_updated)
    
    return df


def ingest_csv(file_path: Union[str, Path], normalize: bool = False) -> pd.DataFrame:
    """
    Ingest a CSV file and return a pandas DataFrame with the expected column headers.

    Args:
        file_path: Path to the CSV file to ingest.
        normalize: If True, apply normalization to all columns.

    Returns:
        pd.DataFrame: DataFrame containing the CSV data with columns:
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
        FileNotFoundError: If the specified file does not exist.
        ValueError: If the CSV does not contain the expected columns.
    """
    file_path = Path(file_path)

    if not file_path.exists():
        raise FileNotFoundError(f"CSV file not found: {file_path}")

    df = pd.read_csv(file_path)

    # Validate that all expected columns are present
    missing_columns = set(EXPECTED_COLUMNS) - set(df.columns)
    if missing_columns:
        raise ValueError(f"CSV is missing required columns: {missing_columns}")

    # Select only the expected columns in the correct order
    df = df[EXPECTED_COLUMNS]

    if normalize:
        df = normalize_dataframe(df)

    return df
