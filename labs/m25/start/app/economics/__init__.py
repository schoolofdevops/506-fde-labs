"""The business case (module 20): the cost of one successful task, a range for one month, a break-even and a recommendation the numbers support.

money.py      money and counts, rounded half up from exact values (never a binary float)
rules.py      the cost of one successful task, which refuses a count too small to divide by (you write it, test first)
model.py      one month from an assumptions file: counts, hours, money, cash, break-even and the recommendation, as pure functions
measured.py   what the application recorded and what the practice weeks hold, printed beside the assumptions
store.py      reads those figures from the database (read only)
__main__.py   the command line: uv run python -m app.economics --help
"""
