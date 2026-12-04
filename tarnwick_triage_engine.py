#!/usr/bin/env python3
"""
Tarnwick Climate Services — AI Sales Inbox Triage & Estimator Routing Engine
===========================================================================
Zero-dependency Python 3 prototype demonstrating:
  1. Multi-channel ingestion (Microsoft 365 shared sales mailbox, website form, reception phone notes)
  2. Noise vs. genuine enquiry classification (marketing, existing service desk, tenders, job apps)
  3. Structured extraction (contact, company, UK postcode, discipline, estimated value band, urgency)
  4. Real Haversine distance check against Tarnwick's 60-mile Leeds (LS1) service radius
  5. Deterministic routing to Dana Whitlock (AC), Marek Zielinski (Ventilation/Heating/D&B),
     Jo Parfitt (Small Works <£5k), Callum Hughes (Human Review), or Service Desk
  6. 1-hour acknowledgement email generator (24/7 safe: never promises a visit time)
  7. Mobile-first SMS + Email alert payloads for field estimators & Job Management System sync

Run:
    python3 tarnwick_triage_engine.py            # Process all 12 sample messages & print report
    python3 tarnwick_triage_engine.py --json     # Output structured JSON results
    python3 tarnwick_triage_engine.py --test     # Run built-in verification assertions
"""

from __future__ import annotations

import json
import math
import re
import sys
from dataclasses import asdict, dataclass, field
from datetime import datetime
from typing import Dict, List, Optional, Tuple

# Leeds LS1 HQ coordinates
LEEDS_HQ: Tuple[float, float] = (53.8008, -1.5491)
SERVICE_RADIUS_MILES: float = 60.0
CONFIDENCE_THRESHOLD: float = 0.75

# Approximate coordinates for UK postcode outward areas (for offline Haversine check)
UK_POSTCODE_COORDS: Dict[str, Tuple[float, float]] = {
    "LS": (53.8008, -1.5491),  # Leeds (0 mi)
    "BD": (53.7950, -1.7594),  # Bradford (~9 mi)
    "WF": (53.6833, -1.4977),  # Wakefield (~8 mi)
    "HD": (53.6458, -1.7850),  # Huddersfield (~14 mi)
    "HX": (53.7248, -1.8658),  # Halifax (~14 mi)
    "HG": (53.9921, -1.5418),  # Harrogate (~13 mi)
    "YO": (53.9591, -1.0815),  # York (~22 mi)
    "S":  (53.3811, -1.4701),  # Sheffield (~29 mi)
    "DN": (53.5228, -1.1285),  # Doncaster (~26 mi)
    "HU": (53.7676, -0.3274),  # Hull (~50 mi)
    "M":  (53.4808, -2.2426),  # Manchester (~36 mi)
    "OL": (53.5409, -2.1114),  # Oldham (~29 mi)
    "BB": (53.7488, -2.4820),  # Blackburn (~38 mi)
    "DL": (54.5236, -1.5597),  # Darlington (~50 mi)
    "TS": (54.5742, -1.2350),  # Middlesbrough (~55 mi)
    # Out-of-area (>60 miles from Leeds)
    "NE": (54.9783, -1.6178),  # Newcastle (~81 mi)
    "B":  (52.4862, -1.8904),  # Birmingham (~92 mi)
    "EC": (51.5155, -0.0922),  # London (~169 mi)
    "SW": (51.4975, -0.1357),  # London (~170 mi)
    "BS": (51.4545, -2.5879),  # Bristol (~168 mi)
    "EH": (55.9533, -3.1883),  # Edinburgh (~163 mi)
}

TEAM = {
    "Dana Whitlock": {"role": "Estimator — Air Conditioning", "email": "dana.whitlock@tarnwickclimate.co.uk", "sms": "+447700900101"},
    "Marek Zielinski": {"role": "Estimator — Ventilation, Heating & Design-Build", "email": "marek.zielinski@tarnwickclimate.co.uk", "sms": "+447700900102"},
    "Jo Parfitt": {"role": "Small Works Coordinator (<£5,000)", "email": "jo.parfitt@tarnwickclimate.co.uk", "sms": "+447700900103"},
    "Callum Hughes": {"role": "Sales Director (Escalation & Review)", "email": "callum.hughes@tarnwickclimate.co.uk", "sms": "+447700900100"},
    "Service Desk": {"role": "Existing Customer Service & Maintenance", "email": "servicedesk@tarnwickclimate.co.uk", "sms": None},
}


