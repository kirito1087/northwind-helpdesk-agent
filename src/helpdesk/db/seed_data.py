"""Demo data for the SQLite fallback, mirroring db/seed.sql.

Fictional company, fictional people. The Postgres path loads db/seed.sql through
docker compose; the fallback path inserts these rows at startup so a checkout
with no database still has an employee to look up and a ticket to read.
"""

EMPLOYEES = [
    ("arjun.mehta@northwind.example", "Arjun Mehta", "Platform Engineering", "Software Engineer II",
     "priya.raghavan@northwind.example", "Pune, IN", "2024-07-15", "full-time"),
    ("priya.raghavan@northwind.example", "Priya Raghavan", "Platform Engineering", "Engineering Manager",
     "vikram.rao@northwind.example", "Pune, IN", "2021-02-01", "full-time"),
    ("vikram.rao@northwind.example", "Vikram Rao", "Platform Engineering", "Director of Engineering",
     None, "Bengaluru, IN", "2019-05-20", "full-time"),
    ("sara.iyer@northwind.example", "Sara Iyer", "People Operations", "HR Business Partner",
     "vikram.rao@northwind.example", "Pune, IN", "2022-11-07", "full-time"),
    ("daniel.osei@northwind.example", "Daniel Osei", "IT Service Desk", "IT Support Specialist",
     "priya.raghavan@northwind.example", "Pune, IN", "2023-03-13", "full-time"),
    ("mei.lin@northwind.example", "Mei Lin", "Data Platform", "Data Engineer",
     "priya.raghavan@northwind.example", "Remote, SG", "2025-01-06", "full-time"),
]

ASSETS = [
    ("NW-LT-1042", "laptop", "ThinkPad T14 Gen 5", "arjun.mehta@northwind.example", "2024-07-15"),
    ("NW-LT-1043", "laptop", "MacBook Pro 14 M3", "priya.raghavan@northwind.example", "2023-09-01"),
    ("NW-MN-2210", "monitor", "Dell U2723QE", "arjun.mehta@northwind.example", "2024-07-20"),
    ("NW-LT-1051", "laptop", "ThinkPad T14 Gen 5", "daniel.osei@northwind.example", "2023-03-13"),
]

TICKETS = [
    ("arjun.mehta@northwind.example", "Monitor flickers on wake", "hardware", "low",
     "External monitor drops signal for ~2s after sleep.", "resolved"),
    ("mei.lin@northwind.example", "VPN drops every 10 minutes", "network", "normal",
     "Client reconnects automatically but drops mid-call.", "open"),
]

ACKS = [
    ("arjun.mehta@northwind.example", "security-and-acceptable-use", "2026-01-08"),
    ("arjun.mehta@northwind.example", "leave-and-time-off", "2026-01-08"),
    ("mei.lin@northwind.example", "security-and-acceptable-use", "2026-01-09"),
]

CATEGORIES = ["hardware", "software", "network", "access", "payroll", "hr", "facilities", "other"]
PRIORITIES = ["low", "normal", "high", "urgent"]
STATUSES = ["open", "in_progress", "resolved", "closed"]
