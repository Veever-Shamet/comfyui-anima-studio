"""Fixed-seed prompt expansion, matching web/data/templates.js without browser state."""

import json
import re

_INNER = re.compile(r"\{([^{}]*)\}")
_MASK = 0xFFFFFFFF


def _key(name):
    return " ".join(name.lower().split())


def _lists(source):
    """Accept the Studio lists file or a multiline widget with [name] sections."""
    if source.lstrip().startswith("{"):
        values = json.loads(source)
        if not isinstance(values, dict) or not all(isinstance(v, str) for v in values.values()):
            raise ValueError('Expected Studio lists as {"name": "first\\nsecond"}.')
        sections = {name: text.splitlines() for name, text in values.items()}
    else:
        sections = {}
        name = "list"
        for line in source.splitlines():
            text = line.strip()
            if text.startswith("[") and text.endswith("]") and text[1:-1].strip():
                name = text[1:-1]
            else:
                sections.setdefault(name, []).append(text)
    return {_key(name): [s for line in lines if (s := line.strip()) and not s.startswith("#")]
            for name, lines in sections.items()}


def _choices(seed):
    # Mulberry32 with the high and low words folded together as in Studio.
    state = (seed ^ (seed >> 32)) & _MASK
    while True:
        state = (state + 0x6D2B79F5) & _MASK
        mixed = ((state ^ (state >> 15)) * (state | 1)) & _MASK
        mixed ^= (mixed + (mixed ^ (mixed >> 7)) * (mixed | 61)) & _MASK
        yield (mixed ^ (mixed >> 14)) / (1 << 32)


def expand_prompts(prompt, negative, lists, seed, list_index):
    known = _lists(lists)
    draws = _choices(seed)
    taken = {}

    def choose(body, original):
        if "|" in body:
            options = [part.strip() for part in body.split("|")]
            return options[int(next(draws) * len(options))]
        name = _key(body.lstrip().removeprefix(">"))
        lines = known.get(name)
        if not lines:
            return original
        if body.lstrip().startswith(">"):
            return lines[list_index % len(lines)]
        used = taken.setdefault(name, set())
        if len(used) == len(lines):
            used.clear()
        options = [line for line in lines if line not in used] or lines
        chosen = options[int(next(draws) * len(options))]
        used.add(chosen)
        return chosen

    def fill(text):
        start = 0
        for _ in range(200):  # Same stop for recursive lists as the page.
            match = _INNER.search(text, start)
            if not match:
                break
            replacement = choose(match[1], match[0])
            if replacement == match[0]:
                start = match.end()
                continue
            text = text[:match.start()] + replacement + text[match.end():]
            start = 0
        return text

    return fill(prompt), fill(negative)
