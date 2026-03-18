from flask import Flask, render_template, request, redirect, url_for, session
from functools import wraps
from datetime import datetime
import pymysql

app = Flask(__name__)
app.secret_key = 'smart-campus-secret-key-2024'

def get_connection():
    return pymysql.connect(
        host="localhost",
        user="root",
        password="820850",
        database="smartc"
    )

def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'user_id' not in session:
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated

def authority_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'user_id' not in session:
            return redirect(url_for('login'))
        if session.get('role') != 'authority':
            return redirect(url_for('lab_map') if session.get('role') == 'student' else url_for('repairer'))
        return f(*args, **kwargs)
    return decorated

def repairer_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'user_id' not in session:
            return redirect(url_for('login'))
        if session.get('role') != 'teacher':
            return redirect(url_for('admin') if session.get('role') == 'authority' else url_for('lab_map'))
        return f(*args, **kwargs)
    return decorated

@app.route('/')
def welcome():
    if 'user_id' in session:
        if session.get('role') == 'authority':
            return redirect(url_for('admin'))
        if session.get('role') == 'student':
            return redirect(url_for('choose_department'))
        if session.get('role') == 'teacher':
            return redirect(url_for('repairer'))
        return redirect(url_for('report'))
    return render_template('welcome.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'GET':
        if 'user_id' in session:
            role = session.get('role')
            if role == 'authority': return redirect(url_for('admin'))
            if role == 'student': return redirect(url_for('choose_department'))
            if role == 'teacher': return redirect(url_for('repairer'))
            return redirect(url_for('report'))
        role = request.args.get('role', 'student')
        return render_template('login.html', selected_role=role)

    selected_role = request.form.get('role', 'student')
    conn = get_connection()
    cursor = conn.cursor(pymysql.cursors.DictCursor)

    try:
        if selected_role == 'student':
            roll_no = request.form.get('roll_no')
            cursor.execute("SELECT id, name, roll_no, role FROM users WHERE roll_no = %s AND role = 'student'", (roll_no,))
        else:
            email = request.form.get('email')
            password = request.form.get('password')
            cursor.execute("SELECT id, name, email, role FROM users WHERE email = %s AND password = %s", (email, password))

        user = cursor.fetchone()
    except Exception as e:
        user = None
    finally:
        conn.close()

    if user:
        session['user_id'] = user['id']
        session['user_name'] = user['name']
        session['role'] = user['role']
        if user['role'] == 'authority':
            return redirect(url_for('admin'))
        if user['role'] == 'student':
            return redirect(url_for('lab_map'))
        if user['role'] == 'teacher':
            return redirect(url_for('repairer'))
        return redirect(url_for('report'))
    else:
        role = request.form.get('role', request.args.get('role', 'student'))
        err = 'Invalid roll number. Ensure roll_no column exists.' if role == 'student' else 'Invalid email or password'
        return render_template('login.html', error=err, selected_role=role)

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('welcome'))

@app.route('/choose-department')
@login_required
def choose_department():
    if session.get('role') != 'student':
        if session.get('role') == 'authority': return redirect(url_for('admin'))
        if session.get('role') == 'teacher': return redirect(url_for('repairer'))
        return redirect(url_for('report'))
    return render_template('choose_department.html', user=session.get('user_name'))

@app.route('/map')
@login_required
def lab_map():
    department = request.args.get('department', 'AIML')
    if department not in ('AIML', 'AIDS'):
        department = 'AIML'
    if session.get('role') != 'student':
        if session.get('role') == 'authority': return redirect(url_for('admin'))
        if session.get('role') == 'teacher': return redirect(url_for('repairer'))
        return redirect(url_for('report'))
    return render_template('lab_map.html', user=session.get('user_name'), role=session.get('role'), department=department)

@app.route('/report')
@login_required
def report():
    return render_template('index.html', user=session.get('user_name'), role=session.get('role'))

