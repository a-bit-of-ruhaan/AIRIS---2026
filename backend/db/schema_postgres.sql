-- =============================================================================
-- SIH26056 - Real-Time Airfare Price Index for India (MoSPI)
-- PostgreSQL / Supabase Schema, Immutability Triggers & Covering Indexes
-- =============================================================================

-- 1. Metadata & Physical Isolation Origin Stamp
CREATE TABLE IF NOT EXISTS meta (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    CHECK (key != 'data_origin' OR value IN ('real', 'synthetic')),
    CHECK (key != 'period_type' OR value IN ('weekly', 'daily'))
);

-- 2. Sampling Frame Routes & Horvitz-Thompson Weights
CREATE TABLE IF NOT EXISTS route (
    route_id          TEXT PRIMARY KEY,
    origin            TEXT NOT NULL,
    destination       TEXT NOT NULL,
    stratum           TEXT NOT NULL CHECK (stratum IN ('metro_trunk', 'metro_tier2', 'thin_regional')),
    size_measure      DOUBLE PRECISION NOT NULL CHECK (size_measure > 0),
    inclusion_prob    DOUBLE PRECISION NOT NULL CHECK (inclusion_prob > 0 AND inclusion_prob <= 1.0),
    ht_weight         DOUBLE PRECISION NOT NULL CHECK (ht_weight >= 0),
    weight_provenance TEXT NOT NULL CHECK (weight_provenance IN ('DGCA', 'illustrative')),
    UNIQUE (origin, destination)
);

-- 3. Dynamic Frame Membership (Entry / Exit Tracking)
CREATE TABLE IF NOT EXISTS frame_membership (
    id         BIGSERIAL PRIMARY KEY,
    route_id   TEXT NOT NULL REFERENCES route(route_id) ON DELETE RESTRICT,
    valid_from TEXT NOT NULL,
    valid_to   TEXT
);

CREATE INDEX IF NOT EXISTS idx_frame_membership_route
    ON frame_membership (route_id, valid_from, valid_to);

-- 4. Collection Run Log & Canary Verdicts
CREATE TABLE IF NOT EXISTS collection_run (
    run_id          TEXT PRIMARY KEY,
    source          TEXT NOT NULL,
    started_at      TEXT NOT NULL,
    ended_at        TEXT,
    queries_sent    INTEGER NOT NULL DEFAULT 0,
    quotes_captured INTEGER NOT NULL DEFAULT 0,
    expected_min    INTEGER NOT NULL DEFAULT 0,
    expected_max    INTEGER NOT NULL DEFAULT 0,
    status          TEXT NOT NULL CHECK (status IN ('ok', 'degraded', 'blocked', 'failed')),
    canary_result   TEXT NOT NULL DEFAULT 'pending',
    error_message   TEXT
);

CREATE INDEX IF NOT EXISTS idx_collection_run_source_status
    ON collection_run (source, status, started_at);

-- 5. Daily Source Status Matrix
CREATE TABLE IF NOT EXISTS source_status (
    status_date TEXT NOT NULL,
    source      TEXT NOT NULL,
    status      TEXT NOT NULL CHECK (status IN ('working', 'blocked', 'degraded')),
    details     TEXT,
    PRIMARY KEY (status_date, source)
);

