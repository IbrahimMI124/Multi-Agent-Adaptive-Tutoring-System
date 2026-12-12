# agentic-learning-platform/backend/app/api/learner_app.py

The app factory can configure how long a worker operation stays reserved. The Tutor runtime allows the configured model timeout plus ten seconds before another call can reclaim the reservation. The authenticated teaching, resume, and progression routes use the same requests and responses as before.
