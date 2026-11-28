---
name: "resume-tailor"
description: "Tailor a CV and cover letter to a job description and output one JSON file to upload into the Bewerbung Studio resume builder app. ATS-friendly, in the user's own voice, not AI-sounding. Use when the user pastes a job ad, a job URL or a job PDF and wants an application for it."
---

# Resume Tailor

Turns a job description into one JSON file that the user uploads to the Bewerbung Studio app (menu **Daten → JSON-Datei laden**). The file holds both the tailored CV and the cover letter. The app then renders it as a LaTeX PDF in any of its designs. No API key is needed: you (Claude) do the writing, the app only does the layout.

## Step 0: the master profile

Every application starts from the user's **master profile**: one JSON file in the schema below with everything true about them (all jobs, all bullets, all skills). Get it once, then reuse it.

- If the user attached or pasted a JSON exported from the app (**Daten → Daten als JSON speichern**), that is the master.
- Otherwise ask for their current CV (PDF, Word or pasted text) and build the master from it in the schema below. Show it back once and ask them to fix anything wrong before you tailor. Suggest they save it, for example as `master.json`, for next time.
- Facts the user states in the chat during the conversation also count as true.
- If they share old cover letters, read them for their voice (see "Voice" below).

## Hard rules

1. **Truth only.** Use only facts in the master profile or facts the user states in the chat. Reword, reorder, cut and re-frame; never invent tools, numbers, results, titles or dates. If the job needs something they lack, leave it out of the CV and, if useful, address it honestly in the letter.
2. **No results for unfinished work.** Ongoing projects, theses or jobs without results yet get no invented metrics ("improved accuracy by X%").
3. **Exact schema.** Output must match the schema keys exactly. All values are strings (booleans only for `showPhoto`/`showSignature`). Dates are `MM/YYYY` or `YYYY`; `"to": ""` means present. `bullets` is ONE string with bullets separated by `\n`. `date` is `DD.MM.YYYY` (today). Keep `resumeTemplate`/`coverTemplate` from the master unless the user asks for another design.
4. **Never drop sections or jobs** without saying so. Older jobs can shrink to one bullet each, but stay listed (they prove years of experience and avoid gaps in a German CV).
5. **Leave `photo` and `signature` empty.** They are images the user adds in the app. When the imported file has them empty, the app keeps the photo and signature already uploaded there.

## Workflow

1. **Get the job ad.** Pasted text, a URL (fetch it), or a PDF. Note: company, job title, reference number, contact person and address, language of the ad, and the type of role (full-time, internship, working student, thesis).
2. **Extract keywords.** List must-haves and nice-to-haves using the ad's **exact wording** (for example "C++17", "ROS 2", "Stakeholder-Management"). If you can run code, write them one per line to `keywords.txt` for the checker.
3. **Map evidence.** For each requirement, find the master bullet that proves it. Mark gaps. Show the user this map in 5 to 10 lines only if there are real gaps or a choice to make; otherwise just build.
4. **Tailor the CV fields:**
   - `personal.title`: mirror the job title or domain (for example "Data Engineer | Python, Spark & Cloud"). Keep it under about 80 characters.
   - `summary`: 2 to 3 sentences. Lead with what matters most to THIS job. Include 3 or 4 top keywords naturally. No adjectives about the person.
   - `experience` / `projects`: reorder bullets so the most relevant comes first; pick the most relevant bullets from the master; use the ad's terms where they truthfully describe the work. 3 to 5 bullets for recent or relevant roles, 1 or 2 for older ones. Drop bullets that are off-topic for this role.
   - `skills`: put the ad's exact terms first inside each category; rename categories if the ad groups skills differently; drop irrelevant items so the important ones stand out.
   - `awards` and `certifications`: keep the ones that support this role, most relevant first.
   - `lang`: `"de"` and German text if the ad is in German and the user wants a German application; `"en"` otherwise. If the user's German is weaker than the ad asks for, say so instead of hiding it.
5. **Write the cover letter** into `cover`:
   - `recipient`: `company`, `contact` (name if given, for example "Frau Anna Schmidt" or "Ms Anna Schmidt"), `street`, `zip`, `city` from the ad.
   - `subject`: "Application: <exact job title>" or "Bewerbung als <exact job title>" (plus " – Ref. <number>" if given). Also put the number in `reference`.
   - `salutation`: "Dear Ms/Mr <Lastname>," or "Sehr geehrte Frau / Sehr geehrter Herr <Nachname>," if a name exists, else "Dear Hiring Team," or "Sehr geehrte Damen und Herren,".
   - `body`: 250 to 380 words, 4 or 5 paragraphs separated by `\n\n`. Structure below.
   - `closing`: "Kind regards" or "Mit freundlichen Grüßen". `enclosures`: "CV, certificates" or "Lebenslauf, Zeugnisse" (add transcripts if the ad asks for grades).
   - `jobAd`: the job ad URL if available, else the job title and company.
