# Jobotic — AI Career Advisor Platform

**🏆 1st place among ~300 graduation projects, CLS/DEPI Graduation Competition.**

Jobotic is an AI-powered career platform: intelligent CV parsing, job-role matching, and mock interview practice with AI-generated feedback. This repository is an **honest showcase, not the full platform source** — see [What's In This Repo](#whats-in-this-repo) below for exactly what that means.

## Why I Built This

Job hunting is the one process where almost everyone is underprepared and almost no one gets honest feedback about why. You either don't hear back and have no idea what went wrong, or you get a rejection with zero explanation. I'd felt that gap myself, and building Jobotic was my team's answer to it: don't just match people to roles, actually help them practice for the interview and tell them, specifically, where their answer fell short.

My two pieces of this — the résumé parser and the mock-interview evaluator — both exist to remove a specific kind of friction. The parser exists so a candidate doesn't have to manually re-type their own CV into yet another form; the interview practice exists so the first time someone hears a hard interview question isn't in the actual interview. Winning 1st place among ~300 teams told me the idea resonated, but the reason I still stand behind this repo today is narrower and more honest than that: I only kept what I could still verify runs, and I said plainly what's missing rather than let a trophy imply the whole platform ships in this folder.

## Project Overview

Jobotic was a team graduation project for the Digital Egypt Pioneers Initiative (DEPI). The full platform — the production web app, the recommendation engine (TF-IDF/cosine candidate-job matching, Random Forest fit scoring), and the team's combined frontend — **is not available as source code**; it was built collaboratively and the complete codebase was never centrally version-controlled in a way that survived after the program ended.

What I do have, and what's in this repository, are **two of my own individually-authored components** plus the project's real documentation and demo materials — enough to demonstrate the actual engineering, verified working, without overstating what's included.

## What's In This Repo

| Component | What it is | Status |
|---|---|---|
| [`cv-extraction/`](cv-extraction/) | An NLP-based résumé parser (spaCy + regex heuristics) that extracts structured data — contact info, experience, education, skills, projects — from an uploaded PDF, with a Dash web UI | ✅ Verified running |
| [`interview-practice/`](interview-practice/) | A Flask app that generates 10 role-specific interview questions from a job description (via Gemini), collects answers, and returns an AI-evaluated fit assessment | ✅ Verified running |
| [`docs/`](docs/) | The original project proposal, business case, and platform specification documents | Reference material |
| [`assets/`](assets/) | Screenshots and a demo video of the deployed platform in action | Real captures, not mockups |

**Not included** (no source survives): the recommendation engine (TF-IDF/cosine matching, Random Forest scoring), the production frontend, and the deployed infrastructure.

## Tech Stack

- **NLP** — spaCy (named entity recognition), regex-based section parsing
- **AI** — Google Gemini (`gemini-2.5-flash`)
- **Backend** — Flask, Dash
- **Document processing** — pdfplumber

## Architecture

```mermaid
flowchart LR
    A[Upload Résumé PDF] --> B[cv-extraction: pdfplumber + spaCy]
    B --> C[Structured JSON: contact, experience, education, skills]
    D[Select Job Role] --> E[interview-practice: Gemini generates questions]
    E --> F[Candidate answers each question]
    F --> G[Gemini evaluates full transcript]
    G --> H[Fit assessment + feedback]
```

## Testing

No automated test suite. **Both components were verified by actually running them** for this release: the CV extraction Dash app was started and confirmed to serve its upload UI correctly; the interview-practice Flask app was started and confirmed to serve its job-role selection page correctly. `cv_extractor.py` in this repo is a cleaned single version — the original file on disk had three successive draft iterations pasted one after another (a copy-paste artifact); this repo ships only the final, most refined iteration.

**Known limitation, noted honestly:** `interview-practice` depends on `google-generativeai`, which Google has fully deprecated in favor of `google-genai` (flagged directly in the library's own deprecation warning at import time). It still works today but should be migrated — see Future Improvements.

## Folder Structure

```
jobotic/
├── README.md
├── cv-extraction/
│   ├── cv_extractor.py
│   └── requirements.txt
├── interview-practice/
│   ├── app.py
│   ├── config.py
│   ├── gemini_utils.py
│   ├── job_descriptions.py
│   ├── static/css/style.css
│   ├── templates/
│   ├── requirements.txt
│   └── .env.example
├── docs/
│   ├── business.pdf
│   ├── Intelligent-Career-Advisor-and-Job-Application-Platform.pdf
│   └── Jopotic.pdf
└── assets/
    ├── main-page.jpeg
    ├── logo.jpeg
    ├── clear-logo.jpeg
    └── demo-video.mp4
```

## How to Run the Project

**CV Extraction:**
```bash
cd cv-extraction
pip install -r requirements.txt
python -m spacy download en_core_web_sm
python cv_extractor.py
```
Open `http://127.0.0.1:8050` and upload a PDF résumé.

**Interview Practice:**
```bash
cd interview-practice
pip install -r requirements.txt
cp .env.example .env   # add your own Gemini API key from aistudio.google.com/apikey
python app.py
```
Open `http://127.0.0.1:5000`, pick a job role, and go through the mock interview.

## Future Improvements

- Migrate `interview-practice` from the deprecated `google-generativeai` package to `google-genai`
- Reconstruct the recommendation engine (TF-IDF/cosine matching + Random Forest scoring) as a standalone, documented module
- Add automated tests for the résumé-parsing heuristics against a small set of sample résumés
- Combine `cv-extraction` and `interview-practice` into a single connected flow (parse résumé → suggest matching roles → practice interview for that role)

## Screenshots

**Platform main page (live deployment):**

![Jobotic main page](assets/main-page.jpeg)

**Demo video:** [`assets/demo-video.mp4`](assets/demo-video.mp4)

## Team & Competition

Built as a team graduation project for the **Digital Egypt Pioneers Initiative (DEPI)** ML/DL/NLP track — **1st place among ~300 graduation projects**. This repository documents and showcases my individual contributions (CV extraction, interview practice) plus the team's project materials; it is not a claim of sole authorship over the full platform.

## Social Links

- **Portfolio:** [abdelrhman-hesham.vercel.app](https://abdelrhman-hesham.vercel.app)
- **LinkedIn:** [linkedin.com/in/abdelrhman-hesham11](https://www.linkedin.com/in/abdelrhman-hesham11/)
- **Email:** abdelrhmanhesham030@gmail.com
