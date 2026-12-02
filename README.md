# ASK PakIS
**Advisory System for Knowledge-based Pakistan Irrigation Scheduling**
MSc Smart Agriculture thesis prototype — Atatürk University, Türkiye
Pilot region: Faisalabad, Punjab, Pakistan

## What's in this package

| File | What it is | How to use it |
|---|---|---|
| `ASK_PakIS.html` | **The finished application.** A complete, single-file web app. | Double-click to open in any browser (Chrome, Edge, Firefox). No installation needed. Needs internet for live weather, the chart and Excel export. |
| `water_engine.py` | The core Python calculation engine (FAO-56 Penman-Monteith + crop coefficients + soil water balance + paddy rice water-layer balance). | For your thesis appendix, and for anyone who wants to run/extend the calculations in Python or Jupyter. |
| `test_engine.py` | Runs the Python engine on the three demo fields in `data_model.json` (wheat, cotton, rice) using synthetic daily weather. | Run with `python3 test_engine.py` (needs `water_engine.py` and `data_model.json` in the same folder). |
| `data_model.json` | The crop, soil, and sample field data the engine is built from. | Not run directly. Useful as a thesis appendix showing your exact parameters. |
| `README.md` | This file. | -- |

## What the app does

1. **Today's date comes from the API.** When the page opens it calls the Open-Meteo weather API, which returns the current date and time in Pakistan (Asia/Karachi) plus the current Faisalabad weather. There is no "today's date" box any more. If there is no internet, the date is taken from the computer clock (in Pakistan time) and the page says so.
2. **Live weather is always on.** There is no checkbox any more. Every schedule uses:
   - recorded daily weather for every past day of the season, up to yesterday (Open-Meteo historical weather API; the last 92 days from the forecast API are used as a backup),
   - the 16-day forecast from today,
   - Faisalabad 1991–2020 climate averages (from the same historical weather service, ERA5 reanalysis) only for days beyond the forecast.
   The page states exactly which weather was used for which dates.
3. The user picks a crop (wheat, cotton, sugarcane, maize or rice), soil type, sowing date (transplanting date for rice), irrigation method and field size. The date is pre-filled with the usual sowing or transplanting time in Faisalabad for that crop, and can be changed. The picture at the top of the page changes with the crop.
4. Optional: the date of the last irrigation. The model then assumes no irrigation since that date, so it can tell the farmer if the field is already late (with FAO-56 water stress, Ks).
5. It shows:
   - **Advice for today**: irrigate today / irrigate in a few days / no irrigation needed, how much water to give, and how much of the safe soil water is already used.
   - **Season summary**: growth stage, next irrigation date, number of irrigations, and total water for the season (mm and m³ for the field size). For sprinkler and drip it also shows the water saved compared with flood irrigation.
   - **A full-season chart**: soil water deficit from sowing to harvest, the irrigation limit (RAW), the point where no water is left (TAW), the forecast period, and every irrigation.
   - **The schedule table** with net water (at the roots), gross water (what to apply, after method losses) and volume in m³.
   - **Downloads**: Excel (three sheets: schedule, full daily water balance, settings and data sources), CSV, and a printable report.

## Method

- Reference evapotranspiration ET₀: FAO-56 Penman-Monteith (Allen et al., 1998), as provided by Open-Meteo for every recorded and forecast day. For days beyond the forecast the app uses the 1991–2020 monthly average of the same daily ET₀ (ERA5 reanalysis of the Copernicus Climate Change Service).
- Crop water use: ETc = Kc × ET₀, with FAO-56 single crop coefficients by growth stage. Kc rises in a straight line from Kc ini to Kc mid during the development stage (FAO-56 eq. 66).
- Daily root-zone water balance (FAO-56 eq. 85, runoff and capillary rise ignored): `Dr(i) = Dr(i-1) − P(i) + ETc(i)`. Rain refills the root zone; rain beyond field capacity drains away.
- Irrigation is recommended when depletion reaches RAW = 0.5 × TAW. The net irrigation depth is the actual depletion on that day (refill to field capacity). Near harvest no irrigation is advised when the water still in the root zone covers all the crop water use left in the season (end-of-season rule).
- **Rice (flooded paddy)** uses a separate daily water-layer balance (FAO Training Manual No. 4, chapter 4): 200 mm to soak and puddle the soil plus 100 mm to flood the field at transplanting; each day the layer loses crop water use and percolation (clay loam 2, loam 5, sandy loam 8 mm/day) and gains rain (rain above 100 mm overflows); the field is refilled to 100 mm when the layer falls to 50 mm; no irrigation in the last 10 days before harvest. Rice has 120 days in the field (30/30/30/30), Kc 1.05 / 1.20 / 0.60 (FAO-56 Table 12), usual transplanting 15 July.
- Gross irrigation = net ÷ field application efficiency. Efficiencies: surface (flood, basin, furrow) 60%, sprinkler 75%, drip 90% — FAO Irrigation Water Management Training Manual No. 4, *Irrigation Scheduling* (Brouwer, Prins & Heibloem, 1989), Annex I: https://www.fao.org/3/t7202e/t7202e08.htm
- Volume: 1 mm over 1 acre = 4.047 m³.

