# Clip Drop: six Claude skills to post one clip everywhere

From pozy.ai/free/clip-drop. Updated 25 November 2026.

## What is in here
- Skills: six folders, one per skill. Claude (web or desktop): zip each folder on its own and upload it in Settings, Capabilities, Skills. Claude Code: copy the folders into .claude/skills.
- Prompts: the starter prompts, one file each. Replace anything in [BRACKETS].
- Guide.md: the setup, cutting clips from a long video with SupoClip, and what each skill does.

## The six skills
1. /clip-captions One caption, rewritten for every app: A title for YouTube, a hook for LinkedIn, hashtags for TikTok, a short line for X and a Reel caption for Instagram, from your one caption.
2. /clip-cover The cover frame and the settings: Picks the frame that reads at thumbnail size, sets it as the cover, and sets TikTok's comments, duets, stitches and AI label.
3. /clip-times Each app at its own best time: Reads when your own posts did best on each platform and schedules each one at its hour, not all of them at 9 a.m.
4. /clip-trial Instagram as a trial reel: Sends the Instagram version as a trial reel, so non-followers see it first and your followers only get it if it does well.
5. /clip-score The scoreboard, 48 hours later: Pulls the views, watch time, shares and saves from every platform and tells you where the clip won, against each account's usual.
6. /clip-encore A second life for the winner: Posts the winning clip again next week with a new caption and a new cover, on the platform where it won.

## Cut the clips first (if you only have a long video)
- SupoClip: https://github.com/FujiwaraChoki/supoclip. It runs on your computer with Docker, an AssemblyAI API key and one AI model (a Google, OpenAI or Anthropic key, or a local Ollama).
- Self-hosting tutorial: https://www.supoclip.com/blog/self-host-supoclip-docker
- Free to self-host for noncommercial use and for individual creators, including monetized channels. Companies, agencies, client work and teams need written permission from Shiori LLC.

## The Pozy plugin
- Claude (web or desktop): Settings, Plugins, add a custom plugin named Pozy with https://mcp.pozy.ai/mcp.
- Claude Code: claude mcp add --transport http --scope user pozy https://mcp.pozy.ai/mcp
- Connect your accounts in Pozy. Start a free trial at pozy.ai.

## What you need
- A paid Claude plan (Pro or above).
- A finished clip: a public link (Dropbox, Google Drive "anyone with the link", or your site, up to 200 MB), or in Claude Code a file on your computer.
