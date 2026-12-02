"""
Core water calculation engine for the Faisalabad irrigation scheduling app.

Implements, using only the Python standard library:
  1. FAO-56 Penman-Monteith reference evapotranspiration (ET0)
  2. Crop-stage-based crop coefficient (Kc) curve -> crop evapotranspiration (ETc)
  3. A daily root-zone soil water balance that triggers irrigation recommendations
     (wheat, cotton, sugarcane, maize)
  4. A daily water-layer balance for flooded paddy rice

This is the same underlying methodology used by FAO's CROPWAT and Turkey's
TAGEM-SuET. Every function is commented in plain language above the code.
"""

import json
import math
from datetime import date, timedelta


# ---------------------------------------------------------------------------
# 1. Reference evapotranspiration (ET0) -- "how thirsty is the air today"
# ---------------------------------------------------------------------------

def calc_et0(tmax, tmin, rh_max, rh_min, wind_2m, sunshine_hours,
             latitude_deg, elevation_m, day_of_year):
    """
    FAO-56 Penman-Monteith reference evapotranspiration (mm/day).
    Inputs are ordinary daily weather station readings:
      tmax, tmin        : max/min air temperature (deg C)
      rh_max, rh_min     : max/min relative humidity (%)
      wind_2m             : wind speed at 2m height (m/s)
      sunshine_hours      : actual sunshine hours that day
      latitude_deg         : site latitude in degrees (positive = North)
      elevation_m           : site elevation above sea level (m)
      day_of_year            : 1-365/366
    """
    tmean = (tmax + tmin) / 2.0

    # Saturation and actual vapour pressure (kPa)
    def sat_vp(t):
        return 0.6108 * math.exp((17.27 * t) / (t + 237.3))

    es = (sat_vp(tmax) + sat_vp(tmin)) / 2.0
    ea = (sat_vp(tmin) * rh_max / 100.0 + sat_vp(tmax) * rh_min / 100.0) / 2.0

    # Slope of saturation vapour pressure curve (kPa/degC)
    delta = (4098 * sat_vp(tmean)) / ((tmean + 237.3) ** 2)

    # Atmospheric pressure and psychrometric constant
    p = 101.3 * (((293 - 0.0065 * elevation_m) / 293) ** 5.26)
    gamma = 0.665e-3 * p

    # Extraterrestrial radiation (Ra) and daylight hours (N)
    lat_rad = math.radians(latitude_deg)
    dr = 1 + 0.033 * math.cos(2 * math.pi / 365 * day_of_year)
    sol_dec = 0.409 * math.sin(2 * math.pi / 365 * day_of_year - 1.39)
    ws = math.acos(-math.tan(lat_rad) * math.tan(sol_dec))
    ra = (24 * 60 / math.pi) * 0.0820 * dr * (
        ws * math.sin(lat_rad) * math.sin(sol_dec)
        + math.cos(lat_rad) * math.cos(sol_dec) * math.sin(ws)
    )
    daylight_hours = (24 / math.pi) * ws

    # Solar radiation from sunshine hours (Angstrom formula), and net radiation
    rs = (0.25 + 0.50 * (sunshine_hours / daylight_hours)) * ra
    rso = (0.75 + 2e-5 * elevation_m) * ra
    rns = (1 - 0.23) * rs  # net shortwave, albedo 0.23 for grass reference

    tmax_k4 = (tmax + 273.16) ** 4
    tmin_k4 = (tmin + 273.16) ** 4
    rnl = (4.903e-9 * ((tmax_k4 + tmin_k4) / 2.0)
           * (0.34 - 0.14 * math.sqrt(max(ea, 0)))
           * (1.35 * min(rs / rso, 1.0) - 0.35))
    rn = rns - rnl

    # Soil heat flux assumed negligible for daily time step
    g = 0.0

    et0 = (0.408 * delta * (rn - g)
           + gamma * (900 / (tmean + 273)) * wind_2m * (es - ea)) / (
              delta + gamma * (1 + 0.34 * wind_2m))

    return round(max(et0, 0), 2)


