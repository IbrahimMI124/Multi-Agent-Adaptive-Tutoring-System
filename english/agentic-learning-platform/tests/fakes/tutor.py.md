# What the recording Tutor fixture adds

The fixture delegates to the same deterministic Tutor adapter used by the authenticated workbench. Before each call, it records the full request so tests can compare inputs and check whether requests were reused. It returns the adapter's normal result.
