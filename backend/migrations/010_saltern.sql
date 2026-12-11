CREATE TABLE brine_ponds (
    code text PRIMARY KEY,
    bank text NOT NULL,
    duty text NOT NULL CHECK (duty IN ('concentrator', 'receiver')),
    capacity_m3 numeric(10,3) NOT NULL CHECK (capacity_m3 > 0),
    volume_m3 numeric(10,3) NOT NULL CHECK (volume_m3 >= 0 AND volume_m3 <= capacity_m3),
    opening_salinity_kg_m3 numeric(7,3) NOT NULL CHECK (opening_salinity_kg_m3 BETWEEN 0 AND 350),
    salinity_limit_kg_m3 numeric(7,3) NOT NULL CHECK (salinity_limit_kg_m3 BETWEEN 0 AND 350)
);

CREATE TABLE brine_gauges (
    pond_code text NOT NULL REFERENCES brine_ponds(code),
    gauge_day date NOT NULL,
    salinity_kg_m3 numeric(7,3) NOT NULL CHECK (salinity_kg_m3 BETWEEN 0 AND 350),
    retained_sample text NOT NULL UNIQUE,
    recorded_by text NOT NULL,
    PRIMARY KEY (pond_code, gauge_day),
    UNIQUE (pond_code, gauge_day, retained_sample)
);
