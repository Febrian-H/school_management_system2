import datetime
import decimal
import os

from dotenv import load_dotenv
from flask import Flask, jsonify, redirect, render_template, request, session, url_for
import mysql.connector
from werkzeug.security import check_password_hash, generate_password_hash

# Load environment variables from .env if present
load_dotenv()

app = Flask(__name__)
app.secret_key = os.getenv("FLASK_SECRET_KEY", "dev-school-management-secret-key")


# ============================================================================
# DATABASE & SIMPLE HELPER FUNCTIONS
# ============================================================================

def get_db_connection():
    """Open and return a MySQL database connection using environment variables."""
    port_text = os.getenv("DB_PORT", "3306")
    db_port = int(port_text)
    conn = mysql.connector.connect(
        host=os.getenv("DB_HOST", "127.0.0.1"),
        port=db_port,
        user=os.getenv("DB_USER", "root"),
        password=os.getenv("DB_PASSWORD", ""),
        database=os.getenv("DB_NAME", "SchoolManagementSystem"),
    )
    return conn


def to_json_safe(rows):
    """Convert Decimal and date/datetime/time/timedelta values in a dict or list of dicts for jsonify."""
    def _convert(value):
        if isinstance(value, decimal.Decimal):
            return float(value)
        if isinstance(value, datetime.timedelta):
            total_minutes = int(value.total_seconds()) // 60
            hours = total_minutes // 60
            minutes = total_minutes % 60
            return f"{hours:02d}:{minutes:02d}"
        if isinstance(value, datetime.time):
            return value.strftime("%H:%M")
        if isinstance(value, (datetime.datetime, datetime.date)):
            return str(value)
        return value

    if rows is None:
        return None

    if isinstance(rows, dict):
        return {key: _convert(value) for key, value in rows.items()}

    safe_list = []
    for row in rows:
        if isinstance(row, dict):
            safe_list.append({key: _convert(value) for key, value in row.items()})
        else:
            safe_list.append(row)
    return safe_list


def json_ok(data=None, message="Success", status_code=200):
    """Return a standard JSON success response."""
    payload = {
        "success": True,
        "message": message,
        "data": data,
    }
    return jsonify(payload), status_code


def json_error(error_message, status_code=400):
    """Return a standard JSON error response."""
    payload = {
        "success": False,
        "error": error_message,
    }
    return jsonify(payload), status_code


def require_role(allowed_roles):
    """Verify the user is logged in and has an allowed role."""
    user_id = session.get("user_id")
    role = session.get("role")
    if not user_id or not role:
        return json_error("Authentication required. Please log in.", 401)
    if role not in allowed_roles:
        return json_error("Access denied for your role.", 403)
    return None


def grade_level_rank(grade_level):
    """Convert grade level strings (1-12) into numeric ranks for safe comparison."""
    if grade_level is None:
        return -1
    cleaned = str(grade_level).strip()
    if cleaned.isdigit():
        num = int(cleaned)
        if 1 <= num <= 12:
            return num
    return -1


def calculate_letter_grade(score):
    """Convert a numeric percentage score into a letter grade."""
    if score is None:
        return "-"
    num = float(score)
    if num >= 90.0:
        return "A"
    elif num >= 80.0:
        return "B"
    elif num >= 70.0:
        return "C"
    elif num >= 60.0:
        return "D"
    else:
        return "F"


def get_user_role_info(cursor, user_id):
    """Look up a user's role name and 10-character role number."""
    cursor.execute("SELECT AdminNumber FROM Admin WHERE UserID = %s", (user_id,))
    row = cursor.fetchone()
    if row:
        return "Admin", row["AdminNumber"]

    cursor.execute("SELECT TeacherNumber FROM Teacher WHERE UserID = %s", (user_id,))
    row = cursor.fetchone()
    if row:
        return "Teacher", row["TeacherNumber"]

    cursor.execute("SELECT StudentNumber FROM Student WHERE UserID = %s", (user_id,))
    row = cursor.fetchone()
    if row:
        return "Student", row["StudentNumber"]

    cursor.execute("SELECT GuardianNumber FROM Guardian WHERE UserID = %s", (user_id,))
    row = cursor.fetchone()
    if row:
        return "Guardian", row["GuardianNumber"]

    return None, None


def generate_role_number(cursor, table_name, id_column, prefix):
    """Generate the next sequential 10-character ID such as STU0000008."""
    query = (
        "SELECT " + id_column + " AS code "
        "FROM " + table_name + " "
        "WHERE " + id_column + " LIKE %s "
        "ORDER BY " + id_column + " DESC LIMIT 1"
    )
    cursor.execute(query, (prefix + "%",))
    row = cursor.fetchone()
    next_num = 1
    if row and row["code"]:
        suffix = row["code"][len(prefix):]
        if suffix.isdigit():
            next_num = int(suffix) + 1
    return prefix + str(next_num).zfill(10 - len(prefix))


def teacher_is_homeroom(cursor, teacher_number, class_id):
    """Check whether a teacher is the assigned HomeroomTeacher for the class."""
    cursor.execute(
        """
        SELECT ClassID
        FROM Class
        WHERE ClassID = %s AND HomeroomTeacher = %s
        """,
        (class_id, teacher_number),
    )
    if cursor.fetchone():
        return True
    return False


def teacher_has_class_access(cursor, teacher_number, class_id):
    """Check whether a teacher is homeroom teacher or teaches a subject in the class."""
    cursor.execute(
        """
        SELECT ClassID
        FROM Class
        WHERE ClassID = %s AND HomeroomTeacher = %s
        """,
        (class_id, teacher_number),
    )
    if cursor.fetchone():
        return True

    cursor.execute(
        """
        SELECT TeachingID
        FROM Teaching
        WHERE ClassID = %s AND TeacherID = %s
        LIMIT 1
        """,
        (class_id, teacher_number),
    )
    if cursor.fetchone():
        return True

    return False


def recalculate_tuition_status(cursor, tuition_id):
    """Recalculate and update Tuition.Status based on total payments and DateDue."""
    cursor.execute(
        """
        SELECT TuitionID, AmountDue, DateDue
        FROM Tuition
        WHERE TuitionID = %s
        """,
        (tuition_id,),
    )
    tuition = cursor.fetchone()
    if not tuition:
        return None

    cursor.execute(
        """
        SELECT COALESCE(SUM(AmountPaid), 0) AS total_paid
        FROM Payment
        WHERE TuitionID = %s
        """,
        (tuition_id,),
    )
    pay_row = cursor.fetchone()
    total_paid = float(pay_row["total_paid"])
    amount_due = float(tuition["AmountDue"])
    date_due = tuition["DateDue"]
    today = datetime.date.today()

    if total_paid >= amount_due:
        new_status = "Paid"
    elif total_paid > 0:
        new_status = "Not paid in full"
    elif date_due < today:
        new_status = "Overdue"
    else:
        new_status = "Unpaid"

    cursor.execute(
        "UPDATE Tuition SET Status = %s WHERE TuitionID = %s",
        (new_status, tuition_id),
    )
    return new_status


def compute_weighted_semester_score(cursor, class_placement_id, teaching_id, semester):
    """Compute weighted score sum of (Score / MaxScore) * Weight for a student in a subject semester."""
    cursor.execute(
        """
        SELECT
            a.Weight,
            a.MaxScore,
            g.Score
        FROM Assessment a
        INNER JOIN Submission s
            ON s.AssessmentID = a.AssessmentID
           AND s.ClassPlacementID = %s
        INNER JOIN Grade g
            ON g.SubmissionID = s.SubmissionID
        WHERE a.TeachingID = %s
          AND a.Semester = %s
        """,
        (class_placement_id, teaching_id, semester),
    )
    rows = cursor.fetchall()
    total = 0.0
    for row in rows:
        max_score = float(row["MaxScore"])
        weight = float(row["Weight"])
        score = float(row["Score"])
        if max_score > 0:
            total = total + (score / max_score) * weight
    return round(total, 2)


def recalculate_unfinalized_semester_grades(cursor, teaching_id, semester):
    """Recalculate FinalScore for unfinalized SemesterGrade rows of a Teaching + Semester."""
    cursor.execute(
        """
        SELECT SemesterGradeID, ClassPlacementID
        FROM SemesterGrade
        WHERE TeachingID = %s AND Semester = %s AND IsFinalized = FALSE
        """,
        (teaching_id, semester),
    )
    for row in cursor.fetchall():
        new_score = compute_weighted_semester_score(cursor, row["ClassPlacementID"], teaching_id, semester)
        cursor.execute(
            "UPDATE SemesterGrade SET FinalScore = %s WHERE SemesterGradeID = %s",
            (new_score, row["SemesterGradeID"]),
        )


def get_student_bundle(cursor, student_number):
    """Load complete student profile, active placement, attendance, subjects, grades, and tuition."""
    cursor.execute(
        """
        SELECT
            s.StudentNumber,
            u.UserID,
            u.FirstName,
            u.LastName,
            u.Gender,
            u.Email,
            u.IsActive
        FROM Student s
        INNER JOIN User u ON u.UserID = s.UserID
        WHERE s.StudentNumber = %s
        """,
        (student_number,),
    )
    student = cursor.fetchone()
    if not student:
        return None

    # Find active class placement (or most recent placement if none active)
    cursor.execute(
        """
        SELECT
            cp.ClassPlacementID,
            cp.ClassID,
            cp.Status AS PlacementStatus,
            cp.DateAssigned,
            c.ClassName,
            c.GradeLevel,
            c.AcademicYearID,
            ay.YearName,
            c.HomeroomTeacher,
            CONCAT(tu.FirstName, ' ', tu.LastName) AS HomeroomTeacherName
        FROM ClassPlacement cp
        INNER JOIN Class c ON c.ClassID = cp.ClassID
        INNER JOIN AcademicYear ay ON ay.AcademicYearID = c.AcademicYearID
        INNER JOIN Teacher t ON t.TeacherNumber = c.HomeroomTeacher
        INNER JOIN User tu ON tu.UserID = t.UserID
        WHERE cp.StudentID = %s
        ORDER BY (cp.Status = 'Active') DESC, ay.DateStart DESC, cp.ClassPlacementID DESC
        LIMIT 1
        """,
        (student_number,),
    )
    placement = cursor.fetchone()

    subjects = []
    attendance_logs = []
    attendance_summary = {
        "total_days": 0,
        "present_count": 0,
        "late_count": 0,
        "excused_count": 0,
        "absent_count": 0,
        "attendance_pct": 100.0,
    }
    assessments = []
    semester_grades = []
    tuition_rows = []
    payments_rows = []

    if placement:
        placement_id = placement["ClassPlacementID"]

        # Enrolled subjects and assigned teachers
        cursor.execute(
            """
            SELECT
                ss.StudentSubjectID,
                tg.TeachingID,
                sub.SubjectID,
                sub.SubjectName,
                sub.IsCore,
                tg.TeacherID,
                CONCAT(u.FirstName, ' ', u.LastName) AS TeacherName
            FROM StudentSubject ss
            INNER JOIN Teaching tg ON tg.TeachingID = ss.TeachingID
            INNER JOIN Subject sub ON sub.SubjectID = tg.SubjectID
            INNER JOIN Teacher t ON t.TeacherNumber = tg.TeacherID
            INNER JOIN User u ON u.UserID = t.UserID
            WHERE ss.ClassPlacementID = %s
            ORDER BY sub.IsCore DESC, sub.SubjectName ASC
            """,
            (placement_id,),
        )
        subjects = to_json_safe(cursor.fetchall())

        # Attendance logs for active placement
        cursor.execute(
            """
            SELECT AttendanceID, Status, DateAttended
            FROM Attendance
            WHERE ClassPlacementID = %s
            ORDER BY DateAttended DESC
            """,
            (placement_id,),
        )
        attendance_logs = to_json_safe(cursor.fetchall())

        total_days = len(attendance_logs)
        present_count = 0
        late_count = 0
        excused_count = 0
        absent_count = 0
        for att in attendance_logs:
            if att["Status"] == "Present":
                present_count = present_count + 1
            elif att["Status"] == "Late":
                late_count = late_count + 1
            elif att["Status"] == "Excused":
                excused_count = excused_count + 1
            elif att["Status"] == "Absent":
                absent_count = absent_count + 1

        att_pct = 100.0
        if total_days > 0:
            att_pct = round(((present_count + late_count + excused_count) / total_days) * 100.0, 1)

        attendance_summary = {
            "total_days": total_days,
            "present_count": present_count,
            "late_count": late_count,
            "excused_count": excused_count,
            "absent_count": absent_count,
            "attendance_pct": att_pct,
        }

        # Assessments, submissions, and grades for enrolled subjects
        cursor.execute(
            """
            SELECT
                a.AssessmentID,
                a.TeachingID,
                sub.SubjectID,
                sub.SubjectName,
                a.Title,
                a.Semester,
                a.Type,
                a.Weight,
                a.MaxScore,
                a.DateDue,
                s.SubmissionID,
                s.Status AS SubmissionStatus,
                s.FilePath,
                s.SubmittedAt,
                g.Score,
                g.Feedback,
                g.DateGraded,
                COALESCE(sg_row.IsFinalized, FALSE) AS IsFinalized
            FROM StudentSubject ss
            INNER JOIN Teaching t ON t.TeachingID = ss.TeachingID
            INNER JOIN Subject sub ON sub.SubjectID = t.SubjectID
            INNER JOIN Assessment a ON a.TeachingID = t.TeachingID
            LEFT JOIN Submission s
                ON s.AssessmentID = a.AssessmentID
               AND s.ClassPlacementID = ss.ClassPlacementID
            LEFT JOIN Grade g
                ON g.SubmissionID = s.SubmissionID
            LEFT JOIN SemesterGrade sg_row
                ON sg_row.ClassPlacementID = ss.ClassPlacementID
               AND sg_row.TeachingID = t.TeachingID
               AND sg_row.Semester = a.Semester
            WHERE ss.ClassPlacementID = %s
            ORDER BY a.Semester ASC, sub.SubjectName ASC, a.DateDue ASC, a.AssessmentID ASC
            """,
            (placement_id,),
        )
        assessments = to_json_safe(cursor.fetchall())

        # Semester grades (finalized or current weighted score)
        cursor.execute(
            """
            SELECT
                sg_row.SemesterGradeID,
                sg_row.TeachingID,
                sub.SubjectID,
                sub.SubjectName,
                sg_row.Semester,
                sg_row.FinalScore,
                sg_row.IsFinalized,
                sg_row.OverriddenByAdmin,
                sg_row.UpdatedAt
            FROM SemesterGrade sg_row
            INNER JOIN Teaching t ON t.TeachingID = sg_row.TeachingID
            INNER JOIN Subject sub ON sub.SubjectID = t.SubjectID
            WHERE sg_row.ClassPlacementID = %s
            ORDER BY sg_row.Semester ASC, sub.SubjectName ASC
            """,
            (placement_id,),
        )
        semester_grades = to_json_safe(cursor.fetchall())
        for sg_item in semester_grades:
            sg_item["LetterGrade"] = calculate_letter_grade(sg_item["FinalScore"])

        # Tuition invoices for all placements of this student
        cursor.execute(
            """
            SELECT
                tu.TuitionID,
                tu.ClassPlacementID,
                c.ClassName,
                ay.YearName,
                tu.BillingPeriod,
                tu.AmountDue,
                tu.Status,
                tu.DateDue,
                COALESCE(SUM(p.AmountPaid), 0) AS TotalPaid
            FROM Tuition tu
            INNER JOIN ClassPlacement cp2 ON cp2.ClassPlacementID = tu.ClassPlacementID
            INNER JOIN Class c ON c.ClassID = cp2.ClassID
            INNER JOIN AcademicYear ay ON ay.AcademicYearID = c.AcademicYearID
            LEFT JOIN Payment p ON p.TuitionID = tu.TuitionID
            WHERE cp2.StudentID = %s
            GROUP BY tu.TuitionID, tu.ClassPlacementID, c.ClassName, ay.YearName,
                     tu.BillingPeriod, tu.AmountDue, tu.Status, tu.DateDue
            ORDER BY tu.DateDue DESC, tu.TuitionID DESC
            """,
            (student_number,),
        )
        tuition_rows = to_json_safe(cursor.fetchall())
        for inv in tuition_rows:
            balance = float(inv["AmountDue"]) - float(inv["TotalPaid"])
            if balance < 0:
                balance = 0.0
            inv["RemainingBalance"] = round(balance, 2)

        # Itemized payment history
        cursor.execute(
            """
            SELECT
                p.PaymentID,
                p.TuitionID,
                tu.BillingPeriod,
                p.GuardianID,
                CONCAT(gu.FirstName, ' ', gu.LastName) AS GuardianName,
                p.AmountPaid,
                p.Method,
                p.DatePaid
            FROM Payment p
            INNER JOIN Tuition tu ON tu.TuitionID = p.TuitionID
            INNER JOIN ClassPlacement cp2 ON cp2.ClassPlacementID = tu.ClassPlacementID
            INNER JOIN Guardian g ON g.GuardianNumber = p.GuardianID
            INNER JOIN User gu ON gu.UserID = g.UserID
            WHERE cp2.StudentID = %s
            ORDER BY p.DatePaid DESC, p.PaymentID DESC
            """,
            (student_number,),
        )
        payments_rows = to_json_safe(cursor.fetchall())

    bundle = {
        "student": to_json_safe(student),
        "placement": to_json_safe(placement),
        "subjects": subjects,
        "attendance_logs": attendance_logs,
        "attendance_summary": attendance_summary,
        "assessments": assessments,
        "semester_grades": semester_grades,
        "tuition": tuition_rows,
        "payments": payments_rows,
    }
    return bundle


# ============================================================================
# PAGE ROUTES (HTML VIEWS)
# ============================================================================

@app.route("/", methods=["GET"])
def index_page():
    """Redirect root URL to dashboard if signed in, otherwise login."""
    if session.get("user_id") and session.get("role"):
        return redirect(url_for("dashboard_page"))
    return redirect(url_for("login_page"))


@app.route("/login", methods=["GET"])
def login_page():
    """Render the login page."""
    if session.get("user_id") and session.get("role"):
        return redirect(url_for("dashboard_page"))
    return render_template("login.html")


@app.route("/dashboard", methods=["GET"])
def dashboard_page():
    """Render the role-specific dashboard template."""
    role = session.get("role")
    if not session.get("user_id") or not role:
        return redirect(url_for("login_page"))

    user_context = {
        "user_id": session.get("user_id"),
        "role": role,
        "role_number": session.get("role_number", ""),
        "full_name": session.get("full_name", ""),
        "email": session.get("email", ""),
    }

    if role == "Admin":
        return render_template("admin_dashboard.html", user=user_context)
    elif role == "Teacher":
        return render_template("teacher_dashboard.html", user=user_context)
    elif role == "Student":
        return render_template("student_dashboard.html", user=user_context)
    elif role == "Guardian":
        return render_template("parent_dashboard.html", user=user_context)
    else:
        session.clear()
        return redirect(url_for("login_page"))


@app.route("/report-card/<student_number>", methods=["GET"])
def report_card_page(student_number):
    """Render a formal printable semester report card for a student."""
    role = session.get("role")
    user_id = session.get("user_id")
    role_number = session.get("role_number")
    if not user_id or not role:
        return redirect(url_for("login_page"))

    semester = request.args.get("semester", "S1").strip().upper()
    if semester not in ["S1", "S2"]:
        semester = "S1"

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        # Check authorization for viewing this student's report card
        allowed = False
        if role == "Admin":
            allowed = True
        elif role == "Student" and role_number == student_number:
            allowed = True
        elif role == "Guardian":
            cursor.execute(
                """
                SELECT 1
                FROM StudentGuardian
                WHERE StudentNumber = %s AND GuardianNumber = %s
                """,
                (student_number, role_number),
            )
            if cursor.fetchone():
                allowed = True
        elif role == "Teacher":
            cursor.execute(
                """
                SELECT cp.ClassID
                FROM ClassPlacement cp
                WHERE cp.StudentID = %s AND cp.Status = 'Active'
                ORDER BY cp.ClassPlacementID DESC
                LIMIT 1
                """,
                (student_number,),
            )
            cp_row = cursor.fetchone()
            if cp_row and teacher_has_class_access(cursor, role_number, cp_row["ClassID"]):
                allowed = True

        if not allowed:
            return render_template(
                "report_card.html",
                error_message="You do not have permission to view this report card.",
                student=None,
                placement=None,
                subjects=[],
                semester=semester,
                overall_average=None,
                overall_letter="-",
                attendance_summary={},
                generated_date=str(datetime.date.today()),
            ), 403

        bundle = get_student_bundle(cursor, student_number)
        if not bundle or not bundle["student"]:
            return render_template(
                "report_card.html",
                error_message="Student record not found.",
                student=None,
                placement=None,
                subjects=[],
                semester=semester,
                overall_average=None,
                overall_letter="-",
                attendance_summary={},
                generated_date=str(datetime.date.today()),
            ), 404

        placement = bundle["placement"]
        subject_rows = []
        score_sum = 0.0
        score_count = 0

        if placement:
            placement_id = placement["ClassPlacementID"]
            for subj in bundle["subjects"]:
                teaching_id = subj["TeachingID"]

                cursor.execute(
                    """
                    SELECT FinalScore, IsFinalized, OverriddenByAdmin, UpdatedAt
                    FROM SemesterGrade
                    WHERE ClassPlacementID = %s AND TeachingID = %s AND Semester = %s
                    """,
                    (placement_id, teaching_id, semester),
                )
                sg = cursor.fetchone()

                if sg:
                    final_score = float(sg["FinalScore"])
                    is_finalized = bool(sg["IsFinalized"])
                    overridden = bool(sg["OverriddenByAdmin"])
                else:
                    final_score = compute_weighted_semester_score(cursor, placement_id, teaching_id, semester)
                    is_finalized = False
                    overridden = False

                cursor.execute(
                    """
                    SELECT COALESCE(SUM(Weight), 0) AS total_weight
                    FROM Assessment
                    WHERE TeachingID = %s AND Semester = %s
                    """,
                    (teaching_id, semester),
                )
                w_row = cursor.fetchone()
                configured_weight = float(w_row["total_weight"])

                subject_rows.append({
                    "SubjectID": subj["SubjectID"],
                    "SubjectName": subj["SubjectName"],
                    "IsCore": bool(subj["IsCore"]),
                    "TeacherName": subj["TeacherName"],
                    "ConfiguredWeight": configured_weight,
                    "FinalScore": round(final_score, 2),
                    "LetterGrade": calculate_letter_grade(final_score),
                    "IsFinalized": is_finalized,
                    "OverriddenByAdmin": overridden,
                })

                if sg or configured_weight > 0:
                    score_sum = score_sum + final_score
                    score_count = score_count + 1

        overall_average = None
        overall_letter = "-"
        if score_count > 0:
            overall_average = round(score_sum / score_count, 2)
            overall_letter = calculate_letter_grade(overall_average)

        return render_template(
            "report_card.html",
            error_message=None,
            student=bundle["student"],
            placement=placement,
            subjects=subject_rows,
            semester=semester,
            overall_average=overall_average,
            overall_letter=overall_letter,
            attendance_summary=bundle["attendance_summary"],
            generated_date=str(datetime.date.today()),
        )
    finally:
        cursor.close()
        conn.close()


