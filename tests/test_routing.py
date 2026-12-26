import re

from accesspath.places import all_places
from accesspath.routing import feet, route


def test_directions_add_up_to_the_stated_distance():
    for pid, place in all_places().items():
        if place.kind != "building" or not (r := route(pid)).found:
            continue
        legs = [int(n) for step in r.steps for n in re.findall(r"about (\d+) feet", step)]
        total = feet(r.distance_m)
        # Each leg is rounded to 50 feet, so two legs can differ from the total by one step.
        assert abs(sum(legs) - total) <= 50 * (len(legs) - 1), pid
