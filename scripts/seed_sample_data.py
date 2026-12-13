"""Populate realistic sample elections, candidates, voters, and historical votes for demo/testing."""

from __future__ import annotations

import secrets
import sys
from datetime import datetime, timedelta
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))

from app.config import Config
from app.db import create_connection
from app.security import hash_password


def main() -> int:
    conn = create_connection(Config)
    now = datetime.now().replace(microsecond=0)
    try:
        with conn.cursor() as cursor:
            # Ensure a default demo admin exists
            cursor.execute("SELECT id FROM admins WHERE username = %s", ("admin",))
            admin_row = cursor.fetchone()
            if not admin_row:
                cursor.execute(
                    "INSERT INTO admins (username, email, full_name, password_hash) VALUES (%s, %s, %s, %s)",
                    (
                        "admin",
                        "admin@securevote.local",
                        "Chief Election Officer",
                        hash_password("Admin@1234"),
                    ),
                )
                admin_id = cursor.lastrowid
                print("Created sample admin: username='admin', password='Admin@1234'")
            else:
                admin_id = admin_row["id"]

            # Sample voters (password: Voter@1234)
            sample_voters = [
                ("Aarav Sharma", "VOT-2026-001", "aarav.sharma@example.edu", "+91-9876543210"),
                ("Priya Nair", "VOT-2026-002", "priya.nair@example.edu", "+91-9876543211"),
                ("Rohan Kulkarni", "VOT-2026-003", "rohan.kulkarni@example.edu", "+91-9876543212"),
                ("Meera Iyer", "VOT-2026-004", "meera.iyer@example.edu", "+91-9876543213"),
                ("Kabir Mehta", "VOT-2026-005", "kabir.mehta@example.edu", "+91-9876543214"),
            ]
            voter_ids = []
            for full_name, voter_code, email, phone in sample_voters:
                cursor.execute("SELECT id FROM voters WHERE voter_id = %s", (voter_code,))
                row = cursor.fetchone()
                if not row:
                    cursor.execute(
                        """
                        INSERT INTO voters (full_name, voter_id, email, phone_number, password_hash, is_eligible)
                        VALUES (%s, %s, %s, %s, %s, 1)
                        """,
                        (full_name, voter_code, email, phone, hash_password("Voter@1234")),
                    )
                    voter_ids.append(cursor.lastrowid)
                else:
                    voter_ids.append(row["id"])
            print(f"Ensured {len(voter_ids)} sample voters (password: Voter@1234).")

            # Sample elections
            elections_spec = [
                {
                    "title": "Student Council Executive Election 2026",
                    "description": "Annual campus-wide election to select the Student Council President for 2026-2027.",
                    "voting_instructions": "Review each candidate's manifesto carefully. Select one candidate and confirm your ballot. You can only vote once.",
                    "start_date": now - timedelta(days=1),
                    "end_date": now + timedelta(days=7),
                    "is_active": 1,
                    "candidates": [
                        (
                            "CAND-SC-01",
                            "Ananya Deshmukh",
                            "Student Innovation Coalition",
                            "Focused on upgrading campus labs, 24/7 library access, and transparent student club funding.",
                        ),
                        (
                            "CAND-SC-02",
                            "Vikramaditya Rao",
                            "Campus Progress Alliance",
                            "Advocating for expanded internship placement drives, mental health resources, and green transit.",
                        ),
                        (
                            "CAND-SC-03",
                            "Neha Kapoor",
                            "Independent",
                            "Committed to open academic forums, hostel Wi-Fi modernization, and interdisciplinary hackathons.",
                        ),
                    ],
                },
                {
                    "title": "Engineering Society Board Election 2026",
                    "description": "Upcoming election for the Engineering & Innovation Society Chairperson.",
                    "voting_instructions": "Voting opens on the scheduled start date. Cast one ballot for your preferred chairperson.",
                    "start_date": now + timedelta(days=3),
                    "end_date": now + timedelta(days=10),
                    "is_active": 1,
                    "candidates": [
                        (
                            "CAND-ES-01",
                            "Siddharth Menon",
                            "Robotics & AI Guild",
                            "Expanding maker-space equipment grants and industry mentorship cohorts.",
                        ),
                        (
                            "CAND-ES-02",
                            "Divya Krishnan",
                            "Open Source Collective",
                            "Promoting collaborative software engineering workshops and annual national symposia.",
                        ),
                    ],
                },
                {
                    "title": "Campus Sustainability Committee Referendum",
                    "description": "Completed election to appoint the Lead Coordinator for Campus Sustainability Initiatives.",
                    "voting_instructions": "This election has closed and official results are published.",
                    "start_date": now - timedelta(days=14),
                    "end_date": now - timedelta(days=2),
                    "is_active": 0,
                    "candidates": [
                        (
                            "CAND-CS-01",
                            "Ishaan Verma",
                            "Green Campus Initiative",
                            "Led solar microgrid feasibility research and zero-plastic cafeteria transition.",
                        ),
                        (
                            "CAND-CS-02",
                            "Tara Chatterjee",
                            "EcoFuture Forum",
                            "Championed campus rainwater harvesting and student-led recycling audits.",
                        ),
                        (
                            "CAND-CS-03",
                            "Devansh Joshi",
                            "Independent",
                            "Proposed bicycle-sharing stations and paperless administrative workflows.",
                        ),
                    ],
                },
            ]

            closed_election_id = None
            closed_candidate_ids = []

            for spec in elections_spec:
                cursor.execute("SELECT id FROM elections WHERE title = %s", (spec["title"],))
                el_row = cursor.fetchone()
                if not el_row:
                    cursor.execute(
                        """
                        INSERT INTO elections (title, description, voting_instructions, start_date, end_date, is_active, created_by)
                        VALUES (%s, %s, %s, %s, %s, %s, %s)
                        """,
                        (
                            spec["title"],
                            spec["description"],
                            spec["voting_instructions"],
                            spec["start_date"].strftime("%Y-%m-%d %H:%M:%S"),
                            spec["end_date"].strftime("%Y-%m-%d %H:%M:%S"),
                            spec["is_active"],
                            admin_id,
                        ),
                    )
                    el_id = cursor.lastrowid
                else:
                    el_id = el_row["id"]

                cand_ids = []
                for code, cname, party, desc in spec["candidates"]:
                    cursor.execute(
                        "SELECT id FROM candidates WHERE election_id = %s AND candidate_code = %s",
                        (el_id, code),
                    )
                    c_row = cursor.fetchone()
                    if not c_row:
                        cursor.execute(
                            """
                            INSERT INTO candidates (candidate_code, election_id, full_name, party_name, description)
                            VALUES (%s, %s, %s, %s, %s)
                            """,
                            (code, el_id, cname, party, desc),
                        )
                        cand_ids.append(cursor.lastrowid)
                    else:
                        cand_ids.append(c_row["id"])

                if spec["title"] == "Campus Sustainability Committee Referendum":
                    closed_election_id = el_id
                    closed_candidate_ids = cand_ids

            # Seed sample closed-election votes so the Results Dashboard is immediately rich
            if closed_election_id and closed_candidate_ids:
                distribution = [0, 1, 0, 1]  # 2 votes cand 0, 2 votes cand 1, or let's vary: [0, 0, 1, 2]
                distribution = [0, 0, 1, 2]
                for idx, v_id in enumerate(voter_ids[:4]):
                    cursor.execute(
                        "SELECT id FROM vote_receipts WHERE election_id = %s AND voter_id = %s",
                        (closed_election_id, v_id),
                    )
                    if not cursor.fetchone():
                        ref = f"SV-{now.strftime('%Y%m%d')}-{secrets.token_hex(5).upper()}"
                        cursor.execute(
                            "INSERT INTO vote_receipts (election_id, voter_id, reference_number) VALUES (%s, %s, %s)",
                            (closed_election_id, v_id, ref),
                        )
                        chosen_cand = closed_candidate_ids[distribution[idx]]
                        cursor.execute(
                            "INSERT INTO votes (election_id, candidate_id) VALUES (%s, %s)",
                            (closed_election_id, chosen_cand),
                        )

        conn.commit()
        print("Sample data seeded successfully.")
    finally:
        conn.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
