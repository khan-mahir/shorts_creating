---
name: clip-encore
description: Give the winning clip a second life: post it again on the platform where it won, about a week later, with a new caption and a new cover, at that platform's best time. Warns that platforms can show repeats to fewer people. Use when the user says /clip-encore, "post the winner again", "repost the best clip" or "second life".
---

# A second life for the winner

Use the Pozy plugin (https://mcp.pozy.ai/mcp). The user's accounts must be connected in Pozy: run list_accounts to get their account ids and check each one is connected.

If /clip-score ran in this chat, start from its winner. If not, ask which post and platform.

## Why change the caption and the cover
Platforms show repeated content to fewer people, and some limit accounts that mostly repost. A new first line and a new cover make it a new post for the people who scroll past, and give the clip a second chance with people who missed it.

## Steps

1. Get the original with get_post: the media URL, the caption, the cover.
2. Write two new captions for that platform, each with a different first line (a different angle: the result, the problem, a question). Ask the user to pick one or edit it.
3. Pick a new cover: a different moment of the clip (ask for the timestamp if you cannot see it), the same way /clip-cover does.
4. Pick the time: about seven days after the first post, at that platform's best time from best_time_to_post.
   - On Instagram, suggest posting it as a trial reel again (/clip-trial), so it goes to non-followers first.
5. Show the plan (platform, time, caption, cover) and ask for the yes. Then schedule it with schedule_post, or call_tool createPost when it needs the TikTok cover setting.
6. After it posts, offer to run /clip-score on the encore two days later, next to the first run.

## Rules
- One encore per clip unless the user asks for more. Never set it to repeat forever.
- Never promise the second run will do better. Some do, some don't.