@dataclass
class IncomingMessage:
    id: str
    channel: str  # "shared_mailbox" | "website_form" | "reception_phone"
    received_at: str
    sender_name: str
    sender_email: str
    sender_phone: Optional[str]
    subject: str
    body: str


@dataclass
class TriageDecision:
    message_id: str
    channel: str
    category: str  # genuine_enquiry | existing_service_call | supplier_marketing | tender_alert | job_application
    discipline: Optional[str]  # air_conditioning | ventilation_heating_db | mixed | unknown
    estimated_value_gbp: Optional[int]
    value_band: str  # under_5k | 5k_plus | unknown
    postcode: Optional[str]
    distance_miles: Optional[float]
    in_service_area: Optional[bool]
    assigned_to: str
    confidence: float
    needs_human_review: bool
    review_reason: Optional[str]
    acknowledgement_action: str  # send_enquiry_ack | send_out_of_area_decline | forward_service_desk | archive_noise | hold_for_callum
    acknowledgement_email: Optional[str]
    estimator_sms: Optional[str]
    jms_quote_payload: Optional[Dict]
    missing_fields: List[str] = field(default_factory=list)


def haversine_miles(coord1: Tuple[float, float], coord2: Tuple[float, float]) -> float:
    lat1, lon1 = map(math.radians, coord1)
    lat2, lon2 = map(math.radians, coord2)
    dlat, dlon = lat2 - lat1, lon2 - lon1
    a = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    return round(3958.8 * 2 * math.asin(math.sqrt(a)), 1)


def extract_postcode(text: str) -> Optional[str]:
    match = re.search(r"\b([A-Z]{1,2}\d[A-Z\d]?\s*\d[A-Z]{2})\b", text.upper())
    if match:
        return re.sub(r"\s+", " ", match.group(1).strip())
    outward = re.search(r"\b(LS|BD|WF|HD|HX|HG|YO|DN|HU|OL|BB|DL|TS|NE|EC|SW|BS|EH)\d{1,2}\b", text.upper())
    return outward.group(0) if outward else None


def distance_from_leeds(postcode: Optional[str]) -> Optional[float]:
    if not postcode:
        return None
    prefix_match = re.match(r"^([A-Z]{1,2})", postcode.upper())
    if not prefix_match:
        return None
    prefix = prefix_match.group(1)
    coords = UK_POSTCODE_COORDS.get(prefix)
    return haversine_miles(LEEDS_HQ, coords) if coords else None


def extract_budget_gbp(text: str) -> Optional[int]:
    t = text.lower()
    m_k = re.search(r"£\s*(\d+(?:\.\d+)?)\s*k\b", t)
    if m_k:
        return int(float(m_k.group(1)) * 1000)
    m_num = re.search(r"£\s*(\d{1,3}(?:,\d{3})+|\d{3,6})\b", t)
    if m_num:
        return int(m_num.group(1).replace(",", ""))
    return None


def is_out_of_hours(iso_timestamp: str) -> bool:
    dt = datetime.fromisoformat(iso_timestamp)
    return dt.weekday() >= 5 or dt.hour < 8 or dt.hour >= 17


