
import os
import sys
import subprocess
import threading
import time
import base64
import json
import re
import hmac
from pathlib import Path
from functools import wraps
from datetime import datetime

import requests
from flask import (
    Flask, render_template, request, redirect, url_for,
    session, flash, send_file, abort, jsonify
)
from werkzeug.middleware.proxy_fix import ProxyFix

from database import init_db, get_db_connection
from attendance import mark_attendance, get_event_attendance
from year_calculator import calculate_year
from branch_utils import normalize_branch
from report_generator import (
    generate_csv, generate_excel, generate_pdf
)

# --------------------------------------------------
# 1. APPLICATION CONFIGURATION
# --------------------------------------------------

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

app = Flask(__name__)
app.config.update(
    MAX_CONTENT_LENGTH=8 * 1024 * 1024,
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    PERMANENT_SESSION_LIFETIME=60 * 60 * 12,
)

# Render and other reverse proxies terminate HTTPS before forwarding to Flask.
app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1, x_port=1)

SECRET_KEY = os.getenv("FLASK_SECRET_KEY")
if not SECRET_KEY:
    raise RuntimeError("FLASK_SECRET_KEY is not configured.")
app.secret_key = SECRET_KEY
app.config["SESSION_COOKIE_SECURE"] = os.getenv("APP_ENV", "development").lower() == "production"

@app.template_filter("ddmmyyyy")
def ddmmyyyy(value):
    """Format application dates consistently as DD/MM/YYYY."""
    if not value:
        return ""
    try:
        return datetime.strptime(str(value)[:10], "%Y-%m-%d").strftime("%d/%m/%Y")
    except (TypeError, ValueError):
        return str(value)

BASE_DIR = Path(__file__).resolve().parent
CAMERA_SCRIPT = BASE_DIR / "scanning.py"
READER_SCRIPT = BASE_DIR / "scanner" / "id_card_reader.py"

init_db()

ADMIN_USERNAME = os.getenv("ADMIN_USERNAME")
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD")
if not ADMIN_USERNAME or not ADMIN_PASSWORD:
    raise RuntimeError("ADMIN_USERNAME and ADMIN_PASSWORD must be configured.")

APP_URL = os.getenv("APP_URL", "").rstrip("/")

# --------------------------------------------------
# 2. SCANNER PROCESS MANAGEMENT
# --------------------------------------------------

camera_process = None
reader_process = None
scanner_event_id = None
scanner_lock = threading.Lock()

# Reuse the HTTPS connection to OpenRouter between scans. This avoids a
# repeated TCP/TLS setup for every ID while keeping the model/request payload
# unchanged.
openrouter_session = requests.Session()


def scanner_is_running():
    global camera_process, reader_process

    with scanner_lock:
        return (
            (camera_process is not None
             and camera_process.poll() is None)
            or
            (reader_process is not None
             and reader_process.poll() is None)
        )


def stop_scanner_processes():
    global camera_process, reader_process, scanner_event_id

    with scanner_lock:
        processes = [reader_process, camera_process]

        for process in processes:
            if process is not None and process.poll() is None:
                process.terminate()

        for process in processes:
            if process is not None and process.poll() is None:
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()

        camera_process = None
        reader_process = None
        scanner_event_id = None


def start_scanner_processes(event_id):
    global camera_process, reader_process, scanner_event_id

    with scanner_lock:
        if (
            (camera_process is not None
             and camera_process.poll() is None)
            or
            (reader_process is not None
             and reader_process.poll() is None)
        ):
            return False, "A scanner is already running."

        camera_process = None
        reader_process = None
        scanner_event_id = None

        if not CAMERA_SCRIPT.is_file():
            return False, f"Camera script not found: {CAMERA_SCRIPT}"

        if not READER_SCRIPT.is_file():
            return False, f"Reader script not found: {READER_SCRIPT}"

        reader_env = os.environ.copy()
        reader_env["EVENT_ID"] = str(event_id)
        reader_env.setdefault(
            "FLASK_URL", "http://127.0.0.1:5000"
        )

        try:
            camera_process = subprocess.Popen(
                [sys.executable, str(CAMERA_SCRIPT)],
                cwd=str(BASE_DIR)
            )

            reader_process = subprocess.Popen(
                [sys.executable, str(READER_SCRIPT)],
                cwd=str(BASE_DIR),
                env=reader_env
            )

            scanner_event_id = event_id
            return True, "Camera and ID card reader started."

        except Exception as error:
            app.logger.exception("Could not start scanner.")

            for process in (reader_process, camera_process):
                if process is not None and process.poll() is None:
                    process.terminate()

            camera_process = None
            reader_process = None
            scanner_event_id = None

            return False, f"Could not start scanner: {error}"


