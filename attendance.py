
from database import get_db_connection
from branch_utils import normalize_branch


def mark_attendance(
    event_id,
    register_number,
    student_name,
    branch,
    year,
    validate_event=True,
    owner_id=None,
):
    """
    Save student details and mark attendance for the selected event.

    The live camera path already validates the event immediately before this
    function is called, so it can pass validate_event=False and avoid one
    redundant database round trip.
    """

    conn = get_db_connection()

    try:
        if validate_event:
            event = conn.execute("""
                SELECT id, status, owner_id
                FROM events
                WHERE id = ?
            """, (event_id,)).fetchone()

            if event is None:
                return {
                    "success": False,
                    "message": "Event not found."
                }

            if event["status"] != "active":
                return {
                    "success": False,
                    "message": "This event is not active."
                }
            if owner_id is not None and event["owner_id"] != owner_id:
                return {
                    "success": False,
                    "message": "Event not found."
                }

        # Validate and normalize student details.
        register_number = str(register_number).strip().upper()
        student_name = str(student_name).strip()
        branch = normalize_branch(branch)

        if not register_number or not student_name or not branch:
            return {
                "success": False,
                "message": "Student details are incomplete."
            }

        if year not in (1, 2, 3, 4):
            return {
                "success": False,
                "message": "Invalid student year."
            }

        if owner_id is None:
            event_owner = conn.execute(
                "SELECT owner_id FROM events WHERE id = ?",
                (event_id,),
            ).fetchone()
            if event_owner is None:
                return {"success": False, "message": "Event not found."}
            owner_id = event_owner["owner_id"]

        # Insert or update only the authenticated event owner's student record.
        student_result = conn.execute("""
            INSERT INTO students (
                register_number,
                student_name,
                branch,
                year,
                owner_id
            )
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT (owner_id, register_number)
            WHERE owner_id IS NOT NULL
            DO UPDATE SET
                student_name = EXCLUDED.student_name,
                branch = EXCLUDED.branch,
                year = EXCLUDED.year
            RETURNING id
        """, (
            register_number,
            student_name,
            branch,
            year,
            owner_id,
        )).fetchone()

        if student_result is None:
            raise RuntimeError("Could not retrieve the student ID.")

        student_id = student_result["id"]

        # Prevent duplicate attendance for the same event.
        attendance_result = conn.execute("""
            INSERT INTO attendance (student_id, event_id)
            VALUES (?, ?)
            ON CONFLICT (student_id, event_id)
            DO NOTHING
            RETURNING id
        """, (student_id, event_id)).fetchone()

        if attendance_result is None:
            conn.commit()
            return {
                "success": False,
                "message": "Already marked present."
            }

        conn.commit()

        return {
            "success": True,
            "message": "Attendance marked successfully.",
            "register_number": register_number,
            "student_name": student_name,
            "branch": branch,
            "year": year
        }

    except Exception as error:
        conn.rollback()
        return {
            "success": False,
            "message": f"Attendance error: {error}"
        }

    finally:
        conn.close()


def get_event_attendance(event_id):
    """
    Get all students who attended a particular event.
    """

    conn = get_db_connection()

    try:
        return conn.execute("""
            SELECT
                s.register_number,
                s.student_name,
                s.branch,
                s.year,
                a.check_in_time
            FROM attendance a
            JOIN students s
                ON a.student_id = s.id
            WHERE a.event_id = ?
            ORDER BY a.check_in_time DESC
        """, (event_id,)).fetchall()

    finally:
        conn.close()


def get_attendance_count(event_id):
    """
    Get total unique attendees for an event.
    """

    conn = get_db_connection()

    try:
        result = conn.execute("""
            SELECT COUNT(*) AS total
            FROM attendance
            WHERE event_id = ?
        """, (event_id,)).fetchone()

        return result["total"]

    finally:
        conn.close()


def get_branch_wise_attendance(event_id):
    """
    Get attendance counts for each branch.
    """

    conn = get_db_connection()

    try:
        return conn.execute("""
            SELECT
                s.branch,
                COUNT(*) AS total
            FROM attendance a
            JOIN students s ON a.student_id = s.id
            WHERE a.event_id = ?
            GROUP BY s.branch
            ORDER BY s.branch
        """, (event_id,)).fetchall()

    finally:
        conn.close()


def get_year_wise_attendance(event_id):
    """
    Get attendance counts for each year.
    """

    conn = get_db_connection()

    try:
        return conn.execute("""
            SELECT
                s.year,
                COUNT(*) AS total
            FROM attendance a
            JOIN students s ON a.student_id = s.id
            WHERE a.event_id = ?
            GROUP BY s.year
            ORDER BY s.year
        """, (event_id,)).fetchall()

    finally:
        conn.close()


if __name__ == "__main__":
    print("Attendance module loaded successfully.")