def classify_and_route(msg: IncomingMessage) -> TriageDecision:
    combined = f"{msg.subject}\n{msg.body}"
    low = combined.lower()

    # 1. Noise & Non-Sales Triage
    if any(k in low for k in ["unsubscribe", "trade price list", "special offer", "wholesale", "promotional", "catalog", "supplier discount"]):
        return TriageDecision(
            message_id=msg.id, channel=msg.channel, category="supplier_marketing",
            discipline=None, estimated_value_gbp=None, value_band="unknown",
            postcode=None, distance_miles=None, in_service_area=None,
            assigned_to="Auto-Archive (Marketing)", confidence=0.96,
            needs_human_review=False, review_reason=None,
            acknowledgement_action="archive_noise", acknowledgement_email=None,
            estimator_sms=None, jms_quote_payload=None,
        )

    if any(k in low for k in ["applying for", "my cv", "curriculum vitae", "job application", "apprenticeship vacancy", "looking for a role"]):
        return TriageDecision(
            message_id=msg.id, channel=msg.channel, category="job_application",
            discipline=None, estimated_value_gbp=None, value_band="unknown",
            postcode=None, distance_miles=None, in_service_area=None,
            assigned_to="HR / Office Admin Folder", confidence=0.95,
            needs_human_review=False, review_reason=None,
            acknowledgement_action="archive_noise", acknowledgement_email=None,
            estimator_sms=None, jms_quote_payload=None,
        )

    if any(k in low for k in ["tender alert", "contracts finder", "framework notice", "bid portal", "procurement alert"]):
        return TriageDecision(
            message_id=msg.id, channel=msg.channel, category="tender_alert",
            discipline=None, estimated_value_gbp=None, value_band="unknown",
            postcode=None, distance_miles=None, in_service_area=None,
            assigned_to="Callum Hughes (Tenders Digest)", confidence=0.92,
            needs_human_review=False, review_reason=None,
            acknowledgement_action="archive_noise", acknowledgement_email=None,
            estimator_sms=None, jms_quote_payload=None,
        )

    if any(k in low for k in ["existing maintenance contract", "contract ref", "engineer visited", "fault code", "unit you installed", "breakdown on our", "call out", "service contract"]):
        return TriageDecision(
            message_id=msg.id, channel=msg.channel, category="existing_service_call",
            discipline=None, estimated_value_gbp=None, value_band="unknown",
            postcode=extract_postcode(combined), distance_miles=distance_from_leeds(extract_postcode(combined)),
            in_service_area=True, assigned_to="Service Desk", confidence=0.93,
            needs_human_review=False, review_reason=None,
            acknowledgement_action="forward_service_desk",
            acknowledgement_email=(
                f"Hi {msg.sender_name.split()[0]},\n\n"
                "Thank you for getting in touch with Tarnwick Climate Services. "
                "We have passed your service request straight to our Service Desk team so they can assist you as quickly as possible. "
                "A member of the service team will contact you shortly.\n\n"
                "Best regards,\nTarnwick Climate Services"
            ),
            estimator_sms=None, jms_quote_payload=None,
        )

    # 2. Genuine New Enquiry — Extract Location, Scope, and Value
    postcode = extract_postcode(combined)
    dist = distance_from_leeds(postcode)
    in_area = (dist <= SERVICE_RADIUS_MILES) if dist is not None else None
    budget = extract_budget_gbp(combined)

    small_work_signals = any(k in low for k in ["single split", "one ac unit", "small office", "minor repair", "annual service quote", "one classroom", "under £5", "budget around £2", "budget around £3", "small job"])
    large_work_signals = any(k in low for k in ["design and build", "design & build", "full fit-out", "warehouse", "3-storey", "three-storey", "chiller", "ahu", "air handling unit", "vrf", "multi-zone", "new build"])

    if re.search(r"under\s*£\s*5(?:,000|k)?\b", low):
        value_band = "under_5k"
    elif budget is not None:
        value_band = "under_5k" if budget < 5000 else "5k_plus"
    elif small_work_signals and not large_work_signals:
        value_band = "under_5k"
    elif large_work_signals:
        value_band = "5k_plus"
    else:
        value_band = "unknown"

    has_ac = any(k in low for k in ["air conditioning", "air con", "a/c", " ac ", "split unit", "vrf", "cooling", "server room cooling"])
    has_vh = any(k in low for k in ["ventilation", "heating", "boiler", "heat pump", "ahu", "air handling", "ductwork", "design and build", "design & build", "extraction", "mvhr"])

    if has_ac and has_vh:
        discipline = "mixed"
    elif has_ac:
        discipline = "air_conditioning"
    elif has_vh:
        discipline = "ventilation_heating_db"
    else:
        discipline = "unknown"

    missing = []
    if not postcode:
        missing.append("site postcode")
    if discipline == "unknown":
        missing.append("system type (AC, heating, or ventilation)")
    if value_band == "unknown":
        missing.append("approximate project scale")

    # 3. Out-of-Area (>60 miles from Leeds)
    if in_area is False:
        return TriageDecision(
            message_id=msg.id, channel=msg.channel, category="genuine_enquiry",
            discipline=discipline, estimated_value_gbp=budget, value_band=value_band,
            postcode=postcode, distance_miles=dist, in_service_area=False,
            assigned_to="Auto-Declined (Out of 60-Mile Area)", confidence=0.94,
            needs_human_review=False, review_reason=None,
            acknowledgement_action="send_out_of_area_decline",
            acknowledgement_email=(
                f"Hi {msg.sender_name.split()[0]},\n\n"
                "Thank you for contacting Tarnwick Climate Services regarding your project. "
                f"Unfortunately, our engineering teams only cover commercial sites within 60 miles of Leeds, "
                f"and {postcode} falls outside our operating area.\n\n"
                "We wish you every success with the project and hope we can help if you have sites in Yorkshire in the future.\n\n"
                "Best regards,\nTarnwick Climate Services"
            ),
            estimator_sms=None, jms_quote_payload=None, missing_fields=missing,
        )

    # 4. Estimator Routing & Confidence Scoring
    needs_review = False
    review_reason = None
    confidence = 0.90

    if value_band == "under_5k":
        assignee = "Jo Parfitt"
    elif discipline == "air_conditioning" and value_band == "5k_plus":
        assignee = "Dana Whitlock"
    elif discipline == "ventilation_heating_db" and value_band == "5k_plus":
        assignee = "Marek Zielinski"
    elif discipline == "mixed" and value_band == "5k_plus":
        assignee = "Marek Zielinski"  # Large design & build lead, CC Callum if unclear
        confidence = 0.80
    else:
        # Ambiguous scope, missing postcode, or unknown value band -> Callum Hughes review
        assignee = "Callum Hughes"
        confidence = 0.62
        needs_review = True
        review_reason = f"Missing or ambiguous details ({', '.join(missing) or 'budget/discipline unclear'}) — routed to Callum Hughes for quick triage."

    if postcode is None and not needs_review:
        confidence = 0.72
        needs_review = True
        review_reason = "No site postcode found to verify 60-mile Leeds radius — flagged for Callum Hughes."
        assignee = "Callum Hughes"

    # 5. Build 1-Hour Acknowledgement (24/7 safe: NEVER promises a visit time)
    ooh = is_out_of_hours(msg.received_at)
    ooh_line = (
        "As your message arrived outside our standard office hours, the team will review it first thing on the next working day."
        if ooh else
        f"Your enquiry has been logged with {assignee if assignee != 'Callum Hughes' else 'our estimating team'}, who will follow up with you directly."
    )
    missing_prompt = (
        f" To help us prepare an accurate estimate faster, feel free to reply with your {', '.join(missing)}."
        if missing else ""
    )
    ack_email = (
        f"Hi {msg.sender_name.split()[0]},\n\n"
        f"Thank you for contacting Tarnwick Climate Services regarding \"{msg.subject}\". "
        f"{ooh_line}{missing_prompt}\n\n"
        "Please note we will confirm any next steps or site survey availability once an estimator has reviewed your requirements.\n\n"
        "Best regards,\nTarnwick Climate Services | Leeds"
    )

    sms_text = (
        f"TARNWICK NEW LEAD -> {assignee}: {msg.sender_name} ({postcode or 'Postcode TBC'}) | "
        f"{discipline.replace('_', ' ').title()} | Est: {value_band.replace('_', ' ')} | "
        f"Call: {msg.sender_phone or 'See email'} | Ref: {msg.id}"
    )

    jms_payload = {
        "source_channel": msg.channel,
        "reference_id": msg.id,
        "contact_name": msg.sender_name,
        "contact_email": msg.sender_email,
        "contact_phone": msg.sender_phone,
        "site_postcode": postcode,
        "distance_from_leeds_miles": dist,
        "discipline": discipline,
        "estimated_value_band": value_band,
        "assigned_owner": assignee,
        "status": "Needs Review" if needs_review else "Assigned — Awaiting Estimator Follow-Up",
        "escalation_sla_hours": 4,
    }

    return TriageDecision(
        message_id=msg.id, channel=msg.channel, category="genuine_enquiry",
        discipline=discipline, estimated_value_gbp=budget, value_band=value_band,
        postcode=postcode, distance_miles=dist, in_service_area=in_area,
        assigned_to=assignee, confidence=confidence,
        needs_human_review=needs_review, review_reason=review_reason,
        acknowledgement_action="hold_for_callum" if (needs_review and not msg.sender_email) else "send_enquiry_ack",
        acknowledgement_email=ack_email if msg.sender_email else None,
        estimator_sms=sms_text, jms_quote_payload=jms_payload, missing_fields=missing,
    )


