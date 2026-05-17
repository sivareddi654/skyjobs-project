from flask import Flask, render_template, request, redirect, session
import sqlite3, time, os
import PyPDF2

app = Flask(__name__)
app.secret_key = "secret123"

UPLOAD_FOLDER = "uploads"
app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER

if not os.path.exists(UPLOAD_FOLDER):
    os.makedirs(UPLOAD_FOLDER)

# ================= DATABASE =================
def init_db():
    conn = sqlite3.connect("database.db")
    c = conn.cursor()

    c.execute("CREATE TABLE IF NOT EXISTS users (id INTEGER PRIMARY KEY, name TEXT, email TEXT, password TEXT)")

    c.execute("""
    CREATE TABLE IF NOT EXISTS jobs (
        id INTEGER PRIMARY KEY,
        title TEXT, skills TEXT, description TEXT,
        company TEXT, location TEXT,
        status TEXT DEFAULT 'pending'
    )
    """)

    c.execute("CREATE TABLE IF NOT EXISTS applications (id INTEGER PRIMARY KEY, user_email TEXT, job_id INTEGER)")

    c.execute("""
    CREATE TABLE IF NOT EXISTS messages (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        sender TEXT,
        receiver TEXT,
        message TEXT,
        status TEXT,
        time TEXT
    )
    """)

    conn.commit()
    conn.close()

init_db()

# ================= AI MATCH =================
def match_score(user_skills, job_skills):
    if not user_skills:
        return 0

    user = set(user_skills.lower().split(","))
    job = set(job_skills.lower().split(","))

    return round((len(user & job) / len(job)) * 100, 2) if job else 0

# ================= RESUME AI =================
def extract_text_from_pdf(path):
    text = ""
    with open(path, "rb") as f:
        reader = PyPDF2.PdfReader(f)
        for page in reader.pages:
            text += page.extract_text() or ""
    return text.lower()

def extract_skills(text):
    keywords = [
        "python","java","html","css","javascript",
        "flask","django","mysql","mongodb",
        "react","node","c++","machine learning"
    ]
    found = [k for k in keywords if k in text]
    return ",".join(found)

# ================= AI CHAT =================
def ai_reply(msg):
    msg = msg.lower()
    if "job" in msg:
        return "Check Jobs section 💼"
    elif "salary" in msg:
        return "Depends on role 💰"
    elif "hi" in msg or "hello" in msg:
        return "Hello 👋"
    else:
        return "HR will respond soon 😊"

# ================= ROUTES =================
@app.route("/")
def index():
    return render_template("index.html")

@app.route("/register", methods=["GET","POST"])
def register():
    if request.method == "POST":
        conn = sqlite3.connect("database.db")
        conn.execute("INSERT INTO users (name,email,password) VALUES (?,?,?)",
                     (request.form["name"], request.form["email"], request.form["password"]))
        conn.commit()
        conn.close()
        return redirect("/login")
    return render_template("register.html")

@app.route("/login", methods=["GET","POST"])
def login():
    if request.method == "POST":
        conn = sqlite3.connect("database.db")
        user = conn.execute("SELECT * FROM users WHERE email=? AND password=?",
                            (request.form["email"], request.form["password"])).fetchone()
        conn.close()

        if user:
            session["user"] = user[1]
            session["email"] = user[2]
            return redirect("/dashboard")

    return render_template("login.html")

# ================= DASHBOARD =================
@app.route("/dashboard")
def dashboard():
    if "user" not in session:
        return redirect("/login")

    return render_template("dashboard.html",
                           name=session["user"],
                           skills=session.get("skills",""))

# ================= RESUME UPLOAD =================
@app.route("/upload-resume", methods=["POST"])
def upload_resume():
    file = request.files["resume"]

    if file:
        path = os.path.join(app.config["UPLOAD_FOLDER"], file.filename)
        file.save(path)

        text = extract_text_from_pdf(path)
        skills = extract_skills(text)

        session["skills"] = skills

    return redirect("/jobs")

# ================= SAVE SKILLS =================
@app.route("/save-skills", methods=["POST"])
def save_skills():
    session["skills"] = request.form["skills"]
    return redirect("/jobs")

