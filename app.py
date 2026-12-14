"""Resume & Anschreiben builder: tiny FastAPI backend.

Endpoints
  GET  /            -> the single-page frontend (static/index.html)
  POST /api/pdf     -> render a LaTeX template with the user's data and return the PDF
  POST /api/tex     -> same, but return the .tex source (for people who want to tweak it)
  POST /api/ai      -> ask the user's chosen AI (with their own key) to help write or polish a piece of text

Run:  pip install -r requirements.txt && uvicorn app:app --reload
Needs pdflatex (TeX Live) on the PATH. ANTHROPIC_API_KEY in the environment is optional (fallback for Claude).
"""
import utils.http_session
import utils.transport
import utils.session
import base64
import json
import os
import re
import subprocess
import tempfile
import urllib.error
import urllib.request
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, PlainTextResponse, Response
from jinja2 import Environment, FileSystemLoader, ChainableUndefined
from pydantic import BaseModel

BASE = Path(__file__).parent
RESUME_TEMPLATES = {"clean", "lebenslauf", "modern", "compact", "awesome", "altacv", "moderncv_classic", "moderncv_banking"}
COVER_TEMPLATES = {"din_b", "din_a", "modern_letter", "awesome_letter", "moderncv_letter"}
XELATEX_TEMPLATES = {"awesome", "awesome_letter"}   # Awesome-CV needs fontspec
# Third-party classes (templates/vendor) and the extra fonts they need (texmf/) are found through these paths.
TEX_ENV = {**os.environ, "TEXINPUTS": os.pathsep.join([".", f"{BASE / 'templates' / 'vendor'}//", ""]),
           "TEXMFHOME": str(BASE / "texmf")}

# ---------------------------------------------------------------- LaTeX helpers
_LATEX_SPECIALS = {
    "\\": r"\textbackslash{}", "&": r"\&", "%": r"\%", "$": r"\$", "#": r"\#",
    "_": r"\_", "{": r"\{", "}": r"\}", "~": r"\textasciitilde{}", "^": r"\textasciicircum{}",
    "<": r"\textless{}", ">": r"\textgreater{}",
}
_LATEX_RE = re.compile("|".join(re.escape(k) for k in _LATEX_SPECIALS))


def tex(value) -> str:
    """Escape user text for LaTeX. Newlines become line breaks."""
    if value is None:
        return ""
    s = _LATEX_RE.sub(lambda m: _LATEX_SPECIALS[m.group()], str(value).strip())
    s = re.sub(r'"([^"\n]*)"', r"``\1''", s)   # "quoted" -> proper opening and closing quotes
    s = s.replace('"', "''")
    return re.sub(r"\s*\n\s*", r"\\\\ ", s)


def paragraphs(value) -> list[str]:
    """Split a long text on blank lines into escaped paragraphs."""
    return [tex(p) for p in re.split(r"\n\s*\n", str(value or "")) if p.strip()]


def lines(value) -> list[str]:
    """One bullet per non-empty line; leading '-', '*' or '•' is dropped."""
    return [tex(re.sub(r"^\s*[-*•]\s*", "", l)) for l in str(value or "").splitlines() if l.strip()]


def period(e) -> str:
    """Project dates: 'from -- to', or just 'from' when there is no end (a hackathon is one date, not 'until today')."""
    e = e or {}
    return " -- ".join(x for x in (tex(e.get("from")), tex(e.get("to"))) if x)


def tags(value) -> list[str]:
    """Split a comma list into escaped tags, but not on commas inside brackets: 'a (b, c), d' -> ['a (b, c)', 'd']."""
    out, cur, depth = [], "", 0
    for ch in str(value or ""):
        depth += ch in "([{"
        depth -= ch in ")]}" and depth > 0
        if ch == "," and depth == 0:
            out.append(cur); cur = ""
        else:
            cur += ch
    out.append(cur)
    return [tex(t) for t in out if t.strip()]


