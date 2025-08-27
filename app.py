from flask import Flask, render_template, request, redirect, url_for, session
import pandas as pd
import joblib
import sqlite3
import hashlib

app = Flask(__name__)
app.secret_key = 'supersecretkey'  # wajib untuk session

# Load model
model = joblib.load('model/model_rekomendasi_smk.pkl')

# Fungsi konversi nilai akademik ke label 1-4
def konversi_nilai(nilai):
    if nilai >= 90:
        return 4
    elif nilai >= 80:
        return 3
    elif nilai >= 70:
        return 2
    else:
        return 1

# Fungsi konversi total skor minat ke label 1-4
def konversi_minat(total):
    if 13 <= total <= 15:
        return 4    
    elif 10 <= total <= 12:
        return 3
    elif 8 <= total <= 9:
        return 2
    else:
        return 1

# Koneksi database SQLite
def get_db_connection():
    conn = sqlite3.connect('database.db')
    conn.row_factory = sqlite3.Row
    return conn

# Route utama diarahkan ke login
@app.route('/')
def home():
    return redirect(url_for('login'))

# Halaman input nilai akademik
@app.route('/index', methods=['GET', 'POST'])
def index():
    if request.method == 'POST':
        mat = int(request.form['mat'])
        tik = int(request.form['tik'])
        seni = int(request.form['seni'])
        bindo = int(request.form['bindo'])

        # Simpan nilai asli di session untuk dashboard admin
        session['mat_asli'] = mat
        session['tik_asli'] = tik
        session['seni_asli'] = seni
        session['bindo_asli'] = bindo

        # Simpan nilai konversi untuk prediksi
        session['mat'] = konversi_nilai(mat)
        session['tik'] = konversi_nilai(tik)
        session['seni'] = konversi_nilai(seni)
        session['bindo'] = konversi_nilai(bindo)

        return redirect(url_for('tes_minat'))
    return render_template('index.html')

# Halaman tes minat
@app.route('/tes_minat', methods=['GET', 'POST'])
def tes_minat():
    if request.method == 'POST':
        # Ambil jawaban tes minat (5 soal per jurusan)
        tkr_score = sum(int(request.form[f'tkr{i}']) for i in range(1, 6))
        tkj_score = sum(int(request.form[f'tkj{i}']) for i in range(1, 6))
        mm_score  = sum(int(request.form[f'mm{i}'])  for i in range(1, 6))
        ap_score  = sum(int(request.form[f'ap{i}'])  for i in range(1, 6))

        # Konversi total skor minat ke label 1-4
        tkr_label = konversi_minat(tkr_score)
        tkj_label = konversi_minat(tkj_score)
        mm_label  = konversi_minat(mm_score)
        ap_label  = konversi_minat(ap_score)

        # Ambil nilai akademik yang sudah dikonversi
        mat_label = session.get('mat')
        tik_label = session.get('tik')
        seni_label = session.get('seni')
        bindo_label = session.get('bindo')

        # Susun DataFrame sesuai kolom saat model dilatih
        score = pd.DataFrame({
            'Score_TKR': [tkr_label + mat_label],
            'Score_TKJ': [tkj_label + tik_label],
            'Score_MM':  [mm_label + seni_label],
            'Score_AP':  [ap_label + bindo_label]
        })

        # Prediksi jurusan
        pred = model.predict(score)[0]

        # Ambil nilai asli untuk dashboard admin
        mat_asli = session.get('mat_asli')
        tik_asli = session.get('tik_asli')
        seni_asli = session.get('seni_asli')
        bindo_asli = session.get('bindo_asli')

        # Simpan ke database
        user_id = session.get('user_id')
        username = session.get('username')
        conn = get_db_connection()
        conn.execute('''
            INSERT INTO requests (user_id, username, mat, tik, seni, bindo, hasil)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        ''', (user_id, username, mat_asli, tik_asli, seni_asli, bindo_asli, pred))
        conn.commit()
        conn.close()

        return render_template('hasil.html', jurusan=pred)

    return render_template('tes_minat.html')


# Register user
@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        hashed = hashlib.sha256(password.encode()).hexdigest()

        conn = get_db_connection()
        try:
            conn.execute("INSERT INTO users (username, password, role) VALUES (?, ?, ?)",
                         (username, hashed, 'user'))
            conn.commit()
        except sqlite3.IntegrityError:
            return "Username sudah dipakai!"
        finally:
            conn.close()

        return redirect(url_for('login'))

    return render_template('register.html')

# Login
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        hashed_input = hashlib.sha256(password.encode()).hexdigest()

        conn = get_db_connection()
        user = conn.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
        conn.close()

        if user and hashed_input == user['password']:
            session['user_id'] = user['id']
            session['username'] = user['username']
            session['role'] = user['role']

            if user['role'] == 'admin':
                return redirect(url_for('admin_dashboard'))
            else:
                return redirect(url_for('index'))
        else:
            return "Login gagal, username/password salah!"

    return render_template('login.html')

# Logout
@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))

# Halaman dashboard admin
@app.route('/admin/dashboard')
def admin_dashboard():
    if 'role' not in session or session['role'] != 'admin':
        return redirect(url_for('login'))

    conn = get_db_connection()
    users = conn.execute("SELECT * FROM users").fetchall()
    requests = conn.execute("SELECT * FROM requests").fetchall()
    conn.close()

    total_users = len(users)
    total_requests = len(requests)

    return render_template('admin_dashboard.html',
                           username=session['username'],
                           users=users,
                           requests=requests,
                           total_users=total_users,
                           total_requests=total_requests)

# Halaman detail data siswa
@app.route('/admin/users')
def admin_users():
    if 'role' not in session or session['role'] != 'admin':
        return redirect(url_for('login'))

    conn = get_db_connection()
    users = conn.execute("SELECT * FROM users").fetchall()
    conn.close()
    return render_template('admin_users.html', users=users, username=session['username'])

# Halaman detail data request
@app.route('/admin/requests')
def admin_requests():
    if 'role' not in session or session['role'] != 'admin':
        return redirect(url_for('login'))

    conn = get_db_connection()
    requests = conn.execute("SELECT * FROM requests").fetchall()
    conn.close()
    return render_template('admin_requests.html', requests=requests, username=session['username'])


if __name__ == '__main__':
    app.run(debug=True)
