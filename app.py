"""
app.py - Main Flask Application for Online Doctor Appointment System
Handles all routes, database logic, and session management.
"""

from flask import Flask, render_template, request, redirect, url_for, session, flash
import sqlite3
import hashlib
import uuid

app = Flask(__name__)
app.secret_key = 'medcare_secret_key_2024'

DATABASE = 'database.db'

# ─── DB Helpers ──────────────────────────────────────────────────────────────

def get_db():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn

def hash_password(password):
    return hashlib.sha256(password.encode()).hexdigest()

def init_db():
    conn = get_db()
    c = conn.cursor()

    c.execute('''CREATE TABLE IF NOT EXISTS patients (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL, email TEXT UNIQUE NOT NULL,
        password TEXT NOT NULL, phone TEXT, age INTEGER, gender TEXT)''')

    c.execute('''CREATE TABLE IF NOT EXISTS doctors (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL, specialization TEXT NOT NULL,
        experience INTEGER, contact TEXT, availability TEXT)''')

    c.execute('''CREATE TABLE IF NOT EXISTS appointments (
        id TEXT PRIMARY KEY, patient_id INTEGER NOT NULL,
        doctor_id INTEGER NOT NULL, date TEXT NOT NULL,
        time TEXT NOT NULL, status TEXT DEFAULT 'Booked',
        FOREIGN KEY (patient_id) REFERENCES patients(id),
        FOREIGN KEY (doctor_id) REFERENCES doctors(id))''')

    c.execute('''CREATE TABLE IF NOT EXISTS admin (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE NOT NULL, password TEXT NOT NULL)''')

    # Default admin: username=admin, password=admin123
    c.execute("INSERT OR IGNORE INTO admin (username, password) VALUES (?,?)",
              ('admin', hash_password('admin123')))

    # Sample doctors
    doctors = [
        ('Dr. Priya Sharma',  'Cardiology',       12, '9876543210', 'Mon-Fri 9AM-5PM'),
        ('Dr. Rahul Mehta',   'Neurology',         8, '9876543211', 'Mon-Wed 10AM-4PM'),
        ('Dr. Anita Desai',   'Pediatrics',       15, '9876543212', 'Tue-Sat 8AM-3PM'),
        ('Dr. Vikram Nair',   'Orthopedics',      10, '9876543213', 'Mon-Fri 11AM-6PM'),
        ('Dr. Sneha Iyer',    'Dermatology',       6, '9876543214', 'Wed-Sun 9AM-5PM'),
        ('Dr. Arun Patel',    'General Medicine', 20, '9876543215', 'Daily 8AM-8PM'),
    ]
    c.executemany(
        "INSERT OR IGNORE INTO doctors (name,specialization,experience,contact,availability) VALUES (?,?,?,?,?)",
        doctors)

    conn.commit()
    conn.close()

# ─── Home ─────────────────────────────────────────────────────────────────────

@app.route('/')
def index():
    conn = get_db()
    doctors = conn.execute('SELECT * FROM doctors LIMIT 3').fetchall()
    conn.close()
    return render_template('index.html', doctors=doctors)

# ─── Patient Auth ─────────────────────────────────────────────────────────────

@app.route('/register', methods=['GET','POST'])
def register():
    if request.method == 'POST':
        name     = request.form['name'].strip()
        email    = request.form['email'].strip()
        password = request.form['password']
        phone    = request.form['phone'].strip()
        age      = request.form['age']
        gender   = request.form['gender']

        if not all([name, email, password, phone, age, gender]):
            flash('All fields are required.', 'error')
            return render_template('register.html')

        conn = get_db()
        if conn.execute('SELECT id FROM patients WHERE email=?', (email,)).fetchone():
            flash('Email already registered. Please login.', 'error')
            conn.close()
            return render_template('register.html')

        conn.execute(
            'INSERT INTO patients (name,email,password,phone,age,gender) VALUES (?,?,?,?,?,?)',
            (name, email, hash_password(password), phone, age, gender))
        conn.commit(); conn.close()
        flash('Registration successful! Please login.', 'success')
        return redirect(url_for('login'))
    return render_template('register.html')


