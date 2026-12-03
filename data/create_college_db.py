"""Create the sample college database (data/college.db).

Run:  python data/create_college_db.py

The data is random but reproducible (fixed seed), so the evaluation
results are the same on every machine.
"""

import random
import sqlite3
from datetime import date, timedelta
from pathlib import Path

DB_PATH = Path(__file__).with_name("college.db")
random.seed(42)

SCHEMA = """
CREATE TABLE departments (
    dept_id     INTEGER PRIMARY KEY,
    dept_code   TEXT NOT NULL UNIQUE,      -- short code, e.g. 'CSE'
    dept_name   TEXT NOT NULL,             -- full name
    hod_name    TEXT NOT NULL,             -- head of department
    building    TEXT NOT NULL
);

CREATE TABLE faculty (
    faculty_id    INTEGER PRIMARY KEY,
    name          TEXT NOT NULL,
    dept_id       INTEGER NOT NULL REFERENCES departments(dept_id),
    designation   TEXT NOT NULL,           -- 'Professor', 'Associate Professor', 'Assistant Professor'
    email         TEXT NOT NULL,
    salary        INTEGER NOT NULL,        -- monthly salary in rupees
    joining_date  TEXT NOT NULL            -- YYYY-MM-DD
);

CREATE TABLE students (
    student_id      INTEGER PRIMARY KEY,
    roll_no         TEXT NOT NULL UNIQUE,
    name            TEXT NOT NULL,
    gender          TEXT NOT NULL,         -- 'Male' or 'Female'
    dept_id         INTEGER NOT NULL REFERENCES departments(dept_id),
    year            INTEGER NOT NULL,      -- year of study, 1 to 4
    section         TEXT NOT NULL,         -- 'A' or 'B'
    city            TEXT NOT NULL,
    email           TEXT NOT NULL,
    admission_date  TEXT NOT NULL,         -- YYYY-MM-DD
    cgpa            REAL NOT NULL          -- 0 to 10
);

CREATE TABLE courses (
    course_id    INTEGER PRIMARY KEY,
    course_code  TEXT NOT NULL UNIQUE,
    course_name  TEXT NOT NULL,
    dept_id      INTEGER NOT NULL REFERENCES departments(dept_id),
    semester     INTEGER NOT NULL,         -- 1 to 8
    credits      INTEGER NOT NULL,
    faculty_id   INTEGER NOT NULL REFERENCES faculty(faculty_id)
);

CREATE TABLE marks (
    mark_id         INTEGER PRIMARY KEY,
    student_id      INTEGER NOT NULL REFERENCES students(student_id),
    course_id       INTEGER NOT NULL REFERENCES courses(course_id),
    internal_marks  INTEGER NOT NULL,      -- out of 40
    external_marks  INTEGER NOT NULL,      -- out of 60
    total_marks     INTEGER NOT NULL,      -- out of 100
    grade           TEXT NOT NULL,         -- 'O','A+','A','B+','B','C','F' (F = fail, below 50)
    exam_year       INTEGER NOT NULL
);

CREATE TABLE attendance (
    attendance_id     INTEGER PRIMARY KEY,
    student_id        INTEGER NOT NULL REFERENCES students(student_id),
    course_id         INTEGER NOT NULL REFERENCES courses(course_id),
    total_classes     INTEGER NOT NULL,
    attended_classes  INTEGER NOT NULL
);
"""

DEPARTMENTS = [
    ("CSE", "Computer Science and Engineering", "Block A"),
    ("IT", "Information Technology", "Block A"),
    ("ECE", "Electronics and Communication Engineering", "Block B"),
    ("EEE", "Electrical and Electronics Engineering", "Block B"),
    ("MECH", "Mechanical Engineering", "Block C"),
    ("CIVIL", "Civil Engineering", "Block D"),
]

COURSES = {
    "CSE": ["Programming in C", "Data Structures", "Database Management Systems", "Operating Systems",
            "Computer Networks", "Machine Learning", "Compiler Design", "Cloud Computing"],
    "IT": ["Python Programming", "Object Oriented Programming", "Web Technology", "Software Engineering",
           "Data Mining", "Information Security", "Mobile App Development", "Big Data Analytics"],
    "ECE": ["Circuit Theory", "Electronic Devices", "Signals and Systems", "Digital Electronics",
            "Microprocessors", "Communication Systems", "VLSI Design", "Embedded Systems"],
    "EEE": ["Electric Circuits", "Electrical Machines I", "Electrical Machines II", "Power Systems",
            "Control Systems", "Power Electronics", "Renewable Energy Systems", "High Voltage Engineering"],
    "MECH": ["Engineering Mechanics", "Thermodynamics", "Fluid Mechanics", "Manufacturing Technology",
             "Machine Design", "Heat Transfer", "Automobile Engineering", "Robotics"],
    "CIVIL": ["Surveying", "Strength of Materials", "Structural Analysis", "Concrete Technology",
              "Geotechnical Engineering", "Transportation Engineering", "Environmental Engineering",
              "Design of Steel Structures"],
}

MALE = ["Arun", "Karthik", "Vignesh", "Suresh", "Prakash", "Rahul", "Dinesh", "Manoj", "Sathish", "Ajith",
        "Vijay", "Hari", "Gokul", "Naveen", "Praveen", "Ashwin", "Balaji", "Dhanush", "Mohan", "Rajesh",
        "Sanjay", "Tamil", "Vinoth", "Yuvan", "Kishore", "Lokesh", "Murali", "Pranav", "Sriram", "Tharun"]
