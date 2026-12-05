from __future__ import annotations

import os
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

DB_PATH = Path(os.environ.get("SALESBOT_DB_PATH", "data/salesbot.sqlite3"))
DB_PATH.parent.mkdir(parents=True, exist_ok=True)

app = FastAPI(
    title="Alleluia Sales Bot",
    description="Lead management and outbound-call readiness checks.",
    version="0.1.0",
)


def connect() -> sqlite3.Connection:
    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row
    return connection


def initialize_database() -> None:
    with connect() as db:
        db.execute(
            """
            CREATE TABLE IF NOT EXISTS leads (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                company TEXT NOT NULL,
                phone TEXT NOT NULL,
                email TEXT,
                contact_type TEXT NOT NULL,
                timezone TEXT NOT NULL,
                permission_basis TEXT NOT NULL,
                permission_evidence TEXT,
                do_not_call INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL
            )
            """
        )


initialize_database()


class LeadInput(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    company: str = Field(min_length=1, max_length=200)
    phone: str = Field(min_length=5, max_length=40)
    email: str | None = Field(default=None, max_length=254)
    contact_type: Literal["business", "consumer"]
    timezone: str = "America/New_York"
    permission_basis: Literal[
        "none",
        "callback_request",
        "written_consent",
        "reviewed_business_outreach",
    ] = "none"
    permission_evidence: str | None = Field(default=None, max_length=1000)


class Lead(BaseModel):
    id: int
    name: str
    company: str
    phone: str
    email: str | None
    contact_type: str
    timezone: str
    permission_basis: str
    permission_evidence: str | None
    do_not_call: bool
    created_at: str


def row_to_lead(row: sqlite3.Row) -> Lead:
    values = dict(row)
    values["do_not_call"] = bool(values["do_not_call"])
    return Lead(**values)


def load_lead(lead_id: int) -> Lead:
    with connect() as db:
        row = db.execute("SELECT * FROM leads WHERE id = ?", (lead_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Lead not found")
    return row_to_lead(row)


@app.get("/")
def status() -> dict[str, str]:
    return {"service": "Alleluia Sales Bot", "status": "ready", "dialing": "not configured"}


@app.get("/leads", response_model=list[Lead])
def list_leads() -> list[Lead]:
    with connect() as db:
        rows = db.execute("SELECT * FROM leads ORDER BY id DESC").fetchall()
    return [row_to_lead(row) for row in rows]


@app.post("/leads", response_model=Lead, status_code=201)
def create_lead(payload: LeadInput) -> Lead:
    if payload.permission_basis != "none" and not payload.permission_evidence:
        raise HTTPException(
            status_code=422,
            detail="Add a note describing the request, consent, or business-outreach review.",
        )
    try:
        ZoneInfo(payload.timezone)
    except ZoneInfoNotFoundError as exc:
        raise HTTPException(status_code=422, detail="Use a valid IANA time zone.") from exc

    created_at = datetime.now(ZoneInfo("UTC")).isoformat()
    with connect() as db:
        cursor = db.execute(
            """
            INSERT INTO leads (
                name, company, phone, email, contact_type, timezone,
                permission_basis, permission_evidence, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                payload.name.strip(),
                payload.company.strip(),
                payload.phone.strip(),
                payload.email,
                payload.contact_type,
                payload.timezone,
                payload.permission_basis,
                payload.permission_evidence,
                created_at,
            ),
        )
        lead_id = cursor.lastrowid
    return load_lead(int(lead_id))


@app.post("/leads/{lead_id}/suppress", response_model=Lead)
def suppress_lead(lead_id: int) -> Lead:
    with connect() as db:
        cursor = db.execute(
            "UPDATE leads SET do_not_call = 1 WHERE id = ?",
            (lead_id,),
        )
        if cursor.rowcount == 0:
            raise HTTPException(status_code=404, detail="Lead not found")
    return load_lead(lead_id)


@app.post("/leads/{lead_id}/call-preview")
def call_preview(lead_id: int) -> dict[str, object]:
    lead = load_lead(lead_id)

    if lead.do_not_call:
        return {"eligible": False, "reason": "This lead is on the do-not-call list."}

    if lead.permission_basis == "none" or not lead.permission_evidence:
        return {"eligible": False, "reason": "No documented contact-permission basis is on file."}

    if lead.contact_type == "consumer" and lead.permission_basis not in {
        "callback_request",
        "written_consent",
    }:
        return {
            "eligible": False,
            "reason": "Consumer calls require a documented callback request or written consent in this prototype.",
        }

    if (
        lead.contact_type == "business"
        and lead.permission_basis == "reviewed_business_outreach"
        and not lead.permission_evidence
    ):
        return {"eligible": False, "reason": "Business outreach review evidence is missing."}

    local_now = datetime.now(ZoneInfo(lead.timezone))
    if local_now.weekday() >= 5 or not (9 <= local_now.hour < 17):
        return {
            "eligible": False,
            "reason": "The default calling window is weekdays, 9:00 a.m.–5:00 p.m. in the lead's time zone.",
        }

    return {
        "eligible": True,
        "reason": "The lead passed this prototype's contact, suppression, and calling-window checks.",
        "opening_script": (
            f"Hi, I'm an AI calling assistant for Alleluia. I'm calling about "
            f"stylometry for teams at {lead.company}. Is this a good time for a brief explanation? "
            "If you'd prefer no further calls, tell me and I'll record that request."
        ),
        "dialing": "not configured",
    }
