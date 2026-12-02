def hall_accepts_grant(grant, version, hall):
    return grant['version'] == version and hall in grant['halls']


def rank_eligible_grants(grants, version, hall, occupied):
    eligible = [
        grant for grant in grants
        if grant['grant'] not in occupied and hall_accepts_grant(grant, version, hall)
    ]
    return sorted(eligible, key=lambda grant: grant['grant'])
