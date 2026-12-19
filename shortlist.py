from pathlib import Path
import re
LIMIT = 2

def picks(folder, names):
    report = Path(folder) / "CLIP_REVIEW.txt"
    hooks = {}
    if report.exists():
        for block in re.split(r"(?m)^\d+\. ", report.read_text(encoding="utf-8")):
            name = re.match(r"READY \| (.+)", block)
            t = re.search(r"Opening activity: (\d+):([\d.]+)", block)
            if name and t:
                hooks[name[1].strip().casefold()] = int(t[1])*60 + float(t[2])
    # Prefer an early opening while retaining the reviewer's overall ranking.
    def cost(pair):
        rank, name = pair
        return rank + 2 * min(5, hooks.get(name.casefold(), 5))
    ranked = sorted(enumerate(names), key=cost)
    return [name for _,name in ranked[:LIMIT]]

def shortlist(folder, ready):
    chosen = picks(folder, [r["file"] for r in ready])
    lines = ["POST FIRST - editorial suggestions only", *chosen, "",
             "Review the opening, ending, title and footage permissions.",
             "Asia/Dhaka trials | YouTube 14:00/21:00 | Facebook 16:00/22:00 | Instagram 13:00/21:00",
             "Record views after 24 and 72 hours.",
             "No automatic posting. Confirm the final selection in the uploader."]
    (Path(folder)/"TOP_2.txt").write_text("\n".join(lines), encoding="utf-8")
    print("Shortlist:", *chosen, sep="\n")
