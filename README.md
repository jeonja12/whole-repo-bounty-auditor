# Whole-Repo Bounty Auditor

**One SubQ Savant request. The entire repository. No chunking, no retrieval.**

Bug-bounty triage is a relational problem. The questions that decide where
an auditor spends the next hour — *which invariant does this test actually
pin down? does the security policy exclude the path this library opens?
where do two files disagree about who may call this?* — cannot be answered
from retrieved fragments, because retrieval can never prove a negative
across a whole tree. A missing test, an excluded scope path, an invariant
enforced jointly by three files: all of these are properties of the whole
corpus, not of any chunk.

SubQ Savant's 4M-token context window removes the reason to chunk. This
tool packs a repository's source, tests, and security policy into **one**
Savant API request and asks for a cross-file audit:

1. **Scope map** — what the security policy puts in and out of bounty
   scope, and which entry points an unprivileged caller can reach.
2. **Cross-file invariants** — the load-bearing invariants that span two
   or more files, each with verbatim quoted evidence per file.
3. **Coverage gaps** — invariants no test actually pins down, with the
   nearest test named and its missing assertion stated precisely.
4. **Triage hypotheses** — at most five places worth a human auditor's
   next hour, ranked, explicitly labelled hypotheses, never findings.
5. **What retrieval would have missed** — which answers required files to
   be co-present in one context.

## How it uses SubQ Savant

- Model `subq-savant-1.4` through the SubQ API
  (`https://api.subq.ai/v1/chat/completions`, OpenAI-compatible).
- The whole corpus goes in a single user message: every source file,
  every test, the security policy, delimited by `=== FILE: path ===`.
  Nothing is truncated, embedded, or retrieved. If the repository does
  not fit, the tool says so instead of silently sampling.
- **Quote verification:** every backticked quote in Savant's reply is
  checked mechanically against the packed corpus. Quotes that do not
  exist verbatim are flagged in the report footer as hallucination risk.
  The model reasons; the verifier keeps it honest.
- **Cost guard:** Savant was free through 13 Dec 2026 23:59 PT for the
  Contextmaxxing Competition. After that instant the tool refuses API
  calls unless `--allow-paid` is passed explicitly, so it can never
  quietly spend account credit.

## Demo: Uniswap v4-core, whole tree, one request

`examples/v4-core-audit.md` is the unedited output of one run on
12 Dec 2026 (WIB): 144 files, 812,916 characters of Solidity source,
tests, and `SECURITY.md` in a single request. v4-core was chosen because
it is public, heavily audited, and its singleton design makes cross-file
invariants (unlock callbacks, currency deltas, hook permissions) exactly
the kind of property single-file review misses. No unreported finding is
disclosed; hypotheses are labelled as hypotheses.

## Usage

```bash
export SUBQ_API_KEY=...        # from console.subq.ai
python3 auditor.py /path/to/repo --out report.md
python3 auditor.py /path/to/repo --dry-run          # pack stats only
python3 auditor.py /path/to/repo --replay report.md.response.json
```

Python 3 standard library only. No dependencies.

## Why this exists

Built by a working bounty hunter who reads entire codebases before
submitting anything. The manual version of this audit — scope first,
invariants second, hypotheses last, every claim tied to a quoted line —
is how real reports get written. Savant makes the whole-tree version
take one request instead of one week.

Built for Subquadratic's Contextmaxxing Competition.
#BuiltWithSavant #contest