SAMPLE_INBOX: List[IncomingMessage] = [
    IncomingMessage(
        id="ENQ-001", channel="shared_mailbox", received_at="2026-12-04T09:12:00",
        sender_name="Rachel Green", sender_email="r.green@airedalelegal.co.uk", sender_phone="0113 496 0211",
        subject="Quote for VRF air conditioning across 3-storey Leeds office",
        body="Hi, we are refurbishing our 3-storey office in Leeds (LS1 4AP) and need a quote for a new VRF air conditioning system. Budget is around £38,000. Can someone get in touch?"
    ),
    IncomingMessage(
        id="ENQ-002", channel="website_form", received_at="2026-12-04T09:25:00",
        sender_name="Tom Hargreaves", sender_email="tom@yorkshirecoldstore.co.uk", sender_phone="01924 555 812",
        subject="Warehouse ventilation and heating design & build — Wakefield",
        body="We are fitting out a new commercial distribution warehouse at WF2 7AA and need full design and build for ventilation, ductwork, and warm-air heating. Anticipated spend £85k."
    ),
    IncomingMessage(
        id="ENQ-003", channel="reception_phone", received_at="2026-12-04T10:05:00",
        sender_name="Priya Patel", sender_email="priya@keighleydental.co.uk", sender_phone="01535 601 442",
        subject="Phone note: Single split AC unit for treatment room (BD21 3AA)",
        body="Reception note: Priya called asking for a quote on a single split air conditioning unit for one small treatment room in Keighley (BD21 3AA). Expecting under £5,000 (around £2,800)."
    ),
    IncomingMessage(
        id="ENQ-004", channel="shared_mailbox", received_at="2026-12-04T10:18:00",
        sender_name="Dave Miller", sender_email="dmiller@northgatehotels.co.uk", sender_phone="01904 441 900",
        subject="URGENT: Fault code E4 on rooftop chiller — existing maintenance contract",
        body="Hi team, our rooftop chiller at York (YO1 6GA) is showing fault code E4. We are on an existing maintenance contract (Contract Ref TC-4412). Please send an engineer."
    ),
    IncomingMessage(
        id="ENQ-005", channel="website_form", received_at="2026-12-04T10:40:00",
        sender_name="Claire Jenkins", sender_email="c.jenkins@thamesfitout.co.uk", sender_phone="020 7946 0881",
        subject="Air conditioning installation for retail unit in London EC2V 6DN",
        body="Looking for commercial air conditioning quotes for a retail fit-out at EC2V 6DN, budget £25,000."
    ),
    IncomingMessage(
        id="ENQ-006", channel="shared_mailbox", received_at="2026-12-04T11:02:00",
        sender_name="HVAC Wholesale Direct", sender_email="promo@hvacwholesaledirect.co.uk", sender_phone=None,
        subject="December Trade Price List — 15% Special Offer on Copper Pipe!",
        body="Check out our winter wholesale catalog and supplier discount. Click here to unsubscribe."
    ),
    IncomingMessage(
        id="ENQ-007", channel="shared_mailbox", received_at="2026-12-04T11:15:00",
        sender_name="Contracts Finder Alerts", sender_email="alerts@contractsfinder.gov.uk", sender_phone=None,
        subject="Tender Alert: Yorkshire NHS Trust Mechanical & HVAC Framework Notice",
        body="New procurement alert published on the bid portal for HVAC maintenance framework."
    ),
    IncomingMessage(
        id="ENQ-008", channel="shared_mailbox", received_at="2026-12-04T11:30:00",
        sender_name="Ben Dawson", sender_email="bendawson99@gmail.com", sender_phone="07700 900 412",
        subject="Applying for Trainee HVAC Engineer — My CV attached",
        body="Hello, I am looking for a role as a trainee engineer and have attached my CV."
    ),
    IncomingMessage(
        id="ENQ-009", channel="shared_mailbox", received_at="2026-12-04T20:45:00",
        sender_name="Hannah Brooks", sender_email="hannah@harrogateclinic.co.uk", sender_phone="01423 502 119",
        subject="Server room cooling replacement — Harrogate HG1 2AA",
        body="Hi, our clinic server room cooling air conditioning needs replacing. Two dual-redundancy units, budget around £9,500 at HG1 2AA. Sending out of hours."
    ),
    IncomingMessage(
        id="ENQ-010", channel="website_form", received_at="2026-12-04T12:10:00",
        sender_name="Gareth Evans", sender_email="gevans@penninelogistics.co.uk", sender_phone="01484 881 200",
        subject="Need help with climate control for our depot",
        body="Hi, we are expanding our depot and need advice on sorting out the temperature and airflow. Please call me to discuss."
    ),
    IncomingMessage(
        id="ENQ-011", channel="reception_phone", received_at="2026-12-04T13:20:00",
        sender_name="Mark Robinson", sender_email="mark@sheffieldbistro.co.uk", sender_phone="0114 270 3310",
        subject="Phone note: Kitchen extraction & air handling upgrade (S1 2BJ)",
        body="Reception note: Mark at Sheffield Bistro (S1 2BJ) wants a quote for new kitchen extraction and ventilation ductwork. Full fit-out around £18,000."
    ),
    IncomingMessage(
        id="ENQ-012", channel="shared_mailbox", received_at="2026-12-04T14:05:00",
        sender_name="Sophie Turner", sender_email="sturner@tynesidehub.co.uk", sender_phone="0191 555 2100",
        subject="Office heating & heat pump upgrade — Newcastle NE1 4ST",
        body="We need a commercial heat pump and heating system quote for our Newcastle offices (NE1 4ST), approx £42,000."
    ),
]


