"""Add optional geocoding metadata without replacing existing location columns.

The intake table already has latitude/longitude. The contact table already
has preferred_search_latitude/preferred_search_longitude. This migration only
adds status/provenance needed to distinguish valid and missing coordinates.
"""
import database

ALTERS = (
    """
    ALTER TABLE patient_intake_information
      ADD COLUMN IF NOT EXISTS geocode_home_status varchar(24),
      ADD COLUMN IF NOT EXISTS geocode_home_provider varchar(24),
      ADD COLUMN IF NOT EXISTS geocode_home_accuracy varchar(60),
      ADD COLUMN IF NOT EXISTS geocode_home_updated_at timestamptz
    """,
    """
    ALTER TABLE user_database_information
      ADD COLUMN IF NOT EXISTS location_geocoding_consent boolean NOT NULL DEFAULT false,
      ADD COLUMN IF NOT EXISTS preferred_geocode_status varchar(24),
      ADD COLUMN IF NOT EXISTS preferred_geocode_provider varchar(24),
      ADD COLUMN IF NOT EXISTS preferred_geocode_accuracy varchar(60),
      ADD COLUMN IF NOT EXISTS preferred_geocode_updated_at timestamptz
    """,
)


def migrate():
    with database.get_connection() as conn:
        with conn.cursor() as cursor:
            cursor.execute("SET LOCAL lock_timeout = '5s'")
            for statement in ALTERS:
                cursor.execute(statement)


if __name__ == "__main__" and database.is_configured():
    migrate()
