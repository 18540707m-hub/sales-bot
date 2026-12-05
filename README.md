# Alleluia Sales Bot

An outbound sales assistant for Alleluia's stylometry product, starting with business prospects in the United States and New York.

## First milestone

This repository starts with a small FastAPI service for a lead list and a call-readiness check. It records the basis for contacting a prospect, honors do-not-call requests, and limits prepared calls to weekday business hours in the prospect's time zone. It does **not** place calls or record audio yet.

AI-generated voice calls to consumers have consent requirements under federal law. New York telemarketing rules also require timely caller, seller, purpose, product, recording, and opt-out disclosures for covered calls. The service therefore requires a recorded permission basis before preparing an outbound call and treats consumer leads more strictly. The business-outreach review flag is an internal workflow check, not a legal determination.

## Run locally

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn salesbot.app:app --reload
```

Open `http://127.0.0.1:8000/docs` for the API interface.

The SQLite database is created at `data/salesbot.sqlite3` by default. Set `SALESBOT_DB_PATH` to change the location.

## Initial endpoints

- `GET /` — service status
- `GET /leads` — list saved leads
- `POST /leads` — add a lead and the contact-permission basis
- `POST /leads/{lead_id}/suppress` — record a do-not-call request
- `POST /leads/{lead_id}/call-preview` — check eligibility and return the transparent opening script; this does not dial

## Planned next step

Choose a phone/voice provider and connect the live call loop, call status webhooks, human handoff, and a tested opt-out path. Keep provider credentials in deployment secrets, never in this repository.
