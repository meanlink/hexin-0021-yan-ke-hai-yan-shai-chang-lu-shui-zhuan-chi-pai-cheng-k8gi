from core.errors import DomainError


def recent_for_pond(conn, code):
    return conn.execute(
        """SELECT * FROM sluice_postings
           WHERE pond_code=%s ORDER BY transfer_day DESC, id DESC LIMIT 1""", (code,),
    ).fetchone()


def ticket_entries(conn, ticket):
    return conn.execute(
        """SELECT * FROM sluice_postings
           WHERE ticket=%s ORDER BY movement_m3""", (ticket,),
    ).fetchall()


def strength_at_posting(conn, code, gauge):
    previous = recent_for_pond(conn, code)
    if previous and previous["transfer_day"] > gauge["gauge_day"]:
        raise DomainError(409, "Posting earlier than the latest settled movement would rewrite pond balances")
    if previous and previous["transfer_day"] == gauge["gauge_day"]:
        return previous["salinity_kg_m3"]
    return gauge["salinity_kg_m3"]


def post_entry(conn, order, gauge, movement, balance, strength, actor):
    return conn.execute(
        """INSERT INTO sluice_postings
           (ticket,pond_code,transfer_day,retained_sample,movement_m3,balance_m3,salinity_kg_m3,posted_by)
           VALUES (%s,%s,%s,%s,%s,%s,%s,%s) RETURNING *""",
        (order["ticket"], gauge["pond_code"], order["transfer_day"], gauge["retained_sample"],
         movement, balance, strength, actor),
    ).fetchone()
