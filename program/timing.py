from festival import Problem


def build_timeline(source_ms, segments):
    if type(source_ms) is not int or source_ms <= 0:
        raise Problem('invalid_source_duration', 400)
    if not isinstance(segments, list) or not segments:
        raise Problem('empty_or_invalid_cut', 400)
    source_intervals = []
    for segment in segments:
        if not isinstance(segment, list) or len(segment) != 2:
            raise Problem('invalid_segment', 400)
        left, right = segment
        if type(left) is not int or type(right) is not int or not 0 <= left < right <= source_ms:
            raise Problem('invalid_segment_bounds', 400)
        source_intervals.append((left, right))

    in_source_order = sorted(source_intervals)
    for (_, right), (following, _) in zip(in_source_order, in_source_order[1:]):
        if right > following:
            raise Problem('overlapping_segments', 400)

    timeline = []
    start = 0
    for left, right in source_intervals:
        end = start + right - left
        timeline.append({'source': [left, right], 'program': [start, end]})
        start = end
    return {'duration_ms': start, 'timeline': timeline}
