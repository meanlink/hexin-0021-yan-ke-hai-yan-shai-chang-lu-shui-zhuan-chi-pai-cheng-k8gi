from datetime import date, timedelta
from decimal import Decimal

BEGIN = date(2026, 10, 1)


def seed(conn):
    with conn.cursor() as cursor:
        cursor.executemany(
            """INSERT INTO brine_ponds
               (code,bank,duty,capacity_m3,volume_m3,opening_salinity_kg_m3,salinity_limit_kg_m3)
               VALUES (%s,%s,%s,%s,%s,%s,%s) ON CONFLICT (code) DO NOTHING""",
            [
                ("EAST-C03", "East gravel bank", "concentrator", 160, 100, 164, 200),
                ("EAST-C07", "East gravel bank", "concentrator", 70, 45, 150, 205),
                ("SOUTH-R02", "South accumulation bank", "receiver", 100, 55, 182, 226),
            ],
        )
        samples = [(i, value) for i, value in enumerate(
            [164, 167, 169, 174, 174, 180, 182, 185, 188, 191, 196, 201]
        )]
        rows = [("EAST-C03", BEGIN + timedelta(days=i), value, f"EC03-{i+1:02d}", "seed")
                for i, value in samples]
        rows.extend(
            ("EAST-C07", BEGIN + timedelta(days=i), Decimal("150.4") + 4 * i, f"EC07-{i+1:02d}", "seed")
            for i in (0, 2, 3, 4, 5, 6, 7, 8)
        )
        cursor.executemany(
            """INSERT INTO brine_gauges (pond_code,gauge_day,salinity_kg_m3,retained_sample,recorded_by)
               VALUES (%s,%s,%s,%s,%s) ON CONFLICT (pond_code,gauge_day) DO NOTHING""",
            rows,
        )