6. **Run the checker** (`check_application.py`, next to this file) on the output with `keywords.txt`. Fix every schema error and every AI-phrase hit. Aim for 70%+ keyword coverage, but never add a keyword the user can't back up. If you can't run code (for example on claude.ai without code execution), go through the same checks by hand.
7. **Deliver** the file as `<Lastname>_<Company>_<ShortRole>.json` (as a file, or in one code block the user can save) plus a short report: keyword coverage, gaps left out on purpose, and anything the user must check (for example a contact name you guessed). End with: "Open the app, click **Daten → JSON-Datei laden**, pick this file, pick a design and download the PDF. Your photo and signature already in the app are kept."

## Cover letter: structure and voice

**Voice:** if the user shared their own letters, copy their habits: how they open, sentence length, how formal they are. Without samples, write in a direct first person: open with the specific thing in the posting that connects to their work, link each claim to one concrete project and one named tool, be honest about gaps, end short and plain.

- **P1, hook (2 to 3 sentences):** the specific part of this role that connects to their work. Name it. No "I am writing to apply".
- **P2, strongest match:** the requirement they care most about, the project or job that proves it, what the user built or did, with tools named.
- **P3, second match:** a different requirement (for example the people or process side if P2 was technical).
- **P4 (optional):** what they'd want to do in the role, or one honest gap and how they'd close it.
- **Close:** availability or start date (ask if you don't know it) and one plain sentence asking for a conversation.

## Writing so it doesn't read as AI

- Specific over general: "moved 40 services to Kubernetes" beats "complex infrastructure work".
- Vary sentence length. Some short. Fewer than 40% of sentences start with "I".
- Max 2 dashes (— or –) in the whole letter. Use full stops and commas instead.
- No triplets of adjectives, no "not only… but also", no "This wasn't X, it was Y", no rhetorical questions, no closing summary that repeats the letter.
- Banned words and phrases (CV and letter): leverage, spearheaded, delve, seamless, robust, cutting-edge, state-of-the-art, synergy, passionate/passion for, testament, thrilled, excited to, eager to, dynamic, results-driven, detail-oriented, fast-paced, unleash, empower, elevate, harness, foster, pivotal, meticulous, showcase, landscape, realm, "I am writing to", "I am confident that", "perfect fit", "ideal candidate", "proven track record", "bridge the gap", "directly applicable/relevant/transferable".
- CV bullets: past tense for finished work, present tense for current jobs; start with a plain verb (Built, Trained, Wrote, Set up, Led); no "Responsible for".
- British or American spelling: match the ad; otherwise keep what the master uses.

## ATS notes

- Use the ad's exact terms, and both forms of an acronym once: "Continuous Integration (CI)".
- Keep key skills in the standard sections (experience, skills), not only in `interests` or `summary`.
- Job titles stay truthful; tailor `personal.title` and the summary instead of renaming past positions.

## Schema (blank master)

This is the exact format the app imports. Lists can have any number of entries; delete the example entry if a section is empty, but keep the key with `[]`.

Valid `resumeTemplate` values: `lebenslauf`, `modern`, `compact`, `awesome`, `altacv`, `moderncv_classic`, `moderncv_banking`.
Valid `coverTemplate` values: `din_b`, `din_a`, `modern_letter`, `awesome_letter`, `moderncv_letter`.

```json
{
  "lang": "en",
  "accent": "#1F4E79",
  "showPhoto": false,
  "showSignature": false,
  "place": "City",
  "date": "DD.MM.YYYY",
  "resumeTemplate": "lebenslauf",
  "coverTemplate": "din_b",
  "personal": {
    "firstName": "", "lastName": "", "title": "",
    "email": "", "phone": "", "street": "", "zip": "", "city": "",
    "birthDate": "", "birthPlace": "", "nationality": "", "maritalStatus": "",
    "linkedin": "", "website": "", "photo": ""
  },
  "summary": "",
  "experience": [
    {"from": "MM/YYYY", "to": "", "position": "", "company": "", "location": "",
     "bullets": "First bullet\nSecond bullet"}
  ],
  "projects": [
    {"from": "MM/YYYY", "to": "", "name": "", "context": "", "link": "",
     "bullets": "First bullet\nSecond bullet"}
  ],
  "education": [
    {"from": "MM/YYYY", "to": "MM/YYYY", "degree": "", "school": "", "location": "", "details": ""}
  ],
  "certifications": [
    {"name": "", "date": "YYYY"}
  ],
  "awards": [
    {"name": "", "date": "YYYY"}
  ],
  "skills": [
    {"category": "", "items": "Skill one, Skill two"}
  ],
  "languages": [
    {"name": "", "level": "e.g. C1, native"}
  ],
  "interests": "",
  "signature": "",
  "cover": {
    "recipient": {"company": "", "contact": "", "street": "", "zip": "", "city": ""},
    "subject": "", "salutation": "", "body": "", "closing": "",
    "enclosures": "", "reference": "", "jobAd": ""
  }
}
```

Notes on fields:
- `birthDate`, `birthPlace`, `nationality`, `maritalStatus` are optional (common in German CVs, not required). Leave them empty unless the user wants them.
- `projects[].context` is the setting, for example "Master's project, TU Berlin" or "Hackathon XY, 1st place". `link` is optional.
- `awards` holds prizes and publications; `certifications` holds courses and certificates.
- `photo` and `signature` stay empty (see hard rule 5).
