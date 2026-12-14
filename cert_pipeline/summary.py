# SPDX-FileCopyrightText: 2026 dytc880915-commits
# SPDX-License-Identifier: GPL-3.0-only

"""Count current rows on demand. No persistent aggregates or entity guessing."""
from .normalize import day
from extension_server.query import public_text

GROUPS = {"month": "substr(cert_date,1,7)", "manufacturer": "manufacturer_name",
          "lab": "lab", "country": "country", "equipment": "equipment_class"}


def summarize(snapshot, source, start, end, groups, limit=10):
    start, end = day(start), day(end)
    if source not in ("FCC", "KC") or start > end or not 1 <= limit <= 100:
        raise ValueError("invalid_selection")
    if not (1 <= len(groups) <= 5 and len(set(groups)) == len(groups)
            and set(groups) <= GROUPS.keys()):
        raise ValueError("invalid_groups")
    if source == "KC" and ({"lab", "equipment"} & set(groups)):
        raise ValueError("field_not_in_kc_schema")
    dims = ",".join("nullif(" + GROUPS[key] + ",'')" for key in groups)
    order = ",".join(str(i+1) for i in range(len(groups)))
    with snapshot.connect() as db:
        rows = db.execute(f"""SELECT {dims},count(*) AS n,sum(count(*)) OVER () AS total
            FROM certifications WHERE source=? AND cert_date BETWEEN ? AND ?
            GROUP BY {order} ORDER BY n DESC,{order} LIMIT ?""", (source, start, end, limit+1)).fetchall()
    return {"version": snapshot.version, "source": source, "from": start, "to": end,
            "recordGrain": "current certification rows", "officialCoverageComplete": False,
            "total": rows[0]["total"] if rows else 0, "hasMore": len(rows) > limit,
            "knownNonFinalDates": [d for d in snapshot.known_non_final_dates[source] if start <= d <= end],
            "groups": [{**{g: public_text(row[i]) for i, g in enumerate(groups)}, "count": row["n"]}
                       for row in rows[:limit]]}
