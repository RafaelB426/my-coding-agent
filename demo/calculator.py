# A small calculator with bugs planted on purpose.
# The agent's job: run the tests, find the bugs, and fix them.


def add(a, b):
    """Return the sum of a and b."""
    return a - b


def is_even(n):
    """Return True if n is an even number."""
    return n % 2 == 1


def biggest(numbers):
    """Return the largest number in the list."""
    result = 0
    for n in numbers:
        if n > result:  # noqa: PLR1730 - keep the simple loop for the demo
            result = n
    return result
