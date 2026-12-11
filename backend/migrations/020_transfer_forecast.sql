CREATE TABLE pond_projections (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    pond_code text NOT NULL,
    through_day date NOT NULL,
    first_gauge_day date NOT NULL,
    sample_count smallint NOT NULL CHECK (sample_count BETWEEN 7 AND 28),
    gauge_digest char(64) NOT NULL,
    horizon_days smallint NOT NULL CHECK (horizon_days BETWEEN 1 AND 14),
    training_mae numeric(8,4) NOT NULL CHECK (training_mae >= 0),
    target_kg_m3 numeric(7,3) NOT NULL CHECK (target_kg_m3 BETWEEN 0 AND 350),
    UNIQUE (pond_code, through_day, horizon_days, gauge_digest),
    FOREIGN KEY (pond_code, through_day) REFERENCES brine_gauges(pond_code, gauge_day),
    FOREIGN KEY (pond_code, first_gauge_day) REFERENCES brine_gauges(pond_code, gauge_day),
    CHECK (through_day - first_gauge_day = sample_count - 1)
);

CREATE TABLE pond_projection_days (
    projection_id bigint NOT NULL REFERENCES pond_projections(id),
    transfer_day date NOT NULL,
    predicted_kg_m3 numeric(7,3) NOT NULL CHECK (predicted_kg_m3 BETWEEN 0 AND 350),
    PRIMARY KEY (projection_id, transfer_day)
);