# ============================================================================
# AUTHENTICATION API ROUTES
# ============================================================================

@app.route("/api/login", methods=["POST"])
def api_login():
    """Authenticate by email/password or quick demo role button."""
    body = request.get_json(silent=True) or {}
    demo_role = body.get("demo_role", "").strip()
    email = body.get("email", "").strip().lower()
    password = body.get("password", "")

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        user_row = None

        if demo_role:
            demo_emails = {
                "Admin": "admin@school.edu",
                "Teacher": "d.brooks@school.edu",
                "Student": "maya.alvarez@school.edu",
                "Guardian": "c.alvarez@example.com",
            }
            target_email = demo_emails.get(demo_role)
            if not target_email:
                return json_error("Unknown demo role selected.", 400)

            cursor.execute(
                """
                SELECT UserID, FirstName, LastName, Email, PasswordHash, IsActive
                FROM User
                WHERE Email = %s
                """,
                (target_email,),
            )
            user_row = cursor.fetchone()
            if not user_row:
                # Fallback to the first active user in the requested role table
                role_tables = {
                    "Admin": ("Admin", "AdminNumber"),
                    "Teacher": ("Teacher", "TeacherNumber"),
                    "Student": ("Student", "StudentNumber"),
                    "Guardian": ("Guardian", "GuardianNumber"),
                }
                tbl, col = role_tables[demo_role]
                fallback_sql = (
                    "SELECT u.UserID, u.FirstName, u.LastName, u.Email, u.PasswordHash, u.IsActive "
                    "FROM User u INNER JOIN " + tbl + " r ON r.UserID = u.UserID "
                    "WHERE u.IsActive = TRUE ORDER BY r." + col + " ASC LIMIT 1"
                )
                cursor.execute(fallback_sql)
                user_row = cursor.fetchone()
            if not user_row:
                return json_error("Demo account not found. Please run 02_seed_data.sql first.", 404)
        else:
            if not email or not password:
                return json_error("Email and password are required.", 400)

            cursor.execute(
                """
                SELECT UserID, FirstName, LastName, Email, PasswordHash, IsActive
                FROM User
                WHERE LOWER(Email) = %s
                """,
                (email,),
            )
            user_row = cursor.fetchone()
            if not user_row:
                return json_error("Invalid email or password.", 401)
            if not check_password_hash(user_row["PasswordHash"], password):
                return json_error("Invalid email or password.", 401)

        if not bool(user_row["IsActive"]):
            return json_error("This account is inactive. Contact the school administrator.", 403)

        role, role_number = get_user_role_info(cursor, user_row["UserID"])
        if not role:
            return json_error("User has no assigned school role.", 403)

        session.clear()
        session["user_id"] = user_row["UserID"]
        session["role"] = role
        session["role_number"] = role_number
        session["full_name"] = user_row["FirstName"] + " " + user_row["LastName"]
        session["email"] = user_row["Email"]

        return json_ok(
            data={
                "user_id": user_row["UserID"],
                "role": role,
                "role_number": role_number,
                "full_name": session["full_name"],
                "redirect": "/dashboard",
            },
            message="Welcome back, " + session["full_name"] + "!",
        )
    finally:
        cursor.close()
        conn.close()


@app.route("/api/logout", methods=["POST"])
def api_logout():
    """Clear the current user session."""
    session.clear()
    return json_ok(data={"redirect": "/login"}, message="Signed out successfully.")


@app.route("/api/me", methods=["GET"])
def api_me():
    """Return the signed-in user's session summary."""
    err = require_role(["Admin", "Teacher", "Student", "Guardian"])
    if err:
        return err

    return json_ok(
        data={
            "user_id": session.get("user_id"),
            "role": session.get("role"),
            "role_number": session.get("role_number"),
            "full_name": session.get("full_name"),
            "email": session.get("email"),
        }
    )


# ============================================================================
# ADMIN: SUMMARY & ACADEMIC STRUCTURE ROUTES
# ============================================================================

@app.route("/api/admin/summary", methods=["GET"])
def api_admin_summary():
    """Return high-level school KPIs and ClassPlacement metrics for the Admin overview."""
    err = require_role(["Admin"])
    if err:
        return err

    active_only = request.args.get("active_only", "").strip() == "1"
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute(
            """
            SELECT COUNT(*) AS cnt
            FROM Student s
            INNER JOIN User u ON u.UserID = s.UserID
            WHERE u.IsActive = TRUE
            """
        )
        active_students = cursor.fetchone()["cnt"]

        cursor.execute(
            """
            SELECT COUNT(*) AS cnt
            FROM Teacher t
            INNER JOIN User u ON u.UserID = t.UserID
            WHERE u.IsActive = TRUE
            """
        )
        active_teachers = cursor.fetchone()["cnt"]

        cursor.execute(
            """
            SELECT COUNT(*) AS cnt
            FROM Guardian g
            INNER JOIN User u ON u.UserID = g.UserID
            WHERE u.IsActive = TRUE
            """
        )
        active_guardians = cursor.fetchone()["cnt"]

        cursor.execute(
            """
            SELECT AcademicYearID, YearName
            FROM AcademicYear
            WHERE IsActive = TRUE
            ORDER BY DateStart DESC
            LIMIT 1
            """
        )
        active_year = cursor.fetchone()

        # Placement status breakdown (scoped to active year if active_only=1)
        placement_counts = {
            "Active": 0,
            "Transferred": 0,
            "Completed": 0,
            "Withdrawn": 0,
        }
        pc_query = """
            SELECT cp.Status, COUNT(*) AS cnt
            FROM ClassPlacement cp
            INNER JOIN Class c ON c.ClassID = cp.ClassID
            INNER JOIN AcademicYear ay ON ay.AcademicYearID = c.AcademicYearID
        """
        if active_only:
            pc_query = pc_query + " WHERE ay.IsActive = TRUE"
        pc_query = pc_query + " GROUP BY cp.Status"
        cursor.execute(pc_query)
        for row in cursor.fetchall():
            st = row["Status"]
            if st in placement_counts:
                placement_counts[st] = int(row["cnt"])

        placed_students = placement_counts["Active"]

        # Active student accounts with no Active placement in the active academic year
        cursor.execute(
            """
            SELECT
                s.StudentNumber,
                CONCAT(u.FirstName, ' ', u.LastName) AS StudentName,
                u.Email
            FROM Student s
            INNER JOIN User u ON u.UserID = s.UserID
            WHERE u.IsActive = TRUE
              AND NOT EXISTS (
                  SELECT 1
                  FROM ClassPlacement cp
                  INNER JOIN Class c ON c.ClassID = cp.ClassID
                  INNER JOIN AcademicYear ay ON ay.AcademicYearID = c.AcademicYearID
                  WHERE cp.StudentID = s.StudentNumber
                    AND cp.Status = 'Active'
                    AND ay.IsActive = TRUE
              )
            ORDER BY u.FirstName ASC, u.LastName ASC
            """
        )
        unplaced_students_list = to_json_safe(cursor.fetchall())
        unplaced_students = len(unplaced_students_list)

        cls_query = """
            SELECT COUNT(*) AS cnt
            FROM Class c
            INNER JOIN AcademicYear ay ON ay.AcademicYearID = c.AcademicYearID
        """
        if active_only:
            cls_query = cls_query + " WHERE ay.IsActive = TRUE"
        cursor.execute(cls_query)
        active_classes = cursor.fetchone()["cnt"]

        inv_query = """
            SELECT COUNT(*) AS cnt
            FROM Tuition tu
            INNER JOIN ClassPlacement cp ON cp.ClassPlacementID = tu.ClassPlacementID
            INNER JOIN Class c ON c.ClassID = cp.ClassID
            INNER JOIN AcademicYear ay ON ay.AcademicYearID = c.AcademicYearID
            WHERE tu.Status IN ('Unpaid', 'Not paid in full', 'Overdue')
        """
        if active_only:
            inv_query = inv_query + " AND ay.IsActive = TRUE"
        cursor.execute(inv_query)
        open_invoices = cursor.fetchone()["cnt"]

        att_query = """
            SELECT
                COUNT(*) AS total_logs,
                SUM(CASE WHEN att.Status IN ('Present', 'Late', 'Excused') THEN 1 ELSE 0 END) AS attended_logs
            FROM Attendance att
            INNER JOIN ClassPlacement cp ON cp.ClassPlacementID = att.ClassPlacementID
            INNER JOIN Class c ON c.ClassID = cp.ClassID
            INNER JOIN AcademicYear ay ON ay.AcademicYearID = c.AcademicYearID
        """
        if active_only:
            att_query = att_query + " WHERE ay.IsActive = TRUE"
        cursor.execute(att_query)
        att_row = cursor.fetchone()
        att_rate = 100.0
        if att_row["total_logs"] and int(att_row["total_logs"]) > 0:
            att_rate = round((float(att_row["attended_logs"]) / float(att_row["total_logs"])) * 100.0, 1)

        return json_ok(
            data={
                "active_students": active_students,
                "placed_students": placed_students,
                "unplaced_students": unplaced_students,
                "unplaced_students_list": unplaced_students_list,
                "placement_counts": placement_counts,
                "active_teachers": active_teachers,
                "active_guardians": active_guardians,
                "active_year_name": active_year["YearName"] if active_year else "None",
                "active_year_id": active_year["AcademicYearID"] if active_year else "",
                "active_classes": active_classes,
                "open_invoices": open_invoices,
                "attendance_rate": att_rate,
            }
        )
    except mysql.connector.Error as exc:
        return json_error("Database error: " + str(exc), 500)
    finally:
        cursor.close()
        conn.close()


@app.route("/api/academic-years", methods=["GET"])
def api_get_academic_years():
    """List all academic years ordered chronologically."""
    err = require_role(["Admin", "Teacher"])
    if err:
        return err

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute(
            """
            SELECT AcademicYearID, YearName, DateStart, DateEnd, IsActive
            FROM AcademicYear
            ORDER BY DateStart ASC
            """
        )
        rows = to_json_safe(cursor.fetchall())
        return json_ok(data=rows)
    except mysql.connector.Error as exc:
        return json_error("Database error: " + str(exc), 500)
    finally:
        cursor.close()
        conn.close()


@app.route("/api/academic-years", methods=["POST"])
def api_create_academic_year():
    """Create a new academic year."""
    err = require_role(["Admin"])
    if err:
        return err

    body = request.get_json(silent=True) or {}
    year_id = body.get("academic_year_id", "").strip()
    year_name = body.get("year_name", "").strip()
    date_start = body.get("date_start", "").strip()
    date_end = body.get("date_end", "").strip()
    is_active = bool(body.get("is_active", False))

    if not year_id or not year_name or not date_start or not date_end:
        return json_error("All academic year fields are required.", 400)
    if len(year_id) > 20:
        return json_error("AcademicYearID must be 20 characters or fewer.", 400)
    if date_start >= date_end:
        return json_error("Start date must be earlier than end date.", 400)

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute(
            "SELECT AcademicYearID FROM AcademicYear WHERE AcademicYearID = %s",
            (year_id,),
        )
        if cursor.fetchone():
            return json_error("AcademicYearID already exists.", 409)

        if is_active:
            cursor.execute("UPDATE AcademicYear SET IsActive = FALSE")

        cursor.execute(
            """
            INSERT INTO AcademicYear (AcademicYearID, YearName, DateStart, DateEnd, IsActive)
            VALUES (%s, %s, %s, %s, %s)
            """,
            (year_id, year_name, date_start, date_end, is_active),
        )
        conn.commit()
        return json_ok(message="Academic year '" + year_name + "' created.")
    except mysql.connector.Error as exc:
        conn.rollback()
        return json_error("Database error: " + str(exc), 400)
    finally:
        cursor.close()
        conn.close()


@app.route("/api/academic-years/<year_id>/toggle", methods=["PUT"])
def api_toggle_academic_year(year_id):
    """Toggle or set an academic year as active."""
    err = require_role(["Admin"])
    if err:
        return err

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute(
            "SELECT AcademicYearID, YearName, IsActive FROM AcademicYear WHERE AcademicYearID = %s",
            (year_id,),
        )
        year_row = cursor.fetchone()
        if not year_row:
            return json_error("Academic year not found.", 404)

        new_state = not bool(year_row["IsActive"])
        if new_state:
            cursor.execute("UPDATE AcademicYear SET IsActive = FALSE")

        cursor.execute(
            "UPDATE AcademicYear SET IsActive = %s WHERE AcademicYearID = %s",
            (new_state, year_id),
        )
        conn.commit()
        status_label = "Active" if new_state else "Inactive"
        return json_ok(message="Academic year '" + year_row["YearName"] + "' is now " + status_label + ".")
    finally:
        cursor.close()
        conn.close()


@app.route("/api/academic-years/<year_id>", methods=["PUT"])
def api_update_academic_year(year_id):
    """Edit an academic year's name, start/end dates, and active flag."""
    err = require_role(["Admin"])
    if err:
        return err

    body = request.get_json(silent=True) or {}
    year_name = body.get("year_name", "").strip()
    date_start = body.get("date_start", "").strip()
    date_end = body.get("date_end", "").strip()
    is_active = bool(body.get("is_active", False))

    if not year_name or not date_start or not date_end:
        return json_error("Year name, start date, and end date are required.", 400)
    if len(year_name) > 50:
        return json_error("Year name must be 50 characters or fewer.", 400)
    if date_start >= date_end:
        return json_error("Start date must be earlier than end date.", 400)

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute(
            "SELECT AcademicYearID FROM AcademicYear WHERE AcademicYearID = %s",
            (year_id,),
        )
        if not cursor.fetchone():
            return json_error("Academic year not found.", 404)

        if is_active:
            cursor.execute("UPDATE AcademicYear SET IsActive = FALSE WHERE AcademicYearID <> %s", (year_id,))

        cursor.execute(
            """
            UPDATE AcademicYear
            SET YearName = %s, DateStart = %s, DateEnd = %s, IsActive = %s
            WHERE AcademicYearID = %s
            """,
            (year_name, date_start, date_end, is_active, year_id),
        )
        conn.commit()
        return json_ok(message="Academic year '" + year_name + "' updated.")
    except mysql.connector.Error as exc:
        conn.rollback()
        return json_error("Database error: " + str(exc), 400)
    finally:
        cursor.close()
        conn.close()


@app.route("/api/academic-years/<year_id>", methods=["DELETE"])
def api_delete_academic_year(year_id):
    """Remove an academic year if no classes reference it."""
    err = require_role(["Admin"])
    if err:
        return err

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute(
            "SELECT AcademicYearID, YearName FROM AcademicYear WHERE AcademicYearID = %s",
            (year_id,),
        )
        year_row = cursor.fetchone()
        if not year_row:
            return json_error("Academic year not found.", 404)

        cursor.execute("SELECT COUNT(*) AS cnt FROM Class WHERE AcademicYearID = %s", (year_id,))
        if int(cursor.fetchone()["cnt"]) > 0:
            return json_error(
                "Cannot remove academic year '" + year_row["YearName"] + "' because classes are assigned to it.",
                409,
            )

        cursor.execute("DELETE FROM AcademicYear WHERE AcademicYearID = %s", (year_id,))
        conn.commit()
        return json_ok(message="Academic year '" + year_row["YearName"] + "' removed.")
    except mysql.connector.Error as exc:
        conn.rollback()
        return json_error("Database error: " + str(exc), 400)
    finally:
        cursor.close()
        conn.close()


@app.route("/api/subjects", methods=["GET"])
def api_get_subjects():
    """List all subjects ordered by core first then alphabetically."""
    err = require_role(["Admin", "Teacher"])
    if err:
        return err

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute(
            """
            SELECT SubjectID, SubjectName, IsCore
            FROM Subject
            ORDER BY IsCore DESC, SubjectName ASC
            """
        )
        rows = to_json_safe(cursor.fetchall())
        return json_ok(data=rows)
    except mysql.connector.Error as exc:
        return json_error("Database error: " + str(exc), 500)
    finally:
        cursor.close()
        conn.close()


@app.route("/api/subjects", methods=["POST"])
def api_create_subject():
    """Create a new subject."""
    err = require_role(["Admin"])
    if err:
        return err

    body = request.get_json(silent=True) or {}
    subject_id = body.get("subject_id", "").strip().upper()
    subject_name = body.get("subject_name", "").strip()
    is_core = bool(body.get("is_core", True))

    if not subject_id or not subject_name:
        return json_error("Subject ID and Subject Name are required.", 400)
    if len(subject_id) > 20:
        return json_error("SubjectID must be 20 characters or fewer.", 400)

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute("SELECT SubjectID FROM Subject WHERE SubjectID = %s", (subject_id,))
        if cursor.fetchone():
            return json_error("Subject ID already exists.", 409)

        cursor.execute(
            """
            INSERT INTO Subject (SubjectID, SubjectName, IsCore)
            VALUES (%s, %s, %s)
            """,
            (subject_id, subject_name, is_core),
        )
        conn.commit()
        return json_ok(message="Subject '" + subject_name + "' added.")
    except mysql.connector.Error as exc:
        conn.rollback()
        return json_error("Database error: " + str(exc), 400)
    finally:
        cursor.close()
        conn.close()


@app.route("/api/subjects/<subject_id>", methods=["PUT"])
def api_update_subject(subject_id):
    """Edit an existing subject's name and core/elective status."""
    err = require_role(["Admin"])
    if err:
        return err

    clean_id = subject_id.strip().upper()
    body = request.get_json(silent=True) or {}
    subject_name = body.get("subject_name", "").strip()
    is_core = bool(body.get("is_core", True))

    if not subject_name:
        return json_error("Subject Name is required.", 400)
    if len(subject_name) > 50:
        return json_error("Subject Name must be 50 characters or fewer.", 400)

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute("SELECT SubjectID FROM Subject WHERE SubjectID = %s", (clean_id,))
        if not cursor.fetchone():
            return json_error("Subject not found.", 404)

        cursor.execute(
            """
            UPDATE Subject
            SET SubjectName = %s, IsCore = %s
            WHERE SubjectID = %s
            """,
            (subject_name, is_core, clean_id),
        )
        conn.commit()
        return json_ok(message="Subject '" + clean_id + "' updated.")
    except mysql.connector.Error as exc:
        conn.rollback()
        return json_error("Database error: " + str(exc), 400)
    finally:
        cursor.close()
        conn.close()


@app.route("/api/subjects/<subject_id>", methods=["DELETE"])
def api_delete_subject(subject_id):
    """Remove a subject from the catalog if not referenced by any Teaching assignment."""
    err = require_role(["Admin"])
    if err:
        return err

    clean_id = subject_id.strip().upper()
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute("SELECT SubjectID, SubjectName FROM Subject WHERE SubjectID = %s", (clean_id,))
        subj_row = cursor.fetchone()
        if not subj_row:
            return json_error("Subject not found.", 404)

        cursor.execute("SELECT COUNT(*) AS cnt FROM Teaching WHERE SubjectID = %s", (clean_id,))
        if int(cursor.fetchone()["cnt"]) > 0:
            return json_error(
                "Cannot remove '" + subj_row["SubjectName"] + "' because it is assigned to class teaching section(s). Remove those teaching assignments first.",
                409,
            )

        cursor.execute("DELETE FROM Subject WHERE SubjectID = %s", (clean_id,))
        conn.commit()
        return json_ok(message="Subject '" + subj_row["SubjectName"] + "' removed.")
    except mysql.connector.Error as exc:
        conn.rollback()
        return json_error("Database error: " + str(exc), 400)
    finally:
        cursor.close()
        conn.close()


@app.route("/api/classes", methods=["GET"])
def api_get_classes():
    """List classes with academic year, homeroom teacher, and active student count."""
    err = require_role(["Admin", "Teacher"])
    if err:
        return err

    year_filter = request.args.get("academic_year_id", "").strip()
    active_only = request.args.get("active_only", "").strip() == "1"
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        query = """
            SELECT
                c.ClassID,
                c.AcademicYearID,
                ay.YearName,
                ay.IsActive AS YearIsActive,
                ay.DateStart AS YearDateStart,
                c.HomeroomTeacher,
                CONCAT(u.FirstName, ' ', u.LastName) AS HomeroomTeacherName,
                c.ClassName,
                c.GradeLevel,
                (
                    SELECT COUNT(*)
                    FROM ClassPlacement cp
                    WHERE cp.ClassID = c.ClassID AND cp.Status = 'Active'
                ) AS ActiveStudentCount
            FROM Class c
            INNER JOIN AcademicYear ay ON ay.AcademicYearID = c.AcademicYearID
            INNER JOIN Teacher t ON t.TeacherNumber = c.HomeroomTeacher
            INNER JOIN User u ON u.UserID = t.UserID
            WHERE 1 = 1
        """
        params = []
        if year_filter:
            query = query + " AND c.AcademicYearID = %s"
            params.append(year_filter)
        if active_only:
            query = query + " AND ay.IsActive = TRUE"

        query = query + " ORDER BY ay.DateStart DESC, CAST(c.GradeLevel AS UNSIGNED) ASC, c.ClassName ASC"
        cursor.execute(query, tuple(params))
        rows = to_json_safe(cursor.fetchall())
        return json_ok(data=rows)
    except mysql.connector.Error as exc:
        return json_error("Database error: " + str(exc), 500)
    finally:
        cursor.close()
        conn.close()


