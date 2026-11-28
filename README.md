# Resume Studio

A desktop web app for job applications, with a focus on Germany: fill in a form, pick a design, and get a LaTeX-typeset PDF resume and cover letter. A built-in AI helper, powered by Claude, can polish your wording, turn duties into achievement bullets, write a profile summary, draft a cover letter from a job ad, and translate between German and English.

![Screenshot](screenshots/desktop.png)

- 7 resume designs and 5 cover letter designs, including DIN 5008 letters and the open-source Awesome-CV, AltaCV and moderncv styles
- English interface; the PDF headings can be English or German
- Your data stays in your browser (localStorage) and can be exported and imported as JSON
- Everything runs on your own machine in one Docker container

---

## Install with Claude Code (easiest)

If you have [Claude Code](https://claude.com/claude-code) installed, open it in the folder where you keep your projects and paste this prompt:

```text
Install and run the resume app from https://github.com/jbrock007/resume-builder.git for me:
1. Clone the repo into a folder named resume-builder and cd into it.
2. Check that Docker is installed and running. If it isn't, tell me how to install
   Docker Desktop for my operating system and stop there.
3. Build the image: docker build -t resume-studio .
4. Ask me for my Anthropic API key (from https://console.anthropic.com/settings/keys).
   Save it in a file named .env in the repo as ANTHROPIC_API_KEY=<key>.
   Do not print the key back to me and do not commit .env.
   If I say I don't have one, skip this step: the app works without it, only the AI buttons are off.
5. Start the app: docker run -d --name resume-studio -p 8000:8000 --env-file .env resume-studio
   (leave out --env-file .env if there is no .env file).
6. Wait a few seconds, check that http://localhost:8000 answers, and tell me to open it
   in my browser and click "Load sample" to load the example.
If any step fails, show me the error and fix it before moving on.
```

Claude Code will do the steps, ask you for the API key, and tell you when the app is ready.

## Install manually with Docker

You need [Docker Desktop](https://www.docker.com/products/docker-desktop/) (Windows, macOS) or Docker Engine (Linux), and [Git](https://git-scm.com/downloads).

```bash
git clone https://github.com/jbrock007/resume-builder.git
cd resume-builder
docker build -t resume-studio .
```

The first build downloads TeX Live and takes a few minutes. Then start the app:

```bash
# with the AI helper
docker run -d --name resume-studio -p 8000:8000 -e ANTHROPIC_API_KEY=sk-ant-... resume-studio

# or without it (everything else works)
docker run -d --name resume-studio -p 8000:8000 resume-studio
```

Open http://localhost:8000 and click **Load sample** to see an example.

Useful commands:

```bash
docker logs resume-studio        # see errors
docker stop resume-studio        # stop the app
docker start resume-studio       # start it again
docker rm -f resume-studio       # remove the container (for example to change the API key)
```

After pulling new code, rebuild the image and recreate the container.

### Getting an API key

The AI buttons call the Claude API. Create a key at https://console.anthropic.com/settings/keys. Usage is billed by Anthropic to your account. The helper uses `claude-sonnet-5-5` by default; set `-e CLAUDE_MODEL=<model id>` to use another model. Your photo and signature are never sent to the API.

## Run without Docker (for development)

You need Python 3.11+ and TeX Live with XeLaTeX. On Debian or Ubuntu:

```bash
sudo apt install texlive-latex-recommended texlive-latex-extra texlive-fonts-recommended \
  texlive-lang-german texlive-xetex lmodern tex-gyre
pip install -r requirements.txt
export ANTHROPIC_API_KEY=sk-ant-...   # optional, only for the AI buttons
uvicorn app:app --reload
```

The extra fonts the templates need are bundled in `texmf/`, and the app points TeX at that folder itself, so you don't need the large `texlive-fonts-extra` package.

---

## No API key? Let Claude write it with the resume-tailor skill

The AI buttons in the app need an Anthropic API key. If you don't have one, you can do the writing in a normal Claude chat (claude.ai or Claude Code) instead, using the skill in [`skills/resume-tailor`](skills/resume-tailor). You give Claude your CV and a job ad; it writes a tailored CV and cover letter and hands you one JSON file that you load into the app.

The skill follows strict rules: it only uses facts from your own CV, mirrors the job ad's keywords for applicant tracking systems (ATS), and avoids phrases that make letters sound AI-written. It comes with `check_application.py`, which checks the JSON format, banned phrases and keyword coverage.

### Install the skill

**claude.ai (web or desktop app):**
1. Download the `skills/resume-tailor` folder and zip it, so the zip contains the `resume-tailor` folder with `SKILL.md` inside. (On GitHub: *Code → Download ZIP*, unzip, then zip only `skills/resume-tailor`.)
2. In Claude, open *Settings → Capabilities*, make sure code execution is on, then upload the zip under *Skills*.

**Claude Code:**
```bash
# for all your projects
mkdir -p ~/.claude/skills && cp -r skills/resume-tailor ~/.claude/skills/
# or only for this repo: it is picked up from .claude/skills/
mkdir -p .claude/skills && cp -r skills/resume-tailor .claude/skills/
```

### Use it

1. **First time only: make your master profile.** In a new chat, attach your current CV (PDF or Word) or paste it, and say: *"Use the resume-tailor skill to build my master profile."* Check what Claude shows you, correct anything wrong, and save the file as `master.json`. If you already filled in the app, you can export it instead: *Data → Save data as JSON*.
2. **For each job:** attach `master.json` and paste the job ad (or its link or PDF), and say: *"Tailor my CV and cover letter for this job."*
3. Claude gives you a file like `Schmidt_Siemens_DataEngineer.json` and a short report on keyword coverage and anything you should double-check.
4. **Load it into the app:** open http://localhost:8000, click **Data → Load JSON file**, and pick the file. Pick a design and download the PDF. A photo and signature you uploaded before are kept.

Loading a file replaces the rest of what is in the app, so export your current data first if you want to keep it.

---

## How it is built

- `static/index.html`: the whole frontend, plain HTML and JavaScript, no build step.
- `app.py`: FastAPI backend. Renders Jinja templates into LaTeX, compiles them with `pdflatex` or `xelatex`, and calls the Claude API.
- `templates/`: the LaTeX designs. `templates/vendor/` holds unmodified copies of the Awesome-CV and AltaCV classes.
- `texmf/`: bundled fonts (Font Awesome 5, Roboto, Lato, Source Sans Pro).
- `samples/`: example PDFs of every design.

## Designs

| Resume | Look |
|---|---|
| `lebenslauf` | Classic German tabular CV: photo top right, personal details, dates on the left, place, date and signature at the end |
| `modern` | Two columns, coloured sidebar, round photo |
| `compact` | Fits a lot on one page, small photo optional |
| `awesome` | Awesome-CV by posquit0 (XeLaTeX), elegant, round photo |
| `altacv` | AltaCV by LianTze Lim, two columns with skill tags |
| `moderncv_classic` | moderncv classic style, date column on the left |
| `moderncv_banking` | moderncv banking style, centred and formal |

| Cover letter | Look |
|---|---|
| `din_b` | DIN 5008 Form B (address field 45 mm from the top), KOMA-Script `scrlttr2` |
| `din_a` | DIN 5008 Form A (address field 27 mm from the top) |
| `modern_letter` | DIN 5008 layout with a coloured name header that matches `modern` |
| `awesome_letter` | Awesome-CV cover letter (matches `awesome`; not DIN 5008) |
| `moderncv_letter` | moderncv letter (matches the moderncv CVs; not DIN 5008) |

## AI helper (`POST /api/ai`)

Tasks: `polish`, `bullets` (job duties to achievement bullets), `summary` (profile from your resume data), `cover` (letter body from your resume and a job ad), `translate` (German and English).

## Before putting it on the internet

This is built for running on your own machine. There are no user accounts and no rate limit on the AI endpoint, so anyone who can reach the server can spend your API credit. Add both before hosting it publicly.

## Credits and licenses

- Awesome-CV (https://github.com/posquit0/Awesome-CV), Byungjin Park, LPPL 1.3c
- AltaCV (https://github.com/liantze/AltaCV), LianTze Lim, LPPL 1.3+
- moderncv (CTAN, part of TeX Live), Xavier Danaux and Pierre Aubert, LPPL
- Fonts in `texmf/`, copied from TeX Live: Font Awesome 5 (SIL OFL 1.1, LPPL for the LaTeX package), Roboto (Apache 2.0), Lato (SIL OFL 1.1), Source Sans Pro (SIL OFL 1.1)

See `templates/vendor/README.md` for the vendored classes.
