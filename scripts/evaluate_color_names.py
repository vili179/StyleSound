"""Score the colour names against survey colours that were not used to build them."""

import colorsys
import json
from pathlib import Path

from stylesound.color import hex_to_lab, name_color

RESULT = Path("docs/results/color_names.json")


def hue_rule(value: str) -> str:
    """Fixed hue ranges: the usual shortcut, written here as a baseline."""
    r, g, b = (byte / 255 for byte in bytes.fromhex(value.removeprefix("#")))
    hue, saturation, brightness = colorsys.rgb_to_hsv(r, g, b)
    if brightness < 0.2:
        return "black"
    if saturation < 0.15:
        return "white" if brightness > 0.85 else "gray"
    degrees = hue * 360
    if 15 <= degrees < 45:
        return "brown" if brightness < 0.65 else "orange"
    ends = [(15, "red"), (70, "yellow"), (165, "green"), (255, "blue"), (295, "purple")]
    ends += [(345, "pink"), (361, "red")]
    return next(name for end, name in ends if degrees < end)


def main() -> None:
    rows = json.loads(Path("tests/color_names_test.json").read_text())
    misses = [
        f"{term} -> {found}"
        for term, name, value in rows
        if (found := name_color(hex_to_lab(value))) != name
    ]
    report = {
        "colors": len(rows),
        "correct": len(rows) - len(misses),
        "hue_rule_correct": sum(hue_rule(value) == name for _, name, value in rows),
        "misses": misses,
    }
    RESULT.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
