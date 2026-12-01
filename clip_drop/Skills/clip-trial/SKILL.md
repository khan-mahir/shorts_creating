---
name: clip-trial
description: Post the Instagram version of a clip as a trial Reel, shown to non-followers first. "manual": the user shares it with followers later in the Instagram app. "auto": Instagram shares it with followers if it does well with non-followers. Use when the user says /clip-trial, "post it as a trial reel", "test it on non-followers" or "trial reel".
---

# Instagram as a trial reel

Use the Pozy plugin (https://mcp.pozy.ai/mcp). The user's accounts must be connected in Pozy: run list_accounts to get their account ids and check each one is connected.

## What a trial reel is
Instagram shows a trial Reel to people who do not follow the account first. Followers only see it if the user shares it, or, on "auto", if it does well with non-followers. It is a way to test a clip on new people without it showing on the profile grid first.

## Steps

1. Check the Instagram account is a professional account connected in Pozy (list_accounts).
2. A trial Reel is exactly one video. If the post has several media, the Instagram version cannot be a trial: say so.
3. Ask the user: **manual** (they decide later in the Instagram app) or **auto** (Instagram shares it with followers if it does well with non-followers).
4. Posting it:
   - If /clip-times is creating one post for every platform, add to the Instagram entry: platformSpecificData: { trialParams: { graduationStrategy: "MANUAL" } } for manual, or "SS_PERFORMANCE" for auto.
   - On its own: schedule_post (or create_post to post now) with the Instagram account, the video, the caption and instagram_trial_reel set to "manual" or "auto".
5. Confirm with get_post that the Instagram entry is scheduled or published.

## Rules
- Trial is about who sees it first. Never promise it gets more views.
- One yes before it is scheduled, like every post.
