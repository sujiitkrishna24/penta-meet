
import os
import secrets
import string

from datetime import datetime
from functools import wraps

from flask import (
    Flask, render_template, request,
    redirect, url_for, session,
    flash, jsonify
)

from flask_socketio import (
    SocketIO, join_room, leave_room, emit
)

import mysql.connector

from werkzeug.security import (
    generate_password_hash,
    check_password_hash
)

from dotenv import load_dotenv

load_dotenv(override=True)

app = Flask(__name__)
app.secret_key = os.getenv(
    "SECRET_KEY",
    "change-this-secret"
)

socketio = SocketIO(
    app,
    cors_allowed_origins="*",
    async_mode="threading"
)


# ---------------- DATABASE ----------------

def get_db():
    return mysql.connector.connect(
        host=os.getenv("DB_HOST", "127.0.0.1"),
        port=int(os.getenv("DB_PORT", "3306")),
        user=os.getenv("DB_USER", "penta_app"),
        password=os.getenv("DB_PASSWORD", ""),
        database=os.getenv("DB_NAME", "vconnect_db")
    )


def execute(sql, values=(), fetch=False):
    conn = get_db()
    cursor = conn.cursor(dictionary=True)

    try:
        cursor.execute(sql, values)

        if fetch:
            return cursor.fetchall()

        conn.commit()
        return cursor.lastrowid

    finally:
        cursor.close()
        conn.close()


def fetch_one(sql, values=()):
    conn = get_db()
    cursor = conn.cursor(dictionary=True)

    try:
        cursor.execute(sql, values)
        return cursor.fetchone()

    finally:
        cursor.close()
        conn.close()


# ---------------- LOGIN REQUIRED ----------------

def login_required(func):

    @wraps(func)
    def wrapper(*args, **kwargs):

        if not session.get("user_id"):
            return redirect(url_for("auth", mode="login"))

        return func(*args, **kwargs)

    return wrapper


# ---------------- MEETING CODE ----------------

def generate_meeting_code():

    characters = string.ascii_uppercase + string.digits

    while True:

        code = "VC-" + "".join(
            secrets.choice(characters)
            for _ in range(6)
        )

        existing = fetch_one(
            "SELECT id FROM meetings WHERE room_code=%s",
            (code,)
        )

        if not existing:
            return code


# ---------------- HOME ----------------

@app.route("/")
def home():

    return render_template(
        "index.html",
        now_year=datetime.now().year
    )


# ---------------- REGISTER / LOGIN ----------------

@app.route("/auth", methods=["GET", "POST"])
def auth():

    mode = request.args.get("mode", "login")
    next_url = request.args.get("next", "")

    if request.method == "POST":

        action = request.form.get("action")

        # ---------------- REGISTER ----------------

        if action == "register":

            name = request.form.get("name", "").strip()
            username = request.form.get("username", "").strip()
            phone = request.form.get("phone", "").strip()
            password = request.form.get("password", "")

            if not name or not username or len(password) < 8:

                flash(
                    "Enter valid details. Password needs 8 characters.",
                    "error"
                )

                return redirect(url_for("auth", mode="register"))

            try:

                existing_user = fetch_one(
                    "SELECT id FROM users WHERE username=%s",
                    (username,)
                )

                if existing_user:

                    flash(
                        "Username already exists. Please choose another.",
                        "error"
                    )

                    return redirect(url_for("auth", mode="register"))

                password_hash = generate_password_hash(password)

                execute("""
                    INSERT INTO users
                    (name, username, whatsapp_number, password_hash)
                    VALUES (%s, %s, %s, %s)
                """, (
                    name,
                    username,
                    phone,
                    password_hash
                ))

                flash(
                    "Registration successful! Please log in.",
                    "success"
                )

                # AUTOMATIC REDIRECT TO LOGIN PAGE

                return redirect(
                    url_for("auth", mode="login")
                )

            except mysql.connector.Error as e:

                print("Registration database error:", e)

                flash(
                    "Registration failed. Please check your details.",
                    "error"
                )

                return redirect(
                    url_for("auth", mode="register")
                )

        # ---------------- LOGIN ----------------

        elif action == "login":

            username = request.form.get("username", "").strip()
            password = request.form.get("password", "")

            user = fetch_one(
                "SELECT * FROM users WHERE username = %s",
                (username,)
            )

            if user and check_password_hash(
                user["password_hash"],
                password
            ):

                session.clear()

                session["user_id"] = user["id"]
                session["name"] = user["name"]

                destination = request.form.get("next", "")

                if destination.startswith("/") and not destination.startswith("//"):
                    return redirect(destination)

                return redirect(url_for("dashboard"))

            flash(
                "Invalid username or password.",
                "error"
            )

    return render_template(
        "auth.html",
        mode=mode,
        next_url=next_url
    )


