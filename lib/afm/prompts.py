# SPDX-License-Identifier: copyleft-next-0.3.1
"""Fixed test prompts. The topics come from unrelated fields so that a
new topic asks for experts that an earlier topic did not load."""

import random

TOPICS = [
    "how ocean tides work",
    "how sourdough bread is baked",
    "the rules of cricket",
    "how a diesel engine works",
    "the causes of the French Revolution",
    "how vaccines train the immune system",
    "how to prune an apple tree",
    "the plot structure of a detective novel",
    "how a suspension bridge carries load",
    "the life cycle of a star",
    "how interest rates affect house prices",
    "the grammar of Japanese particles",
    "how a compiler allocates registers",
    "how glaciers shape valleys",
    "the history of the printing press",
    "how to tune a guitar by ear",
    "how honey bees choose a new nest",
    "the chemistry of soap",
    "how a jury trial proceeds",
    "the tactics of the chess endgame",
    "how to brew green tea",
    "how plate tectonics causes earthquakes",
    "the anatomy of the human knee",
    "how sailing boats go upwind",
    "how a blockchain reaches agreement",
    "the water cycle in a rain forest",
    "how wool is spun into yarn",
    "the origin of the Olympic games",
    "how a radio receiver selects a station",
    "how to write a sonnet",
    "how cheese is aged",
    "the physics of a spinning top",
    "how a central bank prints money",
    "how migratory birds find their way",
    "the building of the Roman roads",
    "how a camera lens focuses light",
    "how to train for a marathon",
    "the logic of a binary search",
    "how volcanoes erupt",
    "how antibiotics kill bacteria",
    "how an orchestra is arranged on stage",
    "the trade routes of the Silk Road",
    "how coral reefs grow",
    "how a mechanical watch keeps time",
    "how rice is grown in terraces",
    "the rules of a haiku",
    "how airliners are pressurized",
    "how a court interprets a contract",
]

FORMS = [
    "Explain {t}, in three paragraphs.",
    "Write a short lecture about {t}.",
    "Describe {t} for a new student, in three paragraphs.",
]

REPEAT = "Explain how ocean tides work, in three paragraphs."
SHORT = "Name three colors."
LONG = "Write a long, detailed essay about the history of bridges."


def fresh(n, seed, skip=0):
    """Return n prompts on n different topics, chosen by the seed.

    The seed shuffles the topic list once. A caller takes n topics
    after the first `skip`, so that two tests of one run that use
    different slices never ask about the same topic.
    """
    rng = random.Random(seed)
    topics = rng.sample(TOPICS, len(TOPICS))[skip : skip + n]
    return [rng.choice(FORMS).format(t=t) for t in topics]


# Slices of the shuffled list, one per user, so that they do not overlap.
SLICE_REPEAT = 0  # cache/0001, one topic
SLICE_IDLE = 1  # cache/0003, one topic
SLICE_SET = 2  # cache/0002, ten topics
SLICE_STORAGE = 12  # the traced session, six topics
SLICE_DECODE = 18  # the decode session, six topics
