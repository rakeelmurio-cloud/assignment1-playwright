# IT3040 – ITPM Assignment 1
## Playwright Automation – pixelssuite.com Preview Test

---

## Prerequisites
- Python 3.11 or 3.12
- Google Chrome

---

## Installation

```bash
cd /d D:\test_automation_ui\test_automation_ui
pip install -U pip
pip install playwright openpyxl
playwright install
```

---

## Run the Test

```bash
python image_preview_test.py --url "https://www.pixelssuite.com/convert-to-png" --slow-mo-ms 2000
```

---

## What it does
- Uploads a PNG image to the Image Format Conversion page
- Checks if the image preview is displayed
- Saves the result in `execution_results.csv`
- Saves a screenshot in the `results/` folder