# ---------------- LOGOUT ----------------

@app.route("/logout")
def logout():

    session.clear()

    return redirect(url_for("home"))


# ---------------- DASHBOARD ----------------

@app.route("/dashboard")
@login_required
def dashboard():

    meetings = execute("""
        SELECT meetings.*, users.name AS host_name
        FROM meetings
        JOIN users ON users.id = meetings.host_id
        WHERE meetings.host_id = %s
           OR meetings.id IN (
               SELECT meeting_id
               FROM meeting_participants
               WHERE user_id = %s
           )
        ORDER BY meetings.scheduled_at DESC
    """, (
        session["user_id"],
        session["user_id"]
    ), fetch=True)

    return render_template(
        "dashboard.html",
        meetings=meetings
    )


# ---------------- CREATE MEETING ----------------

@app.route("/api/create-meeting", methods=["POST"])
@login_required
def create_meeting():

    data = request.get_json(silent=True) or request.form

    title = str(data.get("title", "")).strip()
    scheduled = str(data.get("scheduled_at", "")).strip()

    try:
        duration = int(data.get("duration", 60))
    except (TypeError, ValueError):
        return jsonify(error="Choose a valid meeting duration."), 400

    if duration not in (30, 60, 90, 120):
        return jsonify(
            error="Meeting duration must be 30, 60, 90 or 120 minutes."
        ), 400

    description = str(data.get("description", "")).strip()
    phone = str(data.get("whatsapp_number", "")).strip()

    if not title or not scheduled:
        return jsonify(error="Enter meeting title and date."), 400

    if len(title) > 180:
        return jsonify(error="Meeting title is too long."), 400

    try:

        meeting_date = datetime.fromisoformat(scheduled)
        code = generate_meeting_code()

        meeting_id = execute("""
            INSERT INTO meetings
            (title, host_id, room_code, scheduled_at,
             duration, description, whatsapp_number, status)
            VALUES (%s,%s,%s,%s,%s,%s,%s,'scheduled')
        """, (
            title,
            session["user_id"],
            code,
            meeting_date,
            duration,
            description,
            phone
        ))

        return jsonify({
            "success": True,
            "meeting_id": meeting_id,
            "meeting_code": code,
            "join_url": url_for(
                "join_meeting",
                code=code,
                _external=True
            )
        })

    except ValueError:
        return jsonify(error="Invalid date and time."), 400


# ---------------- JOIN USING CODE ----------------

@app.route("/api/join-by-code", methods=["POST"])
@login_required
def join_by_code():

    data = request.get_json(silent=True) or {}

    code = str(data.get("code", "")).strip().upper()

    meeting = fetch_one(
        "SELECT room_code FROM meetings WHERE room_code=%s",
        (code,)
    )

    if not meeting:
        return jsonify(error="Meeting code not found."), 404

    return jsonify({
        "url": url_for("join_meeting", code=code)
    })


# ---------------- MEETING ROOM ----------------

