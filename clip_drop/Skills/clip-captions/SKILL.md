---
name: clip-captions
description: Rewrite one caption into a native version for every platform the clip goes to (Instagram, TikTok, YouTube Shorts, LinkedIn, X, Facebook, Threads), with a title for YouTube, a hook for LinkedIn and hashtags for TikTok. Shows the table for approval before anything is posted. Use when the user says /clip-captions, "caption this for every platform", "write captions for each app" or "post this clip everywhere".
---

# One caption, rewritten for every app

Use the Pozy plugin (https://mcp.pozy.ai/mcp). The user's accounts must be connected in Pozy: run list_accounts to get their account ids and check each one is connected.

## What you need
- The clip: a public link (Dropbox, Google Drive set to "anyone with the link", the user's own site), a file on this computer when you can read the user's files (Claude Code, for example clips SupoClip saved), or a file already in Pozy. Pozy does not edit video: the clip is finished before it gets here.
- The user's caption, or a sentence on what the clip shows and what they want people to do.
- Which platforms. Default: every connected one that takes video.

## Steps

1. Run list_accounts. Keep the accounts the user wants, one per platform. Note each account's handle.
2. Get the clip into Pozy, so every platform fetches the same file. Keep the URL Pozy gives back.
   - **A public link:** run upload_media_from_url on it (max 200 MB).
   - **A file on this computer** (only when you can read the user's files and run commands, as in Claude Code): this is Pozy's own upload link. Run call_tool with id getMediaPresignedUrl (search_tools "upload" finds it) and body { filename, contentType: "video/mp4" for an .mp4 or "video/quicktime" for a .mov, size: the file size in bytes }. Upload the file to the uploadUrl it returns with an HTTP PUT and the same Content-Type, for example `curl -X PUT -H "Content-Type: video/mp4" --upload-file "clip.mp4" "UPLOAD_URL"`. The publicUrl it returned is the clip's URL in Pozy. The upload link expires, so upload right after you get it.
   - **Several clips** (a folder SupoClip cut from one long video): ask which one goes first, usually the one SupoClip scored highest, and take them one at a time through all the skills.
3. Write one version per platform, from the user's caption. Keep their facts, their offer and their voice. Never add a claim, a number or a price they did not give you.
   - **Instagram Reel:** a first line that stops the scroll, then one or two short lines, then the call to action. Three to five hashtags at most.
   - **TikTok:** one short line, then three to five hashtags people actually search in that niche. Keep it under 150 characters when you can.
   - **YouTube Shorts:** a title under 70 characters that says what the viewer gets. The description can repeat the caption with one link.
   - **LinkedIn:** a first line that works as a hook on its own (it is all people see before "see more"), then two or three short lines in plain words, no hashtag pile. One question at the end if it fits.
   - **X:** one line, lowercase is fine, no hashtags unless the user uses them.
   - **Facebook and Threads:** the Instagram caption without the hashtag block.
4. Show the table: platform, account, caption, title (YouTube only). Ask the user to edit or approve it.

## Output
The approved table, kept in the chat for the next skills. Offer /clip-cover next.

## Rules
- This skill only writes. It does not post. Posting happens in /clip-times, after the user's yes.
- If the user asked for the same caption everywhere, do that. Native is the default, not a rule.
