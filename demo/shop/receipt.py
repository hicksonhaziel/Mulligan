"""Print the receipt for one order. Ends with 1 if the total cannot be right."""

from pathlib import Path

shop = Path(__file__).parent
settings = dict(
    line.split("=", 1) for line in (shop / "settings").read_text().split("\n") if line
)
german = settings["numbers"] == "german"


def read(text):
    """A number as people write it here: 1,250.00 or, in German, 1.250,00."""
    return float(
        text.replace(".", "").replace(",", ".") if german else text.replace(",", "")
    )


def write(number):
    text = f"{number:,.2f}"
    return text.translate(str.maketrans(",.", ".,")) if german else text


prices = dict(
    line.split(";") for line in (shop / "prices").read_text().split("\n") if line
)
total = 0
print(settings["name"])
for line in (shop / "order").read_text().split("\n"):
    if line:
        count, item = line.split(" ", 1)
        cost = int(count) * read(prices[item])
        total += cost
        print(f"{count} {item:<14}{write(cost):>12}")
print(f"{'Total':<16}{write(total):>12}")
print(settings["footer"])
raise SystemExit(0 if 0 < total < 50 else 1)
