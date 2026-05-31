# Demo Walkthrough

## 1. Start The App

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python manage.py migrate
python manage.py seed_demo
python manage.py runserver
```

Open:

- Chat: `http://127.0.0.1:8000/`
- Identity matching: `http://127.0.0.1:8000/identity/`
- Logs: `http://127.0.0.1:8000/logs/`
- Health check: `http://127.0.0.1:8000/api/health`

## 2. Show Support Automation

Open the chat page and submit:

```text
Email: sara.johnson@example.com
Message: Is my book live yet?
```

Expected result:

- Intent is classified as a publishing/status query.
- The author profile is resolved from SQLite.
- The response is grounded in local knowledge-base snippets.
- The query is logged for audit.

## 3. Show Identity Matching

Open `http://127.0.0.1:8000/identity/` and search:

```text
Sara Jonson
```

Expected result:

- The app fuzzy-matches the query to the seeded author record.
- It shows how email, phone, Instagram handle, name, dashboard name, and book title can be unified.

## 4. Show Escalation

Submit:

```text
Message: blue triangle banana
```

Expected result:

- Confidence is low.
- The app escalates the query to human review.
- The event appears in the logs dashboard.

## 5. Explain Production Path

The current POC runs locally with Django, SQLite, local RAG, and optional OpenAI support. In production, SQLite should move to PostgreSQL, local retrieval can move to Pinecone or Weaviate, model calls should run through async workers, and n8n can orchestrate Slack/helpdesk/CRM actions.
