
"""DARYL-NEGDIFF — Flask portfolio application.
Practice version: public project management, portfolio, and PDF CV.
"""

from __future__ import annotations

import hmac
import io
import os
import re
import secrets
import sqlite3
from datetime import datetime, timezone
from functools import wraps
from pathlib import Path

from flask import (
    Flask, abort, flash, jsonify, redirect, render_template,
    request, send_file, send_from_directory, session, url_for
)
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    Paragraph, SimpleDocTemplate, Spacer, HRFlowable
)
from werkzeug.utils import secure_filename


# ============================================================
# PATHS AND CONFIGURATION
# ============================================================

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
UPLOAD_DIR = STATIC_DIR / "uploads"
INSTANCE_DIR = BASE_DIR / "instance"
DB_PATH = INSTANCE_DIR / "portfolio.db"

ALLOWED_IMAGES = {"png", "jpg", "jpeg", "webp", "gif"}

ALLOWED_ATTACHMENTS = ALLOWED_IMAGES | {
    "pdf", "zip", "txt", "doc", "docx",
    "ppt", "pptx", "xls", "xlsx", "mp4", "mp3"
}

CATEGORIES = {"web", "school", "personal", "tools"}
MAX_UPLOAD_BYTES = 25 * 1024 * 1024

app = Flask(__name__)

app.config.update(
    SECRET_KEY=os.environ.get("SECRET_KEY") or secrets.token_hex(32),
    MAX_CONTENT_LENGTH=MAX_UPLOAD_BYTES,
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.environ.get("COOKIE_SECURE", "0") == "1",
    PERMANENT_SESSION_LIFETIME=60 * 60 * 8,
)


# ============================================================
# PROFILE INFORMATION — PRESERVED
# ============================================================

PROFILE = {
    "name": "Daryl P. Rontas",
    "brand": "DARYL-NEGDIFF",
    "role": "Grade 11 Student · Aspiring IT Professional",
    "location": "Camarines Sur, Philippines",
    "email": "darylrontas6@gmail.com",
    "github": "",
    "summary": (
        "A Grade 11 student developing practical skills in web development, "
        "Python programming, and computer systems servicing. Interested in "
        "building useful digital experiences and understanding how software "
        "and computer systems work. Learns through hands-on projects, testing, "
        "and continuous improvement."
    ),
    "school": "San Jose National High School",
    "education": "San Jose National High School",
    "track": "Senior High School — CSS Track",
    "education_location": "Boclod, San Jose, Camarines Sur",
    "skills": [
        "HTML", "CSS", "JavaScript", "Python", "Flask", "SQLite", "Git",
        "Computer Systems Servicing", "Responsive Web Design", "Troubleshooting",
    ],
}


# ============================================================
# DATABASE
# ============================================================

def get_db():
    INSTANCE_DIR.mkdir(parents=True, exist_ok=True)

    connection = sqlite3.connect(DB_PATH, timeout=15)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA journal_mode = WAL")

    return connection


