"""The distance engine: distributions, the Jensen-Shannon distance, the
parity noise, the ranks and the closed status words.

All arithmetic is exact fraction arithmetic on top of the fixed-point
logarithm, so the same recording gives the same numbers on every operating
system. No answer string ever reaches the output from here: the engine
returns counts, fractions and closed words only.
"""

from fractions import Fraction

from .fixedmath import TIE, lg

WITHIN = "within_noise_allowance"
BEYOND = "beyond_noise_allowance"
NEAREST_DECLARED = "nearest_is_declared"
NEAREST_OTHER = "nearest_is_other"
TOO_FEW = "too_few_samples"
MEASURED = "measured"
DECLARED_SEPARATED = "declared_separated"
CONFUSABLE = "confusable"
OTHER_SEPARATED = "other_separated"


def distribution(counts, total):
    """Exact probabilities from {answer: count} and the cell total.

    An empty cell (no samples in this half of a parity split) gives an empty
    distribution, which the distance below treats as all-zero.
    """
    if not total:
        return {}
    return {answer: Fraction(count, total)
            for answer, count in counts.items()}


def jsd_cell(p_side, q_side):
    """The Jensen-Shannon distance of two distributions of one cell.

    Base 2, no square root, so the value stays between 0 and 1. A missing
    answer carries probability zero and contributes nothing.
    """
    answers = set(p_side) | set(q_side)
    total = Fraction(0)
    for answer in answers:
        p_value = p_side.get(answer, Fraction(0))
        q_value = q_side.get(answer, Fraction(0))
        middle = (p_value + q_value) / 2
        if p_value:
            total += p_value * lg(p_value / middle) / 2
        if q_value:
            total += q_value * lg(q_value / middle) / 2
    return total


def average_distance(sides_a, sides_b, cells):
    """The mean cell distance over the given cells."""
    total = Fraction(0)
    for cell in cells:
        total += jsd_cell(sides_a[cell], sides_b[cell])
    return total / len(cells)


def cell_noise(cells_data, cell):
    """The parity distance of one cell: the even-index half against the
    odd-index half. An empty half contributes probability zero."""
    data = cells_data[cell]
    even = distribution(data.even_counts, data.even_total)
    odd = distribution(data.odd_counts, data.odd_total)
    return jsd_cell(even, odd)


def parity_noise(cells_data, cells):
    """The noise of one recording: split every cell into the even-index and
    the odd-index samples, measure their distance, and average it over the
    shared cells."""
    total = Fraction(0)
    for cell in cells:
        total += cell_noise(cells_data, cell)
    return total / len(cells)


def common_cells(observation, references, min_samples):
    """The shared cells: present in the observation and in every reference,
    with a total of at least min_samples samples across all inputs, sorted
    by cell id."""
    shared = set(observation.cells)
    for reference in references:
        shared &= set(reference.cells)
    selected = []
    for cell in sorted(shared):
        total = observation.cells[cell].total
        for reference in references:
            total += reference.cells[cell].total
        if total >= min_samples:
            selected.append(cell)
    return selected


def allowance_word(distance, s_obs, s_ref):
    """The closed word for the allowance rule d <= s_obs + s_ref."""
    if distance <= s_obs + s_ref:
        return WITHIN
    return BEYOND


def margin_word(m, n):
    """The closed word for the margin rule on exact fractions.

    The margin m separates the declared reference from the nearest other
    one when it is larger than the allowance n; the other reference
    separates when m is below minus n; everything in between, including
    the exact boundaries, stays confusable.
    """
    if m > n:
        return DECLARED_SEPARATED
    if m < -n:
        return OTHER_SEPARATED
    return CONFUSABLE


def margin_of(result, declared_name):
    """The margin between the declared reference and the nearest other one.

    Returns None while there is no other reference. Every value is an
    exact fraction; the nearest other reference is the one with the
    smallest distance, and equal distances pick the first name.
    """
    entries = result.get("references") or []
    if len(entries) < 2:
        return None
    declared = next(entry for entry in entries
                    if entry["name"] == declared_name)
    next_distance, next_name = min(
        (entry["distance"], entry["name"]) for entry in entries
        if entry["name"] != declared_name)
    m = next_distance - declared["distance"]
    n = result["s_obs"] + declared["noise"]
    return {"next": next_name, "next_distance": next_distance,
            "value": m, "allowance": n, "word": margin_word(m, n)}


