# Lotto Results

A personal, installable web app (PWA) for Philippine PCSO lotto results.

- **Results**: latest winning numbers and jackpots of the five jackpot games, and every game by draw date.
- **My numbers**: save six-number combinations and see how many numbers match each draw. Saved on the device only.
- **Hot numbers**: how often each number was drawn.

## How it updates

`.github/workflows/update.yml` runs `scripts/update.py` a few times each night after the 9 PM draw (Manila time).
The script reads the public results listings of GMA News and Inquirer, checks every draw against the game's rules,
and rewrites `data/results.json`. The app loads that file each time it opens.

Run it by hand: `python3 scripts/update.py 4` (the number is how many days back to check).

## Install on iPhone

Open the site in Safari, tap Share, then **Add to Home Screen**.

## Note

Results are a convenience copy and can be wrong or late. Confirm against the official PCSO draw before
claiming or discarding a ticket. This project is not affiliated with PCSO.
