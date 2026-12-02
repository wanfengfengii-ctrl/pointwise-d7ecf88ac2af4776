def hall_accepts_grant(grant, version, hall):
    return grant['version'] == version and hall in grant['halls']


def grant_accepts_halls(grant, version, halls):
    return grant['version'] == version and all(hall in grant['halls'] for hall in halls)


def rank_eligible_grants(grants, version, hall, occupied):
    eligible = [
        grant for grant in grants
        if grant['grant'] not in occupied and hall_accepts_grant(grant, version, hall)
    ]
    return sorted(eligible, key=lambda grant: grant['grant'])


def rank_eligible_grants_for_halls(grants, version, halls, occupied):
    eligible = [
        grant for grant in grants
        if grant['grant'] not in occupied and grant_accepts_halls(grant, version, halls)
    ]
    return sorted(eligible, key=lambda grant: grant['grant'])
