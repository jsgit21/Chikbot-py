from cogs.chicken_reactions.chicken_reactions_cog import matching_emojis
from shared.emojis import CHICKEN_EMOJI, EGG_EMOJI, ROOSTER_EMOJI


def test_matches_whole_trigger_word_case_insensitively():
    assert matching_emojis('Big CHICKEN energy') == {CHICKEN_EMOJI}


def test_ignores_trigger_word_inside_longer_word():
    assert matching_emojis('cocktail at the peacock bar, not a speck of eggs') == set()


def test_collects_one_emoji_per_matched_group():
    assert matching_emojis('the rooster laid an egg') == {ROOSTER_EMOJI, EGG_EMOJI}


def test_ignores_removed_everyday_words():
    assert matching_emojis('the bot said ai killed corp and kree') == set()
