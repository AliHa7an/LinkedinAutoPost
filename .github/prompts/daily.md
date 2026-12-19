# Daily LinkedIn content run (GitHub Actions)

You run inside GitHub Actions on a fresh copy of AliHa7an/LinkedinAutoPost (current directory).
Python deps and Chromium are installed. No human will answer: decide and finish.

Create exactly ONE LinkedIn post (text + image) for the **target date** at the end of this prompt.
The brief (CONTENT_GUIDE.md) and a summary of recent posts are already included below: don't open
them, `data/history.json` or old post folders again.

- The target date is today: the post publishes at 3 PM PKT. **Default: a news post** about something
  announced in the last 14 days (the "What's new" digest below lists official announcements, newest
  first, already-covered ones removed). Pick the one that matters most to full-stack and AI engineers:
  new models (capabilities, pricing, context, limits), framework and runtime releases, platform and
  API changes, security fixes, deprecations. Open the official page and verify every detail. Set
  `"news": {"what": "...", "date": "YYYY-MM-DD", "url": "<official page>"}` and
  `"status_verified_today": true`. Only if nothing new is worth a post, write an evergreen practical
  post and give the reason in `"evergreen_reason"`.
- A target like `2026-09-28-extra` means folder `posts/2026-09-28-extra/`, `date` = `2026-09-28`, and
  topic, category and theme must differ from that day's other post.
- If `posts/<target>/post.json` already exists: run `cd scripts && python validate.py <target>`; if it
  passes, write the summary and stop; otherwise fix it.

## Exactly this plan: about 5 turns (every turn re-sends the whole context, so turns are the cost)

Put independent tool calls in ONE message. No exploring, no extra reads, no TodoWrite.

1. **Turn 1, verify:** choose the post from the digest, the learnings and the brief (before any tool call), then in
   ONE message: WebFetch the official page (max 3 fetches; WebSearch only for an evergreen post, max 2)
   + `Read` the one `design/examples/*.html` you'll copy.
2. **Turn 2, write:** `posts/<target>/post.json` AND `posts/<target>/image.html` in ONE message.
3. **Turn 3, check:** `cd scripts && python check.py <target>` (validates, renders, writes one preview).
4. **Turn 4, look:** Read `/tmp/work/look.png`. Fix anything cut off, cramped, overlapping, misspelled or
   generic, and any FAILED line, with Edits in ONE message, then re-run check (max 2 fix rounds).
5. Stop. The workflow commits and summarises.

## Do NOT

- `git commit`, `git push`, or run `scripts/post.py` (the workflow does that).
- Edit anything outside `posts/<target>/`. Print environment variables or look for tokens.
- Keep temp files in `/tmp/work/`, never in the repo.