@app.route("/api/classes", methods=["POST"])
def api_create_class():
    """Create a new class section with a homeroom teacher."""
    err = require_role(["Admin"])
    if err:
        return err

    body = request.get_json(silent=True) or {}
    academic_year_id = body.get("academic_year_id", "").strip()
    homeroom_teacher = body.get("homeroom_teacher", "").strip()
    class_name = body.get("class_name", "").strip()
    grade_level = body.get("grade_level", "").strip().upper()

    if not academic_year_id or not homeroom_teacher or not class_name or not grade_level:
        return json_error("All class fields are required.", 400)
    if grade_level_rank(grade_level) < 0:
        return json_error("GradeLevel must be between 1 and 12.", 400)

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute(
            "SELECT AcademicYearID FROM AcademicYear WHERE AcademicYearID = %s",
            (academic_year_id,),
        )
        if not cursor.fetchone():
            return json_error("Selected academic year does not exist.", 404)

        cursor.execute(
            "SELECT TeacherNumber FROM Teacher WHERE TeacherNumber = %s",
            (homeroom_teacher,),
        )
        if not cursor.fetchone():
            return json_error("Selected homeroom teacher does not exist.", 404)

        cursor.execute(
            """
            INSERT INTO Class (AcademicYearID, HomeroomTeacher, ClassName, GradeLevel)
            VALUES (%s, %s, %s, %s)
            """,
            (academic_year_id, homeroom_teacher, class_name, grade_level),
        )
        conn.commit()
        return json_ok(message="Class '" + class_name + "' created.")
    except mysql.connector.Error as exc:
        conn.rollback()
        return json_error("Could not create class (check duplicate name in same year): " + str(exc), 400)
    finally:
        cursor.close()
        conn.close()


@app.route("/api/classes/<int:class_id>", methods=["PUT"])
def api_update_class(class_id):
    """Edit an existing class section's academic year, homeroom teacher, name, and grade level."""
    err = require_role(["Admin"])
    if err:
        return err

    body = request.get_json(silent=True) or {}
    academic_year_id = body.get("academic_year_id", "").strip()
    homeroom_teacher = body.get("homeroom_teacher", "").strip()
    class_name = body.get("class_name", "").strip()
    grade_level = body.get("grade_level", "").strip().upper()

    if not academic_year_id or not homeroom_teacher or not class_name or not grade_level:
        return json_error("All class fields are required.", 400)
    if len(class_name) > 50:
        return json_error("Class name must be 50 characters or fewer.", 400)
    if grade_level_rank(grade_level) < 0:
        return json_error("GradeLevel must be between 1 and 12.", 400)

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute(
            "SELECT ClassID, AcademicYearID FROM Class WHERE ClassID = %s",
            (class_id,),
        )
        current_cls = cursor.fetchone()
        if not current_cls:
            return json_error("Class not found.", 404)

        cursor.execute(
            "SELECT AcademicYearID FROM AcademicYear WHERE AcademicYearID = %s",
            (academic_year_id,),
        )
        if not cursor.fetchone():
            return json_error("Selected academic year does not exist.", 404)

        cursor.execute(
            "SELECT TeacherNumber FROM Teacher WHERE TeacherNumber = %s",
            (homeroom_teacher,),
        )
        if not cursor.fetchone():
            return json_error("Selected homeroom teacher does not exist.", 404)

        cursor.execute(
            """
            SELECT ClassID
            FROM Class
            WHERE AcademicYearID = %s AND ClassName = %s AND ClassID <> %s
            """,
            (academic_year_id, class_name, class_id),
        )
        if cursor.fetchone():
            return json_error("Another class in that academic year already uses that name.", 409)

        if academic_year_id != current_cls["AcademicYearID"]:
            cursor.execute(
                """
                SELECT cp1.StudentID, c2.ClassName AS ConflictClass
                FROM ClassPlacement cp1
                INNER JOIN ClassPlacement cp2
                    ON cp2.StudentID = cp1.StudentID
                   AND cp2.Status = 'Active'
                   AND cp2.ClassID <> %s
                INNER JOIN Class c2 ON c2.ClassID = cp2.ClassID
                WHERE cp1.ClassID = %s
                  AND cp1.Status = 'Active'
                  AND c2.AcademicYearID = %s
                LIMIT 1
                """,
                (class_id, class_id, academic_year_id),
            )
            conflict = cursor.fetchone()
            if conflict:
                return json_error(
                    "Cannot move class to "
                    + academic_year_id
                    + " because student "
                    + conflict["StudentID"]
                    + " already has an Active placement in "
                    + conflict["ConflictClass"]
                    + ".",
                    409,
                )

        cursor.execute(
            """
            UPDATE Class
            SET AcademicYearID = %s, HomeroomTeacher = %s, ClassName = %s, GradeLevel = %s
            WHERE ClassID = %s
            """,
            (academic_year_id, homeroom_teacher, class_name, grade_level, class_id),
        )
        conn.commit()
        return json_ok(message="Class '" + class_name + "' updated.")
    except mysql.connector.Error as exc:
        conn.rollback()
        return json_error("Database error: " + str(exc), 400)
    finally:
        cursor.close()
        conn.close()


@app.route("/api/classes/<int:class_id>", methods=["DELETE"])
def api_delete_class(class_id):
    """Remove a class if no placements or teaching assignments reference it."""
    err = require_role(["Admin"])
    if err:
        return err

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute("SELECT ClassID, ClassName FROM Class WHERE ClassID = %s", (class_id,))
        cls_row = cursor.fetchone()
        if not cls_row:
            return json_error("Class not found.", 404)

        cursor.execute("SELECT COUNT(*) AS cnt FROM ClassPlacement WHERE ClassID = %s", (class_id,))
        if int(cursor.fetchone()["cnt"]) > 0:
            return json_error(
                "Cannot remove '" + cls_row["ClassName"] + "' because student placements reference it.",
                409,
            )

        cursor.execute("SELECT COUNT(*) AS cnt FROM Teaching WHERE ClassID = %s", (class_id,))
        if int(cursor.fetchone()["cnt"]) > 0:
            return json_error(
                "Cannot remove '" + cls_row["ClassName"] + "' because teaching assignments reference it.",
                409,
            )

        cursor.execute("DELETE FROM Class WHERE ClassID = %s", (class_id,))
        conn.commit()
        return json_ok(message="Class '" + cls_row["ClassName"] + "' removed.")
    except mysql.connector.Error as exc:
        conn.rollback()
        return json_error("Database error: " + str(exc), 400)
    finally:
        cursor.close()
        conn.close()


# ============================================================================
# ADMIN: USERS, GUARDIAN LINKS, PLACEMENTS, TEACHINGS & ENROLLMENTS
# ============================================================================

@app.route("/api/users", methods=["GET"])
def api_get_users():
    """List users sorted alphabetically by FirstName, LastName."""
    err = require_role(["Admin"])
    if err:
        return err

    role_filter = request.args.get("role", "").strip()
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        query = """
            SELECT
                u.UserID,
                u.FirstName,
                u.LastName,
                u.Gender,
                u.Email,
                u.IsActive,
                CASE
                    WHEN a.AdminNumber IS NOT NULL THEN 'Admin'
                    WHEN t.TeacherNumber IS NOT NULL THEN 'Teacher'
                    WHEN s.StudentNumber IS NOT NULL THEN 'Student'
                    WHEN g.GuardianNumber IS NOT NULL THEN 'Guardian'
                    ELSE 'Unknown'
                END AS Role,
                COALESCE(a.AdminNumber, t.TeacherNumber, s.StudentNumber, g.GuardianNumber) AS RoleNumber
            FROM User u
            LEFT JOIN Admin a ON a.UserID = u.UserID
            LEFT JOIN Teacher t ON t.UserID = u.UserID
            LEFT JOIN Student s ON s.UserID = u.UserID
            LEFT JOIN Guardian g ON g.UserID = u.UserID
        """
        if role_filter == "Admin":
            query = query + " WHERE a.AdminNumber IS NOT NULL"
        elif role_filter == "Teacher":
            query = query + " WHERE t.TeacherNumber IS NOT NULL"
        elif role_filter == "Student":
            query = query + " WHERE s.StudentNumber IS NOT NULL"
        elif role_filter == "Guardian":
            query = query + " WHERE g.GuardianNumber IS NOT NULL"

        query = query + " ORDER BY u.FirstName ASC, u.LastName ASC"
        cursor.execute(query)
        rows = to_json_safe(cursor.fetchall())
        return json_ok(data=rows)
    except mysql.connector.Error as exc:
        return json_error("Database error: " + str(exc), 500)
    finally:
        cursor.close()
        conn.close()


@app.route("/api/users", methods=["POST"])
def api_create_user():
    """Create a new User and corresponding Teacher, Student, or Guardian record."""
    err = require_role(["Admin"])
    if err:
        return err

    body = request.get_json(silent=True) or {}
    role = body.get("role", "").strip()
    first_name = body.get("first_name", "").strip()
    last_name = body.get("last_name", "").strip()
    gender = body.get("gender", "").strip().upper()
    email = body.get("email", "").strip().lower()
    password = body.get("password", "").strip()

    if role not in ["Admin", "Teacher", "Student", "Guardian"]:
        return json_error("Role must be Admin, Teacher, Student, or Guardian.", 400)
    if not first_name or not last_name or not email:
        return json_error("First name, last name, and email are required.", 400)
    if len(first_name) > 20 or len(last_name) > 30:
        return json_error("First name (max 20) and last name (max 30) exceed column limits.", 400)
    if gender not in ["F", "M", "NB", "X"]:
        return json_error("Gender must be F, M, NB, or X.", 400)
    if not password:
        password = "password123"

    password_hash = generate_password_hash(password, method="pbkdf2:sha256")

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute("SELECT UserID FROM User WHERE LOWER(Email) = %s", (email,))
        if cursor.fetchone():
            return json_error("An account with this email already exists.", 409)

        cursor.execute(
            """
            INSERT INTO User (FirstName, LastName, Gender, Email, PasswordHash, IsActive)
            VALUES (%s, %s, %s, %s, %s, TRUE)
            """,
            (first_name, last_name, gender, email, password_hash),
        )
        new_user_id = cursor.lastrowid

        if role == "Admin":
            role_number = generate_role_number(cursor, "Admin", "AdminNumber", "ADM")
            cursor.execute(
                "INSERT INTO Admin (UserID, AdminNumber) VALUES (%s, %s)",
                (new_user_id, role_number),
            )
        elif role == "Teacher":
            role_number = generate_role_number(cursor, "Teacher", "TeacherNumber", "TCH")
            cursor.execute(
                "INSERT INTO Teacher (UserID, TeacherNumber) VALUES (%s, %s)",
                (new_user_id, role_number),
            )
        elif role == "Student":
            role_number = generate_role_number(cursor, "Student", "StudentNumber", "STU")
            cursor.execute(
                "INSERT INTO Student (UserID, StudentNumber) VALUES (%s, %s)",
                (new_user_id, role_number),
            )
        else:
            role_number = generate_role_number(cursor, "Guardian", "GuardianNumber", "GRD")
            cursor.execute(
                "INSERT INTO Guardian (UserID, GuardianNumber) VALUES (%s, %s)",
                (new_user_id, role_number),
            )

        conn.commit()
        return json_ok(
            data={"user_id": new_user_id, "role": role, "role_number": role_number},
            message=role + " " + first_name + " " + last_name + " (" + role_number + ") created.",
        )
    except mysql.connector.Error as exc:
        conn.rollback()
        return json_error("Database error: " + str(exc), 400)
    finally:
        cursor.close()
        conn.close()


@app.route("/api/users/<int:user_id>", methods=["PUT"])
def api_update_user(user_id):
    """Edit an existing user's basic details (and optional password)."""
    err = require_role(["Admin"])
    if err:
        return err

    body = request.get_json(silent=True) or {}
    first_name = body.get("first_name", "").strip()
    last_name = body.get("last_name", "").strip()
    gender = body.get("gender", "").strip().upper()
    email = body.get("email", "").strip().lower()
    new_password = body.get("password", "").strip()

    if not first_name or not last_name or not email:
        return json_error("First name, last name, and email are required.", 400)
    if len(first_name) > 20 or len(last_name) > 30:
        return json_error("First name (max 20) and last name (max 30) exceed column limits.", 400)
    if gender not in ["F", "M", "NB", "X"]:
        return json_error("Gender must be F, M, NB, or X.", 400)

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute("SELECT UserID FROM User WHERE UserID = %s", (user_id,))
        if not cursor.fetchone():
            return json_error("User not found.", 404)

        cursor.execute(
            "SELECT UserID FROM User WHERE LOWER(Email) = %s AND UserID <> %s",
            (email, user_id),
        )
        if cursor.fetchone():
            return json_error("Another user already uses that email.", 409)

        if new_password:
            password_hash = generate_password_hash(new_password, method="pbkdf2:sha256")
            cursor.execute(
                """
                UPDATE User
                SET FirstName = %s, LastName = %s, Gender = %s, Email = %s, PasswordHash = %s
                WHERE UserID = %s
                """,
                (first_name, last_name, gender, email, password_hash, user_id),
            )
        else:
            cursor.execute(
                """
                UPDATE User
                SET FirstName = %s, LastName = %s, Gender = %s, Email = %s
                WHERE UserID = %s
                """,
                (first_name, last_name, gender, email, user_id),
            )
        conn.commit()
        if user_id == session.get("user_id"):
            session["full_name"] = first_name + " " + last_name
            session["email"] = email
        return json_ok(message="Updated user profile for " + first_name + " " + last_name + ".")
    except mysql.connector.Error as exc:
        conn.rollback()
        return json_error("Database error: " + str(exc), 400)
    finally:
        cursor.close()
        conn.close()


@app.route("/api/users/<int:user_id>/toggle", methods=["PUT"])
def api_toggle_user(user_id):
    """Toggle User.IsActive between TRUE and FALSE."""
    err = require_role(["Admin"])
    if err:
        return err

    if user_id == session.get("user_id"):
        return json_error("You cannot deactivate your own admin account while signed in.", 400)

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute(
            "SELECT UserID, FirstName, LastName, IsActive FROM User WHERE UserID = %s",
            (user_id,),
        )
        user_row = cursor.fetchone()
        if not user_row:
            return json_error("User not found.", 404)

        new_state = not bool(user_row["IsActive"])
        cursor.execute("UPDATE User SET IsActive = %s WHERE UserID = %s", (new_state, user_id))
        conn.commit()
        label = "Active" if new_state else "Inactive"
        return json_ok(
            message=user_row["FirstName"] + " " + user_row["LastName"] + " is now " + label + "."
        )
    finally:
        cursor.close()
        conn.close()


@app.route("/api/student-guardians", methods=["GET"])
def api_get_student_guardians():
    """List all Guardian-to-Student links sorted alphabetically by student."""
    err = require_role(["Admin"])
    if err:
        return err

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute(
            """
            SELECT
                sg.StudentNumber,
                CONCAT(su.FirstName, ' ', su.LastName) AS StudentName,
                sg.GuardianNumber,
                CONCAT(gu.FirstName, ' ', gu.LastName) AS GuardianName,
                gu.Email AS GuardianEmail,
                sg.RelationshipType,
                sg.IsPrimary
            FROM StudentGuardian sg
            INNER JOIN Student s ON s.StudentNumber = sg.StudentNumber
            INNER JOIN User su ON su.UserID = s.UserID
            INNER JOIN Guardian g ON g.GuardianNumber = sg.GuardianNumber
            INNER JOIN User gu ON gu.UserID = g.UserID
            ORDER BY su.FirstName ASC, su.LastName ASC, gu.FirstName ASC
            """
        )
        rows = to_json_safe(cursor.fetchall())
        return json_ok(data=rows)
    except mysql.connector.Error as exc:
        return json_error("Database error: " + str(exc), 500)
    finally:
        cursor.close()
        conn.close()


@app.route("/api/student-guardians", methods=["POST"])
def api_link_student_guardian():
    """Link a guardian to a student in StudentGuardian."""
    err = require_role(["Admin"])
    if err:
        return err

    body = request.get_json(silent=True) or {}
    student_number = body.get("student_number", "").strip()
    guardian_number = body.get("guardian_number", "").strip()
    relationship_type = body.get("relationship_type", "").strip()
    is_primary = bool(body.get("is_primary", False))

    if not student_number or not guardian_number:
        return json_error("Student and Guardian are required.", 400)

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute(
            "SELECT 1 FROM StudentGuardian WHERE StudentNumber = %s AND GuardianNumber = %s",
            (student_number, guardian_number),
        )
        if cursor.fetchone():
            return json_error("This guardian is already linked to this student.", 409)

        cursor.execute(
            """
            INSERT INTO StudentGuardian (StudentNumber, GuardianNumber, RelationshipType, IsPrimary)
            VALUES (%s, %s, %s, %s)
            """,
            (student_number, guardian_number, relationship_type or "Parent", is_primary),
        )
        conn.commit()
        return json_ok(message="Linked guardian " + guardian_number + " to student " + student_number + ".")
    except mysql.connector.Error as exc:
        conn.rollback()
        return json_error("Database error: " + str(exc), 400)
    finally:
        cursor.close()
        conn.close()


@app.route("/api/student-guardians/<student_number>/<guardian_number>", methods=["PUT"])
def api_update_student_guardian(student_number, guardian_number):
    """Edit RelationshipType and IsPrimary for an existing StudentGuardian link."""
    err = require_role(["Admin"])
    if err:
        return err

    body = request.get_json(silent=True) or {}
    relationship_type = body.get("relationship_type", "").strip()
    is_primary = bool(body.get("is_primary", False))

    if len(relationship_type) > 50:
        return json_error("Relationship type must be 50 characters or fewer.", 400)

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute(
            "SELECT 1 FROM StudentGuardian WHERE StudentNumber = %s AND GuardianNumber = %s",
            (student_number, guardian_number),
        )
        if not cursor.fetchone():
            return json_error("Guardian link not found.", 404)

        cursor.execute(
            """
            UPDATE StudentGuardian
            SET RelationshipType = %s, IsPrimary = %s
            WHERE StudentNumber = %s AND GuardianNumber = %s
            """,
            (relationship_type or "Parent", is_primary, student_number, guardian_number),
        )
        conn.commit()
        return json_ok(message="Updated guardian link for " + student_number + " / " + guardian_number + ".")
    except mysql.connector.Error as exc:
        conn.rollback()
        return json_error("Database error: " + str(exc), 400)
    finally:
        cursor.close()
        conn.close()


@app.route("/api/student-guardians/<student_number>/<guardian_number>", methods=["DELETE"])
def api_unlink_student_guardian(student_number, guardian_number):
    """Remove a Guardian-to-Student link."""
    err = require_role(["Admin"])
    if err:
        return err

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute(
            "DELETE FROM StudentGuardian WHERE StudentNumber = %s AND GuardianNumber = %s",
            (student_number, guardian_number),
        )
        conn.commit()
        return json_ok(message="Guardian link removed.")
    finally:
        cursor.close()
        conn.close()


@app.route("/api/placements", methods=["GET"])
def api_get_placements():
    """List student class placements sorted alphabetically by student name."""
    err = require_role(["Admin", "Teacher"])
    if err:
        return err

    class_id = request.args.get("class_id", "").strip()
    status_filter = request.args.get("status", "").strip()
    active_only = request.args.get("active_only", "").strip() == "1"

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        query = """
            SELECT
                cp.ClassPlacementID,
                cp.StudentID,
                u.FirstName,
                u.LastName,
                CONCAT(u.FirstName, ' ', u.LastName) AS StudentName,
                u.Email AS StudentEmail,
                cp.ClassID,
                c.ClassName,
                c.GradeLevel,
                c.AcademicYearID,
                ay.YearName,
                cp.Status,
                cp.DateAssigned
            FROM ClassPlacement cp
            INNER JOIN Student s ON s.StudentNumber = cp.StudentID
            INNER JOIN User u ON u.UserID = s.UserID
            INNER JOIN Class c ON c.ClassID = cp.ClassID
            INNER JOIN AcademicYear ay ON ay.AcademicYearID = c.AcademicYearID
            WHERE 1 = 1
        """
        params = []
        if class_id:
            query = query + " AND cp.ClassID = %s"
            params.append(int(class_id))
        if status_filter:
            query = query + " AND cp.Status = %s"
            params.append(status_filter)
        if active_only:
            query = query + " AND ay.IsActive = TRUE"

        query = query + " ORDER BY ay.DateStart DESC, c.ClassName ASC, u.FirstName ASC, u.LastName ASC"
        cursor.execute(query, tuple(params))
        rows = to_json_safe(cursor.fetchall())
        return json_ok(data=rows)
    except mysql.connector.Error as exc:
        return json_error("Database error: " + str(exc), 500)
    finally:
        cursor.close()
        conn.close()


@app.route("/api/placements", methods=["POST"])
def api_create_placement():
    """Place a student into a class, blocking >1 Active placement in the same AcademicYear."""
    err = require_role(["Admin"])
    if err:
        return err

    body = request.get_json(silent=True) or {}
    student_id = body.get("student_id", "").strip()
    class_id_raw = body.get("class_id")
    date_assigned = body.get("date_assigned", "").strip() or str(datetime.date.today())

    if not student_id or not class_id_raw:
        return json_error("Student and Class are required.", 400)
    class_id = int(class_id_raw)

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute(
            "SELECT ClassID, AcademicYearID, ClassName FROM Class WHERE ClassID = %s",
            (class_id,),
        )
        cls_row = cursor.fetchone()
        if not cls_row:
            return json_error("Target class not found.", 404)

        cursor.execute(
            "SELECT StudentNumber FROM Student WHERE StudentNumber = %s",
            (student_id,),
        )
        if not cursor.fetchone():
            return json_error("Student not found.", 404)

        # Enforce at most one Active placement per student in the same AcademicYearID
        cursor.execute(
            """
            SELECT cp.ClassPlacementID, c.ClassName
            FROM ClassPlacement cp
            INNER JOIN Class c ON c.ClassID = cp.ClassID
            WHERE cp.StudentID = %s
              AND c.AcademicYearID = %s
              AND cp.Status = 'Active'
            """,
            (student_id, cls_row["AcademicYearID"]),
        )
        existing_active = cursor.fetchone()
        if existing_active:
            return json_error(
                "Student already has an Active placement in "
                + existing_active["ClassName"]
                + " for academic year "
                + cls_row["AcademicYearID"]
                + ".",
                409,
            )

        cursor.execute(
            "SELECT ClassPlacementID FROM ClassPlacement WHERE ClassID = %s AND StudentID = %s",
            (class_id, student_id),
        )
        if cursor.fetchone():
            return json_error("Student already has a placement record in this class.", 409)

        cursor.execute(
            """
            INSERT INTO ClassPlacement (StudentID, ClassID, Status, DateAssigned)
            VALUES (%s, %s, 'Active', %s)
            """,
            (student_id, class_id, date_assigned),
        )
        conn.commit()
        return json_ok(message="Placed " + student_id + " into " + cls_row["ClassName"] + ".")
    except mysql.connector.Error as exc:
        conn.rollback()
        return json_error("Database error: " + str(exc), 400)
    finally:
        cursor.close()
        conn.close()