@app.route('/submit', methods=['POST'])
@login_required
def submit():
    title = request.form.get('title')
    description = request.form.get('description')
    category = request.form.get('category')
    location = request.form.get('location')
    department = request.form.get('department', '')
    lab_name = request.form.get('lab_name', '')
    pc_number = request.form.get('pc_number', 0)
    reported_by = session.get('user_id')

    conn = get_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(
            """INSERT INTO issues (title, description, category, department, lab_name, pc_number, location, reported_by, status)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, 'Submitted')""",
            (title, description, category, department or None, lab_name or None, pc_number or None, location, reported_by)
        )
    except Exception:
        cursor.execute(
            "INSERT INTO issues (title, description, category, location) VALUES (%s, %s, %s, %s)",
            (title, description, category, location)
        )
    conn.commit()
    conn.close()

    if session.get('role') == 'student':
        return redirect(url_for('choose_department'))
    return redirect(url_for('report'))

@app.route('/repairer')
@repairer_required
def repairer():
    conn = get_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("""
            SELECT i.id, i.title, i.description, i.category, i.department, i.lab_name, i.pc_number, i.location, i.status, i.created_at
            FROM issues i
            WHERE i.reported_by IS NOT NULL
            ORDER BY i.created_at DESC
        """)
    except Exception:
        cursor.execute("""
            SELECT id, title, description, category, NULL, NULL, NULL, location, status, created_at
            FROM issues
            ORDER BY created_at DESC
        """)
    issues = cursor.fetchall()
    conn.close()
    return render_template('repairer.html', issues=issues, user=session.get('user_name'))

@app.route('/repairer/update/<int:issue_id>', methods=['POST'])
@repairer_required
def repairer_update(issue_id):
    status = request.form.get('status')
    if status not in ('In Progress', 'Resolved'):
        return redirect(url_for('repairer'))
    conn = get_connection()
    cursor = conn.cursor()
    try:
        if status == 'Resolved':
            cursor.execute(
                "UPDATE issues SET status = %s, assigned_to = %s, solved_by = %s, resolved_at = %s WHERE id = %s",
                (status, session['user_id'], session['user_id'], datetime.now(), issue_id)
            )
            try:
                cursor.execute(
                    "UPDATE users SET teacher_score = COALESCE(teacher_score, 0) + 10 WHERE id = %s AND role = 'teacher'",
                    (session['user_id'],)
                )
            except Exception:
                pass
        else:
            cursor.execute(
                "UPDATE issues SET status = %s, assigned_to = %s WHERE id = %s",
                (status, session['user_id'], issue_id)
            )
    except Exception:
        cursor.execute("UPDATE issues SET status = %s WHERE id = %s", (status, issue_id))
    conn.commit()
    conn.close()
    return redirect(url_for('repairer'))

@app.route('/admin')
@authority_required
def admin():
    conn = get_connection()
    cursor = conn.cursor(pymysql.cursors.DictCursor)
    try:
        cursor.execute("""
            SELECT i.id, i.title, i.description, i.category, i.department, i.lab_name, i.pc_number, i.location, i.status,
                   i.created_at, i.resolved_at,
                   u1.name as reporter_name, u2.name as solved_by_name
            FROM issues i
            LEFT JOIN users u1 ON i.reported_by = u1.id
            LEFT JOIN users u2 ON i.solved_by = u2.id
            ORDER BY i.created_at DESC
        """)
        issues = cursor.fetchall()
    except Exception:
        cursor.execute("SELECT * FROM issues ORDER BY created_at DESC")
        rows = cursor.fetchall()
        issues = [{'id': r[0], 'title': r[1], 'description': r[2], 'category': r[3] if len(r) > 3 else '', 'department': None, 'lab_name': None, 'pc_number': None, 'location': r[4] if len(r) > 4 else '', 'status': r[5] if len(r) > 5 else 'Submitted', 'solved_by_name': None} for r in rows]

    try:
        cursor.execute("SELECT id, name, COALESCE(teacher_score, 0) as teacher_score FROM users WHERE role = 'teacher'")
        teachers = cursor.fetchall()
    except Exception:
        teachers = []
    conn.close()
    return render_template('admin.html', issues=issues, teachers=teachers, user=session.get('user_name'))

if __name__ == '__main__':
    app.run(debug=True)
