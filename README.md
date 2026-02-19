# POSTme

POSTme is a server-rendered Django publishing platform for article-style content with Markdown editing, PDF/DOCX attachments, likes, comments, and a fully custom admin dashboard at `/dashboard/`.

## Features

- Custom user model with roles: `owner`, `editor`, `moderator`, `reader`
- Post publishing workflow: draft/published/archived + optional scheduling
- Two posting methods:
  - Markdown-first authoring
  - Document-first authoring (PDF/DOCX converted into article body)
- Markdown rendering with HTML sanitization (XSS-safe)
- PDF/DOCX text extraction for document-first posts (rendered like normal article content)
- Likes (toggle) + moderated comments with one-level replies
- Anti-spam guardrails: rate limiting + profanity hook + link flagging
- Custom dashboard (no Django admin usage)
- Theme/branding settings stored in DB (`SiteSettings`)
- Audit logs for dashboard actions
- Basic tests for permissions/interactions/publish flow

## Tech Stack

- Python 3.12+
- Django 5+
- PostgreSQL (default)
- Bootstrap 5 + vanilla JS

## Project Layout

- `config/` global Django configuration
- `accounts/` auth, custom user, profile
- `publishing/` posts, categories, tags, attachments
- `interactions/` likes, comments, anti-spam checks
- `dashboard/` custom admin UI and moderation
- `core/` site settings, audit log, shared views

## Local Setup

1. Create and activate virtual environment:

```bash
python3 -m venv .venv
source .venv/bin/activate
```

2. Install dependencies:

```bash
pip install -r requirements.txt
```

3. Configure environment variables:

```bash
cp .env.example .env
```

4. Ensure PostgreSQL DB exists and credentials in `.env` match.

5. Run migrations:

```bash
python manage.py migrate
```

6. Create first owner account (recommended):

```bash
python manage.py seed_demo --owner-username owner --owner-email owner@example.com --owner-password ownerpass123
```

7. Start development server:

```bash
python manage.py runserver
```

Optional document extraction tuning:
- `DOCUMENT_TEXT_MAX_CHARS=0` keeps full extracted text (`0` means unlimited).
- `DOCUMENT_PDF_MAX_PAGES=0` reads all PDF pages (`0` means unlimited).
- `DOCUMENT_UPLOAD_MAX_MB=20` rejects very large uploads early to prevent slow/time-out requests.

8. Login and open dashboard:

- URL: `http://127.0.0.1:8000/dashboard/`
- Owner default from `seed_demo`: `owner / ownerpass123`

## Optional SQLite Mode

For quick local testing without PostgreSQL:

```bash
USE_SQLITE=True python manage.py migrate
USE_SQLITE=True python manage.py runserver
```

## First Owner Account (Manual Path)

If you do not use `seed_demo`, run:

```bash
python manage.py createsuperuser
```

Then assign owner role in Django shell:

```bash
python manage.py shell
```

```python
from django.contrib.auth import get_user_model
User = get_user_model()
u = User.objects.get(username="<your_username>")
u.role = "owner"
u.save()
```

## Running Tests

```bash
USE_SQLITE=True python manage.py test
```

## Security Notes

- CSRF is enabled on all forms
- Markdown output is sanitized via `bleach`
- Dashboard routes enforce server-side role checks
- Comments are rate-limited and can be auto-flagged
- Session/CSRF cookie hardening applied in settings

## File Storage

Default storage is local filesystem via Django `STORAGES`. This can be swapped to S3-compatible storage later without model changes.