# ---------------------------------------------------------------------------
# 2. Crop coefficient (Kc) by growth stage -- "how thirsty is THIS crop today"
# ---------------------------------------------------------------------------

def kc_on_day(days_since_planting, growth_stages):
    """Returns Kc for a crop on a given day since planting, based on its
    stage lengths and Kc values (initial / development / mid / late).
    FAO-56 eq. 66: during the development stage Kc rises in a straight line
    from Kc ini to Kc mid; during the late season it falls from Kc mid to Kc end."""
    d = days_since_planting
    init = growth_stages["initial"]
    dev = growth_stages["development"]
    mid = growth_stages["mid_season"]
    late = growth_stages["late_season"]

    t0 = init["days"]
    t1 = t0 + dev["days"]
    t2 = t1 + mid["days"]
    t3 = t2 + late["days"]

    if d <= t0:
        return init["kc"]
    elif d <= t1:
        frac = (d - t0) / dev["days"]
        return init["kc"] + frac * (mid["kc"] - init["kc"])
    elif d <= t2:
        return mid["kc"]
    elif d <= t3:
        frac = (d - t2) / late["days"]
        return mid["kc"] + frac * (late["kc_end"] - mid["kc"])
    else:
        return late["kc_end"]  # season effectively over


# ---------------------------------------------------------------------------
# 3. Daily soil water balance -- "does the field need water today"
# ---------------------------------------------------------------------------

def run_water_balance(weather_series, crop, soil, planting_date, start_date,
                       num_days, depletion_fraction=0.5):
    """
    weather_series: dict {date: {tmax, tmin, rh_max, rh_min, wind, sun, rain, lat, elev}}
    crop: crop dict from data_model.json (growth_stages, root_depth_m)
    soil: soil dict from data_model.json (field_capacity_pct, wilting_point_pct)
    Returns a day-by-day log plus a list of recommended irrigation dates.
    Each irrigation refills the root zone to field capacity; its net depth
    (mm) is stored in the log as "irrigation_mm".

    Same rules as the web app:
      - FAO-56 eq. 85 balance (runoff and capillary rise ignored);
      - water stress coefficient Ks (FAO-56 eq. 84) once depletion passes RAW;
      - irrigation when depletion reaches RAW, unless the water still held in
        the root zone (TAW - Dr) covers all the crop water use left until the
        end of the period (end-of-season rule).
    """
    root_depth = crop["root_depth_m"]
    fc = soil["field_capacity_pct"] / 100.0
    wp = soil["wilting_point_pct"] / 100.0
    taw = 1000 * (fc - wp) * root_depth       # total available water, mm
    raw = depletion_fraction * taw            # readily available water, mm

    # First pass: ET0, Kc and potential ETc for every day of the period
    days = []
    for i in range(num_days):
        d = start_date + timedelta(days=i)
        days_since_planting = (d - planting_date).days
        if days_since_planting < 0:
            continue
        w = weather_series[d]
        kc = kc_on_day(days_since_planting, crop["growth_stages"])
        et0 = calc_et0(w["tmax"], w["tmin"], w["rh_max"], w["rh_min"],
                       w["wind"], w["sun"], w["lat"], w["elev"], d.timetuple().tm_yday)
        days.append((d, days_since_planting, kc, et0, round(et0 * kc, 2), w.get("rain", 0.0)))

    # Crop water use still to come after each day (for the end-of-season rule)
    left = [0.0] * len(days)
    for i in range(len(days) - 2, -1, -1):
        left[i] = left[i + 1] + days[i + 1][4]

    dr = 0.0  # root-zone depletion, mm (0 = field at capacity)
    log = []
    irrigation_dates = []
    for i, (d, dsp, kc, et0, etc, rain) in enumerate(days):
        ks = max(0.0, (taw - dr) / (taw - raw)) if dr > raw else 1.0   # FAO-56 eq. 84
        etc_adj = etc * ks
        # FAO-56 eq. 85: rain refills the root zone; rain beyond field capacity
        # drains away, so depletion cannot go below zero.
        dr = min(taw, max(dr - rain + etc_adj, 0.0))
        irrigate_today = False
        irrigation_mm = 0.0
        if dr >= raw and left[i] > taw - dr:
            irrigate_today = True
            irrigation_dates.append(d)
            irrigation_mm = dr  # net depth that refills the root zone
            dr = 0.0  # irrigation refills root zone to field capacity

        log.append({
            "date": d.isoformat(), "day_since_planting": dsp,
            "kc": round(kc, 2), "et0": et0, "etc": etc, "ks": round(ks, 2), "rain": rain,
            "depletion_mm": round(dr, 1), "raw_mm": round(raw, 1),
            "irrigate": irrigate_today, "irrigation_mm": round(irrigation_mm, 1)
        })

    return log, irrigation_dates, round(taw, 1), round(raw, 1)


