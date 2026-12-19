"""Token estimates before a call, for the budget check. After the call the provider's own count
is recorded instead. Deliberately on the high side (about 3 characters a token, where English
averages about 4), so a budget is not passed by underestimating."""

import math

CHARS_PER_TOKEN = 3


def estimate(*texts: str) -> int:
    return sum(math.ceil(len(t) / CHARS_PER_TOKEN) for t in texts)