def addr(o, sep=", ") -> str:
    """Street and 'zip city' of an address dict, escaped, skipping empty parts (so no stray ', ' or '\\\\')."""
    o = o or {}
    zip_city = " ".join(x for x in (tex(o.get("zip")), tex(o.get("city"))) if x)
    return sep.join(x for x in (tex(o.get("street")), zip_city) if x)


def recipient(r) -> str:
    """Letter recipient block: company, contact, street, zip city; one per line, empty lines left out."""
    r = r or {}
    return r"\\".join(x for x in (tex(r.get("company")), tex(r.get("contact")), addr(r, r"\\")) if x) or "~"


def hexcolor(value, default="1F4E79") -> str:
    v = str(value or "").lstrip("#")
    return v.upper() if re.fullmatch(r"[0-9A-Fa-f]{6}", v) else default


env = Environment(
    loader=FileSystemLoader(BASE / "templates"),
    block_start_string="((*", block_end_string="*))",
    variable_start_string="(((", variable_end_string=")))",
    comment_start_string="((=", comment_end_string="=))",
    trim_blocks=True, lstrip_blocks=True, undefined=ChainableUndefined,
)
env.filters.update(tex=tex, paragraphs=paragraphs, lines=lines, period=period, tags=tags, addr=addr, recipient=recipient)

# Section titles in German and English (many German employers accept English CVs).
LABELS = {
    "de": dict(cv="Lebenslauf", personal="Persönliche Daten", profile="Profil", experience="Berufserfahrung",
               education="Ausbildung", skills="Kenntnisse", languages="Sprachen", certs="Zertifikate \\& Weiterbildungen", projects="Projekte", awards="Auszeichnungen \\& Publikationen",
               interests="Interessen", contact="Kontakt", born="Geburtsdatum", birthplace="Geburtsort",
               nationality="Staatsangehörigkeit", marital="Familienstand", address="Anschrift", phone="Telefon",
               email="E-Mail", today="heute", encl="Anlagen", place_date="Ort, Datum"),
    "en": dict(cv="Curriculum Vitae", personal="Personal details", profile="Profile", experience="Work experience",
               education="Education", skills="Skills", languages="Languages", certs="Certificates \\& training", projects="Projects", awards="Awards \\& publications",
               interests="Interests", contact="Contact", born="Date of birth", birthplace="Place of birth",
               nationality="Nationality", marital="Marital status", address="Address", phone="Phone",
               email="Email", today="present", encl="Enclosures", place_date="Place, date"),
}


class RenderRequest(BaseModel):
    kind: str            # "resume" or "cover"
    template: str
    data: dict


def _write_image(data_url: str | None, folder: Path, stem: str) -> str | None:
    """Save a data: URL image (photo/signature) next to the .tex file; return its file name."""
    if not data_url or not data_url.startswith("data:image/"):
        return None
    head, _, b64 = data_url.partition(",")
    ext = "png" if "png" in head else "jpg"
    name = f"{stem}.{ext}"
    (folder / name).write_bytes(base64.b64decode(b64))
    return name


def render_tex(req: RenderRequest, folder: Path) -> str:
    allowed = RESUME_TEMPLATES if req.kind == "resume" else COVER_TEMPLATES
    if req.template not in allowed:
        raise HTTPException(400, f"Unknown template '{req.template}'")
    d = req.data
    lang = "en" if d.get("lang") == "en" else "de"
    p = d.get("personal", {})
    ctx = dict(
        d=d, p=p, lang=lang, L=LABELS[lang],
        accent=hexcolor(d.get("accent")),
        photo=_write_image(p.get("photo"), folder, "photo") if d.get("showPhoto", True) else None,
        signature=_write_image(d.get("signature"), folder, "signature"),
    )
    return env.get_template(f"{req.template}.tex").render(**ctx)


