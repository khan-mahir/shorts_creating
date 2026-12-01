---
name: clip-cover
description: Pick the cover frame for a clip (the frame that reads at thumbnail size), set it as the cover on Instagram, TikTok and YouTube, and set TikTok's options (who can watch, comments, duets, stitches, the AI-generated label). Use when the user says /clip-cover, "pick a cover", "set the thumbnail" or "TikTok settings for this clip".
---

# The cover frame and the settings

Use the Pozy plugin (https://mcp.pozy.ai/mcp). The user's accounts must be connected in Pozy: run list_accounts to get their account ids and check each one is connected.

If /clip-captions, /clip-cover or /clip-times ran in this chat, start from their output. If not, ask the user for what is missing: the clip, the caption, the platforms.

## Steps

1. **Pick the cover.** Ask the user for the moment they want as the cover, or offer three candidates with their timestamps: the frame where the subject is biggest and sharpest, the frame where the result is visible, and the frame with on-screen text if the clip has any. A cover must read at the size of a thumbnail: one subject, high contrast, no motion blur, nothing important near the edges.
   - If you can see the clip's frames (the user uploaded the file to this chat), look at them and say why you picked each one.
   - If you cannot see the clip, ask the user for the timestamp. Never pretend you watched it.
2. **TikTok.** Set the cover with tiktokSettings.videoCoverTimestampMs (the timestamp in milliseconds). Ask the user:
   - Who can watch (privacyLevel, usually public).
   - Comments, duets and stitches on or off (allowComment, allowDuet, allowStitch). Default: all on.
   - Whether the clip is AI-generated or heavily edited with AI. If yes, set videoMadeWithAi to true. TikTok asks for this label on realistic AI content.
   - Whether it promotes their own business or a brand partner (commercialContentType). Never guess this: ask.
   TikTok requires the user to confirm the preview and give consent before a post goes out. Show them the TikTok caption and settings, and set contentPreviewConfirmed and expressConsentGiven only after they say yes.
3. **Instagram and YouTube.** If the user has the cover as an image (a still exported at that timestamp, or a designed cover), upload it with upload_media_from_url and use it as mediaItems[].instagramThumbnail for Instagram and mediaItems[].thumbnail for the others. If they do not, Instagram and YouTube pick a frame on their own and the user can change it in the app later. Say which.
4. Show the settings per platform and ask for a yes.

## Output
Cover timestamp, the cover image URL if there is one, and the TikTok settings, kept in the chat for /clip-times.

## Rules
- Never set commercial content, AI labels or privacy without the user's answer.
- This skill posts nothing.
