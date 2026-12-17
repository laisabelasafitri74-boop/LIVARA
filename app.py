import os
import sqlite3
from functools import wraps
from pathlib import Path
from flask import Flask, render_template, request, redirect, url_for, flash, session, g, abort
from werkzeug.security import generate_password_hash, check_password_hash
from flask_wtf.csrf import CSRFProtect

APP_DIR = Path(__file__).resolve().parent
DB_PATH = os.environ.get("DATABASE_PATH", str(APP_DIR / "data" / "livara.db"))
Path(DB_PATH).parent.mkdir(parents=True, exist_ok=True)
app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY")
if not app.config["SECRET_KEY"]:
    raise RuntimeError("SECRET_KEY belum diatur. Salin .env.example menjadi .env dan isi SECRET_KEY.")
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["SESSION_COOKIE_SECURE"] = os.environ.get("COOKIE_SECURE", "0") == "1"
app.config["PERMANENT_SESSION_LIFETIME"] = 1800
app.config["SESSION_REFRESH_EACH_REQUEST"] = True
csrf = CSRFProtect(app)

@app.after_request
def add_security_headers(response):
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    response.headers["Content-Security-Policy"] = "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; script-src 'self'; object-src 'none'; base-uri 'self'; frame-ancestors 'none'"
    if session.get("user_id"):
        response.headers["Cache-Control"] = "no-store"
    return response

def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db

@app.teardown_appcontext
def close_db(_error=None):
    db = g.pop("db", None)
    if db is not None: db.close()

def init_db():
    db = get_db()
    db.executescript("""
    CREATE TABLE IF NOT EXISTS users (id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT NOT NULL UNIQUE, password_hash TEXT NOT NULL, role TEXT NOT NULL CHECK(role IN ('admin','peternak')));
    CREATE TABLE IF NOT EXISTS kandang (id INTEGER PRIMARY KEY AUTOINCREMENT, nama TEXT NOT NULL, lokasi TEXT NOT NULL, kapasitas INTEGER NOT NULL CHECK(kapasitas > 0), keterangan TEXT DEFAULT '');
    CREATE TABLE IF NOT EXISTS pertumbuhan (id INTEGER PRIMARY KEY AUTOINCREMENT, kode_ternak TEXT NOT NULL, tanggal TEXT NOT NULL, berat REAL NOT NULL CHECK(berat > 0), catatan TEXT DEFAULT '');
    CREATE TABLE IF NOT EXISTS kelahiran (id INTEGER PRIMARY KEY AUTOINCREMENT, kode_induk TEXT NOT NULL, tanggal TEXT NOT NULL, jumlah_anak INTEGER NOT NULL CHECK(jumlah_anak > 0), keterangan TEXT DEFAULT '');
    CREATE TABLE IF NOT EXISTS penjualan (id INTEGER PRIMARY KEY AUTOINCREMENT, tanggal TEXT NOT NULL, jenis_ternak TEXT NOT NULL, jumlah INTEGER NOT NULL CHECK(jumlah > 0), harga_total REAL NOT NULL CHECK(harga_total >= 0), pembeli TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS kesehatan (id INTEGER PRIMARY KEY AUTOINCREMENT, kode_ternak TEXT NOT NULL, tanggal TEXT NOT NULL, jenis_pemeriksaan TEXT NOT NULL, tindakan TEXT NOT NULL, catatan TEXT DEFAULT '');
    CREATE TABLE IF NOT EXISTS stok_pakan (id INTEGER PRIMARY KEY AUTOINCREMENT, nama_pakan TEXT NOT NULL, tanggal TEXT NOT NULL, jenis_transaksi TEXT NOT NULL CHECK(jenis_transaksi IN ('Masuk','Keluar')), jumlah REAL NOT NULL CHECK(jumlah > 0), satuan TEXT NOT NULL, keterangan TEXT DEFAULT '');
    CREATE TABLE IF NOT EXISTS pengeluaran (id INTEGER PRIMARY KEY AUTOINCREMENT, tanggal TEXT NOT NULL, kategori TEXT NOT NULL, deskripsi TEXT NOT NULL, jumlah REAL NOT NULL CHECK(jumlah > 0));
    """)
    if not db.execute("SELECT id FROM users LIMIT 1").fetchone():
        admin_password = os.environ.get("ADMIN_PASSWORD", "")
        farmer_password = os.environ.get("FARMER_PASSWORD", "")
        if len(admin_password) < 12 or len(farmer_password) < 12:
            raise RuntimeError("ADMIN_PASSWORD dan FARMER_PASSWORD wajib diatur melalui .env dengan minimal 12 karakter sebelum database pertama kali dibuat.")
        db.execute("INSERT INTO users(username,password_hash,role) VALUES(?,?,?)", ("admin", generate_password_hash(admin_password), "admin"))
        db.execute("INSERT INTO users(username,password_hash,role) VALUES(?,?,?)", ("peternak", generate_password_hash(farmer_password), "peternak"))
    db.commit()