def init_db():
    with get_db() as connection:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS projects (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                category TEXT NOT NULL DEFAULT 'personal',
                description TEXT NOT NULL,
                technologies TEXT NOT NULL DEFAULT '',
                project_url TEXT NOT NULL DEFAULT '',
                repo_url TEXT NOT NULL DEFAULT '',
                thumbnail TEXT NOT NULL DEFAULT '',
                attachment TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """)

        columns = {
            row["name"]
            for row in connection.execute("PRAGMA table_info(projects)")
        }

        if "updated_at" not in columns:
            connection.execute(
                "ALTER TABLE projects ADD COLUMN updated_at TEXT"
            )
            connection.execute("""
                UPDATE projects
                SET updated_at = CURRENT_TIMESTAMP
                WHERE updated_at IS NULL
            """)

        connection.execute("""
            CREATE INDEX IF NOT EXISTS idx_projects_created
            ON projects(id DESC)
        """)


def fetch_projects():
    with get_db() as connection:
        return connection.execute(
            "SELECT * FROM projects ORDER BY id DESC"
        ).fetchall()


def fetch_project(project_id):
    with get_db() as connection:
        return connection.execute(
            "SELECT * FROM projects WHERE id = ?",
            (project_id,)
        ).fetchone()


# ============================================================
# CSRF AND TEMPLATE GLOBALS
# ============================================================

def csrf_token():
    if "csrf_token" not in session:
        session["csrf_token"] = secrets.token_urlsafe(32)

    return session["csrf_token"]


@app.context_processor
def inject_template_globals():
    return {
        "csrf_token": csrf_token,
        "profile": PROFILE,
        "current_year": datetime.now().year,
    }


def verify_csrf():
    supplied = (
        request.form.get("csrf_token")
        or request.headers.get("X-CSRF-Token", "")
    )

    expected = session.get("csrf_token", "")

    if (
        not supplied
        or not expected
        or not hmac.compare_digest(supplied, expected)
    ):
        abort(
            400,
            description="Security token expired. Refresh the page and try again."
        )


# Compatibility decorator for any existing routes using it.
# Practice mode: authentication is intentionally disabled.
def owner_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        return view(*args, **kwargs)

    return wrapped


# ============================================================
# FILE UPLOAD HELPERS
# ============================================================

def allowed_upload(upload, allowed, max_bytes=MAX_UPLOAD_BYTES):
    if upload is None or not upload.filename:
        return None

    original = secure_filename(upload.filename)

    if not original or "." not in original:
        raise ValueError("Choose a valid file with an extension.")

    extension = original.rsplit(".", 1)[1].lower()

    if extension not in allowed:
        raise ValueError(f"The .{extension} file type is not allowed.")

    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

    stored_name = f"{secrets.token_hex(12)}_{original}"
    destination = UPLOAD_DIR / stored_name

    upload.save(destination)

    if destination.stat().st_size > max_bytes:
        destination.unlink(missing_ok=True)
        raise ValueError("That file is too large. Keep each file below 25 MB.")

    return stored_name


def remove_upload(filename):
    if not filename:
        return

    safe_name = Path(filename).name
    target = (UPLOAD_DIR / safe_name).resolve()

    if target.parent == UPLOAD_DIR.resolve():
        target.unlink(missing_ok=True)


# ============================================================
# PROJECT FORM VALIDATION
# ============================================================

def clean_external_url(value):
    value = (value or "").strip()

    if not value:
        return ""

    if not re.match(r"^https?://", value, re.IGNORECASE):
        raise ValueError(
            "External links must start with https:// or http://."
        )

    if len(value) > 500:
        raise ValueError("The supplied link is too long.")

    return value


def clean_project_form(form):
    title = (form.get("title") or "").strip()
    description = (form.get("description") or "").strip()
    category = (form.get("category") or "personal").strip().lower()
    technologies = (form.get("technologies") or "").strip()[:500]

    if not title or not description:
        raise ValueError("Project title and description are required.")

    if len(title) > 100:
        raise ValueError("Project titles must be 100 characters or fewer.")

    if len(description) > 3000:
        raise ValueError("Descriptions must be 3,000 characters or fewer.")

    if category not in CATEGORIES:
        category = "personal"

    return {
        "title": title,
        "description": description,
        "category": category,
        "technologies": technologies,
        "project_url": clean_external_url(form.get("project_url")),
        "repo_url": clean_external_url(form.get("repo_url")),
    }


# ============================================================
# SECURITY HEADERS
# ============================================================

@app.after_request
def add_security_headers(response):
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault(
        "Referrer-Policy", "strict-origin-when-cross-origin"
    )
    response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
    response.headers.setdefault(
        "Permissions-Policy",
        "camera=(), microphone=(), geolocation=()"
    )

    if request.path.startswith("/admin"):
        response.headers["Cache-Control"] = "no-store"

    return response


# ============================================================
# PUBLIC PORTFOLIO ROUTES
# ============================================================

@app.get("/")
def home():
    return render_template(
        "index.html",
        projects=fetch_projects()
    )


@app.get("/health")
def health():
    return jsonify(
        status="online",
        application="DARYL-NEGDIFF",
        timestamp=datetime.now(timezone.utc).isoformat()
    )


@app.get("/project/<int:project_id>/download")
def download_project(project_id):
    project = fetch_project(project_id)

    if not project or not project["attachment"]:
        abort(404)

    return send_from_directory(
        UPLOAD_DIR,
        project["attachment"],
        as_attachment=True
    )


@app.get("/project/<int:project_id>/image")
def project_image(project_id):
    project = fetch_project(project_id)

    if not project or not project["thumbnail"]:
        abort(404)

    return send_from_directory(
        UPLOAD_DIR,
        project["thumbnail"],
        as_attachment=False
    )


# ============================================================
# PROJECT MANAGEMENT — NO LOGIN IN PRACTICE MODE
# ============================================================

@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    # Old login URL now redirects to project management.
    return redirect(url_for("admin_dashboard"))


@app.get("/admin")
def admin_dashboard():
    return render_template(
        "admin_dashboard.html",
        projects=fetch_projects()
    )


@app.post("/admin/logout")
def admin_logout():
    # Compatibility with an existing dashboard template.
    session.clear()
    flash("Session cleared.", "success")
    return redirect(url_for("admin_dashboard"))


@app.post("/admin/projects")
def create_project():
    verify_csrf()

    thumbnail = None
    attachment = None

    try:
        data = clean_project_form(request.form)

        thumbnail = allowed_upload(
            request.files.get("thumbnail"),
            ALLOWED_IMAGES
        )

        attachment = allowed_upload(
            request.files.get("attachment"),
            ALLOWED_ATTACHMENTS
        )

        with get_db() as connection:
            connection.execute("""
                INSERT INTO projects (
                    title, category, description, technologies,
                    project_url, repo_url, thumbnail, attachment
                )
                VALUES (
                    :title, :category, :description, :technologies,
                    :project_url, :repo_url, :thumbnail, :attachment
                )
            """, {
                **data,
                "thumbnail": thumbnail or "",
                "attachment": attachment or ""
            })

        flash("Project published successfully.", "success")

    except ValueError as error:
        remove_upload(thumbnail)
        remove_upload(attachment)
        flash(str(error), "error")

    return redirect(url_for("admin_dashboard"))


@app.post("/admin/projects/<int:project_id>/edit")
def edit_project(project_id):
    verify_csrf()

    old = fetch_project(project_id)

    if not old:
        abort(404)

    new_thumbnail = None
    new_attachment = None

    try:
        data = clean_project_form(request.form)

        new_thumbnail = allowed_upload(
            request.files.get("thumbnail"),
            ALLOWED_IMAGES
        )

        new_attachment = allowed_upload(
            request.files.get("attachment"),
            ALLOWED_ATTACHMENTS
        )

        thumbnail = new_thumbnail or old["thumbnail"]
        attachment = new_attachment or old["attachment"]

        with get_db() as connection:
            connection.execute("""
                UPDATE projects SET
                    title=:title,
                    category=:category,
                    description=:description,
                    technologies=:technologies,
                    project_url=:project_url,
                    repo_url=:repo_url,
                    thumbnail=:thumbnail,
                    attachment=:attachment,
                    updated_at=CURRENT_TIMESTAMP
                WHERE id=:id
            """, {
                **data,
                "thumbnail": thumbnail,
                "attachment": attachment,
                "id": project_id
            })

        if new_thumbnail:
            remove_upload(old["thumbnail"])

        if new_attachment:
            remove_upload(old["attachment"])

        flash("Project changes saved.", "success")

    except ValueError as error:
        remove_upload(new_thumbnail)
        remove_upload(new_attachment)
        flash(str(error), "error")

    return redirect(url_for("admin_dashboard"))


@app.post("/admin/projects/<int:project_id>/delete")
def delete_project(project_id):
    verify_csrf()

    project = fetch_project(project_id)

    if not project:
        flash("Project was not found.", "error")
        return redirect(url_for("admin_dashboard"))

    with get_db() as connection:
        connection.execute(
            "DELETE FROM projects WHERE id = ?",
            (project_id,)
        )

    remove_upload(project["thumbnail"])
    remove_upload(project["attachment"])

    flash("Project deleted.", "success")

    return redirect(url_for("admin_dashboard"))


# ============================================================
# AUTOMATIC PDF RESUME GENERATOR — PRESERVED
# ============================================================

def build_resume_pdf():
    output = io.BytesIO()

    ink = colors.HexColor("#18231F")
    muted = colors.HexColor("#64736B")
    accent = colors.HexColor("#327663")

    styles = getSampleStyleSheet()

    name_style = ParagraphStyle(
        "ResumeName",
        parent=styles["Title"],
        fontName="Helvetica-Bold",
        fontSize=25,
        leading=29,
        textColor=ink,
        alignment=TA_LEFT,
        spaceAfter=3
    )

    role_style = ParagraphStyle(
        "ResumeRole",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=9,
        leading=13,
        textColor=accent,
        spaceAfter=5
    )

    contact_style = ParagraphStyle(
        "ResumeContact",
        parent=styles["Normal"],
        fontSize=8,
        leading=11,
        textColor=muted
    )

    heading_style = ParagraphStyle(
        "ResumeHeading",
        parent=styles["Heading2"],
        fontName="Helvetica-Bold",
        fontSize=9,
        leading=12,
        textColor=accent,
        spaceBefore=10,
        spaceAfter=4
    )

    body_style = ParagraphStyle(
        "ResumeBody",
        parent=styles["BodyText"],
        fontName="Helvetica",
        fontSize=8.4,
        leading=11.5,
        textColor=ink,
        spaceAfter=3
    )

    small_style = ParagraphStyle(
        "ResumeSmall",
        parent=styles["Normal"],
        fontSize=7.8,
        leading=10.5,
        textColor=muted
    )

    story = [
        Paragraph(PROFILE["name"], name_style),

        Paragraph(
            "GRADE 11 STUDENT  |  ASPIRING IT &amp; WEB DEVELOPMENT",
            role_style
        ),

        Paragraph(
            f'{PROFILE["location"]} &nbsp; • &nbsp; {PROFILE["email"]}',
            contact_style
        ),

        Spacer(1, 6),

        HRFlowable(
            width="100%",
            thickness=1.2,
            color=accent,
            spaceAfter=5
        ),

        Paragraph("PROFILE", heading_style),
        Paragraph(PROFILE["summary"], body_style),

        Paragraph("EDUCATION", heading_style),
        Paragraph(f'<b>{PROFILE["school"]}</b>', body_style),

        Paragraph(
            f'{PROFILE["track"]} &nbsp; | &nbsp; '
            f'{PROFILE["education_location"]} &nbsp; | &nbsp; Present',
            small_style
        ),

        Paragraph("TECHNICAL SKILLS", heading_style),
        Paragraph(" &nbsp; • &nbsp; ".join(PROFILE["skills"]), body_style),

        Paragraph("SELECTED PROJECTS", heading_style),

        Paragraph(
            "<b>DARYL-NEGDIFF — Personal Digital Portfolio</b>",
            body_style
        ),

        Paragraph(
            "A Flask-based portfolio project combining responsive HTML, "
            "CSS and JavaScript with Python routes, SQLite-backed project "
            "management, and a project dashboard.",
            body_style
        ),

        Paragraph(
            "<b>Golden Bite Co. — CCPB Crispy Cheesy Potato Balls</b>",
            body_style
        ),

        Paragraph(
            "A school entrepreneurship concept focused on product identity, "
            "branding, and business presentation.",
            body_style
        ),

        Paragraph(
            "<b>English-Oriented Curriculum Research</b>",
            body_style
        ),

        Paragraph(
            "A quantitative school research project examining speaking, "
            "reading comprehension, writing, listening comprehension, "
            "and confidence among EOC students.",
            body_style
        ),

        Paragraph("WORKING APPROACH", heading_style),

        Paragraph(
            "Practical learning • Troubleshooting • Creative problem-solving "
            "• Iterative improvement • Independent study",
            body_style
        ),

        Spacer(1, 7),

        HRFlowable(
            width="100%",
            thickness=.5,
            color=colors.HexColor("#D7E2DC")
        ),

        Spacer(1, 4),

        Paragraph(
            "This CV reflects current student learning and project work. "
            "No professional employment or certifications are claimed.",
            small_style
        ),
    ]

    doc = SimpleDocTemplate(
        output,
        pagesize=A4,
        rightMargin=18 * mm,
        leftMargin=18 * mm,
        topMargin=15 * mm,
        bottomMargin=15 * mm,
        title="Daryl P. Rontas — Curriculum Vitae",
        author="Daryl P. Rontas"
    )

    doc.build(story)
    output.seek(0)

    return output


@app.get("/download-resume")
def download_resume():
    pdf = build_resume_pdf()

    return send_file(
        pdf,
        mimetype="application/pdf",
        as_attachment=True,
        download_name="Daryl_Rontas_Resume.pdf"
    )


# ============================================================
# ERROR PAGES
# ============================================================

@app.errorhandler(400)
def bad_request(error):
    return render_template(
        "error.html",
        code=400,
        title="Request needs refreshing",
        message=getattr(
            error,
            "description",
            "Please refresh and try again."
        )
    ), 400


@app.errorhandler(403)
def forbidden(_error):
    return render_template(
        "error.html",
        code=403,
        title="Access restricted",
        message="This area is not available."
    ), 403


@app.errorhandler(404)
def not_found(_error):
    return render_template(
        "error.html",
        code=404,
        title="Page not found",
        message="The page or file you requested does not exist."
    ), 404


@app.errorhandler(413)
def request_too_large(_error):
    return render_template(
        "error.html",
        code=413,
        title="File is too large",
        message="The maximum combined upload size is 25 MB."
    ), 413


@app.errorhandler(500)
def server_error(_error):
    return render_template(
        "error.html",
        code=500,
        title="Something went wrong",
        message="The server could not complete that request."
    ), 500


# ============================================================
# START APPLICATION
# ============================================================

init_db()

if __name__ == "__main__":
    app.run(
        host="127.0.0.1",
        port=int(os.environ.get("PORT", "5000")),
        debug=os.environ.get("FLASK_DEBUG", "0") == "1"
    )
