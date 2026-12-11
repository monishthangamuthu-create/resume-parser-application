# Resume Parser Application

A local account-based HR tool for reading PDF and DOCX resumes, reviewing extracted details, and exporting reports. The interface is dark by default. Extraction is rule-based and evidence-backed; hiring decisions stay with people and the app does not score or rank candidates.

The public first screen is a product landing page with Sign in and Create account at the top right, a workflow overview, and an About section below. After authentication, the layered private workspace opens.

## Start on Windows

1. Install Python 3.11 or later.
2. Double-click `run_app.bat` (first start installs the requirements), or open PowerShell in this folder and run `python -m pip install -r requirements.txt` then `python -m streamlit run app.py`.
3. Create an account. Work is saved automatically to `data/resume_parser.db`.

Use your email or generated member ID to sign in. PDF and DOCX files are parsed in memory; source files are not stored. Parsed fields, short evidence excerpts, human review statuses, and notes are stored locally in the SQLite database.

## Included

- Bulk PDF/DOCX resume parsing, field evidence, missing-field and duplicate-contact review cues.
- Human review workflow: New, In review, Shortlisted, Not proceeding, and private notes.
- Proof-linked corrections: inspect source excerpts, edit extracted candidate fields, retain original parser output, and export corrected plus original values side by side.
- Saved drafts, completed work, archive and permanent deletion.
- CSV, Excel, JSON exports; account JSON export and passphrase-encrypted backup/restore.
- Optional completed-work retention period (off by default), account deletion, and an activity log that avoids candidate PII.
- Optional scanned-PDF OCR through Tesseract. Install Tesseract and put it on PATH; Docker image includes English Tesseract. Set `OCR_LANGUAGE` for other installed language packs.
- Optional email verification/password reset with one-time links that expire after one hour.

## Email configuration

For local development, email verification stays optional and accounts are immediately usable. To require verified email, configure SMTP first, then set `REQUIRE_EMAIL_VERIFICATION=1`. Set `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM`, `SMTP_USE_SSL`, and `APP_BASE_URL` in the process environment. Never commit real credentials. `.env.example` is a template; the app intentionally does not load it automatically.

Password reset uses the configured SMTP server and the same base URL. For links to work, `APP_BASE_URL` must be the browser-accessible URL of the running app, including HTTPS for public use.

## Run with Docker

Build and run one instance with a persistent local database volume:

```powershell
docker build -t resume-parser-application .
docker run --rm -p 8501:8501 -v resume-parser-data:/app/data --env-file .env resume-parser-application
```

Copy `.env.example` to `.env` and fill in actual mail settings before enabling verification. Keep the `.env` private. The Docker image installs Tesseract for English OCR.

## Privacy and deployment limits

SQLite is local to one installation/host. This project is suitable for local use or a single-instance internal pilot. Do not expose this build directly as a multi-user public website: Streamlit session authentication is not a substitute for production identity management, and a shared production database, HTTPS reverse proxy, rate limiting, managed secrets, backup policy, and security review are still required. Email links depend on SMTP and a stable HTTPS URL. Never upload real candidate resumes to a demo installation.

The account data export is plain JSON and contains parsed personal data; store it carefully. Encrypted backups use scrypt-derived Fernet keys. Losing the backup passphrase makes a backup unrecoverable. Restore imports work items into the currently signed-in account and does not import login credentials.

## API and checks

`run_api.bat` starts the optional local parsing API. The application tests run with:

```powershell
python -m unittest test_project.py
```

Synthetic fixtures are in `sample_resumes/`. Tests exercise PDF/DOCX extraction, invalid and scanned PDFs, exports, accounts, saved work, retention, token use, backup encryption, and the batch UI.

## Product research and differentiation

Established parser products commonly emphasize broad structured field coverage, OCR and layout handling, normalization, many languages/formats, and API or self-hosting options. See the official [Affinda parser documentation](https://resume-parser.affinda.com/docs/), [Textkernel parser overview](https://developers.textkernel.com/Parser/master/), and [RChilli parser documentation](https://docs.rchilli.com/kc/internal/c_RChilli_resume_parser). This project is intentionally differentiated for a smaller HR workflow: evidence remains visible beside the parsed values, a reviewer can correct the profile without overwriting the original extraction, and exports clearly include both versions. It keeps humans responsible for review decisions rather than adding candidate scores.