def run_tests() -> None:
    results = {r.message_id: r for r in (classify_and_route(m) for m in SAMPLE_INBOX)}
    assert results["ENQ-001"].assigned_to == "Dana Whitlock", "Leeds VRF AC >£5k -> Dana Whitlock"
    assert results["ENQ-002"].assigned_to == "Marek Zielinski", "Wakefield Warehouse D&B -> Marek Zielinski"
    assert results["ENQ-003"].assigned_to == "Jo Parfitt", "Keighley <£5k small works -> Jo Parfitt"
    assert results["ENQ-004"].assigned_to == "Service Desk", "Existing contract breakdown -> Service Desk"
    assert results["ENQ-005"].in_service_area is False, "London EC2V >60 miles -> Out of area"
    assert results["ENQ-006"].category == "supplier_marketing", "Supplier marketing -> Archive"
    assert results["ENQ-007"].category == "tender_alert", "Tender alert -> Callum Digest"
    assert results["ENQ-008"].category == "job_application", "Job application -> HR folder"
    assert results["ENQ-009"].assigned_to == "Dana Whitlock", "Harrogate AC £9.5k OOH -> Dana Whitlock"
    assert "outside our standard office hours" in (results["ENQ-009"].acknowledgement_email or ""), "OOH wording check"
    assert "visit time" not in (results["ENQ-009"].acknowledgement_email or "").lower(), "Must not promise visit time"
    assert results["ENQ-010"].assigned_to == "Callum Hughes" and results["ENQ-010"].needs_human_review, "Ambiguous -> Callum review"
    assert results["ENQ-011"].assigned_to == "Marek Zielinski", "Sheffield extraction/ventilation -> Marek"
    assert results["ENQ-012"].in_service_area is False, "Newcastle NE1 >60 miles -> Out of area"
    print("ALL 14 ROUTING, RADIUS & SLA ASSERTIONS PASSED.")


if __name__ == "__main__":
    if "--test" in sys.argv:
        run_tests()
    elif "--json" in sys.argv:
        print(json.dumps([asdict(classify_and_route(m)) for m in SAMPLE_INBOX], indent=2))
    else:
        decisions = [classify_and_route(m) for m in SAMPLE_INBOX]
        print(f"Tarnwick Climate Services — Processed {len(decisions)} Inbox Messages\n" + "=" * 72)
        for d in decisions:
            dist_str = f"{d.distance_miles} mi" if d.distance_miles is not None else "N/A"
            print(f"[{d.message_id}] {d.category:22s} | {d.postcode or 'No PC':8s} ({dist_str:7s}) -> {d.assigned_to} (conf {d.confidence:.2f})")