@app.route("/api/placements/<int:placement_id>", methods=["PUT"])
def api_update_placement(placement_id):
    """Manually edit a ClassPlacement (class, status, date) or transfer while preserving history."""
    err = require_role(["Admin"])
    if err:
        return err

    body = request.get_json(silent=True) or {}
    class_id_raw = body.get("class_id")
    status = body.get("status", "").strip()
    date_assigned = body.get("date_assigned", "").strip()
    transfer_as_new = bool(body.get("transfer_as_new", False))

    valid_statuses = ["Active", "Transferred", "Completed", "Withdrawn"]
    if not class_id_raw or status not in valid_statuses or not date_assigned:
        return json_error("Target class, valid status, and date assigned are required.", 400)

    new_class_id = int(class_id_raw)
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute(
            """
            SELECT cp.ClassPlacementID, cp.StudentID, cp.ClassID, cp.Status, c.AcademicYearID
            FROM ClassPlacement cp
            INNER JOIN Class c ON c.ClassID = cp.ClassID
            WHERE cp.ClassPlacementID = %s
            """,
            (placement_id,),
        )
        current_cp = cursor.fetchone()
        if not current_cp:
            return json_error("Class placement not found.", 404)

        cursor.execute(
            "SELECT ClassID, AcademicYearID, ClassName FROM Class WHERE ClassID = %s",
            (new_class_id,),
        )
        target_cls = cursor.fetchone()
        if not target_cls:
            return json_error("Target class not found.", 404)

        student_id = current_cp["StudentID"]

        if transfer_as_new:
            if new_class_id == current_cp["ClassID"]:
                return json_error("Select a different target class when transferring a student.", 400)

            cursor.execute(
                "SELECT ClassPlacementID FROM ClassPlacement WHERE ClassID = %s AND StudentID = %s",
                (new_class_id, student_id),
            )
            if cursor.fetchone():
                return json_error("Student already has a placement record in " + target_cls["ClassName"] + ".", 409)

            cursor.execute(
                """
                SELECT cp.ClassPlacementID, c.ClassName
                FROM ClassPlacement cp
                INNER JOIN Class c ON c.ClassID = cp.ClassID
                WHERE cp.StudentID = %s
                  AND c.AcademicYearID = %s
                  AND cp.Status = 'Active'
                  AND cp.ClassPlacementID <> %s
                """,
                (student_id, target_cls["AcademicYearID"], placement_id),
            )
            other_active = cursor.fetchone()
            if other_active:
                return json_error(
                    "Student already has another Active placement in "
                    + other_active["ClassName"]
                    + " for academic year "
                    + target_cls["AcademicYearID"]
                    + ".",
                    409,
                )

            cursor.execute(
                "UPDATE ClassPlacement SET Status = 'Transferred' WHERE ClassPlacementID = %s",
                (placement_id,),
            )
            cursor.execute(
                """
                INSERT INTO ClassPlacement (StudentID, ClassID, Status, DateAssigned)
                VALUES (%s, %s, 'Active', %s)
                """,
                (student_id, new_class_id, date_assigned),
            )
            conn.commit()
            return json_ok(
                message="Transferred " + student_id + " to " + target_cls["ClassName"] + " (prior placement marked Transferred)."
            )

        # Direct manual edit on the existing placement row
        if new_class_id != current_cp["ClassID"]:
            cursor.execute(
                """
                SELECT ClassPlacementID
                FROM ClassPlacement
                WHERE ClassID = %s AND StudentID = %s AND ClassPlacementID <> %s
                """,
                (new_class_id, student_id, placement_id),
            )
            if cursor.fetchone():
                return json_error("Student already has a placement record in " + target_cls["ClassName"] + ".", 409)

            # Block direct class overwrite if attendance, grades, or tuition exist on this placement
            history_queries = [
                ("Attendance", "SELECT COUNT(*) AS cnt FROM Attendance WHERE ClassPlacementID = %s"),
                ("Submission", "SELECT COUNT(*) AS cnt FROM Submission WHERE ClassPlacementID = %s"),
                ("SemesterGrade", "SELECT COUNT(*) AS cnt FROM SemesterGrade WHERE ClassPlacementID = %s"),
                ("Tuition", "SELECT COUNT(*) AS cnt FROM Tuition WHERE ClassPlacementID = %s"),
            ]
            for label, h_sql in history_queries:
                cursor.execute(h_sql, (placement_id,))
                if int(cursor.fetchone()["cnt"]) > 0:
                    return json_error(
                        "Cannot change class directly because "
                        + label
                        + " records exist on this placement. Check 'Transfer (preserve prior history)' instead.",
                        409,
                    )

            # Clean up old-class StudentSubject links before moving placement to new class
            cursor.execute(
                "DELETE FROM StudentSubject WHERE ClassPlacementID = %s",
                (placement_id,),
            )

        if status == "Active":
            cursor.execute(
                """
                SELECT cp.ClassPlacementID, c.ClassName
                FROM ClassPlacement cp
                INNER JOIN Class c ON c.ClassID = cp.ClassID
                WHERE cp.StudentID = %s
                  AND c.AcademicYearID = %s
                  AND cp.Status = 'Active'
                  AND cp.ClassPlacementID <> %s
                """,
                (student_id, target_cls["AcademicYearID"], placement_id),
            )
            existing_active = cursor.fetchone()
            if existing_active:
                return json_error(
                    "Student already has an Active placement in "
                    + existing_active["ClassName"]
                    + " for academic year "
                    + target_cls["AcademicYearID"]
                    + ".",
                    409,
                )

        cursor.execute(
            """
            UPDATE ClassPlacement
            SET ClassID = %s, Status = %s, DateAssigned = %s
            WHERE ClassPlacementID = %s
            """,
            (new_class_id, status, date_assigned, placement_id),
        )
        conn.commit()
        return json_ok(
            message="Updated placement #" + str(placement_id) + " (" + target_cls["ClassName"] + ", " + status + ")."
        )
    except mysql.connector.Error as exc:
        conn.rollback()
        return json_error("Database error: " + str(exc), 400)
    finally:
        cursor.close()
        conn.close()


@app.route("/api/placements/<int:placement_id>", methods=["DELETE"])
def api_delete_placement(placement_id):
    """Remove an unused ClassPlacement if no attendance, grade, or tuition rows depend on it."""
    err = require_role(["Admin"])
    if err:
        return err

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute(
            "SELECT ClassPlacementID FROM ClassPlacement WHERE ClassPlacementID = %s",
            (placement_id,),
        )
        if not cursor.fetchone():
            return json_error("Class placement not found.", 404)

        cursor.execute(
            "DELETE FROM ClassPlacement WHERE ClassPlacementID = %s",
            (placement_id,),
        )
        conn.commit()
        return json_ok(message="Placement #" + str(placement_id) + " removed.")
    except mysql.connector.Error:
        conn.rollback()
        return json_error(
            "Cannot delete this placement because attendance, grades, or tuition records are linked to it. Edit its status to Withdrawn or Transferred instead.",
            409,
        )
    finally:
        cursor.close()
        conn.close()


@app.route("/api/teachings", methods=["GET"])
def api_get_teachings():
    """List Teacher-Class-Subject assignments."""
    err = require_role(["Admin", "Teacher"])
    if err:
        return err

    class_id = request.args.get("class_id", "").strip()
    active_only = request.args.get("active_only", "").strip() == "1"
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        query = """
            SELECT
                tg.TeachingID,
                tg.TeacherID,
                CONCAT(u.FirstName, ' ', u.LastName) AS TeacherName,
                tg.ClassID,
                c.ClassName,
                c.GradeLevel,
                ay.YearName,
                tg.SubjectID,
                sub.SubjectName,
                sub.IsCore
            FROM Teaching tg
            INNER JOIN Teacher t ON t.TeacherNumber = tg.TeacherID
            INNER JOIN User u ON u.UserID = t.UserID
            INNER JOIN Class c ON c.ClassID = tg.ClassID
            INNER JOIN AcademicYear ay ON ay.AcademicYearID = c.AcademicYearID
            INNER JOIN Subject sub ON sub.SubjectID = tg.SubjectID
            WHERE 1 = 1
        """
        params = []
        if class_id:
            query = query + " AND tg.ClassID = %s"
            params.append(int(class_id))
        if active_only:
            query = query + " AND ay.IsActive = TRUE"

        query = query + " ORDER BY ay.DateStart DESC, c.ClassName ASC, sub.IsCore DESC, sub.SubjectName ASC"
        cursor.execute(query, tuple(params))
        rows = to_json_safe(cursor.fetchall())
        return json_ok(data=rows)
    except mysql.connector.Error as exc:
        return json_error("Database error: " + str(exc), 500)
    finally:
        cursor.close()
        conn.close()


@app.route("/api/teachings", methods=["POST"])
def api_create_teaching():
    """Assign a teacher to teach a subject in a class."""
    err = require_role(["Admin"])
    if err:
        return err

    body = request.get_json(silent=True) or {}
    teacher_id = body.get("teacher_id", "").strip()
    class_id_raw = body.get("class_id")
    subject_id = body.get("subject_id", "").strip()

    if not teacher_id or not class_id_raw or not subject_id:
        return json_error("Teacher, Class, and Subject are required.", 400)

    class_id = int(class_id_raw)
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute(
            "SELECT TeachingID FROM Teaching WHERE ClassID = %s AND SubjectID = %s",
            (class_id, subject_id),
        )
        if cursor.fetchone():
            return json_error("This subject is already assigned to a teacher in this class.", 409)

        cursor.execute(
            """
            INSERT INTO Teaching (TeacherID, ClassID, SubjectID)
            VALUES (%s, %s, %s)
            """,
            (teacher_id, class_id, subject_id),
        )
        conn.commit()
        return json_ok(message="Teaching assignment created.")
    except mysql.connector.Error as exc:
        conn.rollback()
        return json_error("Database error: " + str(exc), 400)
    finally:
        cursor.close()
        conn.close()


@app.route("/api/teachings/<int:teaching_id>", methods=["PUT"])
def api_update_teaching(teaching_id):
    """Edit an existing Teaching assignment (teacher, class, subject)."""
    err = require_role(["Admin"])
    if err:
        return err

    body = request.get_json(silent=True) or {}
    teacher_id = body.get("teacher_id", "").strip()
    class_id_raw = body.get("class_id")
    subject_id = body.get("subject_id", "").strip().upper()

    if not teacher_id or not class_id_raw or not subject_id:
        return json_error("Teacher, Class, and Subject are required.", 400)

    class_id = int(class_id_raw)
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute(
            "SELECT TeachingID, ClassID, SubjectID FROM Teaching WHERE TeachingID = %s",
            (teaching_id,),
        )
        current_tg = cursor.fetchone()
        if not current_tg:
            return json_error("Teaching assignment not found.", 404)

        cursor.execute("SELECT TeacherNumber FROM Teacher WHERE TeacherNumber = %s", (teacher_id,))
        if not cursor.fetchone():
            return json_error("Selected teacher does not exist.", 404)

        cursor.execute("SELECT ClassID FROM Class WHERE ClassID = %s", (class_id,))
        if not cursor.fetchone():
            return json_error("Selected class does not exist.", 404)

        cursor.execute("SELECT SubjectID FROM Subject WHERE SubjectID = %s", (subject_id,))
        if not cursor.fetchone():
            return json_error("Selected subject does not exist.", 404)

        cursor.execute(
            "SELECT TeachingID FROM Teaching WHERE ClassID = %s AND SubjectID = %s AND TeachingID <> %s",
            (class_id, subject_id, teaching_id),
        )
        if cursor.fetchone():
            return json_error("This subject is already assigned in the target class.", 409)

        if class_id != current_tg["ClassID"]:
            dep_checks = [
                ("student subject enrollments", "SELECT COUNT(*) AS cnt FROM StudentSubject WHERE TeachingID = %s"),
                ("assessments", "SELECT COUNT(*) AS cnt FROM Assessment WHERE TeachingID = %s"),
                ("semester grades", "SELECT COUNT(*) AS cnt FROM SemesterGrade WHERE TeachingID = %s"),
            ]
            for dep_label, dep_sql in dep_checks:
                cursor.execute(dep_sql, (teaching_id,))
                if int(cursor.fetchone()["cnt"]) > 0:
                    return json_error(
                        "Cannot change class because " + dep_label + " already exist for this teaching assignment.",
                        409,
                    )

        cursor.execute(
            """
            UPDATE Teaching
            SET TeacherID = %s, ClassID = %s, SubjectID = %s
            WHERE TeachingID = %s
            """,
            (teacher_id, class_id, subject_id, teaching_id),
        )
        conn.commit()
        return json_ok(message="Teaching assignment updated.")
    except mysql.connector.Error as exc:
        conn.rollback()
        return json_error("Database error: " + str(exc), 400)
    finally:
        cursor.close()
        conn.close()


@app.route("/api/teachings/<int:teaching_id>", methods=["DELETE"])
def api_delete_teaching(teaching_id):
    """Remove a Teaching assignment if no assessments/enrollments block deletion."""
    err = require_role(["Admin"])
    if err:
        return err

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute("DELETE FROM Teaching WHERE TeachingID = %s", (teaching_id,))
        conn.commit()
        return json_ok(message="Teaching assignment removed.")
    except mysql.connector.Error:
        conn.rollback()
        return json_error(
            "Cannot delete this teaching assignment because students, timetable slots, or assessments are already linked to it.",
            409,
        )
    finally:
        cursor.close()
        conn.close()


# ============================================================================
# TIMETABLE (PER-SEMESTER WEEKLY SCHEDULE)
# ============================================================================

VALID_TIMETABLE_DAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday")
VALID_SEMESTERS = ("S1", "S2")


def parse_time_str(raw_time):
    """Parse HH:MM or HH:MM:SS into zero-padded HH:MM:SS, or return None."""
    if raw_time is None:
        return None
    text = str(raw_time).strip()
    if not text:
        return None
    for fmt in ("%H:%M", "%H:%M:%S"):
        try:
            parsed = datetime.datetime.strptime(text, fmt).time()
            return parsed.strftime("%H:%M:%S")
        except ValueError:
            continue
    return None


def validate_and_check_timetable_conflicts(
    cursor,
    teaching_id,
    semester,
    day_of_week,
    start_time_raw,
    end_time_raw,
    room_raw,
    exclude_timetable_id=None,
):
    """Validate a timetable slot and verify zero class, teacher, or room overlaps."""
    if semester not in VALID_SEMESTERS:
        return None, ("Semester must be S1 or S2.", 400)
    if day_of_week not in VALID_TIMETABLE_DAYS:
        return None, ("Day of week must be Monday through Friday.", 400)

    start_time = parse_time_str(start_time_raw)
    end_time = parse_time_str(end_time_raw)
    if not start_time or not end_time:
        return None, ("Start time and end time must be valid HH:MM values.", 400)
    if start_time >= end_time:
        return None, ("Start time must be earlier than end time.", 400)

    room = (room_raw or "").strip()
    if len(room) > 30:
        return None, ("Room name must be 30 characters or fewer.", 400)

    cursor.execute(
        """
        SELECT
            tg.TeachingID,
            tg.ClassID,
            tg.TeacherID,
            tg.SubjectID,
            c.ClassName,
            c.AcademicYearID,
            sub.SubjectName,
            CONCAT(tu.FirstName, ' ', tu.LastName) AS TeacherName
        FROM Teaching tg
        INNER JOIN Class c ON c.ClassID = tg.ClassID
        INNER JOIN Subject sub ON sub.SubjectID = tg.SubjectID
        INNER JOIN Teacher t ON t.TeacherNumber = tg.TeacherID
        INNER JOIN User tu ON tu.UserID = t.UserID
        WHERE tg.TeachingID = %s
        """,
        (teaching_id,),
    )
    tg = cursor.fetchone()
    if not tg:
        return None, ("Teaching assignment not found.", 404)

    exclude_clause = ""
    base_params = [tg["AcademicYearID"], semester, day_of_week, start_time, end_time]
    if exclude_timetable_id is not None:
        exclude_clause = " AND tt.TimetableID <> %s"
        base_params.append(exclude_timetable_id)

    # 1. Class overlap check
    cursor.execute(
        """
        SELECT tt.TimetableID, tt.StartTime, tt.EndTime, sub.SubjectName
        FROM Timetable tt
        INNER JOIN Teaching tg ON tg.TeachingID = tt.TeachingID
        INNER JOIN Class c ON c.ClassID = tg.ClassID
        INNER JOIN Subject sub ON sub.SubjectID = tg.SubjectID
        WHERE c.AcademicYearID = %s
          AND tt.Semester = %s
          AND tt.DayOfWeek = %s
          AND tt.StartTime < %s
          AND %s < tt.EndTime
        """ + exclude_clause + " AND c.ClassID = %s LIMIT 1",
        tuple([tg["AcademicYearID"], semester, day_of_week, end_time, start_time] + ([exclude_timetable_id] if exclude_timetable_id is not None else []) + [tg["ClassID"]]),
    )
    cls_hit = cursor.fetchone()
    if cls_hit:
        hit_s = to_json_safe(cls_hit)
        return None, (
            "Class conflict: " + tg["ClassName"] + " already has " + hit_s["SubjectName"]
            + " on " + day_of_week + " (" + hit_s["StartTime"] + "-" + hit_s["EndTime"] + ").",
            409,
        )

    # 2. Teacher overlap check
    cursor.execute(
        """
        SELECT tt.TimetableID, tt.StartTime, tt.EndTime, c.ClassName, sub.SubjectName
        FROM Timetable tt
        INNER JOIN Teaching tg ON tg.TeachingID = tt.TeachingID
        INNER JOIN Class c ON c.ClassID = tg.ClassID
        INNER JOIN Subject sub ON sub.SubjectID = tg.SubjectID
        WHERE c.AcademicYearID = %s
          AND tt.Semester = %s
          AND tt.DayOfWeek = %s
          AND tt.StartTime < %s
          AND %s < tt.EndTime
        """ + exclude_clause + " AND tg.TeacherID = %s LIMIT 1",
        tuple([tg["AcademicYearID"], semester, day_of_week, end_time, start_time] + ([exclude_timetable_id] if exclude_timetable_id is not None else []) + [tg["TeacherID"]]),
    )
    tch_hit = cursor.fetchone()
    if tch_hit:
        hit_s = to_json_safe(tch_hit)
        return None, (
            "Teacher conflict: " + tg["TeacherName"] + " is already teaching "
            + hit_s["ClassName"] + " " + hit_s["SubjectName"]
            + " on " + day_of_week + " (" + hit_s["StartTime"] + "-" + hit_s["EndTime"] + ").",
            409,
        )

    # 3. Room overlap check (only when Room is provided)
    if room:
        cursor.execute(
            """
            SELECT tt.TimetableID, tt.StartTime, tt.EndTime, c.ClassName, sub.SubjectName, tt.Room
            FROM Timetable tt
            INNER JOIN Teaching tg ON tg.TeachingID = tt.TeachingID
            INNER JOIN Class c ON c.ClassID = tg.ClassID
            INNER JOIN Subject sub ON sub.SubjectID = tg.SubjectID
            WHERE c.AcademicYearID = %s
              AND tt.Semester = %s
              AND tt.DayOfWeek = %s
              AND tt.StartTime < %s
              AND %s < tt.EndTime
            """ + exclude_clause + " AND tt.Room IS NOT NULL AND LOWER(TRIM(tt.Room)) = LOWER(%s) LIMIT 1",
            tuple([tg["AcademicYearID"], semester, day_of_week, end_time, start_time] + ([exclude_timetable_id] if exclude_timetable_id is not None else []) + [room]),
        )
        rm_hit = cursor.fetchone()
        if rm_hit:
            hit_s = to_json_safe(rm_hit)
            return None, (
                "Room conflict: " + room + " is already booked for "
                + hit_s["ClassName"] + " " + hit_s["SubjectName"]
                + " on " + day_of_week + " (" + hit_s["StartTime"] + "-" + hit_s["EndTime"] + ").",
                409,
            )

    return {
        "teaching_id": teaching_id,
        "semester": semester,
        "day_of_week": day_of_week,
        "start_time": start_time,
        "end_time": end_time,
        "room": room or None,
    }, None


