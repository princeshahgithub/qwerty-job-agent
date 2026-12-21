"""Import a real resume locally — no upload, no network, nothing sent.

Usage: python3 resume_import.py path/to/resume.pdf|.docx|.txt|.md

Writes (both git-ignored):
  data/resumes/my_resume.local.txt  extracted plain text
  MY_PROFILE.draft.md               detected name/skills to confirm
Then copy config_local.example.py -> config_local.py and set your roles.
"""
import re, subprocess, sys, zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

BASE = Path(__file__).resolve().parent
SKILLS = ["python","java","javascript","typescript","react","node","sql",
 "machine learning","deep learning","llm","nlp","pytorch","tensorflow",
 "data analysis","excel","power bi","tableau","aws","azure","gcp","docker",
 "kubernetes","linux","network security","soc","siem","penetration testing",
 "git","rest api","pandas","numpy","scikit-learn","html","css","mongodb",
 "postgresql","mysql","spark","hadoop","statistics","a/b testing"]

def extract(path: Path) -> str:
    ext = path.suffix.lower()
    if ext in (".txt", ".md"):
        return path.read_text(encoding="utf-8", errors="replace")
    if ext == ".docx":
        with zipfile.ZipFile(path) as z:
            xml = z.read("word/document.xml")
        ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
        root = ET.fromstring(xml)
        paras = ["".join(t.text or "" for t in p.findall(".//w:t", ns))
                 for p in root.findall(".//w:p", ns)]
        return "\n".join(paras)
    if ext == ".pdf":
        try:
            out = subprocess.run(["pdftotext", "-layout", str(path), "-"],
                                 capture_output=True, text=True, timeout=60)
        except FileNotFoundError:
            raise SystemExit("pdftotext not found — export the resume as .docx/.txt instead")
        if out.returncode or not out.stdout.strip():
            raise SystemExit("Could not extract text from that PDF (scanned image?) — try .docx/.txt")
        return out.stdout
    raise SystemExit(f"Unsupported file type {ext!r} — use PDF, DOCX, TXT or MD")

def analyse(text: str) -> dict:
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    low = text.lower()
    skills = [s for s in SKILLS if re.search(r"(?<![a-z])"+re.escape(s)+r"(?![a-z])", low)]
    email = (re.search(r"[\w.+-]+@[\w-]+\.[\w.]+", text) or [None])[0] \
        if re.search(r"[\w.+-]+@[\w-]+\.[\w.]+", text) else None
    return {"first_line": lines[0] if lines else "", "skills": skills,
            "email_found": bool(email), "words": len(text.split())}

def main(argv):
    if len(argv) != 2:
        raise SystemExit(__doc__)
    src = Path(argv[1]).expanduser()
    if not src.is_file():
        raise SystemExit(f"No such file: {src}")
    text = extract(src).strip()
    if len(text.split()) < 30:
        raise SystemExit("Extracted text looks too short — check the file and try again")
    info = analyse(text)
    dest = BASE / "data/resumes/my_resume.local.txt"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(text + "\n", encoding="utf-8")
    draft = BASE / "MY_PROFILE.draft.md"
    draft.write_text(
        "# Profile draft from your resume (local only — please confirm)\n\n"
        f"- Possible name / first line: {info['first_line']}\n"
        f"- Skills detected: {', '.join(info['skills']) or 'none recognised — add manually'}\n"
        f"- Email found in resume: {'yes' if info['email_found'] else 'no'}\n"
        f"- Words extracted: {info['words']}\n\n"
        "Still needed from you: target role title(s), location / remote "
        "preference, experience level, daily draft cap.\n", encoding="utf-8")
    print(f"Imported {info['words']} words -> {dest.relative_to(BASE)}")
    print(f"Skills detected: {', '.join(info['skills']) or 'none'}")
    print(f"Confirm the draft in {draft.name}; nothing was sent or pushed.")
    return 0

if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
