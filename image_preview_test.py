from playwright.sync_api import sync_playwright
from pathlib import Path
import argparse
import base64
import time
import sys
import csv


DEFAULT_URL = "https://www.pixelssuite.com/convert-to-png"
DEFAULT_TIMEOUT_MS = 60000
DEFAULT_SLOW_MO_MS = 0

PNG_1X1_BASE64 = (
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMB/6X9wYQAAAAASUVORK5CYII="
)


def configure_stdout():
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    except Exception:
        pass


def parse_args():
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default=DEFAULT_URL)
    parser.add_argument("--png", default="sample.png")
    parser.add_argument("--out-dir", default="results")
    parser.add_argument("--csv", default="execution_results.csv")
    parser.add_argument("--headless", action="store_true", default=False)
    parser.add_argument("--timeout-ms", type=int, default=DEFAULT_TIMEOUT_MS)
    parser.add_argument("--slow-mo-ms", type=int, default=DEFAULT_SLOW_MO_MS)
    return parser.parse_args()


def create_default_png_if_missing(file_path: Path):
    file_path.parent.mkdir(parents=True, exist_ok=True)
    if not file_path.exists():
        file_path.write_bytes(base64.b64decode(PNG_1X1_BASE64))


def find_and_upload_file(page, png_path: str, timeout_ms: int):
    # Strategy 1: make all file inputs visible and use directly
    try:
        page.evaluate("""
            () => {
                document.querySelectorAll('input[type="file"]').forEach(el => {
                    el.style.cssText = 'display:block!important;visibility:visible!important;opacity:1!important;width:100px!important;height:100px!important;position:fixed!important;top:0!important;left:0!important;z-index:99999!important;';
                    el.removeAttribute('hidden');
                });
            }
        """)
        page.wait_for_timeout(500)
        file_input = page.locator('input[type="file"]').first
        if file_input.count() > 0:
            file_input.set_input_files(png_path)
            print("Upload strategy 1 succeeded (direct file input).")
            return True
    except Exception as e:
        print(f"Strategy 1 failed: {e}")

    # Strategy 2: file chooser by clicking upload triggers
    try:
        upload_selectors = [
            "button:has-text('Select')",
            "button:has-text('Upload')",
            "button:has-text('Choose')",
            "button:has-text('Browse')",
            "label[for]",
            "[class*='upload-area']",
            "[class*='dropzone']",
            "[class*='drop-zone']",
            "[class*='file-upload']",
            "div[class*='upload']",
        ]
        for selector in upload_selectors:
            try:
                el = page.locator(selector).first
                if el.count() > 0:
                    with page.expect_file_chooser(timeout=8000) as fc_info:
                        el.click()
                    fc = fc_info.value
                    fc.set_files(png_path)
                    print(f"Upload strategy 2 succeeded with selector: {selector}")
                    return True
            except Exception:
                continue
    except Exception as e:
        print(f"Strategy 2 failed: {e}")

    # Strategy 3: try each file input individually
    try:
        count = page.locator('input[type="file"]').count()
        print(f"Found {count} file input(s) on page.")
        for i in range(count):
            try:
                inp = page.locator('input[type="file"]').nth(i)
                inp.set_input_files(png_path)
                print(f"Upload strategy 3 succeeded on input #{i}.")
                return True
            except Exception as ie:
                print(f"  Input #{i} failed: {ie}")
    except Exception as e:
        print(f"Strategy 3 failed: {e}")

    return False


def check_preview_visible(page):
    script = """
    () => {
        const visible = (el) => !!(el && el.getClientRects && el.getClientRects().length > 0);

        const labels = Array.from(document.querySelectorAll("*"))
            .filter(el => el.childElementCount === 0)
            .filter(el => (el.textContent || "").trim().toLowerCase().includes("preview"))
            .filter(visible);

        for (const label of labels) {
            let parent = label;
            for (let i = 0; i < 8 && parent; i++) {
                const media = Array.from(parent.querySelectorAll("img, canvas, svg, video")).filter(visible);
                if (media.length > 0) return true;
                parent = parent.parentElement;
            }
        }

        const imgs = Array.from(document.querySelectorAll("img")).filter(visible).filter(el =>
            el.src && (el.src.startsWith("blob:") || el.src.startsWith("data:") || el.naturalWidth > 10)
        );
        if (imgs.length > 0) return true;

        const canvases = Array.from(document.querySelectorAll("canvas"))
            .filter(visible)
            .filter(el => el.width > 10 && el.height > 10);
        if (canvases.length > 0) return true;

        return false;
    }
    """
    return page.evaluate(script)


def write_result_to_csv(csv_path: Path, row: dict):
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = ["file_type", "file_path", "preview_detected", "status", "screenshot"]
    file_exists = csv_path.exists()
    with csv_path.open("a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        if not file_exists:
            writer.writeheader()
        writer.writerow({
            "file_type": row.get("file_type", ""),
            "file_path": row.get("file_path", ""),
            "preview_detected": row.get("preview_detected", ""),
            "status": row.get("status", ""),
            "screenshot": row.get("screenshot", ""),
        })


def run_test():
    configure_stdout()
    args = parse_args()

    png_path = Path(args.png).resolve()
    out_dir = Path(args.out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    csv_path = Path(args.csv).resolve()
    create_default_png_if_missing(png_path)

    result = {
        "file_type": "PNG",
        "file_path": str(png_path),
        "preview_detected": False,
        "status": "FAIL",
        "screenshot": "",
    }

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=args.headless, slow_mo=args.slow_mo_ms)
        page = browser.new_page()
        page.set_default_timeout(args.timeout_ms)

        try:
            page.goto(args.url, wait_until="domcontentloaded")
            try:
                page.wait_for_load_state("networkidle", timeout=15000)
            except Exception:
                pass
            page.wait_for_timeout(3000)

            uploaded = find_and_upload_file(page, str(png_path), args.timeout_ms)
            if not uploaded:
                raise RuntimeError("File upload input was not found.")

            page.wait_for_timeout(4000)

            deadline = time.time() + (args.timeout_ms / 1000)
            preview_found = False
            while time.time() < deadline:
                if check_preview_visible(page):
                    preview_found = True
                    break
                page.wait_for_timeout(500)

            status = "PASS" if preview_found else "FAIL"
            screenshot_path = out_dir / f"preview_{status.lower()}.png"
            page.screenshot(path=str(screenshot_path), full_page=True)

            result = {
                "file_type": "PNG",
                "file_path": str(png_path),
                "preview_detected": preview_found,
                "status": status,
                "screenshot": str(screenshot_path),
            }

            print("========== TEST RESULT ==========")
            print(f"PNG file        : {png_path}")
            print(f"Preview detected: {preview_found}")
            print(f"Status          : {status}")
            print(f"Screenshot      : {screenshot_path}")
            print(f"CSV             : {csv_path}")

        except Exception as e:
            error_screenshot = out_dir / "preview_error.png"
            try:
                page.screenshot(path=str(error_screenshot), full_page=True)
            except Exception:
                pass
            result["screenshot"] = str(error_screenshot)

            print("========== TEST RESULT ==========")
            print(f"PNG file        : {png_path}")
            print("Preview detected: False")
            print("Status          : FAIL")
            print(f"Screenshot      : {error_screenshot}")
            print(f"CSV             : {csv_path}")
            print(f"Error           : {e}")

        finally:
            browser.close()

    write_result_to_csv(csv_path, result)


if __name__ == "__main__":
    run_test()