import asyncio
import os
import discord
from discord.ext import commands

from .site_client import fetch_announcements, mark_delivered

MARK_ATTEMPTS = 3


class Site_Posts(commands.Cog):

    def __init__(self, bot):
        self.bot = bot
        self.DEV_CHANNEL_ID = int(os.getenv('PERSONAL_DEV_CHANNEL'))
        self.CHANNEL_IDS = {
            'events': int(os.getenv('EVENTS_CHANNEL') or 0),
            'moderators': int(os.getenv('MODERATOR_CHANNEL')),
        }
        self.lock = asyncio.Lock()
        # Posts that were sent, but the website doesn't know it yet
        self.unmarked_keys = set()


    @property
    def dev_channel(self):
        return self.bot.get_channel(self.DEV_CHANNEL_ID)


    async def send_post(self, post):
        channel = self.bot.get_channel(self.CHANNEL_IDS.get(post['channel']))
        if channel is None:
            raise Exception(f"Unknown channel {post['channel']}")

        users = [discord.Object(id=int(user_id)) for user_id in post['mentionUserIds']]
        mentions = discord.AllowedMentions(everyone=False, roles=False, replied_user=False, users=users)
        await channel.send(post['content'], allowed_mentions=mentions)


    async def mark_post(self, key):
        for attempt in range(MARK_ATTEMPTS):
            try:
                await asyncio.to_thread(mark_delivered, key)
                return True
            except Exception as e:
                print(e)
        return False


    async def send_due_posts(self):
        # Returns the number of posts sent and failed
        sent = 0
        failed = 0
        problems = []

        # The command and the daily job could otherwise send the same post twice
        async with self.lock:
            for post in await asyncio.to_thread(fetch_announcements):
                key = post['key']

                if key not in self.unmarked_keys:
                    try:
                        await self.send_post(post)
                    except Exception as e:
                        print(e)
                        failed += 1
                        problems.append(f'Failed to send site post `{key}`: {e}')
                        continue
                    sent += 1
                    self.unmarked_keys.add(key)

                if await self.mark_post(key):
                    self.unmarked_keys.remove(key)
                else:
                    problems.append(f'Sent site post `{key}` but couldn\'t mark it delivered')

        if problems:
            await self.dev_channel.send('\n'.join(problems))

        return sent, failed


def setup(bot):
    bot.add_cog(Site_Posts(bot))
