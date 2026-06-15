ALTER TABLE top40_initiatives
    ADD COLUMN IF NOT EXISTS garnet_impact VARCHAR(10) DEFAULT NULL
    CHECK (garnet_impact IN ('Protect', 'Stretch'));
