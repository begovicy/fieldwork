"""Fabricated community utility records."""
import csv
import io
import random

def encode(rows):
    f=io.StringIO(newline="")
    csv.writer(f,lineterminator="\n").writerows(rows)
    return f.getvalue().encode()

def load_demo(ws):
    existing={x["name"].casefold() for x in ws.datasets()}
    if {"sites","readings"} & existing or len(existing)>22:raise ValueError("Sample tables conflict or dataset limit reached.")
    rng=random.Random(42)
    sites=[["site_id","site","district","solar_kw"],["S01","Library","North",12],["S02","Clinic","East",18],["S03","Community centre","South",9],["S04","School","North",24]]
    readings=[["site_id","date","consumption_kwh","solar_kwh","temperature_c"]]
    for day in range(1,31):
        for row in sites[1:]:
            readings.append([row[0],f"2026-06-{day:02}",round(45+row[3]*2+rng.uniform(-12,18),1),round(row[3]*rng.uniform(1.5,5.5),1),"" if day%11==0 else round(17+rng.uniform(-4,9),1)])
    ws.import_csv("sites",encode(sites),True)
    ws.import_csv("readings",encode(readings),True)
    sql="""SELECT s.site, s.district,
       round(sum(r.consumption_kwh), 1) AS used_kwh,
       round(sum(r.solar_kwh), 1) AS solar_kwh,
       round(100.0 * sum(r.solar_kwh) / sum(r.consumption_kwh), 1) AS solar_percent
FROM readings AS r
JOIN sites AS s ON r.site_id = s.site_id
GROUP BY s.site, s.district
ORDER BY solar_percent DESC"""
    ws.save_query("Monthly_energy",sql)
    return sql