# ---------------------------------------------------------------------------
# 4. Paddy rice -- "how deep is the water standing in the field"
# ---------------------------------------------------------------------------

def run_paddy_balance(weather_series, crop, soil, transplant_date, paddy):
    """
    Daily water-layer balance for transplanted, flooded rice
    (FAO Irrigation Water Management Training Manual No. 4, chapter 4).
    paddy: dict from data_model.json, e.g.
        {"saturation_mm": 200, "water_layer_mm": 100, "refill_at_mm": 50,
         "stop_days_before_harvest": 10}
    soil["paddy_percolation_mm_per_day"]: percolation and seepage (mm/day).

    Day 0 (transplanting): saturation (puddling) + first flooding.
    Each day: layer = min(target, layer + rain) - ETc - percolation;
    rain that would raise the layer above the target overflows the bunds.
    When the layer falls below refill_at_mm it is refilled to the target,
    except in the last stop_days_before_harvest days (the field dries for harvest).
    Returns the daily log and the list of irrigations (date, net mm).
    """
    stages = crop["growth_stages"]
    season = sum(v["days"] for v in stages.values())
    target = paddy["water_layer_mm"]
    perc_rate = soil["paddy_percolation_mm_per_day"]
    last_day = season - paddy["stop_days_before_harvest"]
    layer = 0.0
    log, irrigations = [], []
    for i in range(season + 1):
        d = transplant_date + timedelta(days=i)
        w = weather_series[d]
        kc = kc_on_day(i, stages)
        et0 = calc_et0(w["tmax"], w["tmin"], w["rh_max"], w["rh_min"],
                       w["wind"], w["sun"], w["lat"], w["elev"], d.timetuple().tm_yday)
        etc = et0 * kc
        rain = w.get("rain", 0.0)
        irrigation = 0.0
        if i == 0:
            irrigation = paddy["saturation_mm"] + target   # puddling + first flooding
            layer = target
        layer += rain
        overflow = max(0.0, layer - target)
        layer -= overflow
        perc = perc_rate if layer > 0 else 0.0   # seepage only while the field is flooded
        layer -= etc + perc
        low = layer
        if 0 < i <= last_day and layer < paddy["refill_at_mm"]:
            irrigation = target - layer
            layer = target
        if irrigation:
            irrigations.append((d, round(irrigation, 1)))
        log.append({"date": d.isoformat(), "day_since_transplanting": i, "kc": round(kc, 2),
                    "et0": et0, "etc": round(etc, 2), "rain": rain, "overflow_mm": round(overflow, 1),
                    "percolation_mm": perc, "water_layer_before_mm": round(low, 1),
                    "irrigation_mm": round(irrigation, 1), "water_layer_after_mm": round(layer, 1)})
    return log, irrigations


if __name__ == "__main__":
    print("Water calculation engine loaded successfully.")
    print("calc_et0, kc_on_day, run_water_balance and run_paddy_balance are ready to use.")
