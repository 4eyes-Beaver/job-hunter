# Backlog

Features that are planned but not in the active product. Each entry says what it did, where the code is, and what is needed to bring it back.

## Generate CV (tailored CV and cover letter)

Status: in the backlog since 2026-10-25. Not routed. Decision: the operator does not need it now (job-ops-context decision D5).

What it did:

1. You selected a job and clicked "Generate tailored CV + Cover" (legacy `ui/` Inbox and CV page) or "Generate tailored CV + Cover Letter" (Streamlit Inbox).
2. The API (`POST /api/generate-cv`, body `{title, company, description}`) or Streamlit ran `generate_cv.py --title --company --description <first 4000 chars> --out-dir exports/cvs`.
3. `generate_cv.py` selected content from `Master_Resume.json`, removed personal info and certification IDs, called an LLM, and wrote a CV and a cover letter to `exports/cvs/`.
4. The route returned `{ok, code, log}` from the subprocess.

Where the code is:

- `generate_cv.py` and `Master_Resume.json` are `local_only` files. They are not in this repository (`.gitignore`). Without them the old route returned the import error.
- The route, the Streamlit button and the legacy `ui/` CV page were removed in the PR that added this file. Get them back from git history: `git log -S "generate-cv" -- api.py app.py ui/src/App.tsx`.
- job-ops-system never called the route. Its generated `src/api/schema.d.ts` no longer lists it.

What is needed to bring it back:

- Put `generate_cv.py` under version control, or document its contract (inputs, outputs, the LLM it calls, what it strips).
- Add a route with a response model (not a raw dict) and a test that does not call an LLM.
- Add a control in job-ops-system on the job drawer, with a `data-testid` and a GLOSSARY entry, and say when it is enabled (for example only for Apply or Pending Review).
- Decide where the files go and how you open them from the UI.