@app.before_request
def prepare(): init_db()

def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("user_id"): return redirect(url_for("login"))
        return view(*args, **kwargs)
    return wrapped

def admin_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("user_id"): return redirect(url_for("login"))
        if session.get("role") != "admin": abort(403)
        return view(*args, **kwargs)
    return wrapped

@app.errorhandler(403)
def forbidden(_error): return render_template("403.html"), 403
@app.route("/health")
def health():
    return {"status": "ok"}, 200

@app.route("/")
def index(): return redirect(url_for("dashboard" if session.get("user_id") else "login"))
@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username=request.form.get("username", "").strip(); password=request.form.get("password", "")
        user=get_db().execute("SELECT * FROM users WHERE username=?", (username,)).fetchone()
        if user and check_password_hash(user["password_hash"], password):
            session.clear(); session["user_id"]=user["id"]; session["username"]=user["username"]; session["role"]=user["role"]
            flash("Login berhasil. Selamat datang di LIVARA!", "success")
            return redirect(url_for("dashboard"))
        flash("Username atau password salah.", "error")
    return render_template("login.html")
@app.route("/logout", methods=["POST"])
@login_required
def logout(): session.clear(); return redirect(url_for("login"))

MODULES = {
 "kandang":{"title":"Manajemen Kandang","fields":[("nama","Nama kandang","text"),("lokasi","Lokasi","text"),("kapasitas","Kapasitas","number"),("keterangan","Keterangan","text")]},
 "pertumbuhan":{"title":"Monitoring Pertumbuhan","fields":[("kode_ternak","Kode ternak","text"),("tanggal","Tanggal pengukuran","date"),("berat","Berat (kg)","number"),("catatan","Catatan","text")]},
 "kelahiran":{"title":"Manajemen Kelahiran","fields":[("kode_induk","Kode induk","text"),("tanggal","Tanggal lahir","date"),("jumlah_anak","Jumlah anak","number"),("keterangan","Keterangan","text")]},
 "penjualan":{"title":"Manajemen Penjualan","fields":[("tanggal","Tanggal penjualan","date"),("jenis_ternak","Jenis ternak","text"),("jumlah","Jumlah","number"),("harga_total","Total harga (Rp)","number"),("pembeli","Nama pembeli","text")]},
 "kesehatan":{"title":"Manajemen Kesehatan Ternak","fields":[("kode_ternak","Kode ternak","text"),("tanggal","Tanggal pemeriksaan","date"),("jenis_pemeriksaan","Jenis pemeriksaan","text"),("tindakan","Tindakan / obat","text"),("catatan","Catatan","text")]},
 "stok_pakan":{"title":"Manajemen Stok Pakan","fields":[("nama_pakan","Nama pakan","text"),("tanggal","Tanggal transaksi","date"),("jenis_transaksi","Jenis transaksi","select:Masuk,Keluar"),("jumlah","Jumlah","number"),("satuan","Satuan (kg/karung)","text"),("keterangan","Keterangan","text")]},
 "pengeluaran":{"title":"Pengeluaran Operasional","fields":[("tanggal","Tanggal","date"),("kategori","Kategori","text"),("deskripsi","Deskripsi","text"),("jumlah","Jumlah pengeluaran (Rp)","number")]}
}