@app.route('/login', methods=['GET','POST'])
def login():
    if request.method == 'POST':
        email    = request.form['email'].strip()
        password = request.form['password']
        conn = get_db()
        p = conn.execute('SELECT * FROM patients WHERE email=? AND password=?',
                         (email, hash_password(password))).fetchone()
        conn.close()
        if p:
            session['patient_id']   = p['id']
            session['patient_name'] = p['name']
            session['role']         = 'patient'
            flash(f'Welcome back, {p["name"]}!', 'success')
            return redirect(url_for('patient_dashboard'))
        flash('Invalid email or password.', 'error')
    return render_template('login.html')


@app.route('/logout')
def logout():
    session.clear()
    flash('Logged out successfully.', 'success')
    return redirect(url_for('index'))

# ─── Patient Features ─────────────────────────────────────────────────────────

@app.route('/dashboard')
def patient_dashboard():
    if 'patient_id' not in session:
        flash('Please login to continue.', 'error')
        return redirect(url_for('login'))
    conn = get_db()
    appointments = conn.execute('''
        SELECT a.id, a.date, a.time, a.status,
               d.name AS doctor_name, d.specialization
        FROM appointments a JOIN doctors d ON a.doctor_id=d.id
        WHERE a.patient_id=? ORDER BY a.date DESC''',
        (session['patient_id'],)).fetchall()
    conn.close()
    return render_template('dashboard.html', appointments=appointments)


@app.route('/doctors')
def doctors():
    conn = get_db()
    all_doctors = conn.execute('SELECT * FROM doctors').fetchall()
    conn.close()
    return render_template('doctors.html', doctors=all_doctors)


@app.route('/book/<int:doctor_id>', methods=['GET','POST'])
def book_appointment(doctor_id):
    if 'patient_id' not in session:
        flash('Please login to book.', 'error')
        return redirect(url_for('login'))
    conn = get_db()
    doctor = conn.execute('SELECT * FROM doctors WHERE id=?', (doctor_id,)).fetchone()
    if not doctor:
        flash('Doctor not found.', 'error')
        conn.close()
        return redirect(url_for('doctors'))

    if request.method == 'POST':
        date = request.form['date']
        time = request.form['time']
        if not date or not time:
            flash('Please select date and time.', 'error')
            conn.close()
            return render_template('book_appointment.html', doctor=doctor)

        # Prevent double booking
        if conn.execute(
            "SELECT id FROM appointments WHERE doctor_id=? AND date=? AND time=? AND status!='Cancelled'",
            (doctor_id, date, time)).fetchone():
            flash('Time slot already booked. Choose another.', 'error')
            conn.close()
            return render_template('book_appointment.html', doctor=doctor)

        appt_id = 'APT' + str(uuid.uuid4()).replace('-','').upper()[:8]
        conn.execute(
            "INSERT INTO appointments (id,patient_id,doctor_id,date,time,status) VALUES (?,?,?,?,?,'Booked')",
            (appt_id, session['patient_id'], doctor_id, date, time))
        conn.commit(); conn.close()
        flash(f'Appointment booked! Your ID: {appt_id}', 'success')
        return redirect(url_for('patient_dashboard'))

    conn.close()
    slots = [f"{h if h<=12 else h-12}:{m} {'AM' if h<12 else 'PM'}"
             for h in range(9,17) for m in ['00','30']]
    return render_template('book_appointment.html', doctor=doctor, time_slots=slots)


@app.route('/cancel/<appt_id>')
def cancel_appointment(appt_id):
    if 'patient_id' not in session:
        return redirect(url_for('login'))
    conn = get_db()
    conn.execute("UPDATE appointments SET status='Cancelled' WHERE id=? AND patient_id=?",
                 (appt_id, session['patient_id']))
    conn.commit(); conn.close()
    flash('Appointment cancelled.', 'success')
    return redirect(url_for('patient_dashboard'))

# ─── Admin Auth ───────────────────────────────────────────────────────────────

@app.route('/admin/login', methods=['GET','POST'])
def admin_login():
    if request.method == 'POST':
        username = request.form['username'].strip()
        password = request.form['password']
        conn = get_db()
        admin = conn.execute('SELECT * FROM admin WHERE username=? AND password=?',
                             (username, hash_password(password))).fetchone()
        conn.close()
        if admin:
            session['admin_id']   = admin['id']
            session['admin_name'] = admin['username']
            session['role']       = 'admin'
            return redirect(url_for('admin_dashboard'))
        flash('Invalid admin credentials.', 'error')
    return render_template('admin_login.html')

