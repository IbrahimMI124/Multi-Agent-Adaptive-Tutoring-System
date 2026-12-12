# What bootstrap sets up

Create the excluded local directory and, on first run, write two randomly generated learner passwords to a file readable only by the local owner. Check out the pinned LibreChat release when needed. Copy in the workbench Compose and LibreChat settings. Prepare the mounted directories. Create the initial environment with generated secrets, and backfill the Codex bridge key when an older installation lacks one.

Install or refresh the user service for the Codex bridge, enable and start it, and check its Unix socket. Validate Compose configuration and build and start the services. Restart LibreChat so it reads the updated mounted configuration. Wait for LibreChat and the learner API to report healthy before printing the local URLs. The script preserves the existing seed file and database volumes on normal reruns.
