# Clip Drop

## What this is

Clip Drop is six Claude skills for the part after the edit. You have one finished clip. They rewrite the caption for every app, pick the cover and the settings, post each platform at its own best time, send Instagram a trial reel, and two days later tell you where the clip actually won. Then they give the winner a second run.

A **skill** is a folder with a SKILL.md file inside: plain instructions Claude reads when the job comes up. You add the six once, and from then on you type `/clip-captions` or just ask ("post this clip everywhere") and Claude follows the same steps every time.

Three things are true of all six:

- **Nothing posts without you.** Claude shows you every caption, setting and time first, and waits for your yes.
- **Your own numbers, not guesses.** Best times come from how your own posts did. The scoreboard uses the views each platform reports.
- **Pozy doesn't edit the video.** Bring a finished clip. Clip Drop is everything that happens to it after.

**Only have a long video?** The guide starts one step earlier, with SupoClip: a tool you run on your own computer that cuts a podcast, a talk or a stream into short vertical clips with captions. Then Clip Drop posts them.


## Cut the clips first: SupoClip

Start here if you have one long video (a podcast, a talk, a stream VOD) and no clips yet. If your clips are already cut, skip to [Set it up](#set-it-up).

[SupoClip](https://github.com/FujiwaraChoki/supoclip) is a clip cutter you run on your own computer. You give it one long video, and it:

- scores every clip on hook, engagement, value and shareability,
- crops each one to 9:16 with face tracking, so the speaker stays in the frame,
- adds captions synced to every word.

### What SupoClip needs

- **Docker**, which runs SupoClip on your computer.
- **An AssemblyAI API key**, for the transcript.
- **One AI model** to pick and score the clips: a key from Google, OpenAI or Anthropic, or a local model with Ollama.

### Run SupoClip on your computer

**1. Download it.** In a terminal:

~~~bash
git clone https://github.com/FujiwaraChoki/supoclip.git
cd supoclip
~~~

**2. Add your keys.** Create a file named `.env` in that folder with your AssemblyAI key and your AI model key.

**3. Start it.**

~~~bash
docker-compose up -d
~~~

The first start takes a few minutes.

**4. Open it.** Go to http://localhost:3107, create an account and upload your long video. When the clips are ready, save the ones you want to post in one folder.

SupoClip's [README](https://github.com/FujiwaraChoki/supoclip) shows the exact lines for the `.env` file, and its [self-hosting tutorial](https://www.supoclip.com/blog/self-host-supoclip-docker) walks through every step, including running it fully local with Ollama.

### Who can use SupoClip for free

SupoClip is free to self-host for noncommercial use and for individual creators, including on monetized channels. Companies, agencies, client work and teams need written permission from Shiori LLC, the company that makes it. If you clip for clients or use it for a company, get that permission first. The [license](https://github.com/FujiwaraChoki/supoclip#license) has the details.

### Hand the clips to Clip Drop

SupoClip cuts the clips. Claude, with the Pozy plugin and the six Clip Drop skills, posts them everywhere: a caption written for each app, and each app at its own best time.

How the clips get to Pozy depends on where you use Claude:

- **Claude Code, on the same computer:** tell Claude the folder. For each clip, Claude asks Pozy for an upload link, uploads the file to it and uses the link Pozy gives back in the post. The clips never have to be public.
- **Claude on the web or desktop:** put the clips in Dropbox or Google Drive, share them as "anyone with the link" and give Claude the links. Claude copies them into Pozy.

Then follow the setup below, and start with the clip SupoClip scored highest.

**Prompt: Post your SupoClip clips**

~~~text
/clip-captions SupoClip cut my long video into clips. They are in [THE FOLDER ON THIS COMPUTER, or PUBLIC LINKS TO EACH CLIP]. Start with [CLIP NAME], the one SupoClip scored highest: upload it to Pozy, write a caption for Instagram, TikTok, YouTube Shorts, LinkedIn and X, and show me the table before anything posts.
~~~

## Set it up

### Step 1. Add the Pozy plugin to Claude

The Pozy plugin is what gives Claude your real accounts, so it can act instead of only giving advice. Claude adds it as a custom connector, so that's the name you'll see on its screens.

**Claude on the web or desktop:** open **Customize, Connectors**, click **+ Add**, then **Add custom connector**. Name it **Pozy**, paste this link and click **Continue**:

~~~text
https://mcp.pozy.ai/mcp
~~~

Click **Continue** again on the sign-in settings Claude finds (leave them as they are), then **Add**. Claude opens Pozy's sign-in page: sign in, pick your workspace and allow.

- **Free plan:** you can add one custom connector, so Pozy can be that one.
- **Team or Enterprise plan:** an owner adds it first, in **Organization settings, Connectors**. Then you click **Connect** next to it in **Customize, Connectors**.

Claude's help page has the same steps: [custom connectors](https://support.claude.com/en/articles/11175166).

**Claude Code:** run this once:

~~~bash
claude mcp add --transport http --scope user pozy https://mcp.pozy.ai/mcp
~~~

Then run `/mcp`, pick **pozy** and sign in.

### Step 2. Connect your accounts in Pozy

Connect every account the clip should go to: Instagram (a professional account), TikTok, YouTube, LinkedIn, X, and Facebook or Threads if you use them. Your first 7 days of Pozy are free.

### Step 3. Add the six skills

Download the pack at the end of this page and unzip it. Each folder in **Skills** is one skill.

- **Claude (web or desktop):** zip each folder on its own, then upload it in **Settings, Capabilities, Skills**.
- **Claude Code:** copy the six folders into `.claude/skills` in your project, or `~/.claude/skills` to have them everywhere.

You need a paid Claude plan (Pro or above) for skills and custom plugins.

### Step 4. Get your clip to Pozy

**Claude on the web or desktop** needs a link to the clip, not the file on your laptop. Upload it to Dropbox or Google Drive and share it as "anyone with the link", or use a link from your own site. Claude copies it into Pozy (up to 200 MB), so every platform fetches the same file.

**Claude Code** can take the file straight from your computer: give it the file or the folder, and it uploads each clip through Pozy's own upload link.

### Step 5. Run them in order, in one chat

Start a new chat and type `/clip-captions`. Each skill picks up where the last one stopped. Run /clip-trial before /clip-times if you want the Instagram version as a trial reel, then come back to the same chat two days later for /clip-score.

## The six skills

### 1. One caption, rewritten for every app: /clip-captions

Your caption, rewritten the way each platform reads: a first line that stops the scroll on Instagram, three to five searchable hashtags on TikTok, a title under 70 characters on YouTube Shorts, a hook that works before "see more" on LinkedIn, one line on X. It keeps your facts and your voice, adds nothing you didn't say, and shows you the table before anything is posted.

**Prompt: Captions for every app**

~~~text
/clip-captions Here is my clip: [PUBLIC LINK TO THE CLIP]. My caption: "[YOUR CAPTION]". Write a version for Instagram, TikTok, YouTube Shorts, LinkedIn and X, and show me the table before anything posts.
~~~

### 2. The cover frame and the settings: /clip-cover

The cover is the frame people judge your clip by in the grid and the feed. Claude picks the moment that reads at thumbnail size (one subject, sharp, nothing near the edges), or uses the timestamp you give it, and sets it on TikTok. It asks you TikTok's questions: who can watch, comments, duets and stitches, the AI-generated label, and whether it promotes a business. If you have the cover as an image, it uses it on Instagram and YouTube too.

**Prompt: Cover and settings**

~~~text
/clip-cover The best moment for the cover is at [TIMESTAMP, e.g. 0:03]. Set it on TikTok, ask me the TikTok settings, and tell me what happens on Instagram and YouTube.
~~~

### 3. Each app at its own best time: /clip-times

Posting everything at 9 a.m. is the easy default. Claude reads when your own posts did best on each platform, picks the next good slot for each one inside the next two days, and shows you the plan. After your yes it creates one Pozy post with a caption and a time per platform, and keeps the post id for the scoreboard.

If an account doesn't have enough posts yet to tell, Claude says so and uses a sensible default for that platform, labelled as a default.

**Prompt: Best time per app**

~~~text
/clip-times Schedule it on every platform at that platform's best time in the next 48 hours, from my own results. My time zone is [TIME ZONE]. Show me the plan first.
~~~

### 4. Instagram as a trial reel: /clip-trial

A trial reel goes to people who don't follow you first. Your followers only see it when you share it (manual), or when it does well with non-followers (auto). It's how you test a clip on new people without it sitting on your grid first.

**Prompt: Trial reel**

~~~text
/clip-trial Post the Instagram version as a trial reel, [MANUAL / AUTO].
~~~

### 5. The scoreboard, 48 hours later: /clip-score

The craziest one. Two days after the clip went out, Claude pulls the views, watch time, completion, shares and saves from every platform, and compares each one to that account's usual (the median of its last 30 days). So 2,000 views on an account that usually gets 500 beats 5,000 on one that usually gets 10,000. You get one table and one line: where the clip won, and the number that made it win.

Claude doesn't run in the background, so come back to the chat and type /clip-score, or set the prompt as a scheduled task if your Claude plan has them.

**Prompt: The scoreboard**

~~~text
/clip-score It's been 48 hours. Pull the results from every platform, compare each one to that account's usual, and tell me where the clip won.
~~~

### 6. A second life for the winner: /clip-encore

About a week later, the winner goes out again on the platform where it won, with a new first line and a new cover, at that platform's best time. On Instagram it can go out as a trial reel again, to people who missed it. Platforms show repeats to fewer people, which is why the caption and the cover change. One encore per clip, and no promises: some second runs do better, some don't.

**Prompt: Encore**

~~~text
/clip-encore Post the winner again next week on the platform where it won, with a new caption and a new cover. Show me two captions to pick from.
~~~

## Good to know

- **It's your accounts.** Everything posts as you, through the accounts you connected in Pozy, and only after your yes.
- **TikTok asks you to confirm.** TikTok requires you to see the caption and settings and agree before it posts. Claude shows them and waits.
- **Numbers come from the platforms.** If a platform doesn't report a metric, the scoreboard says so instead of guessing.