@app.route("/api/timetable", methods=["GET"])
def api_get_timetable():
    """Return weekly timetable slots scoped by user role, semester, and filters."""
    err = require_role(["Admin", "Teacher", "Student", "Guardian"])
    if err:
        return err

    role = session.get("role")
    role_number = session.get("role_number")
    semester = request.args.get("semester", "").strip().upper()
    active_only = request.args.get("active_only", "").strip() == "1"
    class_id_raw = request.args.get("class_id", "").strip()
    teacher_id = request.args.get("teacher_id", "").strip()
    student_id = request.args.get("student_id", "").strip()

    if semester and semester not in VALID_SEMESTERS:
        return json_error("Semester must be S1 or S2.", 400)

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        base_select = """
            SELECT
                tt.TimetableID,
                tt.TeachingID,
                tt.Semester,
                tt.DayOfWeek,
                tt.StartTime,
                tt.EndTime,
                tt.Room,
                tg.ClassID,
                c.ClassName,
                c.GradeLevel,
                ay.AcademicYearID,
                ay.YearName,
                ay.IsActive AS YearIsActive,
                tg.SubjectID,
                sub.SubjectName,
                sub.IsCore,
                tg.TeacherID,
                CONCAT(tu.FirstName, ' ', tu.LastName) AS TeacherName
            FROM Timetable tt
            INNER JOIN Teaching tg ON tg.TeachingID = tt.TeachingID
            INNER JOIN Class c ON c.ClassID = tg.ClassID
            INNER JOIN AcademicYear ay ON ay.AcademicYearID = c.AcademicYearID
            INNER JOIN Subject sub ON sub.SubjectID = tg.SubjectID
            INNER JOIN Teacher t ON t.TeacherNumber = tg.TeacherID
            INNER JOIN User tu ON tu.UserID = t.UserID
        """
        where_clauses = []
        params = []

        if role == "Admin":
            if active_only:
                where_clauses.append("ay.IsActive = TRUE")
            if class_id_raw:
                where_clauses.append("c.ClassID = %s")
                params.append(int(class_id_raw))
            if teacher_id:
                where_clauses.append("tg.TeacherID = %s")
                params.append(teacher_id)
        elif role == "Teacher":
            where_clauses.append("tg.TeacherID = %s")
            params.append(role_number)
            if active_only:
                where_clauses.append("ay.IsActive = TRUE")
        elif role in ("Student", "Guardian"):
            target_student = role_number if role == "Student" else student_id
            if role == "Guardian":
                if not target_student:
                    cursor.execute(
                        "SELECT StudentNumber FROM StudentGuardian WHERE GuardianNumber = %s ORDER BY IsPrimary DESC, StudentNumber ASC LIMIT 1",
                        (role_number,),
                    )
                    first_child = cursor.fetchone()
                    if not first_child:
                        return json_ok(data=[])
                    target_student = first_child["StudentNumber"]
                else:
                    cursor.execute(
                        "SELECT StudentNumber FROM StudentGuardian WHERE GuardianNumber = %s AND StudentNumber = %s",
                        (role_number, target_student),
                    )
                    if not cursor.fetchone():
                        return json_error("Access denied for this student.", 403)

            # Find active placement in active academic year, else latest placement
            cursor.execute(
                """
                SELECT cp.ClassPlacementID
                FROM ClassPlacement cp
                INNER JOIN Class c ON c.ClassID = cp.ClassID
                INNER JOIN AcademicYear ay ON ay.AcademicYearID = c.AcademicYearID
                WHERE cp.StudentID = %s AND cp.Status = 'Active'
                ORDER BY ay.IsActive DESC, ay.DateStart DESC, cp.ClassPlacementID DESC
                LIMIT 1
                """,
                (target_student,),
            )
            cp = cursor.fetchone()
            if not cp:
                return json_ok(data=[])
            base_select += " INNER JOIN StudentSubject ss ON ss.TeachingID = tg.TeachingID AND ss.ClassPlacementID = %s"
            params.insert(0, cp["ClassPlacementID"])

        if semester:
            where_clauses.append("tt.Semester = %s")
            params.append(semester)

        query = base_select
        if where_clauses:
            query += " WHERE " + " AND ".join(where_clauses)
        query += (
            " ORDER BY tt.Semester ASC, "
            "FIELD(tt.DayOfWeek, 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday'), "
            "tt.StartTime ASC, c.ClassName ASC"
        )
        cursor.execute(query, tuple(params))
        return json_ok(data=to_json_safe(cursor.fetchall()))
    finally:
        cursor.close()
        conn.close()


@app.route("/api/timetable", methods=["POST"])
def api_create_timetable_slot():
    """Add a weekly timetable slot with class, teacher, and room conflict checks."""
    err = require_role(["Admin"])
    if err:
        return err

    body = request.get_json(silent=True) or {}
    teaching_id_raw = body.get("teaching_id")
    if not teaching_id_raw:
        return json_error("Teaching assignment is required.", 400)

    semester = str(body.get("semester", "S1")).strip().upper()
    day_of_week = str(body.get("day_of_week", "")).strip()
    start_time_raw = body.get("start_time")
    end_time_raw = body.get("end_time")
    room_raw = body.get("room", "")

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cleaned, verr = validate_and_check_timetable_conflicts(
            cursor, int(teaching_id_raw), semester, day_of_week, start_time_raw, end_time_raw, room_raw
        )
        if verr:
            return json_error(verr[0], verr[1])

        cursor.execute(
            """
            INSERT INTO Timetable (TeachingID, Semester, DayOfWeek, StartTime, EndTime, Room)
            VALUES (%s, %s, %s, %s, %s, %s)
            """,
            (
                cleaned["teaching_id"],
                cleaned["semester"],
                cleaned["day_of_week"],
                cleaned["start_time"],
                cleaned["end_time"],
                cleaned["room"],
            ),
        )
        new_id = cursor.lastrowid
        conn.commit()
        return json_ok(data={"timetable_id": new_id}, message="Timetable slot added.")
    except mysql.connector.Error as exc:
        conn.rollback()
        return json_error("Database error: " + str(exc), 400)
    finally:
        cursor.close()
        conn.close()


@app.route("/api/timetable/<int:timetable_id>", methods=["PUT"])
def api_update_timetable_slot(timetable_id):
    """Update a weekly timetable slot with conflict checks."""
    err = require_role(["Admin"])
    if err:
        return err

    body = request.get_json(silent=True) or {}
    teaching_id_raw = body.get("teaching_id")
    if not teaching_id_raw:
        return json_error("Teaching assignment is required.", 400)

    semester = str(body.get("semester", "S1")).strip().upper()
    day_of_week = str(body.get("day_of_week", "")).strip()
    start_time_raw = body.get("start_time")
    end_time_raw = body.get("end_time")
    room_raw = body.get("room", "")

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute("SELECT TimetableID FROM Timetable WHERE TimetableID = %s", (timetable_id,))
        if not cursor.fetchone():
            return json_error("Timetable slot not found.", 404)

        cleaned, verr = validate_and_check_timetable_conflicts(
            cursor,
            int(teaching_id_raw),
            semester,
            day_of_week,
            start_time_raw,
            end_time_raw,
            room_raw,
            exclude_timetable_id=timetable_id,
        )
        if verr:
            return json_error(verr[0], verr[1])

        cursor.execute(
            """
            UPDATE Timetable
            SET TeachingID = %s, Semester = %s, DayOfWeek = %s, StartTime = %s, EndTime = %s, Room = %s
            WHERE TimetableID = %s
            """,
            (
                cleaned["teaching_id"],
                cleaned["semester"],
                cleaned["day_of_week"],
                cleaned["start_time"],
                cleaned["end_time"],
                cleaned["room"],
                timetable_id,
            ),
        )
        conn.commit()
        return json_ok(message="Timetable slot #" + str(timetable_id) + " updated.")
    except mysql.connector.Error as exc:
        conn.rollback()
        return json_error("Database error: " + str(exc), 400)
    finally:
        cursor.close()
        conn.close()


@app.route("/api/timetable/<int:timetable_id>", methods=["DELETE"])
def api_delete_timetable_slot(timetable_id):
    """Delete a weekly timetable slot."""
    err = require_role(["Admin"])
    if err:
        return err

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute("SELECT TimetableID FROM Timetable WHERE TimetableID = %s", (timetable_id,))
        if not cursor.fetchone():
            return json_error("Timetable slot not found.", 404)
        cursor.execute("DELETE FROM Timetable WHERE TimetableID = %s", (timetable_id,))
        conn.commit()
        return json_ok(message="Removed timetable slot #" + str(timetable_id) + ".")
    finally:
        cursor.close()
        conn.close()


@app.route("/api/timetable/copy", methods=["POST"])
def api_copy_timetable():
    """Copy non-conflicting weekly timetable slots from one semester to another."""
    err = require_role(["Admin"])
    if err:
        return err

    body = request.get_json(silent=True) or {}
    source_semester = str(body.get("source_semester", "S1")).strip().upper()
    target_semester = str(body.get("target_semester", "S2")).strip().upper()
    class_id_raw = body.get("class_id")
    active_only = bool(body.get("active_only", True))

    if source_semester not in VALID_SEMESTERS or target_semester not in VALID_SEMESTERS:
        return json_error("Source and target semesters must be S1 or S2.", 400)
    if source_semester == target_semester:
        return json_error("Source and target semesters must be different.", 400)

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        query = """
            SELECT tt.TeachingID, tt.DayOfWeek, tt.StartTime, tt.EndTime, tt.Room
            FROM Timetable tt
            INNER JOIN Teaching tg ON tg.TeachingID = tt.TeachingID
            INNER JOIN Class c ON c.ClassID = tg.ClassID
            INNER JOIN AcademicYear ay ON ay.AcademicYearID = c.AcademicYearID
            WHERE tt.Semester = %s
        """
        params = [source_semester]
        if class_id_raw:
            query += " AND c.ClassID = %s"
            params.append(int(class_id_raw))
        elif active_only:
            query += " AND ay.IsActive = TRUE"

        cursor.execute(query, tuple(params))
        source_slots = to_json_safe(cursor.fetchall())

        copied = 0
        skipped = 0
        for s in source_slots:
            cleaned, verr = validate_and_check_timetable_conflicts(
                cursor,
                s["TeachingID"],
                target_semester,
                s["DayOfWeek"],
                s["StartTime"],
                s["EndTime"],
                s["Room"],
            )
            if verr:
                skipped += 1
                continue
            cursor.execute(
                """
                INSERT INTO Timetable (TeachingID, Semester, DayOfWeek, StartTime, EndTime, Room)
                VALUES (%s, %s, %s, %s, %s, %s)
                """,
                (
                    cleaned["teaching_id"],
                    cleaned["semester"],
                    cleaned["day_of_week"],
                    cleaned["start_time"],
                    cleaned["end_time"],
                    cleaned["room"],
                ),
            )
            copied += 1

        conn.commit()
        return json_ok(
            data={"copied": copied, "skipped": skipped},
            message=(
                "Copied " + str(copied) + " slot(s) from " + source_semester + " to " + target_semester
                + (" (" + str(skipped) + " skipped due to existing slot/conflict)." if skipped else ".")
            ),
        )
    except mysql.connector.Error as exc:
        conn.rollback()
        return json_error("Database error: " + str(exc), 400)
    finally:
        cursor.close()
        conn.close()


@app.route("/api/student-subjects", methods=["GET"])
def api_get_student_subjects():
    """List StudentSubject enrollments sorted alphabetically by student."""
    err = require_role(["Admin"])
    if err:
        return err

    class_id = request.args.get("class_id", "").strip()
    active_only = request.args.get("active_only", "").strip() == "1"
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        query = """
            SELECT
                ss.StudentSubjectID,
                ss.ClassPlacementID,
                cp.StudentID,
                CONCAT(su.FirstName, ' ', su.LastName) AS StudentName,
                c.ClassID,
                c.ClassName,
                ss.TeachingID,
                sub.SubjectID,
                sub.SubjectName,
                sub.IsCore,
                CONCAT(tu.FirstName, ' ', tu.LastName) AS TeacherName
            FROM StudentSubject ss
            INNER JOIN ClassPlacement cp ON cp.ClassPlacementID = ss.ClassPlacementID
            INNER JOIN Student s ON s.StudentNumber = cp.StudentID
            INNER JOIN User su ON su.UserID = s.UserID
            INNER JOIN Class c ON c.ClassID = cp.ClassID
            INNER JOIN AcademicYear ay ON ay.AcademicYearID = c.AcademicYearID
            INNER JOIN Teaching tg ON tg.TeachingID = ss.TeachingID
            INNER JOIN Subject sub ON sub.SubjectID = tg.SubjectID
            INNER JOIN Teacher t ON t.TeacherNumber = tg.TeacherID
            INNER JOIN User tu ON tu.UserID = t.UserID
            WHERE cp.Status = 'Active'
        """
        params = []
        if class_id:
            query = query + " AND c.ClassID = %s"
            params.append(int(class_id))
        if active_only:
            query = query + " AND ay.IsActive = TRUE"

        query = query + " ORDER BY c.ClassName ASC, su.FirstName ASC, su.LastName ASC, sub.IsCore DESC, sub.SubjectName ASC"
        cursor.execute(query, tuple(params))
        rows = to_json_safe(cursor.fetchall())
        return json_ok(data=rows)
    except mysql.connector.Error as exc:
        return json_error("Database error: " + str(exc), 500)
    finally:
        cursor.close()
        conn.close()


@app.route("/api/student-subjects/bulk-core", methods=["POST"])
def api_bulk_enroll_core():
    """Bulk-enroll all Active students in a class into all core Teaching rows for that class."""
    err = require_role(["Admin"])
    if err:
        return err

    body = request.get_json(silent=True) or {}
    class_id_raw = body.get("class_id")
    if not class_id_raw:
        return json_error("Class is required.", 400)
    class_id = int(class_id_raw)

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute(
            "SELECT ClassPlacementID FROM ClassPlacement WHERE ClassID = %s AND Status = 'Active'",
            (class_id,),
        )
        placements = cursor.fetchall()

        cursor.execute(
            """
            SELECT tg.TeachingID
            FROM Teaching tg
            INNER JOIN Subject sub ON sub.SubjectID = tg.SubjectID
            WHERE tg.ClassID = %s AND sub.IsCore = TRUE
            """,
            (class_id,),
        )
        core_teachings = cursor.fetchall()

        if not placements:
            return json_error("No Active students are placed in this class yet.", 400)
        if not core_teachings:
            return json_error("No core subjects are assigned to this class in Teaching yet.", 400)

        inserted_count = 0
        for cp in placements:
            for tg in core_teachings:
                cursor.execute(
                    """
                    SELECT StudentSubjectID
                    FROM StudentSubject
                    WHERE ClassPlacementID = %s AND TeachingID = %s
                    """,
                    (cp["ClassPlacementID"], tg["TeachingID"]),
                )
                if not cursor.fetchone():
                    cursor.execute(
                        "INSERT INTO StudentSubject (ClassPlacementID, TeachingID) VALUES (%s, %s)",
                        (cp["ClassPlacementID"], tg["TeachingID"]),
                    )
                    inserted_count = inserted_count + 1

        conn.commit()
        return json_ok(
            data={"inserted": inserted_count},
            message="Bulk-enrolled core subjects (" + str(inserted_count) + " new enrollment(s) added).",
        )
    except mysql.connector.Error as exc:
        conn.rollback()
        return json_error("Database error: " + str(exc), 400)
    finally:
        cursor.close()
        conn.close()


@app.route("/api/student-subjects", methods=["POST"])
def api_add_student_subject():
    """Individually enroll a student placement into a subject Teaching row."""
    err = require_role(["Admin"])
    if err:
        return err

    body = request.get_json(silent=True) or {}
    placement_id_raw = body.get("class_placement_id")
    teaching_id_raw = body.get("teaching_id")
    if not placement_id_raw or not teaching_id_raw:
        return json_error("Student placement and Subject teaching are required.", 400)

    placement_id = int(placement_id_raw)
    teaching_id = int(teaching_id_raw)

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute("SELECT ClassID FROM ClassPlacement WHERE ClassPlacementID = %s", (placement_id,))
        cp_row = cursor.fetchone()
        cursor.execute("SELECT ClassID FROM Teaching WHERE TeachingID = %s", (teaching_id,))
        tg_row = cursor.fetchone()
        if not cp_row or not tg_row:
            return json_error("Placement or Teaching record not found.", 404)
        if cp_row["ClassID"] != tg_row["ClassID"]:
            return json_error("Selected subject belongs to a different class than the student placement.", 400)

        cursor.execute(
            "SELECT StudentSubjectID FROM StudentSubject WHERE ClassPlacementID = %s AND TeachingID = %s",
            (placement_id, teaching_id),
        )
        if cursor.fetchone():
            return json_error("Student is already enrolled in this subject.", 409)

        cursor.execute(
            "INSERT INTO StudentSubject (ClassPlacementID, TeachingID) VALUES (%s, %s)",
            (placement_id, teaching_id),
        )
        conn.commit()
        return json_ok(message="Student subject enrollment added.")
    except mysql.connector.Error as exc:
        conn.rollback()
        return json_error("Database error: " + str(exc), 400)
    finally:
        cursor.close()
        conn.close()


@app.route("/api/student-subjects/<int:student_subject_id>", methods=["DELETE"])
def api_delete_student_subject(student_subject_id):
    """Remove an individual StudentSubject enrollment."""
    err = require_role(["Admin"])
    if err:
        return err

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute("DELETE FROM StudentSubject WHERE StudentSubjectID = %s", (student_subject_id,))
        conn.commit()
        return json_ok(message="Subject enrollment removed.")
    finally:
        cursor.close()
        conn.close()


# ============================================================================
# ADMIN: YEAR-END PROMOTION, TUITION, ATTENDANCE & TERM GRADE OVERRIDE
# ============================================================================

@app.route("/api/promotions", methods=["POST"])
def api_promote_students():
    """Promote active students from a source class to a higher-grade class in the next academic year."""
    err = require_role(["Admin"])
    if err:
        return err

    body = request.get_json(silent=True) or {}
    source_class_id_raw = body.get("source_class_id")
    target_class_id_raw = body.get("target_class_id")
    student_ids = body.get("student_ids", [])

    if not source_class_id_raw or not target_class_id_raw:
        return json_error("Source class and target class are required.", 400)

    source_class_id = int(source_class_id_raw)
    target_class_id = int(target_class_id_raw)

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute(
            """
            SELECT c.ClassID, c.ClassName, c.GradeLevel, c.AcademicYearID, ay.YearName, ay.DateStart
            FROM Class c
            INNER JOIN AcademicYear ay ON ay.AcademicYearID = c.AcademicYearID
            WHERE c.ClassID = %s
            """,
            (source_class_id,),
        )
        source_class = cursor.fetchone()

        cursor.execute(
            """
            SELECT c.ClassID, c.ClassName, c.GradeLevel, c.AcademicYearID, ay.YearName, ay.DateStart
            FROM Class c
            INNER JOIN AcademicYear ay ON ay.AcademicYearID = c.AcademicYearID
            WHERE c.ClassID = %s
            """,
            (target_class_id,),
        )
        target_class = cursor.fetchone()

        if not source_class or not target_class:
            return json_error("Source or target class not found.", 404)

        if source_class["AcademicYearID"] == target_class["AcademicYearID"]:
            return json_error("Target class must be in a different (next) academic year.", 400)

        if target_class["DateStart"] <= source_class["DateStart"]:
            return json_error("Target academic year must start after the source academic year.", 400)

        source_rank = grade_level_rank(source_class["GradeLevel"])
        target_rank = grade_level_rank(target_class["GradeLevel"])
        if source_rank < 0 or target_rank < 0 or target_rank <= source_rank:
            return json_error(
                "Promotion blocked: target GradeLevel ("
                + target_class["GradeLevel"]
                + ") must be strictly higher than source GradeLevel ("
                + source_class["GradeLevel"]
                + ").",
                400,
            )

        if not student_ids:
            cursor.execute(
                """
                SELECT StudentID
                FROM ClassPlacement
                WHERE ClassID = %s AND Status = 'Active'
                """,
                (source_class_id,),
            )
            rows = cursor.fetchall()
            student_ids = []
            for row in rows:
                student_ids.append(row["StudentID"])

        if not student_ids:
            return json_error("No active students selected for promotion.", 400)

        promoted_count = 0
        today_str = str(datetime.date.today())

        for stu_id in student_ids:
            cursor.execute(
                """
                SELECT ClassPlacementID
                FROM ClassPlacement
                WHERE ClassID = %s AND StudentID = %s AND Status = 'Active'
                """,
                (source_class_id, stu_id),
            )
            src_cp = cursor.fetchone()
            if not src_cp:
                conn.rollback()
                return json_error("Student " + stu_id + " is not Active in the source class.", 400)

            cursor.execute(
                """
                SELECT ClassPlacementID
                FROM ClassPlacement
                WHERE ClassID = %s AND StudentID = %s
                """,
                (target_class_id, stu_id),
            )
            if cursor.fetchone():
                conn.rollback()
                return json_error("Student " + stu_id + " already has a placement in the target class.", 409)

            cursor.execute(
                """
                SELECT cp.ClassPlacementID
                FROM ClassPlacement cp
                INNER JOIN Class c ON c.ClassID = cp.ClassID
                WHERE cp.StudentID = %s AND c.AcademicYearID = %s AND cp.Status = 'Active'
                """,
                (stu_id, target_class["AcademicYearID"]),
            )
            if cursor.fetchone():
                conn.rollback()
                return json_error(
                    "Student " + stu_id + " already has an Active placement in " + target_class["AcademicYearID"] + ".",
                    409,
                )

            cursor.execute(
                "UPDATE ClassPlacement SET Status = 'Completed' WHERE ClassPlacementID = %s",
                (src_cp["ClassPlacementID"],),
            )
            cursor.execute(
                """
                INSERT INTO ClassPlacement (StudentID, ClassID, Status, DateAssigned)
                VALUES (%s, %s, 'Active', %s)
                """,
                (stu_id, target_class_id, today_str),
            )
            promoted_count = promoted_count + 1

        conn.commit()
        return json_ok(
            data={"promoted_count": promoted_count},
            message="Promoted " + str(promoted_count) + " student(s) to " + target_class["ClassName"] + " (" + target_class["YearName"] + ").",
        )
    except mysql.connector.Error as exc:
        conn.rollback()
        return json_error("Database error: " + str(exc), 400)
    finally:
        cursor.close()
        conn.close()