# ─── Admin Features ───────────────────────────────────────────────────────────

@app.route('/admin/dashboard')
def admin_dashboard():
    if session.get('role') != 'admin':
        return redirect(url_for('admin_login'))
    conn = get_db()
    stats = {
        'patients':     conn.execute('SELECT COUNT(*) FROM patients').fetchone()[0],
        'doctors':      conn.execute('SELECT COUNT(*) FROM doctors').fetchone()[0],
        'appointments': conn.execute('SELECT COUNT(*) FROM appointments').fetchone()[0],
        'booked':       conn.execute("SELECT COUNT(*) FROM appointments WHERE status='Booked'").fetchone()[0],
    }
    conn.close()
    return render_template('admin_dashboard.html', stats=stats)


@app.route('/admin/doctors')
def admin_doctors():
    if session.get('role') != 'admin': return redirect(url_for('admin_login'))
    conn = get_db()
    docs = conn.execute('SELECT * FROM doctors').fetchall()
    conn.close()
    return render_template('admin_doctors.html', doctors=docs)


@app.route('/admin/add_doctor', methods=['GET','POST'])
def add_doctor():
    if session.get('role') != 'admin': return redirect(url_for('admin_login'))
    if request.method == 'POST':
        conn = get_db()
        conn.execute(
            'INSERT INTO doctors (name,specialization,experience,contact,availability) VALUES (?,?,?,?,?)',
            (request.form['name'], request.form['specialization'],
             request.form['experience'], request.form['contact'], request.form['availability']))
        conn.commit(); conn.close()
        flash('Doctor added successfully.', 'success')
        return redirect(url_for('admin_doctors'))
    return render_template('add_doctor.html')


@app.route('/admin/edit_doctor/<int:doctor_id>', methods=['GET','POST'])
def edit_doctor(doctor_id):
    if session.get('role') != 'admin': return redirect(url_for('admin_login'))
    conn = get_db()
    doctor = conn.execute('SELECT * FROM doctors WHERE id=?', (doctor_id,)).fetchone()
    if request.method == 'POST':
        conn.execute(
            'UPDATE doctors SET name=?,specialization=?,experience=?,contact=?,availability=? WHERE id=?',
            (request.form['name'], request.form['specialization'], request.form['experience'],
             request.form['contact'], request.form['availability'], doctor_id))
        conn.commit(); conn.close()
        flash('Doctor updated.', 'success')
        return redirect(url_for('admin_doctors'))
    conn.close()
    return render_template('edit_doctor.html', doctor=doctor)


@app.route('/admin/delete_doctor/<int:doctor_id>')
def delete_doctor(doctor_id):
    if session.get('role') != 'admin': return redirect(url_for('admin_login'))
    conn = get_db(); conn.execute('DELETE FROM doctors WHERE id=?', (doctor_id,))
    conn.commit(); conn.close()
    flash('Doctor deleted.', 'success')
    return redirect(url_for('admin_doctors'))


@app.route('/admin/patients')
def admin_patients():
    if session.get('role') != 'admin': return redirect(url_for('admin_login'))
    conn = get_db()
    patients = conn.execute('SELECT id,name,email,phone,age,gender FROM patients').fetchall()
    conn.close()
    return render_template('admin_patients.html', patients=patients)


@app.route('/admin/appointments')
def admin_appointments():
    if session.get('role') != 'admin': return redirect(url_for('admin_login'))
    conn = get_db()
    appts = conn.execute('''
        SELECT a.id, a.date, a.time, a.status,
               p.name AS patient_name, d.name AS doctor_name, d.specialization
        FROM appointments a
        JOIN patients p ON a.patient_id=p.id
        JOIN doctors  d ON a.doctor_id=d.id
        ORDER BY a.date DESC''').fetchall()
    conn.close()
    return render_template('admin_appointments.html', appointments=appts)


@app.route('/admin/update_status/<appt_id>/<status>')
def update_status(appt_id, status):
    if session.get('role') != 'admin': return redirect(url_for('admin_login'))
    if status in ['Booked','Completed','Cancelled']:
        conn = get_db()
        conn.execute('UPDATE appointments SET status=? WHERE id=?', (status, appt_id))
        conn.commit(); conn.close()
        flash(f'Status updated to {status}.', 'success')
    return redirect(url_for('admin_appointments'))


if __name__ == '__main__':
    init_db()
    app.run(debug=True)