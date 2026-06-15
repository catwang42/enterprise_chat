-- Create cities table for caching city data
-- This avoids querying ocd_adw.d_city repeatedly for the dropdown filter

CREATE TABLE IF NOT EXISTS cities (
    id SERIAL PRIMARY KEY,
    city_name VARCHAR(255) NOT NULL,
    country_code VARCHAR(10) NOT NULL,
    country_name VARCHAR(255),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Create indexes for fast lookups
CREATE INDEX IF NOT EXISTS idx_cities_city_name ON cities(city_name);
CREATE INDEX IF NOT EXISTS idx_cities_country_code ON cities(country_code);
CREATE INDEX IF NOT EXISTS idx_cities_city_country ON cities(city_name, country_code);

-- Add unique constraint to prevent duplicates
CREATE UNIQUE INDEX IF NOT EXISTS idx_cities_unique ON cities(city_name, country_code);

-- Add comments
COMMENT ON TABLE cities IS 'Cached city data for dropdown filters to avoid repeated queries to ocd_adw.d_city';
COMMENT ON COLUMN cities.city_name IS 'Name of the city';
COMMENT ON COLUMN cities.country_code IS 'ISO country code (e.g., SG, MY, ID)';
COMMENT ON COLUMN cities.country_name IS 'Full country name for display purposes';