def clean_value(field, value):
    value=value.strip()
    if field in ("kapasitas","jumlah","jumlah_anak"): return int(value)
    if field in ("berat","harga_total"): return float(value)
    if field == "jumlah" and value: return float(value)
    return value

def form_values(cfg):
    vals=[]
    for name, label, kind in cfg["fields"]:
        raw=request.form.get(name, "").strip()
        if not raw: raise ValueError(f"{label} wajib diisi.")
        if name in ("kapasitas","jumlah","jumlah_anak") and int(raw)<=0: raise ValueError(f"{label} harus lebih dari 0.")
        if name in ("berat","harga_total") and float(raw)<0: raise ValueError(f"{label} tidak boleh negatif.")
        if name == "jumlah" and float(raw)<=0: raise ValueError("Jumlah harus lebih dari 0.")
        if name == "jenis_transaksi" and raw not in ("Masuk","Keluar"): raise ValueError("Jenis transaksi pakan tidak valid.")
        vals.append(clean_value(name, raw))
    return vals

@app.route("/dashboard")
@login_required
def dashboard():
    db=get_db()
    stats={"kandang":db.execute("SELECT COUNT(*) FROM kandang").fetchone()[0],"pertumbuhan":db.execute("SELECT COUNT(*) FROM pertumbuhan").fetchone()[0],"kelahiran":db.execute("SELECT COALESCE(SUM(jumlah_anak),0) FROM kelahiran").fetchone()[0],"penjualan":db.execute("SELECT COUNT(*) FROM penjualan").fetchone()[0],"kesehatan":db.execute("SELECT COUNT(*) FROM kesehatan").fetchone()[0]}
    return render_template("dashboard.html",stats=stats)

@app.route("/data/<module>",methods=["GET","POST"])
@login_required
def data_list(module):
    if module not in MODULES: abort(404)
    cfg=MODULES[module]; db=get_db()
    if request.method=="POST":
        if session.get("role")!="admin": abort(403)
        try:
            vals=form_values(cfg)
            if module=="stok_pakan" and vals[2]=="Keluar":
                current=db.execute("SELECT COALESCE(SUM(CASE WHEN jenis_transaksi='Masuk' THEN jumlah ELSE -jumlah END),0) FROM stok_pakan WHERE lower(nama_pakan)=lower(?)",(vals[0],)).fetchone()[0]
                if vals[3]>current: raise ValueError(f"Stok {vals[0]} tidak cukup. Stok tersedia: {current:g} {vals[4]}.")
            cols=[f[0] for f in cfg["fields"]]; marks=",".join("?" for _ in cols)
            db.execute(f"INSERT INTO {module} ({','.join(cols)}) VALUES ({marks})",vals); db.commit(); flash("Data berhasil ditambahkan.","success")
        except (ValueError,TypeError,sqlite3.IntegrityError) as e: flash(str(e) or "Periksa kembali data yang diisi.","error")
        return redirect(url_for("data_list",module=module))
    rows=db.execute(f"SELECT * FROM {module} ORDER BY id DESC").fetchall()
    stock_summary=[]
    if module=="stok_pakan":
        stock_summary=db.execute("SELECT nama_pakan, satuan, SUM(CASE WHEN jenis_transaksi='Masuk' THEN jumlah ELSE -jumlah END) AS stok FROM stok_pakan GROUP BY lower(nama_pakan), satuan ORDER BY nama_pakan").fetchall()
    return render_template("data.html",module=module,cfg=cfg,rows=rows,stock_summary=stock_summary)

