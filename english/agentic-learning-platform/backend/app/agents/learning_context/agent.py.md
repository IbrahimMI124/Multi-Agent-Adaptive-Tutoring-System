# How context is built and updated

Filter evidence to the active course, version, and requested objectives. Keep corrections traceable and omit corrected self-reports in the derived view. Use the summary for a single requested objective when available. Otherwise use a course summary only when all of its covered turns are in scope. Return the scoped turns after the included summary’s cursor.

Append evidence once per stable ID and reject different contents for the same ID. A saved Tutor turn accepts only observations from that turn, objective, course, and version.

Accept a summary proposal if the session and base revision match and the cursor advances within the chosen scope. Write only its summary fields. For the local refresh, find unsummarized turns for the current objective. At 12 turns or 12,000 dialogue characters, produce up to four short learner and Tutor excerpts and move the cursor through the newest covered turn. Keep all original turns and evidence.
