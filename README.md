<div align="center">
  <img src="./assets/readme-banner.svg" alt="Tarnwick — Sales Inbox Triage and Estimator Routing" width="100%">

  # Tarnwick · Sales Inbox Triage

  **An AI-assisted sales operations prototype for commercial HVAC businesses.**

  Capture new enquiries, separate operational noise, qualify projects and assign the right estimator — with a human review path for uncertain decisions.

  **Proof of concept** · **Local-first demo** · **Python 3** · **n8n**

  [Interactive demo source](./index.html) &nbsp;·&nbsp; [Client proposal](./Tarnwick_Client_Proposal.pdf) &nbsp;·&nbsp; [Architecture](#02--system-architecture) &nbsp;·&nbsp; [Quick start](#04--quick-start)

</div>

---

## Video walkthrough

<video controls muted playsinline preload="none" width="960" poster="https://raw.githubusercontent.com/SativusCrocus/tarnwick_triage_demo/main/assets/walkthrough.jpg" src="https://raw.githubusercontent.com/SativusCrocus/tarnwick_triage_demo/main/assets/walkthrough.mp4"></video>

[Watch the silent walkthrough · 5:13](https://raw.githack.com/SativusCrocus/tarnwick_triage_demo/main/index.html#walkthrough) · [Open MP4](https://raw.githubusercontent.com/SativusCrocus/tarnwick_triage_demo/main/assets/walkthrough.mp4)

Follow a Leeds quote to its estimator, see an incomplete enquiry reach human review, and try an after-hours acknowledgement.

## 01 · The business challenge

Commercial HVAC estimators spend much of their working day on site, not monitoring a shared inbox. Supplier marketing, tenders, job applications and existing service requests compete with genuine sales opportunities.

This prototype addresses the workflow for **Tarnwick Climate Services, Leeds**: capture every incoming enquiry, identify the correct operational path and prepare a timely, appropriate response.

| Approx. 60 / day | Approx. 8–10 / day | 2–3 days |
| :---: | :---: | :---: |
| Incoming mailbox messages | Genuine new sales enquiries | Current response delay |
| **Volume to triage** | **Opportunities to protect** | **Baseline to improve** |

*Figures are scenario assumptions from the client proposal, not independently measured operating results.*

### Proposed operational outcomes

| **Under 5 minutes** | **60-mile radius** | **4 working hours** |
| :---: | :---: | :---: |
| Acknowledgement target | Service area policy around Leeds | Unclaimed enquiry escalation target |

The goal is to reduce manual inbox sorting and avoid missed opportunities without removing professional judgement from uncertain enquiries. These are design targets, not achieved production SLAs.

## 02 · System architecture

A proposed multi-channel workflow separates classification from business routing. The local Python engine demonstrates the routing rules; the n8n workflow outlines how they could be connected to live services.

![Full animated workflow from Microsoft 365, website and reception intake through classification, service-area checks, estimator or human review, acknowledgement and proposed integrations](./assets/architecture.svg)

<details>
<summary>View the static flowchart</summary>

```mermaid
flowchart TD
    A["Microsoft 365 · Website form · Reception"] --> B["Normalise enquiry"]
    B --> C["Classify and extract intent, scope, postcode"]
    C --> D{"Message category"}
    D -->|Marketing, CVs, tenders| E["File in appropriate queue"]
    D -->|Existing service request| F["Service desk"]
    D -->|New enquiry| G{"Service area check"}
    G -->|Outside 60 miles| H["Prepare polite decline"]
    G -->|In area| I{"Scope, value and confidence"}
    G -->|Missing postcode| J["Human review"]
    I -->|Small works| K["Small works coordinator"]
    I -->|Air conditioning| L["AC estimator"]
    I -->|Heating, ventilation or mixed| M["Lead estimator"]
    I -->|Unclear| J
    J & K & L & M --> N["Prepare acknowledgement and handoff"]
    N --> O["Proposed JMS record and mobile alert"]

    classDef input fill:#164e63,stroke:#38bdf8,color:#fff
    classDef process fill:#0f766e,stroke:#5eead4,color:#fff
    classDef review fill:#854d0e,stroke:#fbbf24,color:#fff
    classDef output fill:#334155,stroke:#94a3b8,color:#fff
    class A input
    class B,C,D,G,I process
    class J review
    class E,F,H,K,L,M,N,O output
```

</details>

### Routing policy

| Enquiry | Business rule | Assigned queue |
| :--- | :--- | :--- |
| Small works | In area; under £5,000 or small-scope signal | Jo Parfitt · Small Works |
| Air conditioning | In area; £5,000+ | Dana Whitlock · AC |
| Ventilation, heating & design-build | In area; £5,000+ or mixed project | Marek Zielinski · Lead Estimator |
| Outside service area | Estimated distance exceeds 60 miles | Out-of-area response |
| Existing customer service | Maintenance, fault or existing contract | Service Desk |
| Uncertain enquiry | Missing postcode or ambiguous scope | Callum Hughes · Human Review |
| Non-sales messages | Marketing, tender notices or applications | Marketing / Tenders / HR |

## 03 · The deliverables

| Component | Purpose | Status |
| :--- | :--- | :--- |
| [**Interactive browser demo**](./index.html) | Explore 12 sample HVAC messages or enter a custom enquiry. | Offline prototype |
| [**Python decision engine**](./tarnwick_triage_engine.py) | Classify messages, estimate distance, assign owners and generate structured handoff payloads. | Local, testable |
| [**n8n workflow**](./tarnwick_n8n_workflow.json) | Blueprint for Microsoft 365, webhooks, LLM extraction and downstream integrations. | Integration scaffold |
| [**Client proposal**](./Tarnwick_Client_Proposal.pdf) | Two-page business case, routing policy and a proposed phased rollout. | PDF |

> [!NOTE]
> The browser demo and Python engine run locally without an AI API or external service. The AI-enabled n8n workflow is a scaffold, not a validated production integration.

## 04 · Quick start

### A. Interactive browser demo

Clone the repository and open `index.html` in a browser. No account, installation or web server is required.

```bash
git clone https://github.com/SativusCrocus/tarnwick_triage_demo.git
cd tarnwick_triage_demo
```

GitHub Pages can also serve `index.html` from the root of the `main` branch if enabled.

### B. Run the local engine

Requires Python 3. No third-party Python packages are needed.

```bash
# Run the verification suite
python3 tarnwick_triage_engine.py --test

# Process the sample inbox
python3 tarnwick_triage_engine.py

# Export structured routing decisions
python3 tarnwick_triage_engine.py --json
```

### C. Inspect the automation workflow

In n8n, choose **Workflows → Import from File** and select [`tarnwick_n8n_workflow.json`](./tarnwick_n8n_workflow.json). Review the node settings and keep the workflow disabled until the routing implementation, credentials and live integrations are validated.

## 05 · Validation and safeguards

| Prototype evidence | Result |
| :--- | :--- |
| Built-in verification suite | **14 / 14 assertions passed** |
| Representative sample enquiries | **12 included** |
| Local Python runtime dependencies | **Standard library only** |
| Live email, SMS or job management writes | **Not performed by the local engine** |

The decision engine prepares acknowledgement text, estimator alerts and job management payloads rather than sending or creating real records. It demonstrates out-of-hours wording without promising a visit time and routes selected ambiguous enquiries for human review.

**Known limitations — production blockers**

- The offline postcode model uses approximate area coordinates, not authoritative address-level geocoding. Unknown areas and near-boundary cases require manual handling before any automated decline.
- Classification is keyword-based in the local engine; confidence values are heuristic, not calibrated probabilities.
- The n8n routing code, job management endpoint and downstream message configuration are scaffolds that require implementation and integration testing.
- Reception intake, a working escalation watchdog, delivery retries and operational SLA monitoring still need to be completed.

## 06 · Proposed rollout

| Stage | Scope | Acceptance criterion |
| :--- | :--- | :--- |
| **1 · Configure** | Confirm routing policy, service area, team ownership and live systems. | Approved rules and access |
| **2 · Shadow mode** | Compare prototype decisions against real enquiries with authorised staff; disable automatic outbound actions. | Reviewed accuracy and exceptions |
| **3 · Controlled launch** | Introduce approved acknowledgements and estimator alerts with a human fallback. | Reliable delivery and escalation |

The client proposal outlines an indicative two-week rollout. Timing depends on access, integration readiness and the outcome of shadow-mode testing.

---

<div align="center">

**Designed & developed by Sulaiman Balogun**

[GitHub](https://github.com/SativusCrocus) &nbsp;·&nbsp; [LinkedIn](https://www.linkedin.com/in/sulaiman-balogun-208557175/)

<sub>Tarnwick Climate Services · Sales operations proof of concept</sub>

</div>