@app.route("/data/<module>/<int:item_id>/edit",methods=["GET","POST"])
@admin_required
def edit_item(module,item_id):
    if module not in MODULES: abort(404)
    cfg=MODULES[module]; db=get_db(); row=db.execute(f"SELECT * FROM {module} WHERE id=?",(item_id,)).fetchone()
    if not row: abort(404)
    if request.method=="POST":
        try:
            vals=form_values(cfg); cols=[f[0] for f in cfg["fields"]]
            if module=="stok_pakan" and vals[2]=="Keluar":
                current=db.execute("SELECT COALESCE(SUM(CASE WHEN jenis_transaksi='Masuk' THEN jumlah ELSE -jumlah END),0) FROM stok_pakan WHERE lower(nama_pakan)=lower(?) AND id<>?",(vals[0],item_id)).fetchone()[0]
                if vals[3]>current: raise ValueError(f"Stok tidak cukup untuk transaksi ini. Stok tersedia: {current:g} {vals[4]}.")
            db.execute(f"UPDATE {module} SET {','.join(c+'=?' for c in cols)} WHERE id=?",vals+[item_id]); db.commit(); flash("Data berhasil diperbarui.","success")
            return redirect(url_for("data_list",module=module))
        except (ValueError,TypeError,sqlite3.IntegrityError) as e: flash(str(e) or "Periksa kembali data.","error")
    return render_template("edit.html",module=module,cfg=cfg,row=row)

@app.route("/data/<module>/<int:item_id>/delete",methods=["POST"])
@admin_required
def delete_item(module,item_id):
    if module not in MODULES: abort(404)
    db=get_db(); db.execute(f"DELETE FROM {module} WHERE id=?",(item_id,)); db.commit(); flash("Data berhasil dihapus.","success")
    return redirect(url_for("data_list",module=module))

@app.route("/grafik-pertumbuhan")
@login_required
def grafik_pertumbuhan():
    rows=get_db().execute("SELECT kode_ternak,tanggal,berat FROM pertumbuhan ORDER BY tanggal,id").fetchall()
    max_weight=max([r['berat'] for r in rows],default=1) or 1
    chart=[dict(kode=r['kode_ternak'],tanggal=r['tanggal'],berat=r['berat'],tinggi=max(5,round(r['berat']/max_weight*100))) for r in rows[-20:]]
    return render_template("growth.html",chart=chart)

@app.route("/laporan-keuangan")
@login_required
def laporan_keuangan():
    db=get_db(); income=db.execute("SELECT COALESCE(SUM(harga_total),0) FROM penjualan").fetchone()[0]; expense=db.execute("SELECT COALESCE(SUM(jumlah),0) FROM pengeluaran").fetchone()[0]
    sales=db.execute("SELECT * FROM penjualan ORDER BY tanggal DESC,id DESC").fetchall(); expenses=db.execute("SELECT * FROM pengeluaran ORDER BY tanggal DESC,id DESC").fetchall()
    return render_template("finance.html",income=income,expense=expense,balance=income-expense,sales=sales,expenses=expenses)

@app.route("/users",methods=["GET","POST"])
@admin_required
def users():
    db=get_db()
    if request.method=="POST":
        username=request.form.get("username","").strip(); password=request.form.get("password",""); role=request.form.get("role","")
        if not username or len(username)>64 or len(password)<12 or len(password)>256 or role not in ("admin","peternak"): flash("Isi data dengan benar. Username maksimal 64 karakter dan password 12–256 karakter.","error")
        else:
            try: db.execute("INSERT INTO users(username,password_hash,role) VALUES(?,?,?)",(username,generate_password_hash(password),role)); db.commit(); flash("Pengguna berhasil ditambahkan.","success")
            except sqlite3.IntegrityError: flash("Username sudah digunakan.","error")
    rows=db.execute("SELECT id,username,role FROM users ORDER BY id").fetchall(); return render_template("users.html",users=rows)

if __name__=="__main__": app.run(host="0.0.0.0",port=int(os.environ.get("PORT","5000")),debug=False)
