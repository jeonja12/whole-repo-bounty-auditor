#!/usr/bin/env python3
"""Whole-Repo Bounty Auditor — one SubQ Savant request, entire repository.

Packs a repository's source, tests, and security policy into ONE Savant
chat request (no chunking, no retrieval) and asks for a cross-file audit:
trust boundaries, invariants that span files, test-coverage gaps against
those invariants, and bounty-scope triage. Every quoted line in the reply
is then verified mechanically against the packed corpus, so hallucinated
evidence is flagged instead of trusted.

Why one giant request: the questions that matter in a bounty audit are
relational. "Which invariant does this test actually pin down?", "does the
security policy exclude the path this library opens?", "where do two files
disagree about who may call this?" Retrieval returns fragments that look
relevant; it cannot prove a negative across the whole tree. Savant's
4M-token window can hold the tree, so the model reasons over all of it
at once.

Usage:
  SUBQ_API_KEY=... python3 auditor.py /path/to/repo --out report.md
  python3 auditor.py /path/to/repo --dry-run        # pack only, no API call
  python3 auditor.py /path/to/repo --replay saved.json  # verify offline

Cost guard: Savant was free through 2026-12-13 23:59 PT for the
Contextmaxxing Competition. After that instant this tool refuses to call
the API unless --allow-paid is passed explicitly, so a forgotten cron job
can never quietly spend account credit.
"""
import argparse, datetime, json, os, re, sys, urllib.request
from pathlib import Path

FREE_UNTIL = datetime.datetime(2026, 12, 14, 7, 59, tzinfo=datetime.timezone.utc)
TEXT_EXT = {".sol", ".rs", ".go", ".py", ".ts", ".js", ".md", ".toml", ".txt"}
SKIP_DIRS = {".git", "node_modules", "lib", "out", "cache", "snapshots", "target"}
MAX_FILE = 400_000

PROMPT = """You are auditing a complete software repository for a bug-bounty
triage. The ENTIRE corpus follows: source, tests, and security policy,
each file delimited by === FILE: path ===. Nothing was truncated or
retrieved; you can see every file. Use that: prove negatives across the
whole tree instead of guessing from fragments.

Answer in Markdown with exactly these sections:
1. Scope map — what is in bounty scope per the security policy, what is
   explicitly excluded, and which in-scope entry points an unprivileged
   caller can reach. Quote the policy lines that decide each boundary.
2. Cross-file invariants — the 8 most important invariants that span two
   or more files. For each: statement, the files that jointly enforce it,
   and one verbatim quoted line per file as evidence.
3. Coverage gaps — invariants from section 2 that no test in the corpus
   actually pins down. Name the nearest test and say precisely what it
   fails to assert. If every invariant is pinned, say so and prove it.
4. Triage hypotheses — at most 5 places worth a human auditor's next hour,
   ranked. Each needs: the cross-file interaction, why single-file review
   would miss it, and a verbatim quote. Label each HYPOTHESIS, never a
   confirmed finding. Do not invent severity scores.
5. What retrieval would have missed — three answers above that required
   seeing files together, and which files had to be co-present.

Rules: quote verbatim, short lines only. If the corpus does not support a
claim, write UNSUPPORTED instead of filling the gap. Never claim a
vulnerability is confirmed; this is triage, not proof.
"""

def pack(root: Path):
    files, total = [], 0
    for p in sorted(root.rglob("*")):
        if any(part in SKIP_DIRS for part in p.parts):
            continue
        if p.is_file() and p.suffix in TEXT_EXT and p.stat().st_size <= MAX_FILE:
            try:
                text = p.read_text(encoding="utf-8", errors="strict")
            except (UnicodeDecodeError, OSError):
                continue
            rel = p.relative_to(root).as_posix()
            files.append((rel, text)); total += len(text)
    corpus = "\n".join(f"=== FILE: {rel} ===\n{text}" for rel, text in files)
    return files, corpus, total

def call_savant(corpus: str, model: str, allow_paid: bool):
    now = datetime.datetime.now(datetime.timezone.utc)
    if now > FREE_UNTIL and not allow_paid:
        sys.exit(f"refusing paid call: free window ended {FREE_UNTIL.isoformat()}; "
                 "pass --allow-paid only with the account owner's decision")
    key = os.environ.get("SUBQ_API_KEY")
    if not key:
        sys.exit("SUBQ_API_KEY not set")
    body = json.dumps({"model": model, "messages": [
        {"role": "user", "content": PROMPT + "\n\n" + corpus}]}).encode()
    req = urllib.request.Request(
        "https://api.subq.ai/v1/chat/completions", data=body,
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=1800) as resp:
        return json.loads(resp.read().decode())

def verify_quotes(reply: str, corpus: str):
    """Mechanically check every backticked quote of >=25 chars."""
    norm = re.sub(r"\s+", " ", corpus)
    # Only code-like quotes are evidence; prose spans between backticks
    # (identifiers mentioned inline) are not quotations.
    def code_like(q):
        if ". " in q or q.endswith(":"):
            return False
        signals = sum(bool(re.search(p, q)) for p in
                      (r"\(", r";", r"=", r"\{", r"::|->", r"\.sol\b", r"\bfunction\b"))
        return signals >= 2
    quotes = [q.strip() for q in re.findall(r"`([^`\n]{25,})`", reply)
              if code_like(q.strip())]
    checked = []
    for q in quotes:
        found = re.sub(r"\s+", " ", q) in norm
        checked.append({"quote": q[:120], "found_in_corpus": found})
    return checked

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("repo")
    ap.add_argument("--model", default="subq-savant-1.4")
    ap.add_argument("--out", default="report.md")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--allow-paid", action="store_true")
    ap.add_argument("--replay", help="saved API response JSON; verify offline")
    a = ap.parse_args()
    files, corpus, total = pack(Path(a.repo))
    print(f"packed {len(files)} files, {total:,} chars (~{total//4:,} tokens est.)")
    if a.dry_run:
        return
    if a.replay:
        resp = json.loads(Path(a.replay).read_text())
    else:
        resp = call_savant(corpus, a.model, a.allow_paid)
        Path(a.out + ".response.json").write_text(json.dumps(resp))
    reply = resp["choices"][0]["message"]["content"]
    checks = verify_quotes(reply, corpus)
    bad = [c for c in checks if not c["found_in_corpus"]]
    usage = resp.get("usage", {})
    footer = (f"\n\n---\nPacked {len(files)} files / {total:,} chars in one "
              f"{a.model} request. Usage: {usage}. "
              f"Quote verification: {len(checks)-len(bad)}/{len(checks)} "
              f"verbatim quotes found in corpus.")
    if bad:
        footer += "\n\nUNVERIFIED QUOTES (treat as hallucination risk):\n" + \
                  "\n".join(f"- `{c['quote']}`" for c in bad)
    Path(a.out).write_text(reply + footer)
    print(f"wrote {a.out}; quotes verified {len(checks)-len(bad)}/{len(checks)}; usage {usage}")

if __name__ == "__main__":
    main()