## Validation status (for your Materials and Methods / Results chapter)

- The ET₀ function reproduces the official FAO-56 worked example (Uccle, Belgium, 6 July): 3.88 mm/day vs. FAO's published 3.9 mm/day.
- The web app (JavaScript) was cross-checked against a Python version of the same rules for all 5 crops × 3 soils, with climate averages and with recorded 2025–2026 weather (36 cases): the irrigation dates and amounts were identical in every case. `water_engine.py` gives the same irrigation dates when it is given the same daily ET₀.
- Full validation against the actual CROPWAT software (run independently, side by side) is still a recommended next step.

## Changes in this version (December 2026, update 2)

- **Rice added** as a fifth crop, with a flooded-paddy water balance (see Method).
- **Crop pictures:** the illustration at the top changes with the selected crop.
- **Kc fix:** the old data used a separate, lower Kc at the end of the development stage, so Kc jumped up at the start of mid-season. Kc now rises smoothly from Kc ini to Kc mid, as FAO-56 describes. This raises crop water use during development.
- **End-of-season rule:** no more irrigation a few days before harvest when the soil already holds enough water to finish the season.
- **Climate averages:** now 1991–2020 averages of the same ERA5-based data used for past weather (before: Climate-Data.org values, with estimated wind). Normal-year and real-weather results are therefore directly comparable.
- These changes alter the simulated schedules, so all results in the thesis were recalculated.

## Changes in the previous version (December 2026)

- Removed the "Today's date" box; the date now comes from the Open-Meteo API (Pakistan time).
- Live weather is always used (the checkbox was removed), plus real past weather for the season so far.
- **Rainfall fix:** the old model counted rain only up to that day's crop water use (`min(rain, ETc)`), so rain never refilled the soil. It now follows FAO-56 eq. 85 (applied to both the app and `water_engine.py`). This changes irrigation counts, so re-run any numbers already written in the thesis. Example: in `test_engine.py` the wheat demo field went from 3 to 2 irrigations and the cotton field from 5 to 4.
- **Irrigation depth fix:** the app reported every irrigation as exactly RAW; it now reports the real depletion on that day.
- **Status fix:** on a day when irrigation is due, the old app showed "No irrigation needed yet" (it read the soil after the refill). Fixed.
- **Date fix:** dates are now calculated in a time-zone-safe way, so results are the same on every computer.
- New: last irrigation date, irrigation method and field size, next irrigation date, water saved vs. flood, printable report, Excel settings sheet, new professional design.

## Known limitations (be upfront about these in your thesis)

- Weather for past and forecast days comes from Open-Meteo (weather models and reanalysis such as ERA5), not yet from the official PMD Faisalabad station.
- Climate averages (used only beyond the 16-day forecast) are 1991–2020 monthly means of ERA5-based daily data, not PMD station normals.
- Soil parameters (loam / clay loam / sandy loam) are generic textbook values, not a Faisalabad-specific soil survey.
- Crop coefficients (Kc) are FAO-56 international defaults, not locally calibrated for Punjab varieties.
- Root depth is taken as the full depth from sowing (FAO-56 recommends letting it grow with the crop), and the soil is assumed to be at field capacity at sowing (after the pre-sowing irrigation). Both make early-season irrigation needs look smaller.
- Runoff from heavy rain is not modelled; all rain is assumed to enter the soil (excess above field capacity drains).
- Irrigation efficiencies are FAO indicative values, not measured on Faisalabad farms.
- The app does not yet account for the Warabandi rotational canal schedule — it assumes water is available whenever the model recommends it.
- Rice is modelled under continuous flooding only; alternate wetting and drying (AWD), mid-season drainage and field-measured percolation rates are not yet included, and the percolation rates are FAO class values.

## Data sources and credits

- Weather data by Open-Meteo.com, licensed under CC BY 4.0: https://open-meteo.com/
- Allen, R.G., Pereira, L.S., Raes, D. & Smith, M. (1998). *Crop evapotranspiration — Guidelines for computing crop water requirements.* FAO Irrigation and Drainage Paper 56. https://www.fao.org/3/x0490e/x0490e00.htm
- Brouwer, C., Prins, K. & Heibloem, M. (1989). *Irrigation Water Management: Irrigation Scheduling.* FAO Training Manual No. 4. https://www.fao.org/3/t7202e/t7202e00.htm
- Hersbach, H. et al. (2020). The ERA5 global reanalysis. *Quarterly Journal of the Royal Meteorological Society, 146*, 1999–2049. https://doi.org/10.1002/qj.3803
- Shamim, F., Raza, M. A., Munir, M. S. & Ijaz, M. (2025). Optimizing transplanting dates for excellent grain quality in Basmati rice of Punjab, Pakistan. *Journal of Agricultural Research, 63*(4), 305–312. https://doi.org/10.58475/2025.63.4.1221