# ================= ADD JOB =================
@app.route("/add-job", methods=["GET","POST"])
def add_job():
    if request.method == "POST":
        conn = sqlite3.connect("database.db")
        conn.execute("""
        INSERT INTO jobs (title,skills,description,company,location)
        VALUES (?,?,?,?,?)
        """,(request.form["title"], request.form["skills"],
             request.form["description"], request.form["company"],
             request.form["location"]))
        conn.commit()
        conn.close()
        return redirect("/jobs")

    return render_template("add_job.html")

# ================= JOBS =================
@app.route("/jobs")
def jobs():
    conn = sqlite3.connect("database.db")

    jobs = conn.execute("SELECT * FROM jobs WHERE status='approved'").fetchall()

    applied_jobs = conn.execute("SELECT job_id FROM applications WHERE user_email=?",
                                (session.get("email"),)).fetchall()

    conn.close()

    applied_ids = [j[0] for j in applied_jobs]
    user_skills = session.get("skills", "")

    result = []

    for job in jobs:
        score = match_score(user_skills, job[2])
        is_applied = job[0] in applied_ids
        result.append((job, is_applied, score))

    result.sort(key=lambda x: x[2], reverse=True)

    return render_template("jobs.html", jobs=result)

# ================= APPLY =================
@app.route("/apply/<int:job_id>")
def apply(job_id):
    if "email" not in session:
        return redirect("/login")

    conn = sqlite3.connect("database.db")

    existing = conn.execute("SELECT * FROM applications WHERE user_email=? AND job_id=?",
                            (session["email"], job_id)).fetchone()

    if not existing:
        conn.execute("INSERT INTO applications (user_email,job_id) VALUES (?,?)",
                     (session["email"], job_id))
        conn.commit()

    conn.close()
    return render_template("success.html")

# ================= ADMIN =================
@app.route("/admin")
def admin():
    conn = sqlite3.connect("database.db")
    jobs = conn.execute("SELECT * FROM jobs").fetchall()
    conn.close()
    return render_template("admin.html", jobs=jobs)

@app.route("/approve/<int:id>")
def approve(id):
    conn = sqlite3.connect("database.db")
    conn.execute("UPDATE jobs SET status='approved' WHERE id=?", (id,))
    conn.commit()
    conn.close()
    return redirect("/admin")

@app.route("/reject/<int:id>")
def reject(id):
    conn = sqlite3.connect("database.db")
    conn.execute("DELETE FROM jobs WHERE id=?", (id,))
    conn.commit()
    conn.close()
    return redirect("/admin")

# ================= CHAT =================
@app.route("/chat/<receiver>", methods=["GET","POST"])
def chat(receiver):

    if "email" not in session:
        return redirect("/login")

    conn = sqlite3.connect("database.db")

    if request.method == "POST":
        msg = request.form["message"]

        conn.execute("""
        INSERT INTO messages (sender,receiver,message,status,time)
        VALUES (?,?,?,?,?)
        """,(session["email"], receiver, msg, "sent", time.strftime("%H:%M")))

        if receiver == "admin@gmail.com":
            reply = ai_reply(msg)
            conn.execute("""
            INSERT INTO messages (sender,receiver,message,status,time)
            VALUES (?,?,?,?,?)
            """,("admin@gmail.com", session["email"], reply, "seen", time.strftime("%H:%M")))

        conn.commit()

    messages = conn.execute("""
    SELECT sender,message,status,time FROM messages
    WHERE (sender=? AND receiver=?) OR (sender=? AND receiver=?)
    ORDER BY id
    """,(session["email"],receiver,receiver,session["email"])).fetchall()

    conn.execute("""
    UPDATE messages SET status='seen'
    WHERE receiver=? AND sender=?
    """,(session["email"],receiver))

    conn.commit()
    conn.close()

    return render_template("chat.html", messages=messages, receiver=receiver)

# ================= LOGOUT =================
@app.route("/logout")
def logout():
    session.clear()
    return redirect("/")

# ================= RUN =================
if __name__ == "__main__":
    app.run(debug=True)