@app.route("/api/tuition", methods=["GET"])
def api_get_tuition():
    """List all tuition invoices and payment histories for Admin."""
    err = require_role(["Admin"])
    if err:
        return err

    active_only = request.args.get("active_only", "").strip() == "1"
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        inv_query = """
            SELECT
                tu.TuitionID,
                tu.ClassPlacementID,
                cp.StudentID,
                CONCAT(su.FirstName, ' ', su.LastName) AS StudentName,
                c.ClassName,
                c.GradeLevel,
                ay.YearName,
                tu.BillingPeriod,
                tu.AmountDue,
                tu.Status,
                tu.DateDue,
                COALESCE(SUM(p.AmountPaid), 0) AS TotalPaid
            FROM Tuition tu
            INNER JOIN ClassPlacement cp ON cp.ClassPlacementID = tu.ClassPlacementID
            INNER JOIN Student s ON s.StudentNumber = cp.StudentID
            INNER JOIN User su ON su.UserID = s.UserID
            INNER JOIN Class c ON c.ClassID = cp.ClassID
            INNER JOIN AcademicYear ay ON ay.AcademicYearID = c.AcademicYearID
            LEFT JOIN Payment p ON p.TuitionID = tu.TuitionID
        """
        if active_only:
            inv_query = inv_query + " WHERE ay.IsActive = TRUE"
        inv_query = inv_query + """
            GROUP BY tu.TuitionID, tu.ClassPlacementID, cp.StudentID, su.FirstName, su.LastName,
                     c.ClassName, c.GradeLevel, ay.YearName, tu.BillingPeriod, tu.AmountDue, tu.Status, tu.DateDue
            ORDER BY tu.DateDue DESC, su.FirstName ASC, su.LastName ASC
        """
        cursor.execute(inv_query)
        invoices = to_json_safe(cursor.fetchall())
        for inv in invoices:
            balance = float(inv["AmountDue"]) - float(inv["TotalPaid"])
            if balance < 0:
                balance = 0.0
            inv["RemainingBalance"] = round(balance, 2)

        pay_query = """
            SELECT
                p.PaymentID,
                p.TuitionID,
                tu.BillingPeriod,
                cp.StudentID,
                CONCAT(su.FirstName, ' ', su.LastName) AS StudentName,
                p.GuardianID,
                CONCAT(gu.FirstName, ' ', gu.LastName) AS GuardianName,
                p.AmountPaid,
                p.Method,
                p.DatePaid
            FROM Payment p
            INNER JOIN Tuition tu ON tu.TuitionID = p.TuitionID
            INNER JOIN ClassPlacement cp ON cp.ClassPlacementID = tu.ClassPlacementID
            INNER JOIN Student s ON s.StudentNumber = cp.StudentID
            INNER JOIN User su ON su.UserID = s.UserID
            INNER JOIN Class c ON c.ClassID = cp.ClassID
            INNER JOIN AcademicYear ay ON ay.AcademicYearID = c.AcademicYearID
            INNER JOIN Guardian g ON g.GuardianNumber = p.GuardianID
            INNER JOIN User gu ON gu.UserID = g.UserID
        """
        if active_only:
            pay_query = pay_query + " WHERE ay.IsActive = TRUE"
        pay_query = pay_query + " ORDER BY p.DatePaid DESC, p.PaymentID DESC"
        cursor.execute(pay_query)
        payments = to_json_safe(cursor.fetchall())

        return json_ok(data={"invoices": invoices, "payments": payments})
    finally:
        cursor.close()
        conn.close()


@app.route("/api/tuition/issue", methods=["POST"])
def api_issue_tuition():
    """Issue tuition invoices to an entire GradeLevel or a single ClassPlacementID."""
    err = require_role(["Admin"])
    if err:
        return err

    body = request.get_json(silent=True) or {}
    scope = body.get("scope", "student").strip()
    billing_period = body.get("billing_period", "").strip()
    amount_due_raw = body.get("amount_due")
    date_due = body.get("date_due", "").strip()

    if not billing_period or not amount_due_raw or not date_due:
        return json_error("Billing period, amount due, and due date are required.", 400)

    amount_due = float(amount_due_raw)
    if amount_due <= 0:
        return json_error("Amount due must be greater than zero.", 400)

    due_dt = datetime.date.fromisoformat(date_due)
    initial_status = "Overdue" if due_dt < datetime.date.today() else "Unpaid"

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        placement_ids = []
        if scope == "grade":
            grade_level = body.get("grade_level", "").strip().upper()
            if grade_level_rank(grade_level) < 0:
                return json_error("GradeLevel must be between 1 and 12.", 400)
            cursor.execute(
                """
                SELECT cp.ClassPlacementID
                FROM ClassPlacement cp
                INNER JOIN Class c ON c.ClassID = cp.ClassID
                INNER JOIN AcademicYear ay ON ay.AcademicYearID = c.AcademicYearID
                WHERE c.GradeLevel = %s AND cp.Status = 'Active' AND ay.IsActive = TRUE
                """,
                (grade_level,),
            )
            rows = cursor.fetchall()
            for r in rows:
                placement_ids.append(r["ClassPlacementID"])
            if not placement_ids:
                return json_error("No active students found in Grade " + grade_level + " for the active year.", 404)
        else:
            cp_raw = body.get("class_placement_id")
            if not cp_raw:
                return json_error("Student placement is required for individual billing.", 400)
            placement_ids.append(int(cp_raw))

        created_count = 0
        skipped_count = 0
        for cp_id in placement_ids:
            cursor.execute(
                "SELECT TuitionID FROM Tuition WHERE ClassPlacementID = %s AND BillingPeriod = %s",
                (cp_id, billing_period),
            )
            if cursor.fetchone():
                skipped_count = skipped_count + 1
                continue

            cursor.execute(
                """
                INSERT INTO Tuition (ClassPlacementID, BillingPeriod, AmountDue, Status, DateDue)
                VALUES (%s, %s, %s, %s, %s)
                """,
                (cp_id, billing_period, amount_due, initial_status, date_due),
            )
            created_count = created_count + 1

        conn.commit()
        if created_count == 0:
            return json_error("Invoices already exist for that billing period.", 409)

        msg = "Issued " + str(created_count) + " tuition invoice(s)."
        if skipped_count > 0:
            msg = msg + " (" + str(skipped_count) + " already existed.)"
        return json_ok(data={"created": created_count}, message=msg)
    except mysql.connector.Error as exc:
        conn.rollback()
        return json_error("Database error: " + str(exc), 400)
    finally:
        cursor.close()
        conn.close()


@app.route("/api/tuition/<int:tuition_id>", methods=["PUT"])
def api_update_tuition(tuition_id):
    """Edit a tuition invoice's billing period, amount due, and due date, recalculating status."""
    err = require_role(["Admin"])
    if err:
        return err

    body = request.get_json(silent=True) or {}
    billing_period = body.get("billing_period", "").strip()
    amount_due_raw = body.get("amount_due")
    date_due = body.get("date_due", "").strip()

    if not billing_period or amount_due_raw is None or str(amount_due_raw).strip() == "" or not date_due:
        return json_error("Billing period, amount due, and due date are required.", 400)
    if len(billing_period) > 30:
        return json_error("Billing period must be 30 characters or fewer.", 400)

    amount_due = float(amount_due_raw)
    if amount_due <= 0:
        return json_error("Amount due must be greater than zero.", 400)

    try:
        datetime.date.fromisoformat(date_due)
    except ValueError:
        return json_error("Due date must be a valid YYYY-MM-DD date.", 400)

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute(
            "SELECT TuitionID, ClassPlacementID FROM Tuition WHERE TuitionID = %s",
            (tuition_id,),
        )
        t_row = cursor.fetchone()
        if not t_row:
            return json_error("Tuition invoice not found.", 404)

        cursor.execute(
            """
            SELECT TuitionID
            FROM Tuition
            WHERE ClassPlacementID = %s AND BillingPeriod = %s AND TuitionID <> %s
            """,
            (t_row["ClassPlacementID"], billing_period, tuition_id),
        )
        if cursor.fetchone():
            return json_error("Another invoice for this student placement already uses that billing period.", 409)

        cursor.execute(
            """
            UPDATE Tuition
            SET BillingPeriod = %s, AmountDue = %s, DateDue = %s
            WHERE TuitionID = %s
            """,
            (billing_period, amount_due, date_due, tuition_id),
        )
        new_status = recalculate_tuition_status(cursor, tuition_id)
        conn.commit()
        return json_ok(
            data={"tuition_id": tuition_id, "new_status": new_status},
            message="Updated invoice #" + str(tuition_id) + " (status: " + str(new_status) + ").",
        )
    except mysql.connector.Error as exc:
        conn.rollback()
        return json_error("Database error: " + str(exc), 400)
    finally:
        cursor.close()
        conn.close()


@app.route("/api/tuition/<int:tuition_id>", methods=["DELETE"])
def api_delete_tuition(tuition_id):
    """Remove a tuition invoice if no payments reference it."""
    err = require_role(["Admin"])
    if err:
        return err

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute("SELECT TuitionID FROM Tuition WHERE TuitionID = %s", (tuition_id,))
        if not cursor.fetchone():
            return json_error("Tuition invoice not found.", 404)

        cursor.execute("SELECT COUNT(*) AS cnt FROM Payment WHERE TuitionID = %s", (tuition_id,))
        if int(cursor.fetchone()["cnt"]) > 0:
            return json_error(
                "Cannot delete invoice #" + str(tuition_id) + " because payment history is already recorded against it.",
                409,
            )

        cursor.execute("DELETE FROM Tuition WHERE TuitionID = %s", (tuition_id,))
        conn.commit()
        return json_ok(message="Removed invoice #" + str(tuition_id) + ".")
    except mysql.connector.Error as exc:
        conn.rollback()
        return json_error("Database error: " + str(exc), 400)
    finally:
        cursor.close()
        conn.close()


@app.route("/api/payments", methods=["POST"])
def api_record_payment():
    """Record a guardian payment and update Tuition.Status automatically."""
    err = require_role(["Admin"])
    if err:
        return err

    body = request.get_json(silent=True) or {}
    tuition_id_raw = body.get("tuition_id")
    guardian_id = body.get("guardian_id", "").strip()
    amount_paid_raw = body.get("amount_paid")
    method = body.get("method", "Bank Transfer").strip()
    date_paid = body.get("date_paid", "").strip() or str(datetime.date.today())

    if not tuition_id_raw or not guardian_id or not amount_paid_raw:
        return json_error("Invoice, Guardian, and Amount Paid are required.", 400)

    tuition_id = int(tuition_id_raw)
    amount_paid = float(amount_paid_raw)
    if amount_paid <= 0:
        return json_error("Payment amount must be greater than zero.", 400)

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute("SELECT TuitionID FROM Tuition WHERE TuitionID = %s", (tuition_id,))
        if not cursor.fetchone():
            return json_error("Tuition invoice not found.", 404)

        cursor.execute("SELECT GuardianNumber FROM Guardian WHERE GuardianNumber = %s", (guardian_id,))
        if not cursor.fetchone():
            return json_error("Guardian not found.", 404)

        cursor.execute(
            """
            INSERT INTO Payment (TuitionID, GuardianID, AmountPaid, Method, DatePaid)
            VALUES (%s, %s, %s, %s, %s)
            """,
            (tuition_id, guardian_id, amount_paid, method, date_paid),
        )
        new_status = recalculate_tuition_status(cursor, tuition_id)
        conn.commit()
        return json_ok(
            data={"tuition_id": tuition_id, "new_status": new_status},
            message="Payment recorded. Invoice status is now '" + str(new_status) + "'.",
        )
    except mysql.connector.Error as exc:
        conn.rollback()
        return json_error("Database error: " + str(exc), 400)
    finally:
        cursor.close()
        conn.close()


@app.route("/api/admin/attendance-summary", methods=["GET"])
def api_admin_attendance_summary():
    """Return class-level ClassPlacement and attendance summary for Admin oversight."""
    err = require_role(["Admin"])
    if err:
        return err

    active_only = request.args.get("active_only", "").strip() == "1"
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        query = """
            SELECT
                c.ClassID,
                c.ClassName,
                c.GradeLevel,
                ay.YearName,
                CONCAT(u.FirstName, ' ', u.LastName) AS HomeroomTeacherName,
                COUNT(DISTINCT CASE WHEN cp.Status = 'Active' THEN cp.ClassPlacementID END) AS ActivePlacedCount,
                COUNT(DISTINCT CASE WHEN cp.Status = 'Transferred' THEN cp.ClassPlacementID END) AS TransferredCount,
                COUNT(DISTINCT CASE WHEN cp.Status = 'Completed' THEN cp.ClassPlacementID END) AS CompletedCount,
                COUNT(DISTINCT CASE WHEN cp.Status = 'Withdrawn' THEN cp.ClassPlacementID END) AS WithdrawnCount,
                COUNT(att.AttendanceID) AS TotalRecords,
                SUM(CASE WHEN att.Status = 'Present' THEN 1 ELSE 0 END) AS PresentCount,
                SUM(CASE WHEN att.Status = 'Late' THEN 1 ELSE 0 END) AS LateCount,
                SUM(CASE WHEN att.Status = 'Excused' THEN 1 ELSE 0 END) AS ExcusedCount,
                SUM(CASE WHEN att.Status = 'Absent' THEN 1 ELSE 0 END) AS AbsentCount
            FROM Class c
            INNER JOIN AcademicYear ay ON ay.AcademicYearID = c.AcademicYearID
            INNER JOIN Teacher t ON t.TeacherNumber = c.HomeroomTeacher
            INNER JOIN User u ON u.UserID = t.UserID
            LEFT JOIN ClassPlacement cp ON cp.ClassID = c.ClassID
            LEFT JOIN Attendance att ON att.ClassPlacementID = cp.ClassPlacementID
        """
        if active_only:
            query = query + " WHERE ay.IsActive = TRUE"
        query = query + """
            GROUP BY c.ClassID, c.ClassName, c.GradeLevel, ay.YearName, ay.DateStart, u.FirstName, u.LastName
            ORDER BY ay.DateStart DESC, CAST(c.GradeLevel AS UNSIGNED) ASC, c.ClassName ASC
        """
        cursor.execute(query)
        rows = to_json_safe(cursor.fetchall())
        for r in rows:
            total = int(r["TotalRecords"] or 0)
            attended = int(r["PresentCount"] or 0) + int(r["LateCount"] or 0) + int(r["ExcusedCount"] or 0)
            r["AttendancePct"] = round((attended / total) * 100.0, 1) if total > 0 else 100.0
        return json_ok(data=rows)
    except mysql.connector.Error as exc:
        return json_error("Database error: " + str(exc), 500)
    finally:
        cursor.close()
        conn.close()


@app.route("/api/admin/semester-grades", methods=["GET"])
def api_admin_semester_grades():
    """List SemesterGrade records for Admin oversight and unlock/override."""
    err = require_role(["Admin"])
    if err:
        return err

    active_only = request.args.get("active_only", "").strip() == "1"
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        query = """
            SELECT
                sg_row.SemesterGradeID,
                sg_row.ClassPlacementID,
                cp.StudentID,
                CONCAT(su.FirstName, ' ', su.LastName) AS StudentName,
                c.ClassName,
                sub.SubjectName,
                sg_row.Semester,
                sg_row.FinalScore,
                sg_row.IsFinalized,
                sg_row.OverriddenByAdmin,
                sg_row.UpdatedAt
            FROM SemesterGrade sg_row
            INNER JOIN ClassPlacement cp ON cp.ClassPlacementID = sg_row.ClassPlacementID
            INNER JOIN Student s ON s.StudentNumber = cp.StudentID
            INNER JOIN User su ON su.UserID = s.UserID
            INNER JOIN Class c ON c.ClassID = cp.ClassID
            INNER JOIN AcademicYear ay ON ay.AcademicYearID = c.AcademicYearID
            INNER JOIN Teaching tg ON tg.TeachingID = sg_row.TeachingID
            INNER JOIN Subject sub ON sub.SubjectID = tg.SubjectID
        """
        if active_only:
            query = query + " WHERE ay.IsActive = TRUE"
        query = query + " ORDER BY sg_row.Semester ASC, c.ClassName ASC, su.FirstName ASC, su.LastName ASC, sub.SubjectName ASC"
        cursor.execute(query)
        rows = to_json_safe(cursor.fetchall())
        return json_ok(data=rows)
    except mysql.connector.Error as exc:
        return json_error("Database error: " + str(exc), 500)
    finally:
        cursor.close()
        conn.close()


@app.route("/api/admin/semester-grades/<int:semester_grade_id>/unlock", methods=["PUT"])
def api_unlock_semester_grade(semester_grade_id):
    """Unlock a finalized SemesterGrade (and optionally override its FinalScore)."""
    err = require_role(["Admin"])
    if err:
        return err

    body = request.get_json(silent=True) or {}
    override_score_raw = body.get("final_score")

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute(
            "SELECT SemesterGradeID, FinalScore FROM SemesterGrade WHERE SemesterGradeID = %s",
            (semester_grade_id,),
        )
        sg_row = cursor.fetchone()
        if not sg_row:
            return json_error("SemesterGrade record not found.", 404)

        if override_score_raw is not None and str(override_score_raw).strip() != "":
            override_score = float(override_score_raw)
            if override_score < 0 or override_score > 100:
                return json_error("Override FinalScore must be between 0 and 100.", 400)
            cursor.execute(
                """
                UPDATE SemesterGrade
                SET IsFinalized = FALSE, OverriddenByAdmin = TRUE, FinalScore = %s
                WHERE SemesterGradeID = %s
                """,
                (override_score, semester_grade_id),
            )
            msg = "Semester grade unlocked and score overridden to " + str(override_score) + "%."
        else:
            cursor.execute(
                """
                UPDATE SemesterGrade
                SET IsFinalized = FALSE, OverriddenByAdmin = TRUE
                WHERE SemesterGradeID = %s
                """,
                (semester_grade_id,),
            )
            msg = "Semester grade unlocked for teacher editing."

        conn.commit()
        return json_ok(message=msg)
    finally:
        cursor.close()
        conn.close()


@app.route("/api/admin/semester-grades/<int:semester_grade_id>", methods=["PUT"])
def api_admin_update_semester_grade(semester_grade_id):
    """Edit a SemesterGrade row's FinalScore, IsFinalized, and OverriddenByAdmin flags."""
    err = require_role(["Admin"])
    if err:
        return err

    body = request.get_json(silent=True) or {}
    final_score_raw = body.get("final_score")
    if final_score_raw is None or str(final_score_raw).strip() == "":
        return json_error("Final score is required.", 400)

    final_score = float(final_score_raw)
    if final_score < 0 or final_score > 100:
        return json_error("Final score must be between 0 and 100.", 400)

    is_finalized = bool(body.get("is_finalized", False))
    overridden = bool(body.get("overridden_by_admin", True))

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute(
            "SELECT SemesterGradeID FROM SemesterGrade WHERE SemesterGradeID = %s",
            (semester_grade_id,),
        )
        if not cursor.fetchone():
            return json_error("SemesterGrade record not found.", 404)

        cursor.execute(
            """
            UPDATE SemesterGrade
            SET FinalScore = %s, IsFinalized = %s, OverriddenByAdmin = %s
            WHERE SemesterGradeID = %s
            """,
            (final_score, is_finalized, overridden, semester_grade_id),
        )
        conn.commit()
        return json_ok(message="Updated semester grade #" + str(semester_grade_id) + ".")
    except mysql.connector.Error as exc:
        conn.rollback()
        return json_error("Database error: " + str(exc), 400)
    finally:
        cursor.close()
        conn.close()


@app.route("/api/admin/semester-grades/<int:semester_grade_id>", methods=["DELETE"])
def api_admin_delete_semester_grade(semester_grade_id):
    """Delete a SemesterGrade record."""
    err = require_role(["Admin"])
    if err:
        return err

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute(
            "SELECT SemesterGradeID FROM SemesterGrade WHERE SemesterGradeID = %s",
            (semester_grade_id,),
        )
        if not cursor.fetchone():
            return json_error("SemesterGrade record not found.", 404)

        cursor.execute("DELETE FROM SemesterGrade WHERE SemesterGradeID = %s", (semester_grade_id,))
        conn.commit()
        return json_ok(message="Removed semester grade #" + str(semester_grade_id) + ".")
    except mysql.connector.Error as exc:
        conn.rollback()
        return json_error("Database error: " + str(exc), 400)
    finally:
        cursor.close()
        conn.close()


# ============================================================================
# TEACHER ROUTES (LOAD, ATTENDANCE, ASSESSMENTS, GRADES, SEMESTER GRADES)
# ============================================================================

@app.route("/api/teacher/load", methods=["GET"])
def api_teacher_load():
    """Return the signed-in teacher's homeroom classes and assigned subject sections."""
    err = require_role(["Teacher"])
    if err:
        return err

    teacher_number = session.get("role_number")
    active_only = request.args.get("active_only", "").strip() == "1"
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        # Homeroom classes
        hr_query = """
            SELECT c.ClassID, c.ClassName, c.GradeLevel, ay.YearName, ay.IsActive
            FROM Class c
            INNER JOIN AcademicYear ay ON ay.AcademicYearID = c.AcademicYearID
            WHERE c.HomeroomTeacher = %s
        """
        if active_only:
            hr_query = hr_query + " AND ay.IsActive = TRUE"
        hr_query = hr_query + " ORDER BY ay.DateStart DESC, c.ClassName ASC"
        cursor.execute(hr_query, (teacher_number,))
        homeroom_classes = to_json_safe(cursor.fetchall())
        for hc in homeroom_classes:
            cursor.execute(
                """
                SELECT
                    cp.ClassPlacementID,
                    cp.StudentID,
                    CONCAT(u.FirstName, ' ', u.LastName) AS StudentName,
                    u.Email,
                    cp.Status
                FROM ClassPlacement cp
                INNER JOIN Student s ON s.StudentNumber = cp.StudentID
                INNER JOIN User u ON u.UserID = s.UserID
                WHERE cp.ClassID = %s AND cp.Status = 'Active'
                ORDER BY u.FirstName ASC, u.LastName ASC
                """,
                (hc["ClassID"],),
            )
            hc["roster"] = to_json_safe(cursor.fetchall())

        # Assigned Teaching rows
        tg_query = """
            SELECT
                tg.TeachingID,
                tg.ClassID,
                c.ClassName,
                c.GradeLevel,
                ay.YearName,
                tg.SubjectID,
                sub.SubjectName,
                sub.IsCore
            FROM Teaching tg
            INNER JOIN Class c ON c.ClassID = tg.ClassID
            INNER JOIN AcademicYear ay ON ay.AcademicYearID = c.AcademicYearID
            INNER JOIN Subject sub ON sub.SubjectID = tg.SubjectID
            WHERE tg.TeacherID = %s
        """
        if active_only:
            tg_query = tg_query + " AND ay.IsActive = TRUE"
        tg_query = tg_query + " ORDER BY ay.DateStart DESC, c.ClassName ASC, sub.SubjectName ASC"
        cursor.execute(tg_query, (teacher_number,))
        teachings = to_json_safe(cursor.fetchall())
        for t_row in teachings:
            cursor.execute(
                """
                SELECT
                    cp.ClassPlacementID,
                    cp.StudentID,
                    CONCAT(u.FirstName, ' ', u.LastName) AS StudentName
                FROM StudentSubject ss
                INNER JOIN ClassPlacement cp ON cp.ClassPlacementID = ss.ClassPlacementID
                INNER JOIN Student s ON s.StudentNumber = cp.StudentID
                INNER JOIN User u ON u.UserID = s.UserID
                WHERE ss.TeachingID = %s AND cp.Status = 'Active'
                ORDER BY u.FirstName ASC, u.LastName ASC
                """,
                (t_row["TeachingID"],),
            )
            t_row["roster"] = to_json_safe(cursor.fetchall())

        # Distinct accessible classes
        acc_query = """
            SELECT DISTINCT c.ClassID, c.ClassName, c.GradeLevel, ay.YearName, ay.DateStart
            FROM Class c
            INNER JOIN AcademicYear ay ON ay.AcademicYearID = c.AcademicYearID
            LEFT JOIN Teaching tg ON tg.ClassID = c.ClassID
            WHERE (c.HomeroomTeacher = %s OR tg.TeacherID = %s)
        """
        if active_only:
            acc_query = acc_query + " AND ay.IsActive = TRUE"
        acc_query = acc_query + " ORDER BY ay.DateStart DESC, c.ClassName ASC"
        cursor.execute(acc_query, (teacher_number, teacher_number))
        accessible_classes = to_json_safe(cursor.fetchall())

        return json_ok(
            data={
                "homeroom_classes": homeroom_classes,
                "teachings": teachings,
                "accessible_classes": accessible_classes,
            }
        )
    except mysql.connector.Error as exc:
        return json_error("Database error: " + str(exc), 500)
    finally:
        cursor.close()
        conn.close()


