# How the private study agents are bound to learners

Read the two local learner passwords and the existing LibreChat demo login. Create or reuse the separate LibreChat account for learner B. Sign in to each account in turn. Find its own authenticated-study agent by its author and name, then create or update it with the Codex model and study instructions. The instructions require fresh request IDs for new mutations, and real tool-returned IDs. On resume by course name, look up the active version and reopen the saved session. After a previous denial, retry the lookup if the learner asks again, and describe a fresh HTTP 401 as a credential problem.

Sign in to the learner API as the matching learner. Read the new session token from its Set-Cookie header. Store it as the bearer credential on that account's private Action. Send the Action's seventeen operation schemas separately from the credential so the model receives no password or token field. Reuse the existing Action when provisioning again. Save only the study agent IDs in the local agent index and keep the second login file private. This does not need a LibreChat Agents API key for the ordinary learner.

The agent now offers the planned assignment or familiarity on first entry. It displays the saved question, forwards only the actual learner's answer, and lets the learner stop at either prompt. It waits for the choice to resolve before tutoring and explains that, if all instruction was skipped, the normal assessment comes next.

Assessment instructions use the saved assignment revision, full required scope for completion, and explicit assigned scope for mid-study checks that can change a study decision. The agent displays the stored public presentation, preserves exact learner text, and submits only after the learner confirms or expressly asks to submit. After grading, use the backend's saved review and unlock state.

When the learner requests a retry, send the saved attempt ID and a request ID for that action. The server recovers the original inputs. On explicit abandonment, close the unsubmitted attempt and show the restored study. Report using the saved item ID and learner’s own reason, then give the report reference and pending review status.

When the learner asks for a different teaching approach, send the exact message to the teaching Action with the different-approach flag. Any accepted change is used on the next teaching turn. Check the active strategy through resume if the learner asks.

Relay the saved coverage note when the grade for an objective rests on a single item.

Explain an accepted suggestion and wait for the learner to confirm. Advance with the current saved objective and assignment revision. Set aside a pending exercise only at the learner’s request using its exact ID. After the last objective, tell the learner to confirm the finished assignment.

After an explicit replan request, read the active version and use the learner’s reason. For a changed goal, preview it and wait for confirmation before publication. Use the current roadmap for new work. Read an earlier roadmap, session, and attempt for historical feedback.
