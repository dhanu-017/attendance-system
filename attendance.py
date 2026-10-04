
from database import get_db_connection
from branch_utils import normalize_branch


def mark_attendance(event_id, register_number, student_name, branch, year):
    """
    Save student details and mark attendance
    for the selected event.
    """

    conn = get_db_connection()

    try:
        # Check whether the event exists and is active
        event = conn.execute("""
            SELECT id, status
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

        # Validate student details
        register_number = register_number.strip().upper()
        student_name = student_name.strip()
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

        # Check whether student already exists
        student = conn.execute("""
            SELECT id
            FROM students
            WHERE register_number = ?
        """, (register_number,)).fetchone()

        if student:
            student_id = student["id"]

            # Update details from the latest scan
            conn.execute("""
                UPDATE students
                SET student_name = ?,
                    branch = ?,
                    year = ?
                WHERE id = ?
            """, (student_name, branch, year, student_id))

        else:
            # Create a new student profile
            cursor = conn.execute("""
                INSERT INTO students (
                    register_number,
                    student_name,
                    branch,
                    year
                )
                VALUES (?, ?, ?, ?)
            """, (register_number, student_name, branch, year))

            student_id = cursor.lastrowid

        # Check duplicate attendance for this event
        existing = conn.execute("""
            SELECT id
            FROM attendance
            WHERE student_id = ?
              AND event_id = ?
        """, (student_id, event_id)).fetchone()

        if existing:
            conn.commit()
            return {
                "success": False,
                "message": "Already marked present."
            }

        # Record attendance
        conn.execute("""
            INSERT INTO attendance (student_id, event_id)
            VALUES (?, ?)
        """, (student_id, event_id))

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

    students = conn.execute("""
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

    conn.close()

    return students


def get_attendance_count(event_id):
    """
    Get total unique attendees for an event.
    """

    conn = get_db_connection()

    result = conn.execute("""
        SELECT COUNT(*) AS total
        FROM attendance
        WHERE event_id = ?
    """, (event_id,)).fetchone()

    conn.close()

    return result["total"]


def get_branch_wise_attendance(event_id):
    """
    Get attendance counts for each branch.
    """

    conn = get_db_connection()

    results = conn.execute("""
        SELECT
            s.branch,
            COUNT(*) AS total
        FROM attendance a
        JOIN students s
            ON a.student_id = s.id
        WHERE a.event_id = ?
        GROUP BY s.branch
        ORDER BY s.branch
    """, (event_id,)).fetchall()

    conn.close()

    return results


def get_year_wise_attendance(event_id):
    """
    Get attendance counts for each year.
    """

    conn = get_db_connection()

    results = conn.execute("""
        SELECT
            s.year,
            COUNT(*) AS total
        FROM attendance a
        JOIN students s
            ON a.student_id = s.id
        WHERE a.event_id = ?
        GROUP BY s.year
        ORDER BY s.year
    """, (event_id,)).fetchall()

    conn.close()

    return results


if __name__ == "__main__":
    print("Attendance module loaded successfully.")