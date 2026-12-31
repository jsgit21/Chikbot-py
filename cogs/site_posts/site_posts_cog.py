import asyncio
import os
import datetime
import discord
from discord.ext import tasks, commands

from .site_client import fetch_announcements, mark_delivered
from constants import EST

MARK_ATTEMPTS = 3
SITE_ENV_NAMES = ['SITE_API_BASE', 'SITE_API_KEY', 'EVENTS_CHANNEL']
FAILURE_MESSAGE = 'Couldn\'t get today\'s posts from the website. Try /sync_site_posts later.'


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

        self.missing_env = [name for name in SITE_ENV_NAMES if not os.getenv(name)]
        if self.missing_env:
            print(f"Site posts are not set up, missing: {', '.join(self.missing_env)}")
        else:
            self.daily_site_posts.start()


    # Checks
    async def is_moderator(ctx):
        author_roles = ctx.author.roles
        mod_role = discord.utils.get(author_roles, name='Moderator', id=360455451852406797)
        return mod_role is not None

    # Commands
    @commands.check(is_moderator)
    @discord.slash_command(description='''Send any posts the website has ready.''')
    async def sync_site_posts(self, ctx):
        if self.missing_env:
            await ctx.respond('Site posts aren\'t set up yet.', ephemeral=True)
            return

        await ctx.defer(ephemeral=True)
        try:
            sent, failed = await self.send_due_posts()
            response = self.format_counts(sent, failed)
        except Exception as e:
            print(e)
            response = FAILURE_MESSAGE
        await ctx.respond(response, ephemeral=True)

    @sync_site_posts.error
    async def sync_site_posts_error(self, ctx, error):
        if isinstance(error, discord.errors.CheckFailure):
            luigi_fu = discord.utils.get(self.bot.emojis, name='luigi_fu')
            sit = discord.utils.get(self.bot.emojis, name='Sit')
            msg = f'Moderator privileges are required for this command {sit} {luigi_fu}'
            await ctx.respond(msg, ephemeral=True)
        else:
            raise Exception(error)


    @property
    def mod_channel(self):
        return self.bot.get_channel(self.CHANNEL_IDS['moderators'])


    @property
    def dev_channel(self):
        return self.bot.get_channel(self.DEV_CHANNEL_ID)


    def format_counts(self, sent, failed):
        if sent == 0 and failed == 0:
            return 'Nothing to post.'

        msg = f"Sent {sent} {'post' if sent == 1 else 'posts'}."
        if failed > 0:
            msg += f' {failed} failed.'
        return msg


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
            try:
                await self.dev_channel.send('\n'.join(problems))
            except Exception as e:
                print(e)

        return sent, failed


    @tasks.loop(time=datetime.time(hour=10, minute=00, tzinfo=EST))
    async def daily_site_posts(self):
        try:
            await self.send_due_posts()
        except Exception as e:
            print(e)
            # An error that escapes here would stop the loop until a restart
            try:
                await self.mod_channel.send(FAILURE_MESSAGE)
            except Exception as e:
                print(e)


    @daily_site_posts.before_loop
    async def before_daily_site_posts(self):
        await self.bot.wait_until_ready()


def setup(bot):
    bot.add_cog(Site_Posts(bot))
