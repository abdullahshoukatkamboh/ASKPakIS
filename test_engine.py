"""
Test script: generates realistic (but synthetic/made-up) daily weather for
Faisalabad and runs the water calculation engine on the two demo fields
defined in data_model.json. This is Phase 2 of the build plan -- checking
the engine's logic works correctly BEFORE we plug in real station data.
"""

import json
import math
import random
from datetime import date, timedelta
from water_engine import run_water_balance, run_paddy_balance

random.seed(42)

FAISALABAD_LAT = 31.42
FAISALABAD_ELEV = 184  # metres

# Monthly values used ONLY to generate synthetic test weather for this script.
# Temperatures and rain agree with the ERA5-based 1991-2020 averages for
# Faisalabad used by the web app; humidity, wind and sunshine are approximate.
# The web app itself does not use this table.
MONTHLY_NORMALS = {
    1:  {"tmax": 18.9, "tmin": 6.5,  "rh": 66, "wind": 1.3, "sun": 7.8,  "rain_mm": 19,  "rain_days": 3},
    2:  {"tmax": 21.9, "tmin": 9.1,  "rh": 61, "wind": 1.3, "sun": 9.1,  "rain_mm": 34,  "rain_days": 3},
    3:  {"tmax": 27.7, "tmin": 14.1, "rh": 52, "wind": 1.4, "sun": 10.3, "rain_mm": 37,  "rain_days": 4},
    4:  {"tmax": 34.9, "tmin": 19.8, "rh": 34, "wind": 1.6, "sun": 11.5, "rain_mm": 27,  "rain_days": 4},
    5:  {"tmax": 39.7, "tmin": 24.9, "rh": 29, "wind": 1.7, "sun": 12.3, "rain_mm": 20,  "rain_days": 4},
    6:  {"tmax": 39.5, "tmin": 27.8, "rh": 42, "wind": 1.8, "sun": 12.3, "rain_mm": 53,  "rain_days": 6},
    7:  {"tmax": 36.5, "tmin": 27.8, "rh": 62, "wind": 1.6, "sun": 11.0, "rain_mm": 119, "rain_days": 12},
    8:  {"tmax": 35.8, "tmin": 27.3, "rh": 65, "wind": 1.4, "sun": 10.6, "rain_mm": 115, "rain_days": 12},
    9:  {"tmax": 35.2, "tmin": 25.1, "rh": 59, "wind": 1.2, "sun": 10.4, "rain_mm": 65,  "rain_days": 6},
    10: {"tmax": 32.6, "tmin": 19.8, "rh": 50, "wind": 1.1, "sun": 10.2, "rain_mm": 16,  "rain_days": 2},
    11: {"tmax": 26.6, "tmin": 13.4, "rh": 55, "wind": 1.1, "sun": 9.3,  "rain_mm": 8,   "rain_days": 1},
    12: {"tmax": 21.4, "tmin": 8.2,  "rh": 60, "wind": 1.2, "sun": 8.6,  "rain_mm": 13,  "rain_days": 2},
}


def generate_weather(start_date, end_date):
    weather = {}
    d = start_date
    while d <= end_date:
        norm = MONTHLY_NORMALS[d.month]
        tmax = norm["tmax"] + random.uniform(-2, 2)
        tmin = norm["tmin"] + random.uniform(-1.5, 1.5)
        rh = max(15, min(95, norm["rh"] + random.uniform(-8, 8)))
        wind = max(0.3, norm["wind"] + random.uniform(-0.4, 0.4))
        sun = max(1, norm["sun"] + random.uniform(-1.5, 1.5))
        rain_chance = norm["rain_days"] / 30.0
        avg_event_depth = norm["rain_mm"] / max(norm["rain_days"], 1)
        rain = round(random.uniform(avg_event_depth * 0.4, avg_event_depth * 1.8), 1) \
            if random.random() < rain_chance else 0.0

        weather[d] = {
            "tmax": round(tmax, 1), "tmin": round(tmin, 1),
            "rh_max": round(min(rh + 12, 98), 1), "rh_min": round(max(rh - 12, 10), 1),
            "wind": round(wind, 2), "sun": round(sun, 1), "rain": rain,
            "lat": FAISALABAD_LAT, "elev": FAISALABAD_ELEV,
        }
        d += timedelta(days=1)
    return weather