-- 6. Politeness & HTTP Request Log (robots_allowed & request_succeeded separated)
CREATE TABLE IF NOT EXISTS request_log (
    log_id            BIGSERIAL PRIMARY KEY,
    run_id            TEXT NOT NULL REFERENCES collection_run(run_id) ON DELETE RESTRICT,
    host              TEXT NOT NULL,
    url_path          TEXT NOT NULL,
    robots_allowed    INTEGER NOT NULL CHECK (robots_allowed IN (0, 1)),
    request_succeeded INTEGER NOT NULL CHECK (request_succeeded IN (0, 1)),
    http_status       INTEGER,
    delay_sec         DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    robots_directives TEXT,
    host_req_rate     DOUBLE PRECISION,
    logged_at         TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_request_log_run
    ON request_log (run_id, logged_at);

-- 7. Immutable Raw Quote Layer (Append-Only)
CREATE TABLE IF NOT EXISTS raw_quote (
    raw_id             BIGSERIAL PRIMARY KEY,
    run_id             TEXT NOT NULL REFERENCES collection_run(run_id) ON DELETE RESTRICT,
    source             TEXT NOT NULL,
    collected_at       TEXT NOT NULL,
    collection_date    TEXT NOT NULL,
    origin             TEXT NOT NULL,
    destination        TEXT NOT NULL,
    departure_date     TEXT NOT NULL,
    horizon_days       INTEGER NOT NULL,
    raw_json           TEXT NOT NULL,
    parsed_fields_json TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_raw_quote_run
    ON raw_quote (run_id);

CREATE INDEX IF NOT EXISTS idx_raw_quote_lookup
    ON raw_quote (collection_date, origin, destination, departure_date, horizon_days);

CREATE OR REPLACE FUNCTION prevent_raw_quote_mutation()
RETURNS TRIGGER AS $$
BEGIN
    RAISE EXCEPTION 'raw_quote is immutable';
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_raw_quote_no_update ON raw_quote;
CREATE TRIGGER trg_raw_quote_no_update
BEFORE UPDATE ON raw_quote
FOR EACH ROW
EXECUTE FUNCTION prevent_raw_quote_mutation();

DROP TRIGGER IF EXISTS trg_raw_quote_no_delete ON raw_quote;
CREATE TRIGGER trg_raw_quote_no_delete
BEFORE DELETE ON raw_quote
FOR EACH ROW
EXECUTE FUNCTION prevent_raw_quote_mutation();

-- 8. Elementary Cell Definitions (6-Dimension Unique Key)
CREATE TABLE IF NOT EXISTS cell (
    cell_id          BIGSERIAL PRIMARY KEY,
    route_id         TEXT NOT NULL REFERENCES route(route_id) ON DELETE RESTRICT,
    carrier          TEXT NOT NULL,
    cabin            TEXT NOT NULL,
    product_identity TEXT NOT NULL,
    identity_method  TEXT NOT NULL CHECK (identity_method IN ('fare_basis', 'rbd', 'surrogate')),
    horizon_days     INTEGER NOT NULL,
    source           TEXT NOT NULL,
    UNIQUE (route_id, carrier, cabin, product_identity, horizon_days, source)
);

-- 9. Normalised Observations (Pure Function of raw_quote)
CREATE TABLE IF NOT EXISTS observation (
    obs_id           BIGSERIAL PRIMARY KEY,
    raw_id           BIGINT NOT NULL REFERENCES raw_quote(raw_id) ON DELETE RESTRICT,
    cell_id          BIGINT REFERENCES cell(cell_id) ON DELETE RESTRICT,
    collection_date  TEXT NOT NULL,
    period_id        TEXT NOT NULL,
    departure_date   TEXT NOT NULL,
    price_used       DOUBLE PRECISION,
    base_fare        DOUBLE PRECISION,
    taxes            DOUBLE PRECISION,
    is_valid         INTEGER NOT NULL CHECK (is_valid IN (0, 1)),
    rejection_reason TEXT,
    is_duplicate     INTEGER NOT NULL DEFAULT 0 CHECK (is_duplicate IN (0, 1)),
    is_outlier       INTEGER NOT NULL DEFAULT 0 CHECK (is_outlier IN (0, 1)),
    outlier_z        DOUBLE PRECISION DEFAULT 0.0,
    is_degraded_run  INTEGER NOT NULL DEFAULT 0 CHECK (is_degraded_run IN (0, 1))
);

CREATE INDEX IF NOT EXISTS idx_observation_raw_id
    ON observation (raw_id);

CREATE INDEX IF NOT EXISTS idx_observation_cell_period
    ON observation (cell_id, period_id, is_valid, is_duplicate, is_degraded_run, is_outlier);

CREATE INDEX IF NOT EXISTS idx_observation_collection_date
    ON observation (collection_date, period_id);

-- 10. Level 1 Elementary Geometric Mean Cell Prices
CREATE TABLE IF NOT EXISTS cell_price (
    cell_id            BIGINT NOT NULL REFERENCES cell(cell_id) ON DELETE RESTRICT,
    period_id          TEXT NOT NULL,
    series_type        TEXT NOT NULL CHECK (series_type IN ('A', 'B')),
    price_concept      TEXT NOT NULL CHECK (price_concept IN ('all_inclusive', 'base_fare')),
    geom_mean          DOUBLE PRECISION NOT NULL CHECK (geom_mean > 0),
    obs_count          INTEGER NOT NULL CHECK (obs_count > 0),
    dispersion         DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    valid_obs_ids_json TEXT NOT NULL,
    PRIMARY KEY (cell_id, period_id, series_type, price_concept)
);

CREATE INDEX IF NOT EXISTS idx_cell_price_period
    ON cell_price (period_id, series_type, price_concept, cell_id);

-- 11. Materialised Index Values & Coverage Grades
CREATE TABLE IF NOT EXISTS index_value (
    index_id                  TEXT PRIMARY KEY,
    series_id                 TEXT NOT NULL,
    series_type               TEXT NOT NULL CHECK (series_type IN ('A', 'B')),
    estimator                 TEXT NOT NULL,
    splice_method             TEXT NOT NULL,
    price_concept             TEXT NOT NULL CHECK (price_concept IN ('all_inclusive', 'base_fare')),
    level                     TEXT NOT NULL,
    entity_id                 TEXT NOT NULL,
    period_id                 TEXT NOT NULL,
    value                     DOUBLE PRECISION NOT NULL,
    matched_obs               INTEGER NOT NULL DEFAULT 0,
    contributing_cells        INTEGER NOT NULL DEFAULT 0,
    thin_cell_share           DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    spliced_share             DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    surrogate_share           DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    dispersion                DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    ci_lower                  DOUBLE PRECISION,
    ci_upper                  DOUBLE PRECISION,
    contributing_sources_json TEXT NOT NULL DEFAULT '[]',
    coverage_grade            TEXT NOT NULL CHECK (coverage_grade IN ('A', 'B', 'C', 'D')),
    grade_reason              TEXT NOT NULL,
    status                    TEXT NOT NULL CHECK (status IN ('provisional', 'revised', 'final')),
    updated_at                TEXT NOT NULL,
    UNIQUE (series_id, level, entity_id, period_id)
);

CREATE INDEX IF NOT EXISTS idx_index_value_lookup
    ON index_value (series_type, estimator, level, entity_id, period_id);

CREATE INDEX IF NOT EXISTS idx_index_value_series
    ON index_value (series_id, period_id);

-- 12. Index Revision Vintage Ledger
CREATE TABLE IF NOT EXISTS index_vintage (
    vintage_id      BIGSERIAL PRIMARY KEY,
    index_id        TEXT NOT NULL REFERENCES index_value(index_id) ON DELETE CASCADE,
    series_id       TEXT NOT NULL,
    level           TEXT NOT NULL,
    entity_id       TEXT NOT NULL,
    period_id       TEXT NOT NULL,
    previous_value  DOUBLE PRECISION,
    published_value DOUBLE PRECISION NOT NULL,
    published_at    TEXT NOT NULL,
    reason          TEXT NOT NULL,
    status          TEXT NOT NULL CHECK (status IN ('provisional', 'revised', 'final'))
);

CREATE INDEX IF NOT EXISTS idx_index_vintage_lookup
    ON index_vintage (series_id, level, entity_id, period_id, published_at);

-- 13. Additive Movement Contributions ("Why did it move?")
CREATE TABLE IF NOT EXISTS index_contribution (
    id                   BIGSERIAL PRIMARY KEY,
    series_id            TEXT NOT NULL,
    parent_level         TEXT NOT NULL,
    parent_entity_id     TEXT NOT NULL,
    component_type       TEXT NOT NULL,
    component_id         TEXT NOT NULL,
    period_id            TEXT NOT NULL,
    weight               DOUBLE PRECISION NOT NULL,
    component_index_prev DOUBLE PRECISION NOT NULL,
    component_index_curr DOUBLE PRECISION NOT NULL,
    contribution         DOUBLE PRECISION NOT NULL,
    UNIQUE (series_id, parent_level, parent_entity_id, component_type, component_id, period_id)
);

CREATE INDEX IF NOT EXISTS idx_index_contribution_lookup
    ON index_contribution (series_id, parent_level, parent_entity_id, period_id);

-- 14. Mix-Shift Decomposition (Matched Price vs Composition Effect)
CREATE TABLE IF NOT EXISTS index_decomposition (
    id                 BIGSERIAL PRIMARY KEY,
    series_id          TEXT NOT NULL,
    level              TEXT NOT NULL,
    entity_id          TEXT NOT NULL,
    period_id          TEXT NOT NULL,
    naive_log_rel      DOUBLE PRECISION NOT NULL,
    matched_log_rel    DOUBLE PRECISION NOT NULL,
    composition_effect DOUBLE PRECISION NOT NULL,
    UNIQUE (series_id, level, entity_id, period_id)
);

CREATE INDEX IF NOT EXISTS idx_index_decomposition_lookup
    ON index_decomposition (series_id, level, entity_id, period_id);

-- 15. GEKS vs TPD Estimator Divergence Monitor
CREATE TABLE IF NOT EXISTS estimator_divergence (
    id         BIGSERIAL PRIMARY KEY,
    level      TEXT NOT NULL,
    entity_id  TEXT NOT NULL,
    period_id  TEXT NOT NULL,
    geks_value DOUBLE PRECISION NOT NULL,
    tpd_value  DOUBLE PRECISION NOT NULL,
    abs_diff   DOUBLE PRECISION NOT NULL,
    rel_diff   DOUBLE PRECISION NOT NULL,
    tolerance  DOUBLE PRECISION NOT NULL,
    flagged    INTEGER NOT NULL CHECK (flagged IN (0, 1)),
    UNIQUE (level, entity_id, period_id)
);

CREATE INDEX IF NOT EXISTS idx_estimator_divergence_flagged
    ON estimator_divergence (flagged, level, entity_id, period_id);

-- 16. Synthetic Truth Lab Evaluation Table (airis_synthetic schema only)
CREATE TABLE IF NOT EXISTS synthetic_check (
    id              BIGSERIAL PRIMARY KEY,
    run_timestamp   TEXT NOT NULL,
    scenario        TEXT NOT NULL,
    estimator       TEXT NOT NULL,
    mae             DOUBLE PRECISION NOT NULL,
    rmse            DOUBLE PRECISION NOT NULL,
    max_abs_error   DOUBLE PRECISION NOT NULL,
    drift_error     DOUBLE PRECISION NOT NULL,
    recovered_truth INTEGER NOT NULL CHECK (recovered_truth IN (0, 1))
);

-- 17. Deterministic SHA-256 Table Digests
CREATE TABLE IF NOT EXISTS output_digest (
    id            BIGSERIAL PRIMARY KEY,
    run_timestamp TEXT NOT NULL,
    table_name    TEXT NOT NULL,
    row_count     INTEGER NOT NULL,
    sha256_hex    TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_output_digest_run
    ON output_digest (run_timestamp, table_name);