# --------------------------------------------------
# 3. SECURITY / REQUEST PROTECTION
# --------------------------------------------------

CSRF_EXEMPT_PATHS = {"healthz", "static"}
CSRF_UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


def get_csrf_token():
    token = session.get("csrf_token")
    if not token:
        token = os.urandom(32).hex()
        session["csrf_token"] = token
    return token


@app.context_processor
def inject_security_helpers():
    return {"csrf_token": get_csrf_token}


@app.before_request
def protect_requests():
    if request.method in CSRF_UNSAFE_METHODS and request.endpoint not in CSRF_EXEMPT_PATHS:
        expected = session.get("csrf_token")
        provided = request.form.get("csrf_token") or request.headers.get("X-CSRFToken")
        if not expected or not provided or not hmac.compare_digest(expected, provided):
            if request.path.startswith("/api/"):
                return jsonify(success=False, message="Security token expired. Refresh and try again."), 403
            abort(403, description="Security token expired. Please refresh the page and try again.")


@app.after_request
def add_security_headers(response):
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("Permissions-Policy", "camera=(self), microphone=()")
    if request.is_secure or os.getenv("APP_ENV", "").lower() == "production":
        response.headers.setdefault(
            "Strict-Transport-Security",
            "max-age=31536000; includeSubDomains"
        )
    return response


@app.get("/healthz")
def healthz():
    try:
        conn = get_db_connection()
        conn.execute("SELECT 1").fetchone()
        conn.close()
        return jsonify(status="ok"), 200
    except Exception:
        app.logger.exception("Health check failed.")
        return jsonify(status="error"), 503


# --------------------------------------------------
# 4. LOGIN PROTECTION
# --------------------------------------------------

def login_required(route):
    @wraps(route)
    def wrapper(*args, **kwargs):
        if not session.get("admin_logged_in"):
            flash("Please log in first.")
            return redirect(url_for("login"))
        return route(*args, **kwargs)
    return wrapper


# --------------------------------------------------
# 4. HOME AND LOGIN
# --------------------------------------------------

@app.route("/")
def index():
    if session.get("admin_logged_in"):
        return redirect(url_for("dashboard"))
    return redirect(url_for("login"))


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")

        if username == ADMIN_USERNAME and password == ADMIN_PASSWORD:
            session.clear()
            session["admin_logged_in"] = True
            session["csrf_token"] = os.urandom(32).hex()
            session.permanent = True
            flash("Login successful.")
            return redirect(url_for("dashboard"))

        flash("Invalid username or password.")

    return render_template("login.html")


@app.route("/logout")
def logout():
    if session.get("admin_logged_in"):
        stop_scanner_processes()

    session.clear()
    flash("You have been logged out.")
    return redirect(url_for("login"))


# --------------------------------------------------
# 5. ADMIN DASHBOARD
# --------------------------------------------------

@app.route("/dashboard")
@login_required
def dashboard():
    conn = get_db_connection()
    try:
        events = conn.execute("""
            SELECT
                e.id,
                e.event_name,
                e.event_date,
                e.venue,
                e.status,
                COUNT(DISTINCT a.student_id) AS total_attendees
            FROM events e
            LEFT JOIN attendance a ON e.id = a.event_id
            GROUP BY e.id
            ORDER BY e.id DESC
        """).fetchall()
    finally:
        conn.close()

    return render_template("dashboard.html", events=events)


# --------------------------------------------------
# 6. CREATE EVENT
# --------------------------------------------------

