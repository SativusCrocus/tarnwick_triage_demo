# Tarnwick Climate Services — AI Sales Inbox Triage & Estimator Routing

An end-to-end AI automation prototype built for **Tarnwick Climate Services** (commercial HVAC installation & maintenance, Leeds HQ) to eliminate lost sales enquiries, cut response times from **2–3 days to under 5 minutes**, and route every genuine lead to the right estimator.

---

## The Problem

Tarnwick's shared Microsoft 365 sales mailbox receives roughly **60 emails per day**, of which only **8–10/day (~45/week)** are genuine new enquiries. The remaining ~85% is supplier marketing, existing customer service calls, tender alerts, and job applications. Because estimators spend most of their week on site visits and rarely use Microsoft Teams, enquiries currently wait **2–3 days** for a reply—and some are missed completely.

## What's in This Repository

| File | Description |
| :--- | :--- |
| [`tarnwick_triage_demo.html`](./tarnwick_triage_demo.html) (`index.html`) | **Interactive browser prototype** (works offline). Test the AI triage pipeline on 12 realistic Yorkshire HVAC messages or enter your own custom enquiry. |
| [`tarnwick_triage_engine.py`](./tarnwick_triage_engine.py) | **Zero-dependency Python 3 engine** implementing multi-channel classification, UK postcode Haversine distance from Leeds (60-mile cutoff), estimator routing, OOH-safe acknowledgements, SMS alerts, and 14 automated tests. |
| [`tarnwick_n8n_workflow.json`](./tarnwick_n8n_workflow.json) | **Importable n8n workflow** connecting Microsoft 365 shared mailbox + website webhook → LLM JSON classifier → 60-mile radius router → Job Management System API + Outlook acknowledgement + Twilio SMS alert. |
| [`Tarnwick_Client_Proposal.pdf`](./Tarnwick_Client_Proposal.pdf) | **Executive 2-page client proposal** prepared for Sales Director Callum Hughes covering ROI, routing rules, guardrails, assumptions, and a 2-week shadow-mode rollout. |

---

## Architecture & Routing Logic

```mermaid
flowchart LR
    A[M365 Shared Mailbox<br/>Website Form<br/>Reception Phone Form] --> B[Normalise Payload]
    B --> C[AI Classifier &<br/>JSON Extractor]
    C --> D{Category?}
    D -->|Marketing / CVs / Tenders| E[Auto-File / Archive]
    D -->|Existing Customer Service| F[Forward to Service Desk<br/>+ Reassuring Ack]
    D -->|Genuine New Enquiry| G{Within 60 mi<br/>of Leeds LS1?}
    G -->|No >60 mi| H[Polite Out-of-Area Decline]
    G -->|Yes / Missing PC| I{Value & Discipline}
    I -->|Under £5,000| J[Jo Parfitt<br/>Small Works]
    I -->|Air Conditioning ≥£5k| K[Dana Whitlock<br/>AC Estimator]
    I -->|Ventilation / Heating / D&B| L[Marek Zielinski<br/>Lead Estimator]
    I -->|Ambiguous / Conf <75%| M[Callum Hughes<br/>Human Review]
    J & K & L & M --> N[Log in Job Mgmt System<br/>Send <1hr OOH-Safe Ack<br/>SMS + Mobile Email Alert]
```

### Routing Matrix

| Incoming Message Type | Rule / Signal | Assigned Owner | Automated Action |
| :--- | :--- | :--- | :--- |
| **Small Works (<£5,000)** | Within 60 mi of Leeds; single split, minor install, or budget <£5k | **Jo Parfitt** | JMS lead + <1hr ack + SMS & mobile email |
| **Air Conditioning (≥£5,000)** | Within 60 mi of Leeds; VRF, split systems, server room cooling | **Dana Whitlock** | JMS lead + <1hr ack + SMS & mobile email |
| **Ventilation, Heating & D&B** | Within 60 mi of Leeds; AHU, boilers, ductwork, heat pumps, D&B | **Marek Zielinski** | JMS lead + <1hr ack + SMS & mobile email |
| **Out of Area (>60 miles)** | UK postcode >60 miles from Leeds LS1 | **Auto-Declined** | Polite out-of-area decline email |
| **Existing Customer Service** | Contract ref, fault code, breakdown on existing unit | **Service Desk** | Instant forward + reassuring acknowledgement |
| **Ambiguous / Low Confidence (<75%)** | Missing postcode, unclear scope, or unstated scale | **Callum Hughes** | Safe ack requesting missing info + review flag |
| **Noise (Marketing / CVs / Tenders)** | Supplier promos, job applications, tender portals | **Auto-Filed** | Archived / moved to Tenders or HR folder |

---

## Quick Start

### 1. Run the Interactive Demo
Open `tarnwick_triage_demo.html` directly in any browser (no build step or server required), or enable **GitHub Pages** on `main` (root) to host `index.html` live.

### 2. Run the Python Engine & Automated Tests
```bash
# Run all 14 routing, 60-mile radius, and OOH SLA verification tests
python3 tarnwick_triage_engine.py --test

# Process the 12 sample messages and print the triage summary
python3 tarnwick_triage_engine.py

# Export structured JSON decisions & Job Management System payloads
python3 tarnwick_triage_engine.py --json
```

### 3. Inspect the n8n Workflow
Import `tarnwick_n8n_workflow.json` into any n8n instance (`Workflows → Import from File`) to review the full production node graph.

---

## Key Guardrails & Assumptions

- **24/7 Safe Acknowledgements (No Promised Visit Times):** Out-of-hours messages receive an acknowledgement within minutes stating that the team will review on the next working day—never promising a visit date or survey time.
- **Mobile-First Estimator Alerts:** Because Dana and Marek are rarely at a desk and seldom use Teams, assignments trigger concise SMS + mobile email alerts with a 4-hour escalation watchdog to Callum Hughes.
- **Human-in-the-Loop Safety:** Missing postcodes or confidence scores below 75% route to Callum Hughes rather than risking a false out-of-area decline.
- **Production Next Steps:** Connect live Microsoft 365 Graph API, live UK postcode geocoding (`postcodes.io`), and Tarnwick's job management system API; run **Week 1 in shadow mode** on ~45 real enquiries before enabling live customer replies in **Week 2**.

---

*Built by [Sulaiman Balogun](https://github.com/SativusCrocus) · [LinkedIn](https://www.linkedin.com/in/sulaiman-balogun-208557175/)*
