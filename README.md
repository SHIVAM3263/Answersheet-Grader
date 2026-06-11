# CS348 Answersheet Grader — Django Web App

Web-based replacement for the OpenCV GUI in GetBoundaries.py.
All original scripts from CS348-Scripts are in `/scripts/`.

## Setup

```bash
pip install requirements.txt

cd answersheet_grader
python manage.py migrate
python manage.py runserver
```

Then open http://127.0.0.1:8000

## Workflow

### Step 1 — Upload answer sheet
Upload any one representative answer sheet PDF via the home page.

### Step 2 — Define boundaries in the PDF viewer
- Open the viewer for the uploaded sheet
- Click **two points** on the canvas (top-left → bottom-right of the region)
- The boundary `{x, y, w, h}` is computed automatically (same logic as GetBoundaries.py)
- Label it (Roll Number / Name / Answer 1 / etc.) and save
- Repeat for every region you need

### Step 3 — Copy boundaries to scripts
Go to **View All Regions** to see the ready-to-use Python snippet for all boundaries.
Paste the x, y, w, h values into:
- `ExtractRollNumber.py` for renaming PDFs by roll number
- `GetImagesAndCSV.py` for extracting question-wise images and generating submission CSV

### Step 4 — Run scripts
```bash
python scripts/ExtractRollNumber.py   # renames all answer sheets
python scripts/GetImagesAndCSV.py     # extracts question images + CSV
```

## API Endpoints

| Method | URL | Description |
|--------|-----|-------------|
| GET | `/` | Home / upload |
| POST | `/upload/` | Upload PDF |
| GET | `/viewer/<id>/` | Interactive PDF viewer |
| GET | `/api/get-page-image/` | Returns page as base64 PNG |
| POST | `/api/compute-boundary/` | Computes {x,y,w,h} from 2 points |
| POST | `/api/save-region/` | Save a labelled region |
| DELETE | `/api/delete-region/<id>/` | Delete a region |
| GET | `/api/get-regions/<id>/` | List all regions for a sheet |
| GET | `/regions/<id>/` | Summary page with Python snippet |