@app.route("/create-event", methods=["GET", "POST"])
@login_required
def create_event():
    if request.method == "POST":
        event_name = request.form.get("event_name", "").strip()
        event_date = request.form.get("event_date", "").strip()
        event_type = request.form.get("event_type", "Other").strip()
        venue = request.form.get("venue", "").strip()

        if event_type == "Other":
            event_type = request.form.get(
                "custom_event_type", ""
            ).strip()

        try:
            # <input type="date"> submits ISO format: YYYY-MM-DD.
            event_date = datetime.strptime(
                event_date, "%Y-%m-%d"
            ).strftime("%Y-%m-%d")
        except ValueError:
            flash("Please select a valid event date.")
            return render_template("create_event.html")

        if not event_name or not event_type or not venue:
            flash("Please fill in all event details.")
            return render_template("create_event.html")

        conn = get_db_connection()
        try:
            conn.execute("""
                INSERT INTO events
                    (event_name, event_type, event_date, venue, status)
                VALUES (?, ?, ?, ?, ?)
            """, (
                event_name, event_type, event_date, venue, "active"
            ))
            conn.commit()
            flash("Event created successfully.")
        except Exception:
            conn.rollback()
            app.logger.exception("Event creation failed.")
            flash("Could not create the event.")
        finally:
            conn.close()

        return redirect(url_for("dashboard"))

    return render_template("create_event.html")


# --------------------------------------------------
# 7. VIEW EVENT ATTENDANCE
# --------------------------------------------------

@app.route("/event/<int:event_id>")
@login_required
def event_attendance(event_id):
    conn = get_db_connection()
    try:
        event = conn.execute(
            "SELECT * FROM events WHERE id = ?", (event_id,)
        ).fetchone()

        if event is None:
            abort(404)

        attendance = conn.execute("""
            SELECT
                s.register_number,
                s.student_name,
                s.branch,
                s.year,
                a.check_in_time
            FROM attendance a
            JOIN students s ON a.student_id = s.id
            WHERE a.event_id = ?
            ORDER BY a.check_in_time
        """, (event_id,)).fetchall()
    finally:
        conn.close()

    return render_template(
        "event_attendance.html",
        event=event,
        attendance=attendance
    )


# --------------------------------------------------
# 8. SCANNER PAGE
# --------------------------------------------------

@app.route("/scan/<int:event_id>")
@login_required
def scan_attendance(event_id):
    conn = get_db_connection()
    try:
        event = conn.execute(
            "SELECT * FROM events WHERE id = ?", (event_id,)
        ).fetchone()
    finally:
        conn.close()

    if event is None:
        abort(404)

    running = (
        scanner_is_running()
        and scanner_event_id == event_id
    )

    return render_template(
        "scan_attendance.html",
        event=event,
        scanner_running=running,
        attendance=get_event_attendance(event_id)
    )


# --------------------------------------------------
# 9. START SCANNER
# --------------------------------------------------

@app.route("/start-scanner/<int:event_id>", methods=["POST"])
@login_required
def start_scanner(event_id):
    conn = get_db_connection()
    try:
        event = conn.execute(
            "SELECT id, status FROM events WHERE id = ?",
            (event_id,)
        ).fetchone()
    finally:
        conn.close()

    if event is None:
        abort(404)

    if event["status"] != "active":
        flash("You can only scan an active event.")
        return redirect(url_for("scan_attendance", event_id=event_id))

    if os.getenv("APP_ENV", "development").lower() == "production":
        flash("Use the browser camera scanner on the Scan page.")
        return redirect(url_for("scan_attendance", event_id=event_id))

    success, message = start_scanner_processes(event_id)
    flash(message)

    return redirect(url_for("scan_attendance", event_id=event_id))


# --------------------------------------------------
# 10. STOP SCANNER
# --------------------------------------------------

@app.route("/stop-scanner/<int:event_id>", methods=["POST"])
@login_required
def stop_scanner(event_id):
    if scanner_event_id == event_id:
        stop_scanner_processes()
        flash("Camera and ID card reader stopped.")
    else:
        flash("No scanner is running for this event.")

    return redirect(url_for("scan_attendance", event_id=event_id))


# --------------------------------------------------
# 11. REPORTS
# --------------------------------------------------

@app.route("/reports/<int:event_id>")
@login_required
def reports(event_id):
    conn = get_db_connection()
    try:
        event = conn.execute(
            "SELECT * FROM events WHERE id = ?", (event_id,)
        ).fetchone()

        raw_branches = conn.execute("""
            SELECT DISTINCT s.branch
            FROM attendance a
            JOIN students s ON s.id = a.student_id
            WHERE a.event_id = ?
            ORDER BY s.branch
        """, (event_id,)).fetchall()
        normalized_branches = sorted({
            normalize_branch(row["branch"])
            for row in raw_branches
            if normalize_branch(row["branch"])
        })
        branches = [{"branch": branch} for branch in normalized_branches]

        years = conn.execute("""
            SELECT DISTINCT s.year
            FROM attendance a
            JOIN students s ON s.id = a.student_id
            WHERE a.event_id = ?
            ORDER BY s.year
        """, (event_id,)).fetchall()
    finally:
        conn.close()

    if event is None:
        abort(404)

    return render_template(
        "reports.html",
        event=event,
        branches=branches,
        years=years
    )