def ranks_and_nearest(names, distances):
    """Ranks on the shared cells.

    The references are sorted by distance (equal distances by name). A
    reference joins the rank of the group it lands in: a new group starts
    when the distance moves away from the distance that opened the group by
    1e-9 or more. The nearest set is the first group (everything within
    1e-9 of the smallest distance).
    """
    order = sorted(range(len(names)),
                   key=lambda index: (distances[index], names[index]))
    ranks = [0] * len(names)
    group_distance = None
    group_rank = 0
    for position, index in enumerate(order, 1):
        if (group_distance is None
                or distances[index] - group_distance >= TIE):
            group_rank = position
            group_distance = distances[index]
        ranks[index] = group_rank
    nearest = {names[index] for index in order
               if distances[index] - distances[order[0]] < TIE}
    return ranks, nearest


def room_of(result, declared_name):
    """The allowance slack: s_obs + s_ref - distance, as an exact fraction.

    Returns None when the result is too_few_samples. A negative value
    means the distance sits outside the allowance.
    """
    if result["status"] == TOO_FEW:
        return None
    declared = next(entry for entry in result["references"]
                    if entry["name"] == declared_name)
    return result["s_obs"] + declared["noise"] - declared["distance"]


def coverage(observation, reference):
    """The unseen-answer coverage of one observation against one reference.

    Common cells are the cells present in both, with no sample-count
    filter. For each common cell, the unseen samples are the observation
    samples whose normalized answer never appears in the reference's
    answer set for that cell.
    """
    common = sorted(set(observation.cells) & set(reference.cells))
    unseen_total = 0
    samples_total = 0
    per_cell = []
    for cell in common:
        obs_data = observation.cells[cell]
        ref_answers = set(reference.cells[cell].counts)
        unseen = sum(count for answer, count in obs_data.counts.items()
                     if answer not in ref_answers)
        samples_total += obs_data.total
        unseen_total += unseen
        if unseen:
            per_cell.append({"cell": cell, "unseen": unseen,
                             "samples": obs_data.total,
                             "share": Fraction(unseen, obs_data.total)})
    share = (Fraction(unseen_total, samples_total)
             if samples_total else None)
    return {
        "cells": len(common),
        "samples": samples_total,
        "unseen_samples": unseen_total,
        "unseen_share": share,
        "per_cell": per_cell,
    }


def compare(observation, references, declared_name, min_samples, min_cells):
    """The full comparison of one observation against its references.

    Returns a dict with exact fractions and closed words. When the shared
    cells stay below min_cells, the status and the nearest word are both
    too_few_samples and no distances are computed.
    """
    cells = common_cells(observation, references, min_samples)
    result = {
        "cells": cells,
        "min_samples": min_samples,
        "min_cells": min_cells,
    }
    if len(cells) < min_cells:
        result["status"] = TOO_FEW
        result["nearest"] = TOO_FEW
        return result

    observed = {}
    for cell in cells:
        data = observation.cells[cell]
        observed[cell] = distribution(data.counts, data.total)
    distances = {}
    noises = {}
    per_cell = {}
    for reference in references:
        side = {}
        for cell in cells:
            data = reference.cells[cell]
            side[cell] = distribution(data.counts, data.total)
        distances[reference.name] = average_distance(observed, side, cells)
        noises[reference.name] = parity_noise(reference.cells, cells)
        per_cell[reference.name] = {
            cell: jsd_cell(observed[cell], side[cell]) for cell in cells
        }
    s_obs = parity_noise(observation.cells, cells)

    names = [reference.name for reference in references]
    ranks, nearest = ranks_and_nearest(
        names, [distances[name] for name in names])

    result["s_obs"] = s_obs
    result["references"] = [
        {
            "name": reference.name,
            "distance": distances[reference.name],
            "noise": noises[reference.name],
            "rank": ranks[position],
            "per_cell": per_cell[reference.name],
        }
        for position, reference in enumerate(references)
    ]
    declared_distance = distances[declared_name]
    result["status"] = allowance_word(
        declared_distance, s_obs, noises[declared_name])
    result["nearest"] = (NEAREST_DECLARED
                         if declared_name in nearest else NEAREST_OTHER)
    return result
