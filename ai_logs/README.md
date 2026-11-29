# AI logs

**Full, unedited chat export (Claude):** CHAT_SHARE_LINK_HERE

This export is the record. The chat was mostly in Hinglish (Hindi + English). Below is an English
summary of the same session to make it easier to read. It was written by Claude from the chat, and it
leaves nothing out on purpose. If the summary and the export ever disagree, the export is correct.

## Tools used

- Claude (claude.ai, Claude Opus 5.5) in one long session, 28–29 Nov 2026
- Other AI tools (ChatGPT, Gemini, etc.): OTHER_AI_TOOLS_HERE

## Summary of the session, in order

1. **Understanding the task.** I uploaded the assignment PDF and the data pack and asked what I had
   to do. Claude summarised the brief and the deliverables. It pointed out that the email said
   "Monday 30 Nov" but the PDF said "48 hours", and suggested finishing by Sunday afternoon to be safe.
   It listed hints from the maintenance log and worked out S04 solar noon as ~19:08 UTC.
2. **GitHub questions.** I asked whether anything had to be deployed and how to upload. Claude said
   only a public repo was needed, with no hosting, and explained the web upload and git steps.
3. **I asked Claude to do the project and upload it.** Claude explored every station's data, then
   wrote `checker.py`. It ran it, tuned it, and tested it on a modified copy of the pack (one station's
   GPS file removed, fake clock shifts). It then built `report.html` and wrote the README.
4. **Where the AI was wrong, and what was fixed** (all found by comparing output with the raw data):
   - The first wind check flagged S01 and S08 with a "change" from 1.63× to 1.62×, i.e. no real change.
     A minimum 1.8× change was added.
   - The S07 anemometer swap was first placed at 17:20 UTC. The raw 10-minute data showed the drop at
     15:40. The method was changed from `log(w+1)` to a 12-hour ratio of sums.
   - The S02 pressure step was first placed at 11:00 UTC with size +6.8 hPa. The neighbour difference
     showed 17:20 and 6.5 hPa. The cause was an hourly-resample label plus a whole-period median.
   - The first temperature-bias check flagged S01, S05 and one day at S04 that were only weather noise.
     It was changed to a 7-day median that must persist for at least 10 days.
   - The "missing data" check first created fake gaps at every station when one clock was shifted in
     the test pack. The common period was changed to the median of station start and end times.
5. **Repo creation.** I asked Claude to connect GitHub and create the repo. There was no GitHub
   connector, so Claude used the browser, where I was already signed in. It created the public repo
   `mohit-hingase` and committed each file separately, checking each one against the local copy with
   a SHA-256 hash.
6. **Google Form.** Claude filled in name, college, email, phone and repo link, but did not submit.
   It said to submit only after the video and logs were done.
7. **DECISIONS.md.** I asked Claude to write it. Claude refused, because the brief says to write it
   ourselves. I gave my own answers in Hinglish. The first version was too general; Claude asked for
   specific facts per question, and I rewrote them. Claude then translated my answers into English
   without adding new points, and committed the file.
8. **Video and logs.** Claude gave a step-by-step plan and script for the 3-minute recording, and
   explained what `ai_logs/` is. When I asked for a made-up chat log, Claude refused and wrote this
   honest summary instead.

## What I did myself

- Asked the questions and made the requests above
- Wrote the answers in DECISIONS.md (Claude only translated them)
- Recorded the video
- Checked the repo and submitted the form