@app.route("/join/<code>")
@login_required
def join_meeting(code):

    meeting = fetch_one(
        "SELECT * FROM meetings WHERE room_code=%s",
        (code,)
    )

    if not meeting:
        flash("Meeting not found.", "error")
        return redirect(url_for("dashboard"))

    if meeting["status"] == "ended":
        flash("This meeting has ended.", "error")
        return redirect(url_for("dashboard"))

    execute("""
        INSERT IGNORE INTO meeting_participants
        (meeting_id, user_id)
        VALUES (%s,%s)
    """, (
        meeting["id"],
        session["user_id"]
    ))

    execute("""
        INSERT INTO meeting_history
        (meeting_id,user_id,action)
        VALUES (%s,%s,'joined')
    """, (
        meeting["id"],
        session["user_id"]
    ))

    if meeting["status"] == "scheduled":

        execute(
            "UPDATE meetings SET status='live' WHERE id=%s",
            (meeting["id"],)
        )

    return render_template(
        "room.html",
        meeting=meeting,
        current_user=session["name"]
    )


# ---------------- END MEETING ----------------

@app.route("/api/meeting/<int:meeting_id>/end", methods=["POST"])
@login_required
def end_meeting(meeting_id):

    meeting = fetch_one(
        "SELECT * FROM meetings WHERE id=%s",
        (meeting_id,)
    )

    if not meeting or meeting["host_id"] != session["user_id"]:
        return jsonify(
            error="Only the host can end this meeting."
        ), 403

    execute(
        "UPDATE meetings SET status='ended' WHERE id=%s",
        (meeting_id,)
    )

    socketio.emit(
        "meeting_ended",
        {"message": "Host ended the meeting."},
        room=str(meeting_id)
    )

    return jsonify(success=True)


# ---------------- SOCKET.IO ----------------

@socketio.on("join_room")
def handle_join(data):

    if not session.get("user_id"):
        return

    room = str(data.get("room", ""))

    if not room.isdigit():
        return

    meeting = fetch_one(
        "SELECT id, status FROM meetings WHERE id=%s",
        (int(room),)
    )

    if not meeting or meeting["status"] == "ended":
        return

    membership = fetch_one("""
        SELECT id FROM meeting_participants
        WHERE meeting_id=%s AND user_id=%s
    """, (
        int(room),
        session["user_id"]
    ))

    if not membership:

        host = fetch_one(
            "SELECT id FROM meetings WHERE id=%s AND host_id=%s",
            (int(room), session["user_id"])
        )

        if not host:
            return

    name = session.get("name", "Participant")

    join_room(room)

    emit(
        "participant_joined",
        {"sid": request.sid, "name": name},
        room=room,
        include_self=False
    )

    emit(
        "system_message",
        {"text": name + " joined the meeting."},
        room=room
    )


@socketio.on("leave_room")
def handle_leave(data):

    room = str(data.get("room", ""))
    name = session.get("name", "Participant")

    leave_room(room)

    emit(
        "participant_left",
        {"sid": request.sid, "name": name},
        room=room
    )


@socketio.on("chat_message")
def handle_chat(data):

    if not session.get("user_id"):
        return

    room = str(data.get("room", ""))

    if not room.isdigit():
        return

    membership = fetch_one("""
        SELECT id FROM meeting_participants
        WHERE meeting_id=%s AND user_id=%s
    """, (
        int(room),
        session["user_id"]
    ))

    if not membership:
        return

    message = str(data.get("text", "")).strip()

    if not message:
        return

    emit(
        "chat_message",
        {
            "name": session["name"],
            "text": message[:1000],
            "time": datetime.now().strftime("%I:%M %p")
        },
        room=room
    )


@socketio.on("webrtc_signal")
def handle_webrtc_signal(data):

    if not session.get("user_id"):
        return

    target = data.get("target")

    if not target:
        return

    emit(
        "webrtc_signal",
        {
            "sender": request.sid,
            "signal": data.get("signal"),
            "name": session["name"]
        },
        room=target
    )


# ---------------- RUN APPLICATION ----------------

if __name__ == "__main__":

    socketio.run(
        app,
        host="127.0.0.1",
        port=5001,
        debug=True,
        allow_unsafe_werkzeug=True
    )
