# ClearHaul

Helps a truck driver pick the safest route for the weather, the load and the clock.

Enter an origin, destination, departure time and load weight. ClearHaul finds three routes, checks the forecast at every checkpoint **for the time the truck will be there**, scores the risk and recommends one. A heatmap shows the weather along the corridor for the 48 hours after departure.

**Live app:** https://clearhaul-ten.vercel.app

**Stack:** React 19, TypeScript, MapLibre GL, Django 6, Django REST Framework. No API keys and no database.

## Run it

You need Python 3.12+ and Node 22+.

```bash
# API, on http://localhost:8000
cd backend
python -m venv .venv
.venv/Scripts/activate        # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
python manage.py runserver

# UI, in a second terminal, on http://localhost:5173
cd frontend
npm install
npm run dev
```

After `npm run build`, Django serves the UI as well, so port 8000 is the whole app. With Docker: `docker build -t clearhaul . && docker run -p 8000:8000 clearhaul`.

Tests: `python manage.py test` in `backend`, `npm test` in `frontend`.

## Deploy

**Vercel:** import the repository. [`vercel.json`](vercel.json) serves the React build from the CDN and sends `/api/*` to Django. The forecast cache is in memory, so each running instance keeps its own.

**Render:** choose **New > Blueprint** and pick the repository. [`render.yaml`](render.yaml) runs the [`Dockerfile`](Dockerfile) as one web service.

| Variable | Purpose | Default |
| --- | --- | --- |
| `DJANGO_ALLOWED_HOSTS` | Comma-separated host names (Vercel's and Render's are added automatically) | `localhost,127.0.0.1` |
| `DJANGO_SECRET_KEY` | Django secret | random at each start |
| `DJANGO_DEBUG` | `1` turns on debug mode | `0` |
| `OPEN_METEO_API_KEY` | Uses Open-Meteo's paid endpoint, for higher limits | none |

## How it works

```
React UI ── POST /api/plan/ ────► routing ► checkpoints + ETAs ► forecasts ► risk ► ranking
         ── POST /api/heatmap/ ─► corridor grid ► forecasts ► 49 hourly frames
         ── GET  /api/geocode/ ─► place search
```

| File (`backend/trips/`) | Job |
| --- | --- |
| `routing.py` | Three distinct routes, with time and distance at every point |
| `weather.py` | Forecast fetching, caching and lookup at a given moment |
| `risk.py` | Thresholds and load rules, defined once |
| `recommend.py` | Ranking and the sentence that explains it |
| `planner.py` | Joins the steps above for one trip |
| `heatmap.py` | Weather grid around the routes |

### Routes

[Valhalla](https://valhalla.github.io/valhalla/)'s truck profile finds the routes, using the load plus 35,000 lb for the empty truck. If it returns fewer than three that differ by at least 15% of their length, the app asks for routes through points to either side of the direct line, snapped to main roads. It drops any that double back or take over 1.6 times as long.

The public Valhalla server stops at 1,500 km. Longer trips use [OSRM](https://project-osrm.org/), which routes for cars, and the app tells the driver so.

### Weather

Checkpoints fall every 10, 25 or 50 miles, plus the destination. Each ETA comes from the routing engine's own speeds, road by road. [Open-Meteo](https://open-meteo.com/) supplies hourly forecasts:

- **Wind** is a reading at the hour, so it is interpolated to the ETA. The rules use sustained wind; gusts appear in the map popup.
- **Rain and snow** are totals for the hour *before* each timestamp, so the app reads the total for the hour that contains the ETA.
- **Readings are judged before rounding**, so 1.004 in/hr of rain is No travel. Extra decimals are shown only when the rounded number would contradict the level.
- A missing forecast stops the plan with a message. It is never treated as good weather.

### Risk

A checkpoint's risk is its worst single condition after the load rules. It applies to the road halfway to each neighbouring checkpoint, which gives the miles at each level and the distance-weighted average (Low 0 to No travel 4).

Where the brief's ranges touch, the higher level applies (0.25 in/hr of rain is High). The exception is the top of the rain and snow tables, where No travel starts *above* 1.00 and 3.0 in/hr.

### Recommendation

Routes are ranked by fewest No travel miles, fewest Severe miles, fewest High miles, lowest average risk, then shortest time.

- **No travel miles come first.** The brief's order doesn't mention them, but a road that must not be driven is worse than any Severe stretch. If every route has some, the app advises not leaving at that time.
- **Average risk is compared to one decimal**, as displayed, so a 0.01 difference can't outweigh hours of driving.

### Heatmap

The server returns a coarse grid of up to 250 points for 49 hours. The browser works out once which grid points each pixel blends, so moving the slider only repeats a weighted sum. A redraw took about 1 ms on integrated graphics, and requests are only made when a new trip is planned. The slider starts at the departure time, and the truck marker shows where the truck will be at that hour.

## Known limits

- ETAs assume continuous driving at normal speeds: no rest breaks, fuel stops, live traffic or weather delays. Long trips need the driver's own stops added.
- Trips must leave within 10 days and finish inside the 16-day forecast.
- The public routing and weather services are free and shared, with rate limits and no uptime guarantee. Open-Meteo allows 600 locations a minute and a long trip can use most of that, so planning several in a row may pause for up to a minute. Open-Meteo's free tier is for non-commercial use.
- Very long trips sampled every 10 miles share forecasts between nearby checkpoints to stay within the weather quota.
- This is a planning aid. Official warnings and road closures take priority.