def summarize(field_name, crop_name, log, irrigation_dates, taw, raw):
    print(f"\n{'=' * 60}")
    print(f"FIELD: {field_name}  |  CROP: {crop_name}")
    print(f"{'=' * 60}")
    print(f"Root-zone total available water (TAW): {taw} mm")
    print(f"Readily available water threshold (RAW): {raw} mm  "
          f"(irrigation triggers when depletion reaches this)")
    print(f"Simulated period: {log[0]['date']} to {log[-1]['date']} "
          f"({len(log)} days)")
    print(f"Number of recommended irrigations: {len(irrigation_dates)}")
    print(f"Recommended irrigation dates:")
    for dt in irrigation_dates:
        print(f"   - {dt.isoformat()}")
    total_etc = sum(day["etc"] for day in log)
    total_rain = sum(day["rain"] for day in log)
    print(f"Total crop water use (ETc) over period: {round(total_etc, 1)} mm")
    print(f"Total rainfall over period: {round(total_rain, 1)} mm")
    print(f"\nSample of daily log (every 15th day):")
    print(f"{'Date':<12}{'DaysAfterPlant':<16}{'Kc':<6}{'ET0':<7}{'ETc':<7}{'Rain':<7}{'Depletion':<11}{'Irrigate?'}")
    for i, day in enumerate(log):
        if i % 15 == 0:
            print(f"{day['date']:<12}{day['day_since_planting']:<16}{day['kc']:<6}"
                  f"{day['et0']:<7}{day['etc']:<7}{day['rain']:<7}{day['depletion_mm']:<11}"
                  f"{'YES' if day['irrigate'] else ''}")


if __name__ == "__main__":
    with open("data_model.json") as f:
        data = json.load(f)

    # --- Field 1: wheat ---
    f1 = data["sample_fields"]["demo_field_1"]
    crop1 = data["crops"][f1["crop"]]
    soil1 = data["soil_types"][f1["soil_type"]]
    planting1 = date.fromisoformat(f1["planting_date"])
    sim_start1 = planting1
    sim_end1 = planting1 + timedelta(days=140)
    weather1 = generate_weather(sim_start1, sim_end1)
    log1, irr1, taw1, raw1 = run_water_balance(
        weather1, crop1, soil1, planting1, sim_start1, 141)
    summarize("demo_field_1", f1["crop"], log1, irr1, taw1, raw1)

    # --- Field 2: cotton ---
    f2 = data["sample_fields"]["demo_field_2"]
    crop2 = data["crops"][f2["crop"]]
    soil2 = data["soil_types"][f2["soil_type"]]
    planting2 = date.fromisoformat(f2["planting_date"])
    sim_start2 = planting2
    sim_end2 = planting2 + timedelta(days=175)
    weather2 = generate_weather(sim_start2, sim_end2)
    log2, irr2, taw2, raw2 = run_water_balance(
        weather2, crop2, soil2, planting2, sim_start2, 176)
    summarize("demo_field_2", f2["crop"], log2, irr2, taw2, raw2)

    # --- Field 3: paddy rice ---
    f3 = data["sample_fields"]["demo_field_3"]
    crop3 = data["crops"][f3["crop"]]
    soil3 = data["soil_types"][f3["soil_type"]]
    planting3 = date.fromisoformat(f3["planting_date"])
    weather3 = generate_weather(planting3, planting3 + timedelta(days=121))
    log3, irr3 = run_paddy_balance(weather3, crop3, soil3, planting3, data["paddy"])
    print(f"\n{'=' * 60}")
    print(f"FIELD: demo_field_3  |  CROP: rice (flooded paddy, {soil3['paddy_percolation_mm_per_day']} mm/day percolation)")
    print(f"{'=' * 60}")
    print(f"Irrigations including land preparation: {len(irr3)}")
    print(f"Net water for the season: {round(sum(x[1] for x in irr3))} mm")
    for d, mm in irr3[:6]:
        print(f"   - {d.isoformat()}: {mm} mm")
    print("   ...")

    print(f"\n{'=' * 60}")
    print("TEST COMPLETE -- engine ran successfully on all three demo fields.")
    print(f"{'=' * 60}")