@app.route("/download-report/<int:event_id>/<report_type>")
@login_required
def download_report(event_id, report_type):
    if report_type not in {"csv", "excel", "pdf"}:
        abort(404)

    branch = request.args.get("branch", "").strip()
    year = request.args.get("year", "").strip()

    if year and not year.isdigit():
        abort(400)

    try:
        from report_generator import generate_filtered_report

        path = generate_filtered_report(
            event_id,
            report_type,
            branch or None,
            int(year) if year else None
        )

        return send_file(
            path,
            as_attachment=True,
            download_name=os.path.basename(path)
        )
    except ValueError as error:
        abort(404, description=str(error))


# --------------------------------------------------
# 12. DELETE OPTIONS
# --------------------------------------------------

@app.route("/delete-event/<int:event_id>", methods=["POST"])
@login_required
def delete_event(event_id):
    if scanner_event_id == event_id:
        stop_scanner_processes()

    conn = get_db_connection()
    try:
        conn.execute(
            "DELETE FROM attendance WHERE event_id = ?", (event_id,)
        )
        conn.execute(
            "DELETE FROM events WHERE id = ?", (event_id,)
        )
        conn.commit()
        flash("Event and its attendance records deleted.")
    except Exception:
        conn.rollback()
        app.logger.exception("Event deletion failed.")
        flash("Could not delete the event.")
    finally:
        conn.close()

    return redirect(url_for("dashboard"))


@app.route(
    "/delete-attendance/<int:event_id>/<register_number>",
    methods=["POST"]
)
@login_required
def delete_attendance(event_id, register_number):
    conn = get_db_connection()
    try:
        conn.execute("""
            DELETE FROM attendance
            WHERE event_id = ?
              AND student_id = (
                  SELECT id FROM students
                  WHERE register_number = ?
              )
        """, (event_id, register_number))
        conn.commit()
        flash("Student attendance removed from this event.")
    except Exception:
        conn.rollback()
        app.logger.exception("Attendance deletion failed.")
        flash("Could not remove attendance.")
    finally:
        conn.close()

    return redirect(
        request.referrer
        or url_for("event_attendance", event_id=event_id)
    )


# --------------------------------------------------
# 13. LIVE ID SCAN API
# --------------------------------------------------

