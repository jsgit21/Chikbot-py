import random
import re

from discord.ext import commands

from shared.emojis import CHICKEN_EMOJI, CHIKBOT_EMOJI, EGG_EMOJI, HATCHLING_EMOJI, ROOSTER_EMOJI

REACTION_ODDS = 10

EMOJI_WORDS = {
    EGG_EMOJI: ["egg"],
    ROOSTER_EMOJI: ["cock", "rooster"],
    HATCHLING_EMOJI: ["scared", "coward"],
    CHIKBOT_EMOJI: ["ai"],
    CHICKEN_EMOJI: ["chicken", "cluck", "bawk", "feathers", "poultry", "peck"],
}

_WORD_PATTERNS = {
    emoji: re.compile(rf"\b({'|'.join(map(re.escape, words))})\b", re.IGNORECASE)
    for emoji, words in EMOJI_WORDS.items()
}


def matching_emojis(content: str) -> set:
    return {emoji for emoji, pattern in _WORD_PATTERNS.items() if pattern.search(content)}


class Chicken_Reactions(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.Cog.listener()
    async def on_message(self, message):
        if message.author.bot:
            return
        emojis = matching_emojis(message.content)
        if emojis and random.randint(1, REACTION_ODDS) == 1:
            await message.add_reaction(random.choice(list(emojis)))


def setup(bot):
    bot.add_cog(Chicken_Reactions(bot))
