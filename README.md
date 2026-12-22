# Weather-aware truck routing

React + Django app that compares 3 routes using the forecast at each checkpoint's ETA.

## Run
Run the backend and frontend in separate terminals:

    cd backend
    .\venv\Scripts\python.exe manage.py runserver 127.0.0.1:8001

    cd frontend
    npm run dev

Open http://localhost:5173. The frontend proxies `/api` requests to port 8001.
To install dependencies in a fresh checkout, run `pip install -r requirements.txt`
in `backend` and `npm install` in `frontend`.

Run backend tests from `backend`:

    .\venv\Scripts\python.exe manage.py test

## Deploy (Render)
New Web Service, connect the repo, runtime Docker. Set `SECRET_KEY`.
For reliable weather access, set `OPEN_METEO_API_KEY` as a secret environment variable in Render.
This uses Open-Meteo's customer API; without a key, the app uses the rate-limited free endpoint.

## How it decides
- Routes: OSRM; if it offers fewer than 3, detours are added through points beside the midpoint.
- Ranking: No Travel, Severe, High miles, then average risk, then time.
- Each checkpoint covers half the distance to each neighbour.
- Thresholds: boundary values go to the higher band, except exactly 1.00 in/hr rain and 3.0 in/hr snow stay Severe.

## Assumptions and limits
- OSRM uses a car profile: no truck height, weight or hazmat restrictions.
- Trucks average at most 55 mph. Hours-of-service breaks are not modelled.
- Wind is sustained speed, not gusts.
- Heatmap hours are relative to departure.
- Free public APIs have rate limits; long trips at 10 miles may hit them.
- Forecast requests use a trip-sized horizon and cached ~17-mile grid cells to reduce weather API usage.
