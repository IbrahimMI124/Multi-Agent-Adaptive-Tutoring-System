# What the local Docker services run

Use the pinned LibreChat server image with the local configuration and a loopback port. The original prototype remains on port 8000 with its own SQLite volume. Build the shared Python image there. Use that image again for the separate learner API on port 8001. Mount its seed file read-only and keep its SQLite state in a distinct named volume. The Codex bridge proxy uses the same image, connects to the shared Unix socket directory, and stays inside the Docker network. Additional admin, search, and retrieval services remain behind Compose profiles.
