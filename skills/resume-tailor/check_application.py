"""Check a tailored Bewerbung Studio JSON: schema, AI-sounding phrases, keyword coverage.
Usage: python3 check_application.py tailored.json [keywords.txt]
keywords.txt holds one keyword or phrase per line, copied from the job ad.
"""
import json, re, sys

TOP = ["lang","accent","showPhoto","showSignature","place","date","resumeTemplate","coverTemplate",
       "personal","summary","experience","education","projects","skills","languages",
       "certifications","awards","interests","signature","cover"]
ITEM = {
 "experience": ["from","to","position","company","location","bullets"],
 "education": ["from","to","degree","school","location","details"],
 "projects": ["from","to","name","context","link","bullets"],
 "skills": ["category","items"],
 "languages": ["name","level"],
 "certifications": ["date","name"],
 "awards": ["date","name"],
}
PERSONAL = ["firstName","lastName","title","email","phone","street","zip","city","birthDate",
            "birthPlace","nationality","maritalStatus","linkedin","website","photo"]
RECIPIENT = ["company","contact","street","zip","city"]
COVER = ["recipient","subject","salutation","body","closing","enclosures","reference","jobAd"]

BANNED = [
 r"\bleverag\w*", r"\bspearhead\w*", r"\bdelv\w*", r"\bseamless\w*", r"\brobust\b", r"\bcutting[- ]edge\b",
 r"\bstate[- ]of[- ]the[- ]art\b", r"\bsynerg\w*", r"\bpassionate\b", r"\bpassion for\b", r"\btestament\b",
 r"\bthrilled\b", r"\bexcited to\b", r"\beager to\b", r"\bdynamic\b", r"\bresults[- ]driven\b",
 r"\bdetail[- ]oriented\b", r"\bfast[- ]paced\b", r"\bgame[- ]changer\b", r"\bunleash\w*", r"\bempower\w*",
 r"\belevat\w*", r"\bharness\w*", r"\bfoster\w*", r"\bpivotal\b", r"\bmeticulous\w*", r"\bshowcas\w*",
 r"\bin today's\b", r"\bever[- ]evolving\b", r"\blandscape\b", r"\brealm\b", r"\btapestry\b",
 r"\bI am writing to\b", r"\bI am confident that\b", r"\bperfect fit\b", r"\bideal candidate\b",
 r"\bnot only\b.*\bbut also\b", r"\bnot just\b", r"\bit'?s not about\b", r"\bthis wasn'?t\b", r"\bthis was not\b",
 r"\bdirectly (applicable|relevant|transferable)\b", r"\bunique blend\b", r"\bproven track record\b",
 r"\bhit the ground running\b", r"\bbridg(e|ing) the gap\b",
]

def text_of(d):
    parts = [d.get("summary",""), d["personal"].get("title","")]
    for k in ("experience","projects"):
        parts += [i.get("bullets","") + " " + i.get("position", i.get("name","")) for i in d.get(k,[])]
    parts += [i.get("details","") for i in d.get("education",[])]
    parts += [i.get("items","") for i in d.get("skills",[])]
    parts += [i.get("name","") for k in ("certifications","awards") for i in d.get(k,[])]
    return "\n".join(parts)

def main():
    d = json.load(open(sys.argv[1], encoding="utf-8"))
    problems = []
    for k in TOP:
        if k not in d: problems.append(f"missing top-level key: {k}")
    for k in PERSONAL:
        if k not in d.get("personal",{}): problems.append(f"missing personal.{k}")
    for k in COVER:
        if k not in d.get("cover",{}): problems.append(f"missing cover.{k}")
    for k in RECIPIENT:
        if k not in d.get("cover",{}).get("recipient",{}): problems.append(f"missing cover.recipient.{k}")
    for k in ("showPhoto","showSignature"):
        if not isinstance(d.get(k), bool): problems.append(f"{k} must be true or false")
    for sec in ITEM:
        if not isinstance(d.get(sec, []), list): problems.append(f"{sec} must be a list")
    for sec, keys in ITEM.items():
        for i, it in enumerate(d.get(sec, [])):
            for k in keys:
                if k not in it: problems.append(f"{sec}[{i}] missing {k}")
            for k, v in it.items():
                if not isinstance(v, str): problems.append(f"{sec}[{i}].{k} must be a string")
    if not re.fullmatch(r"\d{2}\.\d{2}\.\d{4}", d.get("date","")): problems.append("date must be DD.MM.YYYY")
    for sec in ("experience","education","projects"):
        for i, it in enumerate(d.get(sec, [])):
            for k in ("from","to"):
                v = it.get(k,"")
                if v and not re.fullmatch(r"(\d{2}/)?\d{4}", v): problems.append(f"{sec}[{i}].{k}='{v}' not MM/YYYY")

    cv, body = text_of(d), d.get("cover",{}).get("body","")
    hits = []
    for label, txt in (("CV", cv), ("cover", body)):
        for p in BANNED:
            for m in re.finditer(p, txt, re.I):
                hits.append(f"{label}: '{m.group(0)}'")
    dashes = body.count("—") + body.count(" – ")
    words = len(body.split())

    print("SCHEMA:", "OK" if not problems else "\n  " + "\n  ".join(problems))
    print("AI-PHRASES:", "none" if not hits else "\n  " + "\n  ".join(hits))
    print(f"COVER: {words} words (target 250-380), {dashes} dashes (max 2), "
          f"{len([p for p in body.split(chr(10)+chr(10)) if p.strip()])} paragraphs")
    starts = [s.split()[0].lower() for s in re.split(r"(?<=[.!?])\s+", body) if s.split()]
    i_share = starts.count("i") / max(len(starts), 1)
    print(f"COVER: {i_share:.0%} of sentences start with 'I' (keep under 40%)")

    if len(sys.argv) > 2:
        kws = [k.strip() for k in open(sys.argv[2], encoding="utf-8").read().splitlines() if k.strip()]
        low = (cv + "\n" + body).lower()
        found = [k for k in kws if k.lower() in low]
        missing = [k for k in kws if k.lower() not in low]
        print(f"KEYWORDS: {len(found)}/{len(kws)} ({len(found)/max(len(kws),1):.0%})")
        if missing: print("  missing:", ", ".join(missing))

if __name__ == "__main__":
    main()