@app.route("/api/scan-image/<int:event_id>", methods=["POST"])
@login_required
def scan_image(event_id):
    """Process a live camera image in memory without saving it."""

    if not request.data:
        return jsonify(
            success=False,
            message="No image received."
        ), 400

    if len(request.data) > 8 * 1024 * 1024:
        return jsonify(
            success=False,
            message="Image is too large."
        ), 400

    conn = get_db_connection()
    try:
        event = conn.execute(
            "SELECT id, status FROM events WHERE id = ?",
            (event_id,)
        ).fetchone()
    finally:
        conn.close()

    if event is None:
        return jsonify(
            success=False,
            message="Event not found."
        ), 404

    if event["status"] != "active":
        return jsonify(
            success=False,
            message="This event is not active."
        ), 400

    api_key = os.getenv("OPENROUTER_API_KEY")
    if not api_key:
        return jsonify(
            success=False,
            message="OPENROUTER_API_KEY is not configured on the server."
        ), 500

    try:
        request_received = time.perf_counter()

        # Encode the captured image in memory only. The image bytes themselves
        # are not resized, cropped, filtered, or saved.
        encoded = base64.b64encode(request.data).decode("ascii")
        incoming_mime = (
            request.headers.get("Content-Type", "image/jpeg")
            .split(";", 1)[0]
            .strip()
        )
        if not incoming_mime.startswith("image/"):
            incoming_mime = "image/jpeg"
        prepared_at = time.perf_counter()

        payload = {
            "model": "openai/gpt-5.4-nano",
            "max_tokens": 96,
            "reasoning": {"effort": "none"},
            "response_format": {"type": "json_object"},
            "provider": {
                "order": ["openai"],
                # Do not wait for a second provider after OpenAI has been
                # selected. This keeps the normal successful path fast.
                "allow_fallbacks": False,
                "sort": "latency"
            },
            "service_tier": "priority",
            "temperature": 0,
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "text",
                            "text": (
                                "Read this college ID card. Return ONLY JSON "
                                '{"name":"","register_number":"","branch":""}. '
                                "Return branch as the branch code only (for example AIML, CSE, ECE, EEE, IT). If the card says B.Tech: AIML, return AIML, not B.Tech: AIML. Empty string if unreadable."
                            )
                        },
                        {
                            "type": "image_url",
                            "image_url": {
                                "url": (
                                    "data:" + incoming_mime + ";base64," + encoded
                                )
                            }
                        }
                    ]
                }
            ]
        }

        http_started = time.perf_counter()
        response = openrouter_session.post(
            "https://openrouter.ai/api/v1/chat/completions",
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
                "HTTP-Referer": APP_URL or "https://localhost",
                "X-Title": "College Event Attendance System",
                "Connection": "keep-alive"
            },
            json=payload,
            timeout=(2, 5)
        )
        http_finished = time.perf_counter()

        response.raise_for_status()
        response_received = time.perf_counter()
        app.logger.info(
            "SCAN TIMING | image=%0.1f KB | prep=%0.1f ms | OpenRouter HTTP=%0.1f ms | total-to-response=%0.1f ms | keep_alive=True",
            len(request.data) / 1024,
            (prepared_at - request_received) * 1000,
            (http_finished - http_started) * 1000,
            (response_received - request_received) * 1000
        )
        json_started = time.perf_counter()
        api_data = response.json()
        json_finished = time.perf_counter()
        app.logger.info(
            "SCAN TIMING | response JSON parse=%0.1f ms",
            (json_finished - json_started) * 1000
        )
        choices = api_data.get("choices") or []
        if not choices:
            raise ValueError("OpenRouter returned no choices.")

        message = choices[0].get("message") or {}
        content = message.get("content")

        if isinstance(content, list):
            parts = []
            for item in content:
                if isinstance(item, dict):
                    text = item.get("text")
                    if isinstance(text, str):
                        parts.append(text)
            content = "".join(parts)

        if not isinstance(content, str) or not content.strip():
            # Some providers may return a structured response in a different
            # field. Log a compact response shape so the real cause is visible
            # instead of reporting only a misleading empty-response error.
            finish_reason = choices[0].get("finish_reason")
            reasoning = message.get("reasoning")
            raise ValueError(
                "OpenRouter returned no text content "
                f"(finish_reason={finish_reason!r}, "
                f"reasoning_present={bool(reasoning)}). "
                f"Response keys: {list(message.keys())}"
            )

        # Remove Markdown fences, if present.
        content = re.sub(
            r"```(?:json)?\s*",
            "",
            content.strip(),
            flags=re.IGNORECASE
        )
        content = re.sub(r"\s*```", "", content).strip()

        # Extract the first complete JSON object.
        # This prevents 'Extra data' errors caused by trailing text.
        start = content.find("{")
        if start == -1:
            raise ValueError("No JSON object found in API response.")

        depth = 0
        in_string = False
        escaped = False
        end = None

        for index in range(start, len(content)):
            char = content[index]

            if in_string:
                if escaped:
                    escaped = False
                elif char == "\\":
                    escaped = True
                elif char == '"':
                    in_string = False
                continue

            if char == '"':
                in_string = True
            elif char == "{":
                depth += 1
            elif char == "}":
                depth -= 1
                if depth == 0:
                    end = index + 1
                    break

        if end is None:
            raise ValueError("Incomplete JSON from OpenRouter.")

        student = json.loads(content[start:end])

        if not isinstance(student, dict):
            raise ValueError("Invalid student details.")

        name = str(student.get("name", "")).strip()
        reg = str(student.get("register_number", "")).strip().upper()
        branch = normalize_branch(student.get("branch", ""))

        if not name or not branch:
            raise ValueError(
                "Could not read the student's name or branch. "
                "Please scan again."
            )

        # Validate regular and lateral-entry register numbers.
        match = re.fullmatch(r"([YL])(\d{2})[A-Z]+\d+", reg)

        if not match:
            raise ValueError(
                "Could not read a valid register number. "
                "Please scan the ID card again."
            )

        batch_year = 2000 + int(match.group(2))
        entry_type = (
            "regular" if match.group(1) == "Y" else "lateral"
        )
        year = calculate_year(batch_year, entry_type)

        # Record attendance; no image is saved.
        attendance_started = time.perf_counter()
        result = mark_attendance(
            event_id,
            reg,
            name,
            branch,
            year,
            validate_event=False
        )

        app.logger.info(
            "SCAN TIMING | attendance DB=%0.1f ms | end-to-end=%0.1f ms",
            (time.perf_counter() - attendance_started) * 1000,
            (time.perf_counter() - request_received) * 1000
        )

        if not result.get("success"):
            message = result.get(
                "message", "Attendance could not be recorded."
            )

            if "already" in message.lower():
                message = "You scanned already."

            return jsonify(
                success=False,
                message=message
            ), 409

        return jsonify(
            success=True,
            message="Scan successful",
            student={
                "name": result["student_name"],
                "register_number": result["register_number"],
                "branch": result["branch"],
                "year": result["year"]
            }
        ), 200

    except requests.exceptions.Timeout:
        app.logger.exception("OpenRouter request timed out.")
        return jsonify(
            success=False,
            message="OpenRouter timed out. Please try again."
        ), 504

    except requests.exceptions.RequestException:
        app.logger.exception("OpenRouter API request failed.")
        return jsonify(
            success=False,
            message="OpenRouter API request failed."
        ), 502

    except (KeyError, IndexError, TypeError):
        app.logger.exception("Invalid OpenRouter response.")
        return jsonify(
            success=False,
            message="Invalid response from OpenRouter."
        ), 502

    except (ValueError, json.JSONDecodeError) as error:
        app.logger.warning("ID scan could not be processed: %s", error)
        return jsonify(
            success=False,
            message=str(error)
        ), 400

    except Exception:
        app.logger.exception("Live ID scan failed.")
        return jsonify(
            success=False,
            message="An unexpected error occurred during scanning."
        ), 500