def compile_pdf(source: str, folder: Path, engine: str = "pdflatex") -> bytes:
    (folder / "main.tex").write_text(source, encoding="utf-8")
    try:
        run = subprocess.run(
            [engine, "-interaction=nonstopmode", "-halt-on-error", "-no-shell-escape", "main.tex"],
            cwd=folder, capture_output=True, text=True, timeout=60, env=TEX_ENV,
        )
    except subprocess.TimeoutExpired:
        raise HTTPException(500, "LaTeX took too long")
    pdf = folder / "main.pdf"
    if run.returncode != 0 or not pdf.exists():
        log = (folder / "main.log").read_text(errors="ignore") if (folder / "main.log").exists() else run.stdout
        ls = log.splitlines()
        errors = [" ".join(ls[i:i + 3]) for i, l in enumerate(ls) if l.startswith("!")] or ls[-15:]
        raise HTTPException(500, "LaTeX error: " + " | ".join(errors[:5]))
    return pdf.read_bytes()


# ---------------------------------------------------------------- AI helper
# The user picks a provider in the web page and pastes their own API key. The key travels with each request,
# is used once for the call to that provider and is never stored or logged here.
# All providers except Claude speak the OpenAI chat-completions format.
PROVIDERS = {
    "gemini":     dict(url="https://generativelanguage.googleapis.com/v1beta/openai/chat/completions", model="gemini-3.8-flash"),
    "mistral":    dict(url="https://api.mistral.ai/v1/chat/completions", model="mistral-small-latest"),
    "groq":       dict(url="https://api.groq.com/openai/v1/chat/completions", model="openai/gpt-oss-120b"),
    "openrouter": dict(url="https://openrouter.ai/api/v1/chat/completions", model="openrouter/free"),
    "deepseek":   dict(url="https://api.deepseek.com/chat/completions", model="deepseek-chat"),
    "openai":     dict(url="https://api.openai.com/v1/chat/completions", model="gpt-5-mini"),
    "claude":     dict(url="https://api.anthropic.com/v1/messages", model=os.environ.get("CLAUDE_MODEL", "claude-sonnet-5-5")),
}

SYSTEM = (
    "You are an expert career coach for the German job market. You help applicants write resume (Lebenslauf) "
    "and cover letter (Anschreiben) content that German recruiters expect: factual, concise, achievement-oriented, "
    "no exaggeration, no clichés, quantified results where the facts allow. Never invent facts, employers, numbers "
    "or qualifications that are not in the input; if something is missing, write around it. Write in the language "
    "requested. Return only the finished text, with no preamble, no quotes and no Markdown formatting."
)

TASKS = {
    "polish": "Polish this text. Keep the meaning and facts, improve clarity, grammar and tone.",
    "bullets": "Rewrite this job description as 3-5 short achievement bullets, one per line, each starting with a "
               "strong verb. No bullet symbols.",
    "summary": "Write a 2-4 sentence professional profile (Kurzprofil) for the top of the resume, based on the resume data.",
    "cover": "Write the body of a German-style cover letter (Anschreiben) for this job, based on the resume data and the "
             "job ad. 3-4 short paragraphs separated by blank lines: why this role/company, relevant experience with "
             "evidence, what the applicant brings, availability/salary only if given, a confident closing sentence. "
             "Do not include the address, date, subject line, salutation or the sign-off. Max about 300 words.",
    "translate": "Translate this text into the target language, keeping a professional resume tone.",
}


class AIRequest(BaseModel):
    task: str
    text: str = ""
    lang: str = "de"
    context: dict | None = None   # resume data and/or job ad, for 'summary' and 'cover'
    provider: str = "claude"
    model: str = ""               # empty = the provider's default
    apiKey: str = ""              # the user's own key; empty = server key from the environment (Claude only)

    def __repr__(self):           # keep the key out of any traceback or debug print
        return f"AIRequest(task={self.task!r}, provider={self.provider!r})"
    __str__ = __repr__


