"""Create sample files for testing the "Upload my own" feature.

Run:  python samples/create_samples.py

Creates three files in this folder, each a different domain from the college
database, to show the system works on ANY schema:

  hospital.db     SQLite database: departments, doctors, patients, appointments
  shop_sales.xlsx Excel workbook, 3 sheets: customers, products, orders
  employees.csv   Single CSV table of company employees
"""

import random
import sqlite3
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

HERE = Path(__file__).parent
random.seed(7)

FIRST = ["Arun", "Priya", "Karthik", "Divya", "Suresh", "Lakshmi", "Vijay", "Meena", "Rahul", "Kavya",
         "Mohan", "Swathi", "Ganesh", "Anitha", "Ravi", "Deepa", "Senthil", "Nisha", "Bala", "Revathi"]
LAST = ["Kumar", "Raj", "Krishnan", "Murugan", "Subramani", "Natarajan", "Pandian", "Selvam"]
CITIES = ["Chennai", "Coimbatore", "Madurai", "Trichy", "Salem", "Tirunelveli", "Erode", "Vellore"]


def name():
    return f"{random.choice(FIRST)} {random.choice(LAST)}"


def day(start: date, end: date) -> str:
    return (start + timedelta(days=random.randint(0, (end - start).days))).isoformat()


# ---------------- 1. hospital.db ----------------
def make_hospital():
    path = HERE / "hospital.db"
    path.unlink(missing_ok=True)
    conn = sqlite3.connect(path)
    conn.executescript("""
    CREATE TABLE departments (dept_id INTEGER PRIMARY KEY, name TEXT NOT NULL, floor INTEGER NOT NULL);
    CREATE TABLE doctors (
        doctor_id INTEGER PRIMARY KEY, name TEXT NOT NULL,
        dept_id INTEGER NOT NULL REFERENCES departments(dept_id),
        experience_years INTEGER NOT NULL, consultation_fee INTEGER NOT NULL);
    CREATE TABLE patients (
        patient_id INTEGER PRIMARY KEY, name TEXT NOT NULL, gender TEXT NOT NULL,
        age INTEGER NOT NULL, city TEXT NOT NULL, blood_group TEXT NOT NULL);
    CREATE TABLE appointments (
        appointment_id INTEGER PRIMARY KEY,
        patient_id INTEGER NOT NULL REFERENCES patients(patient_id),
        doctor_id INTEGER NOT NULL REFERENCES doctors(doctor_id),
        appointment_date TEXT NOT NULL,          -- YYYY-MM-DD
        status TEXT NOT NULL,                    -- 'Completed', 'Cancelled', 'No-show'
        bill_amount INTEGER NOT NULL);
    """)
    depts = [("Cardiology", 2), ("Orthopedics", 3), ("Pediatrics", 1), ("Neurology", 4), ("General Medicine", 1)]
    conn.executemany("INSERT INTO departments VALUES (?,?,?)", [(i + 1, n, f) for i, (n, f) in enumerate(depts)])
    doctors = []
    for d in range(1, 16):
        exp = random.randint(2, 30)
        doctors.append((d, "Dr. " + name(), (d - 1) % 5 + 1, exp, 300 + exp * 25 + random.choice([0, 100, 200])))
    conn.executemany("INSERT INTO doctors VALUES (?,?,?,?,?)", doctors)
    patients = [(p, name(), random.choice(["Male", "Female"]), random.randint(1, 85), random.choice(CITIES),
                 random.choice(["A+", "A-", "B+", "B-", "O+", "O-", "AB+"])) for p in range(1, 201)]
    conn.executemany("INSERT INTO patients VALUES (?,?,?,?,?,?)", patients)
    appts = []
    for a in range(1, 601):
        doc = random.choice(doctors)
        status = random.choices(["Completed", "Cancelled", "No-show"], [80, 12, 8])[0]
        bill = doc[4] + random.randint(0, 2000) if status == "Completed" else 0
        appts.append((a, random.randint(1, 200), doc[0], day(date(2025, 1, 1), date(2026, 11, 30)), status, bill))
    conn.executemany("INSERT INTO appointments VALUES (?,?,?,?,?,?)", appts)
    conn.commit()
    conn.close()
    return path


# ---------------- 2. shop_sales.xlsx ----------------
def make_shop():
    path = HERE / "shop_sales.xlsx"
    customers = pd.DataFrame({
        "Customer ID": range(1, 81),
        "Customer Name": [name() for _ in range(80)],
        "City": [random.choice(CITIES) for _ in range(80)],
        "Joined On": [day(date(2023, 1, 1), date(2025, 12, 31)) for _ in range(80)],
    })
    items = [("Basmati Rice 5kg", "Groceries", 650), ("Sunflower Oil 1L", "Groceries", 180),
             ("Filter Coffee 500g", "Groceries", 320), ("Cotton Saree", "Clothing", 1800),
             ("Men's Veshti", "Clothing", 650), ("Kids T-Shirt", "Clothing", 350),
             ("Mixer Grinder", "Appliances", 3200), ("Ceiling Fan", "Appliances", 2400),
             ("LED Bulb Pack", "Appliances", 450), ("Steel Tiffin Box", "Kitchen", 550),
             ("Pressure Cooker 5L", "Kitchen", 1900), ("Dosa Tawa", "Kitchen", 780)]
    products = pd.DataFrame({
        "Product ID": range(1, len(items) + 1),
        "Product Name": [i[0] for i in items],
        "Category": [i[1] for i in items],
        "Unit Price": [i[2] for i in items],
    })
    rows = []
    for o in range(1, 401):
        pid = random.randint(1, len(items))
        qty = random.randint(1, 5)
        rows.append((o, random.randint(1, 80), pid, qty, qty * items[pid - 1][2],
                     day(date(2025, 1, 1), date(2026, 11, 30)),
                     random.choice(["Cash", "UPI", "Card"])))
    orders = pd.DataFrame(rows, columns=["Order ID", "Customer ID", "Product ID", "Quantity", "Total Amount",
                                         "Order Date", "Payment Mode"])
    with pd.ExcelWriter(path) as xl:
        customers.to_excel(xl, sheet_name="Customers", index=False)
        products.to_excel(xl, sheet_name="Products", index=False)
        orders.to_excel(xl, sheet_name="Orders", index=False)
    return path


# ---------------- 3. employees.csv ----------------
def make_employees():
    path = HERE / "employees.csv"
    depts = {"Engineering": (45000, 150000), "Sales": (30000, 90000), "HR": (30000, 80000),
             "Finance": (40000, 120000), "Support": (25000, 60000)}
    rows = []
    for e in range(1, 121):
        dept = random.choice(list(depts))
        lo, hi = depts[dept]
        rows.append({"Emp ID": f"E{e:03d}", "Name": name(), "Department": dept,
                     "Designation": random.choice(["Junior", "Senior", "Lead", "Manager"]),
                     "City": random.choice(CITIES), "Monthly Salary": random.randrange(lo, hi, 1000),
                     "Joining Date": day(date(2015, 1, 1), date(2026, 6, 30)),
                     "Performance Rating": random.choice([1, 2, 3, 3, 4, 4, 4, 5, 5])})
    pd.DataFrame(rows).to_csv(path, index=False)
    return path


if __name__ == "__main__":
    for make in (make_hospital, make_shop, make_employees):
        p = make()
        print(f"Created {p.name:16s} {p.stat().st_size / 1024:6.1f} KB")
