# Chikbot-py
Personal discord bot using the Py-cord library

## Deploying

chikbot runs as a systemd service from `/opt/chikbot` on `jsvps`. To ship `main`,
SSH in and run `./deploy.sh` from that directory.

The script refuses to run on a dirty tree or on any branch but `main`, skips the
restart when there is nothing new to pull, reinstalls dependencies only when
`requirements.txt` changed, and fails the deploy if the bot is not healthy five
seconds after the restart.

## Site posts

The website writes posts and chikbot sends them. Chikbot checks for them every
day at 10 AM Eastern, and mods can run the same check with `/sync_site_posts`.

Set `SITE_API_BASE`, `SITE_API_KEY` and `EVENTS_CHANNEL` in `.env` to turn it on.
The bot still starts without them.