def _post_json(url: str, body: dict, headers: dict) -> dict:
    req = urllib.request.Request(url, json.dumps(body).encode(), {"Content-Type": "application/json", **headers})
    try:
        with urllib.request.urlopen(req, timeout=90) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        try:
            err = json.loads(e.read())
            err = err[0] if isinstance(err, list) and err else err
            detail = err.get("error", err) if isinstance(err, dict) else err
            detail = detail.get("message", "") if isinstance(detail, dict) else str(detail)
        except Exception:
            detail = ""
        if e.code in (401, 403):
            raise HTTPException(401, "The API key was not accepted. Please check it in AI settings.")
        if e.code == 429:
            raise HTTPException(429, "Rate limit or free quota reached at the AI provider. Wait a moment or pick another AI.")
        raise HTTPException(502, f"AI error ({e.code}) {str(detail)[:300]}".strip())
    except (urllib.error.URLError, TimeoutError):
        raise HTTPException(502, "Could not reach the AI service.")


def ask_ai(req: AIRequest) -> str:
    if req.task not in TASKS:
        raise HTTPException(400, "Unknown task")
    prov = PROVIDERS.get(req.provider)
    if not prov:
        raise HTTPException(400, "Unknown AI provider")
    key = req.apiKey.strip() or (os.environ.get("ANTHROPIC_API_KEY", "") if req.provider == "claude" else "")
    if not key:
        raise HTTPException(400, "Please add your API key in AI settings first.")
    model = req.model.strip() or prov["model"]
    language = "English" if req.lang == "en" else "German"
    ctx = req.context or {}
    # Drop images before sending resume data to the model.
    resume = {k: v for k, v in (ctx.get("resume") or {}).items() if k not in ("signature",)}
    if "personal" in resume:
        resume["personal"] = {k: v for k, v in resume["personal"].items() if k != "photo"}
    prompt = f"Task: {TASKS[req.task]}\nTarget language: {language}\n"
    if resume:
        prompt += f"\n<resume_data>\n{resume}\n</resume_data>\n"
    if ctx.get("jobAd"):
        prompt += f"\n<job_ad>\n{ctx['jobAd']}\n</job_ad>\n"
    if req.text:
        prompt += f"\n<text>\n{req.text}\n</text>\n"

    return call_llm(req.provider, key, model, SYSTEM, [{"role": "user", "content": prompt}])


def call_llm(provider: str, key: str, model: str, system: str, messages: list[dict]) -> str:
    prov = PROVIDERS[provider]
    if provider == "claude":
        r = _post_json(prov["url"], dict(model=model, max_tokens=4000, system=system, messages=messages),
                       {"x-api-key": key, "anthropic-version": "2023-06-01"})
        if r.get("stop_reason") == "refusal":
            raise HTTPException(422, "The AI helper could not help with this text.")
        out = "".join(b.get("text", "") for b in r.get("content", []) if b.get("type") == "text")
    else:
        headers = {"Authorization": f"Bearer {key}"}
        if provider == "openrouter":
            headers["X-Title"] = "Resume Studio"
        r = _post_json(prov["url"], dict(model=model, messages=[{"role": "system", "content": system}] + messages), headers)
        try:
            out = r["choices"][0]["message"].get("content") or ""
        except (KeyError, IndexError, TypeError):
            out = ""
        if isinstance(out, list):    # some APIs return content parts
            out = "".join(p.get("text", "") for p in out if isinstance(p, dict))
    out = re.sub(r"<think>.*?</think>", "", out, flags=re.S).strip()   # reasoning models sometimes inline their thoughts
    if not out:
        raise HTTPException(502, "The AI returned no text. Try again or pick another model.")
    return out