@app.route("/api/attendance", methods=["GET"])
def api_get_attendance():
    """Load attendance sheet for a class and date with live attendance percentages."""
    err = require_role(["Teacher", "Admin"])
    if err:
        return err

    class_id_raw = request.args.get("class_id", "").strip()
    date_attended = request.args.get("date", "").strip() or str(datetime.date.today())
    if not class_id_raw:
        return json_error("class_id is required.", 400)
    class_id = int(class_id_raw)

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        if session.get("role") == "Teacher":
            if not teacher_is_homeroom(cursor, session.get("role_number"), class_id):
                return json_error("Only the homeroom teacher for this class can access its attendance sheet.", 403)

        cursor.execute(
            """
            SELECT
                cp.ClassPlacementID,
                cp.StudentID,
                CONCAT(u.FirstName, ' ', u.LastName) AS StudentName,
                att.AttendanceID,
                att.Status AS DayStatus,
                (
                    SELECT COUNT(*)
                    FROM Attendance a2
                    WHERE a2.ClassPlacementID = cp.ClassPlacementID
                ) AS TotalDays,
                (
                    SELECT COUNT(*)
                    FROM Attendance a3
                    WHERE a3.ClassPlacementID = cp.ClassPlacementID
                      AND a3.Status IN ('Present', 'Late', 'Excused')
                ) AS AttendedDays
            FROM ClassPlacement cp
            INNER JOIN Student s ON s.StudentNumber = cp.StudentID
            INNER JOIN User u ON u.UserID = s.UserID
            LEFT JOIN Attendance att
                ON att.ClassPlacementID = cp.ClassPlacementID
               AND att.DateAttended = %s
            WHERE cp.ClassID = %s AND cp.Status = 'Active'
            ORDER BY u.FirstName ASC, u.LastName ASC
            """,
            (date_attended, class_id),
        )
        roster = to_json_safe(cursor.fetchall())
        for row in roster:
            total = int(row["TotalDays"] or 0)
            attended = int(row["AttendedDays"] or 0)
            row["AttendancePct"] = round((attended / total) * 100.0, 1) if total > 0 else 100.0

        cursor.execute(
            """
            SELECT
                att.DateAttended,
                COUNT(*) AS LoggedCount,
                SUM(CASE WHEN att.Status = 'Present' THEN 1 ELSE 0 END) AS PresentCount,
                SUM(CASE WHEN att.Status = 'Late' THEN 1 ELSE 0 END) AS LateCount,
                SUM(CASE WHEN att.Status = 'Excused' THEN 1 ELSE 0 END) AS ExcusedCount,
                SUM(CASE WHEN att.Status = 'Absent' THEN 1 ELSE 0 END) AS AbsentCount
            FROM Attendance att
            INNER JOIN ClassPlacement cp ON cp.ClassPlacementID = att.ClassPlacementID
            WHERE cp.ClassID = %s
            GROUP BY att.DateAttended
            ORDER BY att.DateAttended DESC
            """,
            (class_id,),
        )
        logged_dates = to_json_safe(cursor.fetchall())
        selected_date_logged_count = sum(1 for row in roster if row.get("AttendanceID"))

        return json_ok(
            data={
                "class_id": class_id,
                "date": date_attended,
                "roster": roster,
                "logged_dates": logged_dates,
                "selected_date_logged_count": selected_date_logged_count,
            }
        )
    except mysql.connector.Error as exc:
        return json_error("Database error: " + str(exc), 500)
    finally:
        cursor.close()
        conn.close()


@app.route("/api/attendance/bulk", methods=["POST"])
def api_save_attendance_bulk():
    """Save or update attendance records for a class on a specific date (homeroom teacher or admin)."""
    err = require_role(["Teacher", "Admin"])
    if err:
        return err

    body = request.get_json(silent=True) or {}
    class_id_raw = body.get("class_id")
    date_attended = body.get("date", "").strip()
    records = body.get("records", [])

    if not class_id_raw or not date_attended or not records:
        return json_error("Class, date, and attendance records are required.", 400)
    class_id = int(class_id_raw)

    valid_statuses = ["Present", "Late", "Excused", "Absent"]
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        if session.get("role") == "Teacher":
            if not teacher_is_homeroom(cursor, session.get("role_number"), class_id):
                return json_error("Only the homeroom teacher for this class can update attendance.", 403)

        for rec in records:
            cp_id = int(rec["class_placement_id"])
            status = rec["status"]
            if status not in valid_statuses:
                conn.rollback()
                return json_error("Invalid attendance status: " + str(status), 400)

            cursor.execute(
                """
                SELECT ClassPlacementID
                FROM ClassPlacement
                WHERE ClassPlacementID = %s AND ClassID = %s AND Status = 'Active'
                """,
                (cp_id, class_id),
            )
            if not cursor.fetchone():
                conn.rollback()
                return json_error(
                    "Placement " + str(cp_id) + " is not an Active student in this homeroom class.",
                    400,
                )

            cursor.execute(
                """
                SELECT AttendanceID
                FROM Attendance
                WHERE ClassPlacementID = %s AND DateAttended = %s
                """,
                (cp_id, date_attended),
            )
            existing = cursor.fetchone()
            if existing:
                cursor.execute(
                    "UPDATE Attendance SET Status = %s WHERE AttendanceID = %s",
                    (status, existing["AttendanceID"]),
                )
            else:
                cursor.execute(
                    """
                    INSERT INTO Attendance (ClassPlacementID, Status, DateAttended)
                    VALUES (%s, %s, %s)
                    """,
                    (cp_id, status, date_attended),
                )

        conn.commit()
        return json_ok(message="Saved attendance for " + date_attended + ".")
    except mysql.connector.Error as exc:
        conn.rollback()
        return json_error("Database error: " + str(exc), 400)
    finally:
        cursor.close()
        conn.close()


@app.route("/api/attendance/<int:attendance_id>", methods=["DELETE"])
def api_delete_attendance(attendance_id):
    """Remove an individual attendance record (homeroom teacher for that class or admin)."""
    err = require_role(["Teacher", "Admin"])
    if err:
        return err

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute(
            """
            SELECT att.AttendanceID, att.DateAttended, cp.ClassID
            FROM Attendance att
            INNER JOIN ClassPlacement cp ON cp.ClassPlacementID = att.ClassPlacementID
            WHERE att.AttendanceID = %s
            """,
            (attendance_id,),
        )
        att_row = cursor.fetchone()
        if not att_row:
            return json_error("Attendance record not found.", 404)

        if session.get("role") == "Teacher":
            if not teacher_is_homeroom(cursor, session.get("role_number"), att_row["ClassID"]):
                return json_error("Only the homeroom teacher for this class can remove attendance records.", 403)

        cursor.execute("DELETE FROM Attendance WHERE AttendanceID = %s", (attendance_id,))
        conn.commit()
        return json_ok(message="Cleared attendance record for " + str(att_row["DateAttended"]) + ".")
    except mysql.connector.Error as exc:
        conn.rollback()
        return json_error("Database error: " + str(exc), 400)
    finally:
        cursor.close()
        conn.close()


@app.route("/api/assessments", methods=["GET"])
def api_get_assessments():
    """Return assessments, weight totals, and student gradebook matrix for a TeachingID + Semester."""
    err = require_role(["Teacher"])
    if err:
        return err

    teaching_id_raw = request.args.get("teaching_id", "").strip()
    semester = request.args.get("semester", "S1").strip().upper()
    if not teaching_id_raw:
        return json_error("teaching_id is required.", 400)
    if semester not in ["S1", "S2"]:
        return json_error("Semester must be S1 or S2.", 400)

    teaching_id = int(teaching_id_raw)
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute(
            """
            SELECT tg.TeachingID, tg.TeacherID, tg.ClassID, c.ClassName, sub.SubjectName
            FROM Teaching tg
            INNER JOIN Class c ON c.ClassID = tg.ClassID
            INNER JOIN Subject sub ON sub.SubjectID = tg.SubjectID
            WHERE tg.TeachingID = %s
            """,
            (teaching_id,),
        )
        teaching_row = cursor.fetchone()
        if not teaching_row:
            return json_error("Teaching assignment not found.", 404)

        if session.get("role") == "Teacher" and teaching_row["TeacherID"] != session.get("role_number"):
            return json_error("You can only view gradebooks for your assigned subjects.", 403)

        cursor.execute(
            """
            SELECT AssessmentID, TeachingID, Title, Semester, Type, Weight, MaxScore, DateDue
            FROM Assessment
            WHERE TeachingID = %s AND Semester = %s
            ORDER BY DateDue ASC, AssessmentID ASC
            """,
            (teaching_id, semester),
        )
        assessments = to_json_safe(cursor.fetchall())

        total_weight = 0.0
        for a in assessments:
            total_weight = total_weight + float(a["Weight"])
        total_weight = round(total_weight, 2)
        remaining_weight = round(100.0 - total_weight, 2)

        # Enrolled students sorted alphabetically
        cursor.execute(
            """
            SELECT
                cp.ClassPlacementID,
                cp.StudentID,
                CONCAT(u.FirstName, ' ', u.LastName) AS StudentName,
                sg_row.SemesterGradeID,
                sg_row.FinalScore AS SavedFinalScore,
                COALESCE(sg_row.IsFinalized, FALSE) AS IsFinalized,
                COALESCE(sg_row.OverriddenByAdmin, FALSE) AS OverriddenByAdmin
            FROM StudentSubject ss
            INNER JOIN ClassPlacement cp ON cp.ClassPlacementID = ss.ClassPlacementID
            INNER JOIN Student s ON s.StudentNumber = cp.StudentID
            INNER JOIN User u ON u.UserID = s.UserID
            LEFT JOIN SemesterGrade sg_row
                ON sg_row.ClassPlacementID = cp.ClassPlacementID
               AND sg_row.TeachingID = ss.TeachingID
               AND sg_row.Semester = %s
            WHERE ss.TeachingID = %s AND cp.Status = 'Active'
            ORDER BY u.FirstName ASC, u.LastName ASC
            """,
            (semester, teaching_id),
        )
        students = to_json_safe(cursor.fetchall())

        any_finalized = False
        missing_grades_count = 0
        for stu in students:
            if bool(stu["IsFinalized"]):
                any_finalized = True
            cp_id = stu["ClassPlacementID"]
            stu["ComputedWeightedScore"] = compute_weighted_semester_score(cursor, cp_id, teaching_id, semester)

            # Fetch submissions and grades for each assessment
            grades_by_assessment = {}
            for a in assessments:
                cursor.execute(
                    """
                    SELECT
                        s.SubmissionID,
                        s.Status AS SubmissionStatus,
                        s.FilePath,
                        s.SubmittedAt,
                        g.GradeID,
                        g.Score,
                        g.Feedback,
                        g.DateGraded
                    FROM Submission s
                    LEFT JOIN Grade g ON g.SubmissionID = s.SubmissionID
                    WHERE s.AssessmentID = %s AND s.ClassPlacementID = %s
                    """,
                    (a["AssessmentID"], cp_id),
                )
                sub_row = cursor.fetchone()
                if not sub_row or sub_row["Score"] is None:
                    missing_grades_count = missing_grades_count + 1
                grades_by_assessment[str(a["AssessmentID"])] = to_json_safe(sub_row) if sub_row else None
            stu["grades"] = grades_by_assessment

        can_finalize = False
        finalize_block_reason = ""
        if len(assessments) == 0:
            finalize_block_reason = "Add assessments totaling 100% weight before finalizing."
        elif abs(total_weight - 100.0) >= 0.01:
            finalize_block_reason = (
                "Total assessment weight must be 100.00% before finalizing (currently "
                + f"{total_weight:.2f}"
                + "%)."
            )
        elif len(students) == 0:
            finalize_block_reason = "No active students enrolled in this subject section."
        elif missing_grades_count > 0:
            finalize_block_reason = (
                str(missing_grades_count)
                + " student assessment score(s) are still missing. Enter all scores before finalizing."
            )
        else:
            can_finalize = True

        return json_ok(
            data={
                "teaching": to_json_safe(teaching_row),
                "semester": semester,
                "assessments": assessments,
                "total_weight": total_weight,
                "remaining_weight": remaining_weight,
                "any_finalized": any_finalized,
                "missing_grades_count": missing_grades_count,
                "can_finalize": can_finalize,
                "finalize_block_reason": finalize_block_reason,
                "students": students,
            }
        )
    except mysql.connector.Error as exc:
        return json_error("Database error: " + str(exc), 500)
    finally:
        cursor.close()
        conn.close()


@app.route("/api/assessments", methods=["POST"])
def api_create_assessment():
    """Create a weighted assessment, validating total weight <= 100.00."""
    err = require_role(["Teacher"])
    if err:
        return err

    body = request.get_json(silent=True) or {}
    teaching_id_raw = body.get("teaching_id")
    title = body.get("title", "").strip()
    semester = body.get("semester", "").strip().upper()
    assess_type = body.get("type", "Assignment").strip()
    weight_raw = body.get("weight")
    max_score_raw = body.get("max_score", 100.0)
    date_due = body.get("date_due", "").strip() or None

    if not teaching_id_raw or not title or semester not in ["S1", "S2"] or not weight_raw:
        return json_error("Teaching, Title, Semester (S1/S2), and Weight are required.", 400)

    teaching_id = int(teaching_id_raw)
    weight = float(weight_raw)
    max_score = float(max_score_raw)

    if weight <= 0 or weight > 100:
        return json_error("Weight must be greater than 0 and at most 100.", 400)
    if max_score <= 0:
        return json_error("MaxScore must be greater than 0.", 400)

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute("SELECT TeacherID FROM Teaching WHERE TeachingID = %s", (teaching_id,))
        tg_row = cursor.fetchone()
        if not tg_row:
            return json_error("Teaching section not found.", 404)
        if session.get("role") == "Teacher" and tg_row["TeacherID"] != session.get("role_number"):
            return json_error("You do not own this teaching section.", 403)

        cursor.execute(
            """
            SELECT COUNT(*) AS cnt
            FROM SemesterGrade
            WHERE TeachingID = %s AND Semester = %s AND IsFinalized = TRUE
            """,
            (teaching_id, semester),
        )
        if int(cursor.fetchone()["cnt"]) > 0:
            return json_error(
                "Semester grades are finalized. Ask an Admin to unlock before adding assessments.",
                409,
            )

        cursor.execute(
            """
            SELECT COALESCE(SUM(Weight), 0) AS total_weight
            FROM Assessment
            WHERE TeachingID = %s AND Semester = %s
            """,
            (teaching_id, semester),
        )
        current_weight = float(cursor.fetchone()["total_weight"])
        if round(current_weight + weight, 2) > 100.0:
            remaining = round(100.0 - current_weight, 2)
            return json_error(
                "Total weight for " + semester + " cannot exceed 100%. Remaining weight: " + str(remaining) + "%.",
                400,
            )

        cursor.execute(
            """
            INSERT INTO Assessment (TeachingID, Title, Semester, Type, Weight, MaxScore, DateDue)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            """,
            (teaching_id, title, semester, assess_type, weight, max_score, date_due),
        )
        conn.commit()
        return json_ok(message="Assessment '" + title + "' (" + str(weight) + "%) added.")
    except mysql.connector.Error as exc:
        conn.rollback()
        return json_error("Database error: " + str(exc), 400)
    finally:
        cursor.close()
        conn.close()


@app.route("/api/assessments/<int:assessment_id>", methods=["PUT"])
def api_update_assessment(assessment_id):
    """Edit an assessment's title, type, weight, max score, and due date."""
    err = require_role(["Teacher"])
    if err:
        return err

    body = request.get_json(silent=True) or {}
    title = body.get("title", "").strip()
    assess_type = body.get("type", "Assignment").strip()
    weight_raw = body.get("weight")
    max_score_raw = body.get("max_score", 100.0)
    date_due = body.get("date_due", "").strip() or None

    if not title or weight_raw is None or str(weight_raw).strip() == "":
        return json_error("Title and Weight are required.", 400)
    if len(title) > 50 or len(assess_type) > 30:
        return json_error("Title (max 50) or Type (max 30) exceeds column limits.", 400)

    weight = float(weight_raw)
    max_score = float(max_score_raw)
    if weight <= 0 or weight > 100:
        return json_error("Weight must be greater than 0 and at most 100.", 400)
    if max_score <= 0:
        return json_error("MaxScore must be greater than 0.", 400)

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute(
            """
            SELECT a.AssessmentID, a.TeachingID, a.Semester, tg.TeacherID
            FROM Assessment a
            INNER JOIN Teaching tg ON tg.TeachingID = a.TeachingID
            WHERE a.AssessmentID = %s
            """,
            (assessment_id,),
        )
        assess = cursor.fetchone()
        if not assess:
            return json_error("Assessment not found.", 404)
        if session.get("role") == "Teacher" and assess["TeacherID"] != session.get("role_number"):
            return json_error("You do not own this assessment.", 403)

        cursor.execute(
            """
            SELECT COUNT(*) AS cnt
            FROM SemesterGrade
            WHERE TeachingID = %s AND Semester = %s AND IsFinalized = TRUE
            """,
            (assess["TeachingID"], assess["Semester"]),
        )
        if int(cursor.fetchone()["cnt"]) > 0:
            return json_error(
                "Semester grades are finalized. Ask an Admin to unlock before editing assessments.",
                409,
            )

        cursor.execute(
            """
            SELECT COALESCE(SUM(Weight), 0) AS other_weight
            FROM Assessment
            WHERE TeachingID = %s AND Semester = %s AND AssessmentID <> %s
            """,
            (assess["TeachingID"], assess["Semester"], assessment_id),
        )
        other_weight = float(cursor.fetchone()["other_weight"])
        if round(other_weight + weight, 2) > 100.0:
            remaining = round(100.0 - other_weight, 2)
            return json_error(
                "Total weight for " + assess["Semester"] + " cannot exceed 100%. Max allowed weight is " + str(remaining) + "%.",
                400,
            )

        cursor.execute(
            """
            SELECT MAX(g.Score) AS max_existing_score
            FROM Grade g
            INNER JOIN Submission s ON s.SubmissionID = g.SubmissionID
            WHERE s.AssessmentID = %s
            """,
            (assessment_id,),
        )
        max_row = cursor.fetchone()
        if max_row and max_row["max_existing_score"] is not None:
            highest = float(max_row["max_existing_score"])
            if max_score < highest:
                return json_error(
                    "MaxScore (" + str(max_score) + ") cannot be lower than an existing student score (" + str(highest) + ").",
                    400,
                )

        cursor.execute(
            """
            UPDATE Assessment
            SET Title = %s, Type = %s, Weight = %s, MaxScore = %s, DateDue = %s
            WHERE AssessmentID = %s
            """,
            (title, assess_type, weight, max_score, date_due, assessment_id),
        )
        recalculate_unfinalized_semester_grades(cursor, assess["TeachingID"], assess["Semester"])
        conn.commit()
        return json_ok(message="Assessment '" + title + "' updated.")
    except mysql.connector.Error as exc:
        conn.rollback()
        return json_error("Database error: " + str(exc), 400)
    finally:
        cursor.close()
        conn.close()


@app.route("/api/assessments/<int:assessment_id>", methods=["DELETE"])
def api_delete_assessment(assessment_id):
    """Delete an assessment and its dependent submissions/grades if semester is not finalized."""
    err = require_role(["Teacher"])
    if err:
        return err

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute(
            """
            SELECT a.AssessmentID, a.TeachingID, a.Semester, a.Title, tg.TeacherID
            FROM Assessment a
            INNER JOIN Teaching tg ON tg.TeachingID = a.TeachingID
            WHERE a.AssessmentID = %s
            """,
            (assessment_id,),
        )
        assess = cursor.fetchone()
        if not assess:
            return json_error("Assessment not found.", 404)
        if session.get("role") == "Teacher" and assess["TeacherID"] != session.get("role_number"):
            return json_error("You do not own this assessment.", 403)

        cursor.execute(
            """
            SELECT COUNT(*) AS cnt
            FROM SemesterGrade
            WHERE TeachingID = %s AND Semester = %s AND IsFinalized = TRUE
            """,
            (assess["TeachingID"], assess["Semester"]),
        )
        if int(cursor.fetchone()["cnt"]) > 0:
            return json_error("Cannot delete an assessment after semester grades are finalized.", 409)

        cursor.execute(
            """
            DELETE g
            FROM Grade g
            INNER JOIN Submission s ON s.SubmissionID = g.SubmissionID
            WHERE s.AssessmentID = %s
            """,
            (assessment_id,),
        )
        cursor.execute("DELETE FROM Submission WHERE AssessmentID = %s", (assessment_id,))
        cursor.execute("DELETE FROM Assessment WHERE AssessmentID = %s", (assessment_id,))
        recalculate_unfinalized_semester_grades(cursor, assess["TeachingID"], assess["Semester"])
        conn.commit()
        return json_ok(message="Deleted assessment '" + assess["Title"] + "'.")
    except mysql.connector.Error as exc:
        conn.rollback()
        return json_error("Database error: " + str(exc), 400)
    finally:
        cursor.close()
        conn.close()


