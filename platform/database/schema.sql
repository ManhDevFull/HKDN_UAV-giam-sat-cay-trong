-- AgriScan Platform - Reference Spatial Schema (PostgreSQL 16 + PostGIS 3.4)
-- SRID: EPSG:4326 (WGS 84)

CREATE EXTENSION IF NOT EXISTS postgis;
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- 1. Vùng trồng (plots)
CREATE TABLE IF NOT EXISTS plots (
    id          UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    name        VARCHAR(150) NOT NULL,
    crop_type   VARCHAR(100) NOT NULL,
    owner_name  VARCHAR(150),
    boundary    GEOMETRY(POLYGON, 4326) NOT NULL,
    area_m2     DOUBLE PRECISION,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_plots_boundary ON plots USING GIST (boundary);

-- 2. Đợt khảo sát (surveys)
CREATE TABLE IF NOT EXISTS surveys (
    id                  UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    plot_id             UUID NOT NULL REFERENCES plots(id) ON DELETE RESTRICT,
    survey_code         VARCHAR(100) UNIQUE NOT NULL,
    started_at          TIMESTAMPTZ NOT NULL,
    ended_at            TIMESTAMPTZ,
    acquisition_method  VARCHAR(30) CHECK (acquisition_method IN ('handheld', 'pole', 'fixed', 'drone')),
    operator            VARCHAR(150),
    camera_model        VARCHAR(100),
    camera_filter       VARCHAR(50),
    processing_status   VARCHAR(30) NOT NULL DEFAULT 'PENDING'
                        CHECK (processing_status IN ('PENDING', 'PROCESSING', 'COMPLETED', 'FAILED')),
    metadata_path       TEXT,
    orthomosaic_path    TEXT,
    ortho_preview_path  TEXT,
    ndvi_path           TEXT,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_surveys_plot_id ON surveys (plot_id);

-- 3. Đơn vị phân tích không gian (analysis_units)
CREATE TABLE IF NOT EXISTS analysis_units (
    id            UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    plot_id       UUID NOT NULL REFERENCES plots(id) ON DELETE RESTRICT,
    unit_code     VARCHAR(100) NOT NULL,
    geometry      GEOMETRY(POLYGON, 4326) NOT NULL,
    center_point  GEOMETRY(POINT, 4326) NOT NULL,
    area_m2       DOUBLE PRECISION,
    UNIQUE (plot_id, unit_code)
);

CREATE INDEX IF NOT EXISTS idx_analysis_units_geometry ON analysis_units USING GIST (geometry);
CREATE INDEX IF NOT EXISTS idx_analysis_units_center_point ON analysis_units USING GIST (center_point);

-- 4. Giá trị chỉ số thực vật (index_values)
CREATE TABLE IF NOT EXISTS index_values (
    id            UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    survey_id     UUID NOT NULL REFERENCES surveys(id) ON DELETE RESTRICT,
    unit_id       UUID NOT NULL REFERENCES analysis_units(id) ON DELETE RESTRICT,
    index_name    VARCHAR(30) NOT NULL,
    mean_value    DOUBLE PRECISION,
    median_value  DOUBLE PRECISION,
    std_value     DOUBLE PRECISION,
    min_value     DOUBLE PRECISION,
    max_value     DOUBLE PRECISION,
    pixel_count   INTEGER,
    UNIQUE (survey_id, unit_id, index_name)
);

CREATE INDEX IF NOT EXISTS idx_index_values_survey_id ON index_values (survey_id);
CREATE INDEX IF NOT EXISTS idx_index_values_unit_id ON index_values (unit_id);

-- 5. Cảnh báo bất thường (alerts)
CREATE TABLE IF NOT EXISTS alerts (
    id               UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    survey_id        UUID NOT NULL REFERENCES surveys(id) ON DELETE RESTRICT,
    unit_id          UUID NOT NULL REFERENCES analysis_units(id) ON DELETE RESTRICT,
    alert_code       VARCHAR(100) UNIQUE NOT NULL,
    anomaly_type     VARCHAR(30) CHECK (anomaly_type IN ('absolute', 'spatial', 'temporal')),
    index_name       VARCHAR(30) NOT NULL,
    observed_value   DOUBLE PRECISION NOT NULL,
    reference_value  DOUBLE PRECISION,
    severity         VARCHAR(20) CHECK (severity IN ('low', 'medium', 'high')),
    priority_score   DOUBLE PRECISION NOT NULL,
    geometry         GEOMETRY(GEOMETRY, 4326) NOT NULL,
    status           VARCHAR(30) NOT NULL DEFAULT 'PENDING'
                     CHECK (status IN ('PENDING', 'ASSIGNED', 'INSPECTING', 'VERIFIED', 'DISMISSED')),
    reason           TEXT,
    created_at       TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_alerts_geometry ON alerts USING GIST (geometry);
CREATE INDEX IF NOT EXISTS idx_alerts_survey_id ON alerts (survey_id);
CREATE INDEX IF NOT EXISTS idx_alerts_unit_id ON alerts (unit_id);
CREATE INDEX IF NOT EXISTS idx_alerts_status ON alerts (status);

-- 6. Kiểm tra thực địa (field_checks)
CREATE TABLE IF NOT EXISTS field_checks (
    id          UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    alert_id    UUID NOT NULL REFERENCES alerts(id) ON DELETE RESTRICT,
    inspector   VARCHAR(150) NOT NULL,
    checked_at  TIMESTAMPTZ NOT NULL,
    conclusion  VARCHAR(50) CHECK (conclusion IN ('NORMAL', 'WATER_STRESS', 'NUTRIENT_STRESS', 'PEST_OR_DISEASE_SUSPECTED', 'OTHER')),
    notes       TEXT,
    image_path  TEXT,
    location    GEOMETRY(POINT, 4326),
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_field_checks_location ON field_checks USING GIST (location);
CREATE INDEX IF NOT EXISTS idx_field_checks_alert_id ON field_checks (alert_id);
