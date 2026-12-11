CREATE TABLE sluice_orders (
    ticket text PRIMARY KEY,
    projection_id bigint NOT NULL,
    source_code text NOT NULL REFERENCES brine_ponds(code),
    receiver_code text NOT NULL REFERENCES brine_ponds(code),
    transfer_day date NOT NULL,
    volume_m3 numeric(10,3) NOT NULL CHECK (volume_m3 > 0),
    phase text NOT NULL DEFAULT 'scheduled' CHECK (phase IN ('scheduled', 'posted', 'cancelled')),
    scheduled_by text NOT NULL,
    cancellation_reason text,
    FOREIGN KEY (projection_id, transfer_day) REFERENCES pond_projection_days(projection_id, transfer_day),
    UNIQUE (ticket, transfer_day),
    CHECK (source_code <> receiver_code),
    CHECK ((phase = 'cancelled') = (cancellation_reason IS NOT NULL))
);

CREATE TABLE sluice_postings (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    ticket text NOT NULL,
    pond_code text NOT NULL REFERENCES brine_ponds(code),
    transfer_day date NOT NULL,
    retained_sample text NOT NULL,
    movement_m3 numeric(10,3) NOT NULL CHECK (movement_m3 <> 0),
    balance_m3 numeric(10,3) NOT NULL CHECK (balance_m3 >= 0),
    salinity_kg_m3 numeric(7,3) NOT NULL CHECK (salinity_kg_m3 BETWEEN 0 AND 350),
    posted_by text NOT NULL,
    posted_at timestamptz NOT NULL DEFAULT now(),
    FOREIGN KEY (ticket, transfer_day) REFERENCES sluice_orders(ticket, transfer_day),
    FOREIGN KEY (pond_code, transfer_day, retained_sample) REFERENCES brine_gauges(pond_code, gauge_day, retained_sample),
    UNIQUE (ticket, pond_code)
);
