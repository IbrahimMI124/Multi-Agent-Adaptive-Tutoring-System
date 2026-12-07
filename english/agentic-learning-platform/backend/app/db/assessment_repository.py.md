# How owned assessment records are stored

Read attempts by learner and attempt ID. A missing or foreign attempt returns the same unavailable issue. Insert, update and parse attempt rows with their indexed lifecycle state and typed private state. Save or read one completion series per learner, curriculum version, and course. Use that same scope to read past attempts for freshness and add completion without duplicates. Study reads and updates use their existing owned session records. The caller's transaction groups these operations with accepting the worker result in the request ledger.
