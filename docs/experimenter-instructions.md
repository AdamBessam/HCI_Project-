# Experimenter instructions (draft)

## Before the session

This candidate is for technical rehearsal and integration. The consent and debrief language, data handling
and grading materials need team approval before recruitment.

Build from a clean checkout, record the commit, and run with the approved pinned Docker image. Set an unused
`DB_PATH` for a rehearsal and keep the server on loopback. Use `TIME_SCALE=1` and leave **Pilot session** checked
for full-duration rehearsals. Session creation records the build, content and runtime. Rebuild the frontend after
changing the checkout. Keep the built files and server settings fixed for the duration of a run. Check the participant record in `dump.json` before relying on the provenance.

Explain participation and the withdrawal procedure before consent. Give the participant their link and tell them
where to find the study code and session identifier. Treat the link as a credential. Use the code and identifier
on the consent or debrief screen for withdrawal records.

## During the session

Read the same instructions to everyone. Participants work independently in the pre-test and post-test. In each
practice block the tutor is optional. They can run their code on the visible example. Explain where the timer and
Submit button are. When a timer expires, the server uses the saved draft from before the deadline.

Avoid explaining a problem or suggesting a hint level. If a browser or runner fails, record the incident through
the approved channel. Refreshing resumes an active step or recovers a submission. Step skipping is available for
pilot sessions and is logged. Preserve incomplete study records for review.

Download the six research files from the local admin page once the sessions in the export are finished and
uploads have settled. Keep the files together, since separate downloads taken while someone is working can
reflect different points in time. Keep server logs restricted too. The default HTTP access log can contain
participant URLs.

## Data handling and withdrawal

The app records background answers, raw code blanks, submission results and timing, predictions, questionnaire
answers, optional comments, tutor requests and browser integrity events. The database and exports are
pseudonymised. They can still be linked using the session identifier, and optional comments may contain personal
details. Store exports and the study-code roster in the approved location. Keep access credentials separate.

1. If someone wants to stop, stop the session and record their request with the study code and session identifier.
2. Confirm whether they also request withdrawal of their records under the approved procedure. Verify the
   reference against the session detail locally. Avoid using the participant URL as a reference.
3. For an approved withdrawal, select **Withdrawal**, enter the matching session identifier and re-enter the
   experimenter PIN. This removes that session's attempts, responses and events and revokes its link.
   The database keeps only a numbering watermark to prevent display-code reuse. Historical records without a
   stable identifier require the separate archival procedure approved by the institution.
4. Check whether extracts, report inputs or backups already contain the session. Follow the approved erasure,
   backup and audit procedure for those copies. The app deletes database rows. Retention and disposal of the
   SQLite file, its journal and storage backups are part of the approved procedure.

**Pending institutional approval:** named contact and responsible institution, authorised roles and storage,
retention and deletion periods, withdrawal cutoff and limits after aggregation, backup handling and required
administrative records. The on-screen participant drafts mark the unresolved contact, access, retention and
withdrawal details.
