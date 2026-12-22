
import os
import re
import time
import json
import base64
from pathlib import Path

import requests
from dotenv import load_dotenv

from branch_utils import normalize_branch


# --------------------------------------------------
# 1. CONFIGURATION
# --------------------------------------------------

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

API_KEY = os.getenv("OPENROUTER_API_KEY")
FLASK_URL = os.getenv("FLASK_URL", "http://127.0.0.1:5000").rstrip("/")
EVENT_ID = os.getenv("EVENT_ID")
SCANNER_TOKEN = os.getenv("SCANNER_TOKEN", "")

IMAGE_DIR = BASE_DIR / "captured_images"
IMAGE_DIR.mkdir(parents=True, exist_ok=True)

MODEL = "openai/gpt-5.4-nano"

HEADERS = {
    "Authorization": f"Bearer {API_KEY}",
    "Content-Type": "application/json",
    "HTTP-Referer": "http://localhost",
    "X-Title": "College Event Attendance System",
}


# --------------------------------------------------
# 2. VALIDATE CONFIGURATION
# --------------------------------------------------

if not API_KEY:
    raise ValueError("OPENROUTER_API_KEY is missing from .env")

if not EVENT_ID:
    raise ValueError("EVENT_ID is missing from .env")

try:
    EVENT_ID = int(EVENT_ID)
except ValueError:
    raise ValueError("EVENT_ID must be a number")


# --------------------------------------------------
# 3. WAIT UNTIL IMAGE IS FULLY WRITTEN
# --------------------------------------------------

def wait_for_stable_image(image_path):
    previous_size = -1
    stable_count = 0

    for _ in range(15):
        if not image_path.exists():
            return False

        current_size = image_path.stat().st_size

        if current_size > 0 and current_size == previous_size:
            stable_count += 1
            if stable_count >= 2:
                return True
        else:
            stable_count = 0

        previous_size = current_size
        time.sleep(0.5)

    return False


# --------------------------------------------------
# 4. CONVERT IMAGE TO BASE64
# --------------------------------------------------

def encode_image(image_path):
    with open(image_path, "rb") as image_file:
        return base64.b64encode(image_file.read()).decode("utf-8")


# --------------------------------------------------
# 5. EXTRACT STUDENT DETAILS USING OPENROUTER
# --------------------------------------------------

def extract_student_details(image_path):
    print(f"\nReading ID card: {image_path.name}")

    image_base64 = encode_image(image_path)

    payload = {
        "model": MODEL,
        "messages": [
            {
                "role": "user",
                "content": [
                    {
                        "type": "text",
                        "text": """
Read the college ID card in this image.

Extract these fields:
- name
- register_number
- branch

Return only valid JSON in this exact format:
{
  "name": "Student Name",
  "register_number": "Y24ACM472",
  "branch": "AIML"
}

Rules:
1. Do not guess unreadable information.
2. Preserve the register number exactly as printed.
3. Do not include markdown or explanations.
4. If a field cannot be read, return an empty string for it.
"""
                    },
                    {
                        "type": "image_url",
                        "image_url": {
                            "url": f"data:image/jpeg;base64,{image_base64}"
                        }
                    }
                ]
            }
        ],
        "temperature": 0,
        "max_tokens": 96,
        "reasoning": {"effort": "none"},
        "response_format": {"type": "json_object"},
        "provider": {"order": ["openai"], "allow_fallbacks": True},
        "service_tier": "priority"
    }

    response = requests.post(
        "https://openrouter.ai/api/v1/chat/completions",
        headers=HEADERS,
        json=payload,
        timeout=5
    )

    print("OpenRouter status:", response.status_code)

    if not response.ok:
        print("OpenRouter error:", response.text)
        return None

    result = response.json()
    content = result["choices"][0]["message"]["content"]

    if isinstance(content, list):
        content = "".join(
            part.get("text", "")
            for part in content
            if isinstance(part, dict)
        )

    content = content.strip()
    content = re.sub(r"^```(?:json)?\s*", "", content)
    content = re.sub(r"\s*```$", "", content)

    try:
        student = json.loads(content)
    except json.JSONDecodeError:
        print("Could not parse model response:")
        print(content)
        return None

    print("Extracted details:", student)
    return student


