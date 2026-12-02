from collections import defaultdict


def build_venue_chronology(venues, plays):
    by_hall = defaultdict(list)
    for receipt in plays:
        by_hall[receipt['hall']].append(receipt)
    result = []
    for hall in sorted(set(venues).union(by_hall)):
        ordered = sorted(by_hall[hall], key=lambda play: play['sequence'])
        result.append({
            'hall': hall,
            'plays': ordered,
            'duration_ms': sum(play['duration_ms'] for play in ordered),
        })
    return result
