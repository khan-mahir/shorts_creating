---
name: clip-score
description: Read the results of one clip across every platform 48 hours after posting (views, watch time, completion, shares, saves, comments) with get_analytics, compare each platform to that account's usual, and name the platform where the clip won. Use when the user says /clip-score, "scoreboard", "how did my clip do", "where did it win" or "results of the post".
---

# The scoreboard, 48 hours later

Use the Pozy plugin (https://mcp.pozy.ai/mcp). The user's accounts must be connected in Pozy: run list_accounts to get their account ids and check each one is connected.

## When
About 48 hours after the last platform published. Claude does not run in the background: the user opens the chat and types /clip-score, or sets this prompt as a scheduled task if their Claude plan has scheduled tasks.

## Steps

1. Find the post: the post id from /clip-times in this chat, or list_posts with the date and a few words of the caption. Run get_post to get each platform's status and URL.
2. For each platform, run get_analytics with view=posts, post_id and platform. Read views, likes, comments, shares, saves and, on Instagram Reels, average watch time and completion rate. Some platforms report fewer metrics: write "not reported", never 0.
3. **The usual.** For each account, run get_analytics with view=posts for the last 30 days on that platform, and take the median views of its posts. Score = this clip's views / that median. A clip with 2,000 views on an account that usually gets 500 (4x) beat one with 5,000 on an account that usually gets 10,000 (0.5x).
4. Show the scoreboard, sorted by score:

| Platform | Views | Usual (median) | Score | Shares | Saves | Watch time / completion |
|---|---|---|---|---|---|---|

5. Name the winner in one line, and the one number that made it win (for example: shares, or completion rate). If two platforms are close, say so. If every platform is under its usual, say that plainly too.
6. Offer /clip-encore for the winner.

## Rules
- Real numbers from get_analytics only. Never estimate a number a platform did not report.
- If the account has fewer than 5 posts in 30 days, say the usual is thin and show raw views next to the score.