# --------------------------------------------------
# 6. GET BATCH YEAR AND ENTRY TYPE
# --------------------------------------------------

def get_entry_details(register_number):
    """
    Expected formats:
    Y24ACM472 -> regular, batch year 2024
    L25ACM541 -> lateral, batch year 2025
    """

    register_number = register_number.strip().upper()

    match = re.fullmatch(r"([YL])(\d{2})[A-Z]+\d+", register_number)

    if not match:
        print("Invalid register number format:", register_number)
        return None

    entry_letter = match.group(1)
    year_digits = match.group(2)

    batch_year = 2000 + int(year_digits)
    entry_type = "regular" if entry_letter == "Y" else "lateral"

    return batch_year, entry_type


# --------------------------------------------------
# 7. SEND ATTENDANCE TO FLASK
# --------------------------------------------------

def send_attendance(student):
    name = str(student.get("name", "")).strip()
    register_number = str(
        student.get("register_number", "")
    ).strip().upper()
    branch = normalize_branch(student.get("branch", ""))

    if not name or not register_number or not branch:
        print("Missing student details. Attendance not submitted.")
        return False

    entry_details = get_entry_details(register_number)

    if entry_details is None:
        print("Could not determine admission details.")
        return False

    batch_year, entry_type = entry_details

    payload = {
        "event_id": EVENT_ID,
        "register_number": register_number,
        "student_name": name,
        "branch": branch,
        "batch_year": batch_year,
        "entry_type": entry_type
    }

    print("\nSending attendance data:")
    print(json.dumps(payload, indent=4))

    try:
        response = requests.post(
            f"{FLASK_URL}/api/attendance",
            json=payload,
            headers={"X-Scanner-Token": SCANNER_TOKEN},
            timeout=30
        )

        print("Attendance API status:", response.status_code)
        print("Attendance API response:", response.text)

        if not response.ok:
            print("Attendance API request failed.")
            return False

        try:
            result = response.json()
        except ValueError:
            print("API did not return valid JSON.")
            return False

        if result.get("success"):
            print("Attendance saved successfully!")
            return True

        print("Attendance was not saved:", result.get("message", result))
        return False

    except requests.RequestException as error:
        print("Could not connect to Flask:", error)
        return False


# --------------------------------------------------
# 8. PROCESS ONE IMAGE
# --------------------------------------------------

def process_image(image_path):
    if not wait_for_stable_image(image_path):
        print("Image is missing or still being written.")
        return False

    student = extract_student_details(image_path)

    if not student:
        print("Student details could not be extracted.")
        return False

    return send_attendance(student)


# --------------------------------------------------
# 9. WATCH FOR NEW IMAGES
# --------------------------------------------------

def watch_images():
    print("========================================")
    print(" COLLEGE EVENT ATTENDANCE READER")
    print("========================================")
    print("Watching folder:", IMAGE_DIR)
    print("Event ID:", EVENT_ID)
    print("Flask URL:", FLASK_URL)
    print("Press Ctrl+C to stop.")
    print("----------------------------------------")

    processed_images = set()

    while True:
        try:
            images = sorted(
                IMAGE_DIR.glob("*.jpg"),
                key=lambda path: path.stat().st_mtime
            )

            for image_path in images:
                if image_path.name in processed_images:
                    continue

                print("\nNew image detected:", image_path.name)

                success = process_image(image_path)

                # Avoid repeatedly charging the vision API for the
                # same image. Failed images are reported in the output.
                processed_images.add(image_path.name)

                if not success:
                    print("Processing failed for:", image_path.name)

            time.sleep(1)

        except KeyboardInterrupt:
            print("\nReader stopped.")
            break

        except Exception as error:
            print("Unexpected reader error:", error)
            time.sleep(2)


# --------------------------------------------------
# 10. START READER
# --------------------------------------------------

if __name__ == "__main__":
    watch_images()