@app.route("/api/grades", methods=["POST"])
def api_save_grade():
    """Enter or update a student's score and feedback for an assessment."""
    err = require_role(["Teacher"])
    if err:
        return err

    body = request.get_json(silent=True) or {}
    assessment_id_raw = body.get("assessment_id")
    placement_id_raw = body.get("class_placement_id")
    score_raw = body.get("score")
    feedback = body.get("feedback", "").strip()

    if not assessment_id_raw or not placement_id_raw or score_raw is None or str(score_raw).strip() == "":
        return json_error("Assessment, student placement, and score are required.", 400)

    assessment_id = int(assessment_id_raw)
    placement_id = int(placement_id_raw)
    score = float(score_raw)

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute(
            """
            SELECT a.AssessmentID, a.TeachingID, a.Semester, a.MaxScore, tg.TeacherID
            FROM Assessment a
            INNER JOIN Teaching tg ON tg.TeachingID = a.TeachingID
            WHERE a.AssessmentID = %s
            """,
            (assessment_id,),
        )
        assess = cursor.fetchone()
        if not assess:
            return json_error("Assessment not found.", 404)
        if session.get("role") == "Teacher" and assess["TeacherID"] != session.get("role_number"):
            return json_error("You do not own this assessment.", 403)

        max_score = float(assess["MaxScore"])
        if score < 0 or score > max_score:
            return json_error("Score must be between 0 and " + str(max_score) + ".", 400)

        # Check if SemesterGrade is finalized for this student + subject + semester
        cursor.execute(
            """
            SELECT SemesterGradeID, IsFinalized
            FROM SemesterGrade
            WHERE ClassPlacementID = %s AND TeachingID = %s AND Semester = %s
            """,
            (placement_id, assess["TeachingID"], assess["Semester"]),
        )
        sg_row = cursor.fetchone()
        if sg_row and bool(sg_row["IsFinalized"]):
            return json_error(
                "This student's SemesterGrade is finalized. An Admin must unlock it before editing grades.",
                409,
            )

        # Create or update Submission (FilePath may remain NULL for exams/in-class work)
        cursor.execute(
            """
            SELECT SubmissionID
            FROM Submission
            WHERE AssessmentID = %s AND ClassPlacementID = %s
            """,
            (assessment_id, placement_id),
        )
        sub_row = cursor.fetchone()
        if sub_row:
            submission_id = sub_row["SubmissionID"]
            cursor.execute(
                "UPDATE Submission SET Status = 'Graded' WHERE SubmissionID = %s",
                (submission_id,),
            )
        else:
            cursor.execute(
                """
                INSERT INTO Submission (AssessmentID, ClassPlacementID, Status, FilePath, SubmittedAt)
                VALUES (%s, %s, 'Graded', NULL, NULL)
                """,
                (assessment_id, placement_id),
            )
            submission_id = cursor.lastrowid

        today_str = str(datetime.date.today())
        cursor.execute("SELECT GradeID FROM Grade WHERE SubmissionID = %s", (submission_id,))
        grade_row = cursor.fetchone()
        if grade_row:
            cursor.execute(
                """
                UPDATE Grade
                SET Score = %s, Feedback = %s, DateGraded = %s
                WHERE GradeID = %s
                """,
                (score, feedback, today_str, grade_row["GradeID"]),
            )
        else:
            cursor.execute(
                """
                INSERT INTO Grade (SubmissionID, Score, Feedback, DateGraded)
                VALUES (%s, %s, %s, %s)
                """,
                (submission_id, score, feedback, today_str),
            )

        # Update unfinalized SemesterGrade draft score
        new_weighted = compute_weighted_semester_score(cursor, placement_id, assess["TeachingID"], assess["Semester"])
        if sg_row:
            cursor.execute(
                "UPDATE SemesterGrade SET FinalScore = %s WHERE SemesterGradeID = %s",
                (new_weighted, sg_row["SemesterGradeID"]),
            )
        else:
            cursor.execute(
                """
                INSERT INTO SemesterGrade (ClassPlacementID, TeachingID, Semester, FinalScore, IsFinalized, OverriddenByAdmin)
                VALUES (%s, %s, %s, %s, FALSE, FALSE)
                """,
                (placement_id, assess["TeachingID"], assess["Semester"], new_weighted),
            )

        conn.commit()
        return json_ok(
            data={"weighted_score": new_weighted},
            message="Grade saved (" + str(score) + " / " + str(max_score) + ").",
        )
    except mysql.connector.Error as exc:
        conn.rollback()
        return json_error("Database error: " + str(exc), 400)
    finally:
        cursor.close()
        conn.close()


@app.route("/api/grades/<int:grade_id>", methods=["DELETE"])
def api_delete_grade(grade_id):
    """Clear a student's assessment grade if their semester grade is not finalized."""
    err = require_role(["Teacher"])
    if err:
        return err

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute(
            """
            SELECT
                g.GradeID,
                g.SubmissionID,
                s.ClassPlacementID,
                s.FilePath,
                a.TeachingID,
                a.Semester,
                tg.TeacherID
            FROM Grade g
            INNER JOIN Submission s ON s.SubmissionID = g.SubmissionID
            INNER JOIN Assessment a ON a.AssessmentID = s.AssessmentID
            INNER JOIN Teaching tg ON tg.TeachingID = a.TeachingID
            WHERE g.GradeID = %s
            """,
            (grade_id,),
        )
        row = cursor.fetchone()
        if not row:
            return json_error("Grade record not found.", 404)
        if session.get("role") == "Teacher" and row["TeacherID"] != session.get("role_number"):
            return json_error("You do not own this assessment grade.", 403)

        cursor.execute(
            """
            SELECT SemesterGradeID, IsFinalized
            FROM SemesterGrade
            WHERE ClassPlacementID = %s AND TeachingID = %s AND Semester = %s
            """,
            (row["ClassPlacementID"], row["TeachingID"], row["Semester"]),
        )
        sg_row = cursor.fetchone()
        if sg_row and bool(sg_row["IsFinalized"]):
            return json_error(
                "This student's SemesterGrade is finalized. An Admin must unlock it before clearing grades.",
                409,
            )

        cursor.execute("DELETE FROM Grade WHERE GradeID = %s", (grade_id,))
        if row["FilePath"] and str(row["FilePath"]).strip() != "":
            cursor.execute(
                "UPDATE Submission SET Status = 'Ungraded' WHERE SubmissionID = %s",
                (row["SubmissionID"],),
            )
        else:
            cursor.execute("DELETE FROM Submission WHERE SubmissionID = %s", (row["SubmissionID"],))

        if sg_row:
            new_weighted = compute_weighted_semester_score(
                cursor, row["ClassPlacementID"], row["TeachingID"], row["Semester"]
            )
            cursor.execute(
                "UPDATE SemesterGrade SET FinalScore = %s WHERE SemesterGradeID = %s",
                (new_weighted, sg_row["SemesterGradeID"]),
            )

        conn.commit()
        return json_ok(message="Grade cleared.")
    except mysql.connector.Error as exc:
        conn.rollback()
        return json_error("Database error: " + str(exc), 400)
    finally:
        cursor.close()
        conn.close()


@app.route("/api/semester-grades/finalize", methods=["POST"])
def api_finalize_semester_grades():
    """Finalize computed weighted SemesterGrade rows for a TeachingID and Semester."""
    err = require_role(["Teacher"])
    if err:
        return err

    body = request.get_json(silent=True) or {}
    teaching_id_raw = body.get("teaching_id")
    semester = body.get("semester", "").strip().upper()
    single_cp_raw = body.get("class_placement_id")

    if not teaching_id_raw or semester not in ["S1", "S2"]:
        return json_error("TeachingID and Semester (S1/S2) are required.", 400)
    teaching_id = int(teaching_id_raw)

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute("SELECT TeacherID FROM Teaching WHERE TeachingID = %s", (teaching_id,))
        tg_row = cursor.fetchone()
        if not tg_row:
            return json_error("Teaching section not found.", 404)
        if session.get("role") == "Teacher" and tg_row["TeacherID"] != session.get("role_number"):
            return json_error("You do not own this teaching section.", 403)

        if single_cp_raw:
            placement_ids = [int(single_cp_raw)]
        else:
            cursor.execute(
                """
                SELECT cp.ClassPlacementID
                FROM StudentSubject ss
                INNER JOIN ClassPlacement cp ON cp.ClassPlacementID = ss.ClassPlacementID
                WHERE ss.TeachingID = %s AND cp.Status = 'Active'
                """,
                (teaching_id,),
            )
            rows = cursor.fetchall()
            placement_ids = []
            for r in rows:
                placement_ids.append(r["ClassPlacementID"])

        if not placement_ids:
            return json_error("No enrolled active students found to finalize.", 400)

        cursor.execute(
            """
            SELECT AssessmentID, Title, Weight
            FROM Assessment
            WHERE TeachingID = %s AND Semester = %s
            ORDER BY AssessmentID ASC
            """,
            (teaching_id, semester),
        )
        assessments = cursor.fetchall()
        if not assessments:
            return json_error("Cannot finalize: no assessments are configured for this semester.", 400)

        total_weight = round(sum(float(a["Weight"]) for a in assessments), 2)
        if abs(total_weight - 100.0) > 0.001:
            return json_error(
                "Cannot finalize: total assessment weight must be exactly 100.00% (currently "
                + f"{total_weight:.2f}"
                + "%).",
                400,
            )

        placeholders = ", ".join(["%s"] * len(placement_ids))
        missing_sql = (
            """
            SELECT
                CONCAT(u.FirstName, ' ', u.LastName) AS StudentName,
                a.Title AS AssessmentTitle
            FROM ClassPlacement cp
            INNER JOIN Student s ON s.StudentNumber = cp.StudentID
            INNER JOIN User u ON u.UserID = s.UserID
            INNER JOIN Assessment a
                ON a.TeachingID = %s AND a.Semester = %s
            LEFT JOIN Submission sub
                ON sub.AssessmentID = a.AssessmentID
               AND sub.ClassPlacementID = cp.ClassPlacementID
            LEFT JOIN Grade g
                ON g.SubmissionID = sub.SubmissionID
            WHERE cp.ClassPlacementID IN ("""
            + placeholders
            + """)
              AND g.Score IS NULL
            ORDER BY u.FirstName ASC, u.LastName ASC, a.AssessmentID ASC
            """
        )
        cursor.execute(missing_sql, (teaching_id, semester) + tuple(placement_ids))
        missing_rows = cursor.fetchall()
        if missing_rows:
            sample = ", ".join(
                r["StudentName"] + " (" + r["AssessmentTitle"] + ")" for r in missing_rows[:3]
            )
            extra = " and " + str(len(missing_rows) - 3) + " more" if len(missing_rows) > 3 else ""
            return json_error(
                "Cannot finalize: "
                + str(len(missing_rows))
                + " score(s) missing ("
                + sample
                + extra
                + "). Enter all assessment scores before finalizing.",
                400,
            )

        finalized_count = 0
        for cp_id in placement_ids:
            weighted_score = compute_weighted_semester_score(cursor, cp_id, teaching_id, semester)
            cursor.execute(
                """
                SELECT SemesterGradeID
                FROM SemesterGrade
                WHERE ClassPlacementID = %s AND TeachingID = %s AND Semester = %s
                """,
                (cp_id, teaching_id, semester),
            )
            existing = cursor.fetchone()
            if existing:
                cursor.execute(
                    """
                    UPDATE SemesterGrade
                    SET FinalScore = %s, IsFinalized = TRUE
                    WHERE SemesterGradeID = %s
                    """,
                    (weighted_score, existing["SemesterGradeID"]),
                )
            else:
                cursor.execute(
                    """
                    INSERT INTO SemesterGrade (ClassPlacementID, TeachingID, Semester, FinalScore, IsFinalized, OverriddenByAdmin)
                    VALUES (%s, %s, %s, %s, TRUE, FALSE)
                    """,
                    (cp_id, teaching_id, semester, weighted_score),
                )
            finalized_count = finalized_count + 1

        conn.commit()
        return json_ok(
            data={"finalized_count": finalized_count},
            message="Finalized " + semester + " semester grades for " + str(finalized_count) + " student(s).",
        )
    except mysql.connector.Error as exc:
        conn.rollback()
        return json_error("Database error: " + str(exc), 400)
    finally:
        cursor.close()
        conn.close()


# ============================================================================
# STUDENT & GUARDIAN PORTAL ROUTES
# ============================================================================

@app.route("/api/student/dashboard", methods=["GET"])
def api_student_dashboard():
    """Return full dashboard data for the signed-in student."""
    err = require_role(["Student"])
    if err:
        return err

    student_number = session.get("role_number")
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        bundle = get_student_bundle(cursor, student_number)
        if not bundle:
            return json_error("Student record not found.", 404)
        return json_ok(data=bundle)
    finally:
        cursor.close()
        conn.close()


@app.route("/api/submissions", methods=["POST"])
def api_submit_coursework():
    """Allow a student to submit or update coursework notes/URL for an assessment."""
    err = require_role(["Student"])
    if err:
        return err

    body = request.get_json(silent=True) or {}
    assessment_id_raw = body.get("assessment_id")
    file_path = body.get("file_path", "").strip()

    if not assessment_id_raw or not file_path:
        return json_error("Assessment and submission link/note are required.", 400)
    if len(file_path) > 255:
        return json_error("Submission link/note must be 255 characters or fewer.", 400)

    assessment_id = int(assessment_id_raw)
    student_number = session.get("role_number")

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute(
            """
            SELECT ClassPlacementID
            FROM ClassPlacement
            WHERE StudentID = %s AND Status = 'Active'
            ORDER BY ClassPlacementID DESC
            LIMIT 1
            """,
            (student_number,),
        )
        cp = cursor.fetchone()
        if not cp:
            return json_error("You do not have an Active class placement.", 400)
        placement_id = cp["ClassPlacementID"]

        cursor.execute(
            """
            SELECT a.AssessmentID, a.TeachingID, a.Semester, a.Title
            FROM Assessment a
            INNER JOIN StudentSubject ss
                ON ss.TeachingID = a.TeachingID
               AND ss.ClassPlacementID = %s
            WHERE a.AssessmentID = %s
            """,
            (placement_id, assessment_id),
        )
        assess = cursor.fetchone()
        if not assess:
            return json_error("You are not enrolled in the subject for this assessment.", 403)

        cursor.execute(
            """
            SELECT IsFinalized
            FROM SemesterGrade
            WHERE ClassPlacementID = %s AND TeachingID = %s AND Semester = %s
            """,
            (placement_id, assess["TeachingID"], assess["Semester"]),
        )
        sg_row = cursor.fetchone()
        if sg_row and bool(sg_row["IsFinalized"]):
            return json_error("This semester's grades are finalized and submissions are closed.", 409)

        now_dt = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        cursor.execute(
            """
            SELECT SubmissionID
            FROM Submission
            WHERE AssessmentID = %s AND ClassPlacementID = %s
            """,
            (assessment_id, placement_id),
        )
        existing = cursor.fetchone()
        if existing:
            cursor.execute(
                """
                UPDATE Submission
                SET FilePath = %s, SubmittedAt = %s
                WHERE SubmissionID = %s
                """,
                (file_path, now_dt, existing["SubmissionID"]),
            )
        else:
            cursor.execute(
                """
                INSERT INTO Submission (AssessmentID, ClassPlacementID, Status, FilePath, SubmittedAt)
                VALUES (%s, %s, 'Ungraded', %s, %s)
                """,
                (assessment_id, placement_id, file_path, now_dt),
            )

        conn.commit()
        return json_ok(message="Coursework submitted for '" + assess["Title"] + "'.")
    except mysql.connector.Error as exc:
        conn.rollback()
        return json_error("Database error: " + str(exc), 400)
    finally:
        cursor.close()
        conn.close()


@app.route("/api/submissions/<int:submission_id>", methods=["PUT"])
def api_update_submission(submission_id):
    """Edit a coursework submission's FilePath (Admin, owning Teacher, or owning Student)."""
    err = require_role(["Admin", "Teacher", "Student"])
    if err:
        return err

    body = request.get_json(silent=True) or {}
    file_path = body.get("file_path")
    cleaned_path = file_path.strip() if isinstance(file_path, str) else ""
    if len(cleaned_path) > 255:
        return json_error("Submission link/note must be 255 characters or fewer.", 400)

    role = session.get("role")
    role_number = session.get("role_number")
    if role == "Student" and not cleaned_path:
        return json_error("Submission link/note is required.", 400)

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute(
            """
            SELECT
                s.SubmissionID,
                s.ClassPlacementID,
                cp.StudentID,
                a.TeachingID,
                a.Semester,
                tg.TeacherID
            FROM Submission s
            INNER JOIN ClassPlacement cp ON cp.ClassPlacementID = s.ClassPlacementID
            INNER JOIN Assessment a ON a.AssessmentID = s.AssessmentID
            INNER JOIN Teaching tg ON tg.TeachingID = a.TeachingID
            WHERE s.SubmissionID = %s
            """,
            (submission_id,),
        )
        sub_row = cursor.fetchone()
        if not sub_row:
            return json_error("Submission not found.", 404)

        if role == "Student" and sub_row["StudentID"] != role_number:
            return json_error("You can only edit your own submissions.", 403)
        if role == "Teacher" and sub_row["TeacherID"] != role_number:
            return json_error("You do not own this assessment.", 403)

        cursor.execute(
            """
            SELECT IsFinalized
            FROM SemesterGrade
            WHERE ClassPlacementID = %s AND TeachingID = %s AND Semester = %s
            """,
            (sub_row["ClassPlacementID"], sub_row["TeachingID"], sub_row["Semester"]),
        )
        sg_row = cursor.fetchone()
        if sg_row and bool(sg_row["IsFinalized"]):
            return json_error("Semester grades are finalized and submissions are locked.", 409)

        if cleaned_path:
            now_dt = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            cursor.execute(
                "UPDATE Submission SET FilePath = %s, SubmittedAt = %s WHERE SubmissionID = %s",
                (cleaned_path, now_dt, submission_id),
            )
        else:
            cursor.execute(
                "UPDATE Submission SET FilePath = NULL, SubmittedAt = NULL WHERE SubmissionID = %s",
                (submission_id,),
            )
        conn.commit()
        return json_ok(message="Submission updated.")
    except mysql.connector.Error as exc:
        conn.rollback()
        return json_error("Database error: " + str(exc), 400)
    finally:
        cursor.close()
        conn.close()


@app.route("/api/submissions/<int:submission_id>", methods=["DELETE"])
def api_delete_submission(submission_id):
    """Delete an ungraded coursework submission (Admin, owning Teacher, or owning Student)."""
    err = require_role(["Admin", "Teacher", "Student"])
    if err:
        return err

    role = session.get("role")
    role_number = session.get("role_number")
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute(
            """
            SELECT
                s.SubmissionID,
                s.ClassPlacementID,
                cp.StudentID,
                a.TeachingID,
                a.Semester,
                tg.TeacherID
            FROM Submission s
            INNER JOIN ClassPlacement cp ON cp.ClassPlacementID = s.ClassPlacementID
            INNER JOIN Assessment a ON a.AssessmentID = s.AssessmentID
            INNER JOIN Teaching tg ON tg.TeachingID = a.TeachingID
            WHERE s.SubmissionID = %s
            """,
            (submission_id,),
        )
        sub_row = cursor.fetchone()
        if not sub_row:
            return json_error("Submission not found.", 404)

        if role == "Student" and sub_row["StudentID"] != role_number:
            return json_error("You can only delete your own submissions.", 403)
        if role == "Teacher" and sub_row["TeacherID"] != role_number:
            return json_error("You do not own this assessment.", 403)

        cursor.execute(
            """
            SELECT IsFinalized
            FROM SemesterGrade
            WHERE ClassPlacementID = %s AND TeachingID = %s AND Semester = %s
            """,
            (sub_row["ClassPlacementID"], sub_row["TeachingID"], sub_row["Semester"]),
        )
        sg_row = cursor.fetchone()
        if sg_row and bool(sg_row["IsFinalized"]):
            return json_error("Semester grades are finalized and submissions are locked.", 409)

        cursor.execute("SELECT GradeID FROM Grade WHERE SubmissionID = %s", (submission_id,))
        if cursor.fetchone():
            return json_error("Cannot delete a graded submission. Clear the grade first.", 409)

        cursor.execute("DELETE FROM Submission WHERE SubmissionID = %s", (submission_id,))
        conn.commit()
        return json_ok(message="Submission removed.")
    except mysql.connector.Error as exc:
        conn.rollback()
        return json_error("Database error: " + str(exc), 400)
    finally:
        cursor.close()
        conn.close()


@app.route("/api/guardian/children", methods=["GET"])
def api_guardian_children():
    """Return all children linked to the signed-in guardian sorted alphabetically."""
    err = require_role(["Guardian"])
    if err:
        return err

    guardian_number = session.get("role_number")
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute(
            """
            SELECT
                sg.StudentNumber,
                CONCAT(u.FirstName, ' ', u.LastName) AS FullName,
                u.FirstName,
                u.LastName,
                sg.RelationshipType,
                sg.IsPrimary,
                c.ClassName,
                c.GradeLevel,
                ay.YearName
            FROM StudentGuardian sg
            INNER JOIN Student s ON s.StudentNumber = sg.StudentNumber
            INNER JOIN User u ON u.UserID = s.UserID
            LEFT JOIN ClassPlacement cp
                ON cp.StudentID = s.StudentNumber
               AND cp.Status = 'Active'
            LEFT JOIN Class c ON c.ClassID = cp.ClassID
            LEFT JOIN AcademicYear ay ON ay.AcademicYearID = c.AcademicYearID
            WHERE sg.GuardianNumber = %s
            ORDER BY u.FirstName ASC, u.LastName ASC
            """,
            (guardian_number,),
        )
        rows = to_json_safe(cursor.fetchall())
        return json_ok(data=rows)
    except mysql.connector.Error as exc:
        return json_error("Database error: " + str(exc), 500)
    finally:
        cursor.close()
        conn.close()


@app.route("/api/guardian/child/<student_number>", methods=["GET"])
def api_guardian_child_detail(student_number):
    """Return full monitoring data for one linked child without page reload."""
    err = require_role(["Guardian"])
    if err:
        return err

    guardian_number = session.get("role_number")
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute(
            """
            SELECT RelationshipType, IsPrimary
            FROM StudentGuardian
            WHERE GuardianNumber = %s AND StudentNumber = %s
            """,
            (guardian_number, student_number),
        )
        link_row = cursor.fetchone()
        if not link_row:
            return json_error("You are not linked to this student.", 403)

        bundle = get_student_bundle(cursor, student_number)
        if not bundle:
            return json_error("Student not found.", 404)
        bundle["relationship"] = to_json_safe(link_row)
        return json_ok(data=bundle)
    finally:
        cursor.close()
        conn.close()


if __name__ == "__main__":
    app.run(debug=True, host="127.0.0.1", port=5000)