CHAT_SYSTEM = (
    "You are a career coach inside a resume builder, chatting with the applicant. You can see their current resume "
    "data (JSON) and the job description they pasted, both given in the first message and refreshed with every turn. "
    "Answer questions about fit, gaps, wording and keywords, concisely and honestly. Never invent facts, employers, "
    "numbers or qualifications. Reply in the language the user writes in.\n"
    "If the user asks you to change the resume, or you propose a concrete change, include ONE fenced block at the end:\n"
    "```edits\n[{\"path\": \"summary\", \"value\": \"new text\"}]\n```\n"
    "Each edit sets one field using a dotted path into the resume JSON, e.g. \"summary\", \"personal.title\", "
    "\"experience.0.bullets\" (bullets are one string, one bullet per line), \"skills.2.items\", \"interests\". "
    "Use the exact indexes of the data you were given. Replace whole fields only, and only propose edits the user "
    "asked for or would clearly want; explain them briefly in plain text before the block."
)


class ChatRequest(BaseModel):
    messages: list[dict]          # [{role: user|assistant, content: str}]
    resume: dict | None = None
    jobAd: str = ""
    provider: str = "claude"
    model: str = ""
    apiKey: str = ""

    def __repr__(self):
        return f"ChatRequest(provider={self.provider!r})"
    __str__ = __repr__


def chat_ai(req: ChatRequest) -> str:
    prov = PROVIDERS.get(req.provider)
    if not prov:
        raise HTTPException(400, "Unknown AI provider")
    key = req.apiKey.strip() or (os.environ.get("ANTHROPIC_API_KEY", "") if req.provider == "claude" else "")
    if not key:
        raise HTTPException(400, "Please add your API key in AI settings first.")
    resume = {k: v for k, v in (req.resume or {}).items() if k != "signature"}
    if "personal" in resume:
        resume["personal"] = {k: v for k, v in resume["personal"].items() if k != "photo"}
    msgs = [{"role": m["role"], "content": str(m.get("content", ""))} for m in req.messages[-20:]
            if m.get("role") in ("user", "assistant") and str(m.get("content", "")).strip()]
    if not msgs or msgs[-1]["role"] != "user":
        raise HTTPException(400, "No question to answer")
    context = (f"<resume_data>\n{json.dumps(resume, ensure_ascii=False)}\n</resume_data>\n"
               f"<job_description>\n{req.jobAd.strip() or '(none pasted yet)'}\n</job_description>\n\n")
    msgs[-1] = {"role": "user", "content": context + msgs[-1]["content"]}   # always the freshest resume
    return call_llm(req.provider, key, req.model.strip() or prov["model"], CHAT_SYSTEM, msgs)


# ---------------------------------------------------------------- routes
app = FastAPI(title="Resume builder")
app.mount("/static", StaticFiles(directory=BASE / "static"), name="static")


@app.get("/")
def index():
    # no-store: after an update the browser must not keep showing an old copy of the page
    return FileResponse(BASE / "static" / "index.html", headers={"Cache-Control": "no-store"})


@app.post("/api/pdf")
def pdf(req: RenderRequest):
    photo = str((req.data.get("personal") or {}).get("photo") or "")
    print(f"pdf: {req.kind}/{req.template} showPhoto={req.data.get('showPhoto')} "
          f"photo={photo[:photo.find(',')] if photo else 'none'} ({len(photo) // 1024} KB)", flush=True)
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        data = compile_pdf(render_tex(req, folder), folder,
                           "xelatex" if req.template in XELATEX_TEMPLATES else "pdflatex")
    return Response(data, media_type="application/pdf")


@app.post("/api/tex")
def tex_source(req: RenderRequest):
    with tempfile.TemporaryDirectory() as tmp:
        return PlainTextResponse(render_tex(req, Path(tmp)))


@app.post("/api/ai")
def ai(req: AIRequest):
    return {"text": ask_ai(req)}


@app.post("/api/chat")
def chat(req: ChatRequest):
    return {"text": chat_ai(req)}
