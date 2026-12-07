from datetime import date, datetime, timedelta
from flask import Flask, render_template, request, redirect, url_for, flash
import sqlite3
from pathlib import Path
app = Flask(__name__)
app.secret_key = "change-this-secret-key"
DB_PATH = Path(__file__).with_name("tasks.db")


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def create_table():
    with get_db() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS tasks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                description TEXT DEFAULT '',
                due_date TEXT DEFAULT '',
                priority TEXT NOT NULL DEFAULT 'Medium',
                completed INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                completed_at TEXT DEFAULT ''
            )
        """)
        # Safely add columns when opening an older database created by the starter app.
        columns = {row["name"] for row in conn.execute("PRAGMA table_info(tasks)")}
        additions = {
            "description": "TEXT DEFAULT ''",
            "created_at": "TEXT DEFAULT ''",
            "completed_at": "TEXT DEFAULT ''",
        }
        for name, definition in additions.items():
            if name not in columns:
                conn.execute(f"ALTER TABLE tasks ADD COLUMN {name} {definition}")
        conn.execute(
            "UPDATE tasks SET created_at = ? WHERE created_at IS NULL OR created_at = ''",
            (date.today().isoformat(),)
        )


@app.route("/")
def home():
    today = date.today().isoformat()
    search = request.args.get("q", "").strip()
    status = request.args.get("status", "all")
    priority_filter = request.args.get("priority", "all")

    query = "SELECT * FROM tasks WHERE 1=1"
    params = []
    if search:
        query += " AND (title LIKE ? OR description LIKE ?)"
        params.extend([f"%{search}%", f"%{search}%"])
    if status == "pending":
        query += " AND completed = 0"
    elif status == "completed":
        query += " AND completed = 1"
    if priority_filter in ("Low", "Medium", "High"):
        query += " AND priority = ?"
        params.append(priority_filter)
    query += """ ORDER BY completed ASC,
        CASE priority WHEN 'High' THEN 1 WHEN 'Medium' THEN 2 ELSE 3 END,
        CASE WHEN due_date = '' THEN 1 ELSE 0 END, due_date ASC, id DESC"""

    with get_db() as conn:
        tasks = conn.execute(query, params).fetchall()
        all_tasks = conn.execute("SELECT * FROM tasks").fetchall()
        total = len(all_tasks)
        completed = sum(t["completed"] for t in all_tasks)
        pending = total - completed
        overdue = sum(1 for t in all_tasks if not t["completed"] and t["due_date"] and t["due_date"] < today)
        due_today = sum(1 for t in all_tasks if not t["completed"] and t["due_date"] == today)

        activity_rows = conn.execute("""
            SELECT completed_at, COUNT(*) AS amount
            FROM tasks
            WHERE completed = 1 AND completed_at IS NOT NULL AND completed_at != ''
            GROUP BY completed_at
        """).fetchall()

    activity_counts = {r["completed_at"]: r["amount"] for r in activity_rows}
    start = date.today() - timedelta(days=364)
    start -= timedelta(days=start.weekday())
    weeks = []
    cursor = start
    while cursor <= date.today():
        week = []
        for _ in range(7):
            key = cursor.isoformat()
            count = activity_counts.get(key, 0)
            week.append({
                "date": key,
                "count": count,
                "level": 0 if count == 0 else 1 if count == 1 else 2 if count == 2 else 3 if count == 3 else 4
            })
            cursor += timedelta(days=1)
        weeks.append(week)

    active_days = sum(1 for n in activity_counts.values() if n > 0)
    completed_activity = sum(activity_counts.values())
    streak = 0
    day = date.today()
    if activity_counts.get(day.isoformat(), 0) == 0:
        day -= timedelta(days=1)
    while activity_counts.get(day.isoformat(), 0) > 0:
        streak += 1
        day -= timedelta(days=1)

    return render_template(
        "index.html", tasks=tasks, total=total, completed=completed,
        pending=pending, overdue=overdue, due_today=due_today,
        activity_weeks=weeks, active_days=active_days,
        completed_activity=completed_activity, streak=streak,
        today=today, search=search, status=status,
        priority_filter=priority_filter
    )


@app.route("/add", methods=["POST"])
def add_task():
    title = request.form.get("title", "").strip()
    if not title:
        flash("Please enter a task name.", "error")
        return redirect(url_for("home"))
    due_date = request.form.get("due_date", "").strip()
    priority = request.form.get("priority", "Medium")
    if priority not in ("Low", "Medium", "High"):
        priority = "Medium"
    description = request.form.get("description", "").strip()
    with get_db() as conn:
        conn.execute("""
            INSERT INTO tasks (title, description, due_date, priority, created_at)
            VALUES (?, ?, ?, ?, ?)
        """, (title, description, due_date, priority, date.today().isoformat()))
    flash("Task added successfully.", "success")
    return redirect(url_for("home"))


@app.route("/complete/<int:task_id>", methods=["POST"])
def complete_task(task_id):
    with get_db() as conn:
        task = conn.execute("SELECT completed FROM tasks WHERE id = ?", (task_id,)).fetchone()
        if task:
            if task["completed"]:
                conn.execute("UPDATE tasks SET completed = 0, completed_at = '' WHERE id = ?", (task_id,))
                flash("Task moved back to pending.", "success")
            else:
                conn.execute("UPDATE tasks SET completed = 1, completed_at = ? WHERE id = ?",
                             (date.today().isoformat(), task_id))
                flash("Great work! Task completed.", "success")
    return redirect(url_for("home"))


@app.route("/edit/<int:task_id>", methods=["POST"])
def edit_task(task_id):
    title = request.form.get("title", "").strip()
    if not title:
        flash("Task name cannot be empty.", "error")
        return redirect(url_for("home"))
    due_date = request.form.get("due_date", "").strip()
    priority = request.form.get("priority", "Medium")
    if priority not in ("Low", "Medium", "High"):
        priority = "Medium"
    description = request.form.get("description", "").strip()
    with get_db() as conn:
        conn.execute("""
            UPDATE tasks SET title = ?, description = ?, due_date = ?, priority = ?
            WHERE id = ?
        """, (title, description, due_date, priority, task_id))
    flash("Task updated.", "success")
    return redirect(url_for("home"))


@app.route("/delete/<int:task_id>", methods=["POST"])
def delete_task(task_id):
    with get_db() as conn:
        conn.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
    flash("Task deleted.", "success")
    return redirect(url_for("home"))


if __name__ == "__main__":
    create_table()
    app.run(host="0.0.0.0", port=5000, debug=True)