# --------------------------------------------------
# 14. ATTENDANCE API
# --------------------------------------------------

@app.route("/api/attendance", methods=["POST"])
@login_required
def api_attendance():
    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify(
            success=False,
            message="Invalid JSON request."
        ), 400

    event_id = data.get("event_id")
    register_number = data.get("register_number")
    student_name = data.get("student_name")
    branch = data.get("branch")

    if not all([event_id, register_number, student_name, branch]):
        return jsonify(
            success=False,
            message="Missing required student details."
        ), 400

    try:
        event_id = int(event_id)
    except (ValueError, TypeError):
        return jsonify(
            success=False,
            message="Invalid event ID."
        ), 400

    conn = get_db_connection()
    try:
        event = conn.execute(
            "SELECT id, status FROM events WHERE id = ?",
            (event_id,)
        ).fetchone()
    finally:
        conn.close()

    if event is None:
        return jsonify(
            success=False,
            message="Event not found."
        ), 404

    if event["status"] != "active":
        return jsonify(
            success=False,
            message="This event is not active."
        ), 400

    batch_year = data.get("batch_year")
    entry_type = data.get("entry_type")

    if batch_year is None or not entry_type:
        return jsonify(
            success=False,
            message="Batch year and entry type are required."
        ), 400

    try:
        year = calculate_year(
            batch_year=int(batch_year),
            entry_type=entry_type
        )
    except (ValueError, TypeError) as error:
        return jsonify(
            success=False,
            message=f"Year calculation failed: {error}"
        ), 400

    result = mark_attendance(
        event_id=event_id,
        register_number=register_number,
        student_name=student_name,
        branch=branch,
        year=year,
        validate_event=False
    )

    if result.get("success"):
        return jsonify(
            success=True,
            message=result.get(
                "message", "Attendance recorded successfully."
            ),
            year=year
        ), 200

    return jsonify(
        success=False,
        message=result.get(
            "message", "Attendance could not be recorded."
        )
    ), 400


# --------------------------------------------------
# 15. RUN APPLICATION
# --------------------------------------------------

if __name__ == "__main__":
    app.run(
        host="0.0.0.0",
        port=int(os.getenv("PORT", "5000")),
        debug=False,
        use_reloader=False,
    )