FEMALE = ["Priya", "Divya", "Keerthana", "Lakshmi", "Meena", "Nandhini", "Pavithra", "Revathi", "Sangeetha",
          "Swathi", "Anitha", "Bhavani", "Deepika", "Gayathri", "Harini", "Janani", "Kavya", "Monisha",
          "Nisha", "Pooja", "Ramya", "Sowmya", "Thenmozhi", "Uma", "Vaishnavi", "Yamini", "Abinaya",
          "Dharani", "Indhu", "Shalini"]
INITIALS = list("ABDGKMNPRSTV")
CITIES = ["Chennai", "Coimbatore", "Madurai", "Tiruchirappalli", "Salem", "Tirunelveli", "Erode",
          "Vellore", "Thoothukudi", "Nagercoil", "Thanjavur", "Dindigul"]
DESIGNATIONS = [("Professor", 150000, 190000), ("Associate Professor", 100000, 140000),
                ("Assistant Professor", 55000, 90000)]


def person_name(gender):
    first = random.choice(MALE if gender == "Male" else FEMALE)
    return f"{first} {random.choice(INITIALS)}"


def random_date(start, end):
    return (start + timedelta(days=random.randint(0, (end - start).days))).isoformat()


def grade_for(total):
    for cutoff, g in [(91, "O"), (81, "A+"), (71, "A"), (61, "B+"), (56, "B"), (50, "C")]:
        if total >= cutoff:
            return g
    return "F"


def build(conn):
    conn.executescript(SCHEMA)
    cur = conn.cursor()

    # Departments + faculty
    faculty_by_dept = {}
    fid = 1
    for did, (code, name, building) in enumerate(DEPARTMENTS, start=1):
        staff = []
        for i in range(6):
            designation, lo, hi = DESIGNATIONS[0] if i == 0 else DESIGNATIONS[1] if i < 3 else DESIGNATIONS[2]
            fname = "Dr. " + person_name(random.choice(["Male", "Female"]))
            email = f"{fname.split()[1].lower()}.{code.lower()}{fid}@college.edu"
            cur.execute("INSERT INTO faculty VALUES (?,?,?,?,?,?,?)",
                        (fid, fname, did, designation, email, random.randrange(lo, hi, 500),
                         random_date(date(2005, 6, 1), date(2024, 6, 1))))
            staff.append((fid, fname))
            fid += 1
        faculty_by_dept[did] = staff
        hod = staff[0][1]  # the Professor is HOD
        cur.execute("INSERT INTO departments VALUES (?,?,?,?,?)", (did, code, name, hod, building))

    # Courses: 8 per department, one per semester
    courses_by_dept = {}
    cid = 1
    for did, (code, _, _) in enumerate(DEPARTMENTS, start=1):
        courses_by_dept[did] = []
        for sem, cname in enumerate(COURSES[code], start=1):
            teacher = random.choice(faculty_by_dept[did])[0]
            cur.execute("INSERT INTO courses VALUES (?,?,?,?,?,?,?)",
                        (cid, f"{code}{sem}0{cid % 10}", cname, did, sem, random.choice([3, 4]), teacher))
            courses_by_dept[did].append((cid, sem))
            cid += 1

    # Students: 12 per (department, year) => 288 students
    sid, mid, aid = 1, 1, 1
    for did, (code, _, _) in enumerate(DEPARTMENTS, start=1):
        for year in range(1, 5):
            batch = 2026 - year  # admission year
            for n in range(12):
                gender = random.choice(["Male", "Female"])
                name = person_name(gender)
                ability = random.gauss(70, 12)  # drives marks and attendance
                roll = f"{batch % 100}{code}{n + 1:03d}"
                cur.execute("INSERT INTO students VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                            (sid, roll, name, gender, did, year, "A" if n < 6 else "B",
                             random.choice(CITIES), f"{roll.lower()}@college.edu",
                             random_date(date(batch, 7, 1), date(batch, 8, 15)), 0.0))

                totals = []
                completed_sems = year * 2 - 1  # semesters finished so far
                for course_id, sem in courses_by_dept[did]:
                    if sem > completed_sems:
                        continue
                    internal = max(10, min(40, round(ability * 0.4 + random.gauss(0, 4))))
                    external = max(10, min(60, round(ability * 0.6 + random.gauss(0, 7))))
                    total = internal + external
                    totals.append(total)
                    cur.execute("INSERT INTO marks VALUES (?,?,?,?,?,?,?,?)",
                                (mid, sid, course_id, internal, external, total, grade_for(total),
                                 batch + (sem + 1) // 2))
                    mid += 1
                    held = random.randint(40, 50)
                    present = max(15, min(held, round(held * min(1.0, (ability + random.gauss(15, 8)) / 100))))
                    cur.execute("INSERT INTO attendance VALUES (?,?,?,?,?)", (aid, sid, course_id, held, present))
                    aid += 1

                cgpa = round(min(10.0, max(4.0, sum(totals) / len(totals) / 10 + 0.5)), 2)
                cur.execute("UPDATE students SET cgpa = ? WHERE student_id = ?", (cgpa, sid))
                sid += 1
    conn.commit()


if __name__ == "__main__":
    DB_PATH.unlink(missing_ok=True)
    with sqlite3.connect(DB_PATH) as conn:
        build(conn)
        for table in ["departments", "faculty", "students", "courses", "marks", "attendance"]:
            count = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            print(f"{table:12s} {count:5d} rows")
    print(f"Created {DB_PATH}")
