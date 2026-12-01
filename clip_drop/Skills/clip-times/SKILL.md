---
name: clip-times
description: Schedule one clip on every platform at that platform's own best time, from the user's own past results (best_time_to_post per platform), with the caption and settings from /clip-captions and /clip-cover. One Pozy post with a time and a caption per platform. Shows the plan for approval first. Use when the user says /clip-times, "post this at the best time", "schedule this clip everywhere" or "when should I post this".
---

# Each app at its own best time

Use the Pozy plugin (https://mcp.pozy.ai/mcp). The user's accounts must be connected in Pozy: run list_accounts to get their account ids and check each one is connected.

If /clip-captions, /clip-cover or /clip-times ran in this chat, start from their output. If not, ask the user for what is missing: the clip, the caption, the platforms.

## Steps

1. Ask the user's time zone if you do not know it.
2. For each platform, run best_time_to_post with that platform (and the account id). It returns the weekly hours when this user's own posts did best, in UTC, best first. Convert to the user's time zone.
   - If it says there is not enough history for a platform, say so, and suggest a sensible default for that platform. Make clear it is a default, not their data.
3. Pick the next good slot for each platform inside the next 48 hours, so the scoreboard in two days compares fair windows. Space them at least an hour apart.
4. Show the plan: platform, account, local time, caption (first line), cover. Ask for the yes.
5. After the yes, create ONE post for all platforms with call_tool, operation createPost (find it with search_tools "create post" if needed):
   - content: the Instagram caption (the default),
   - mediaItems: [{ type: "video", url: the Pozy media URL, plus thumbnail / instagramThumbnail from /clip-cover if any }],
   - title: the YouTube title,
   - platforms: one entry per account, each with platform (X is "twitter"), accountId, customContent (that platform's caption) and scheduledFor (ISO 8601 in UTC),
   - tiktokSettings: from /clip-cover,
   - timezone: the user's time zone.
   If /clip-trial is part of the plan, run it before this step so the Instagram entry carries the trial setting.
6. Run get_post on the result and show the status per platform. Keep the post id: /clip-score needs it.

## Rules
- Nothing is scheduled before the user's yes on the full plan.
- If one platform rejects the post (a caption too long, a format it does not take), fix that platform's entry and show it again. Do not drop it silently.
- Never say a time will get more views. It is the hour this account's own posts did best so far.
