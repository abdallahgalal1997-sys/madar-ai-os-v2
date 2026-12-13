"""Owner-only route display, bounded independently from visit analytics."""

from collections import Counter

from madar import core, location, visit_intelligence

POINT_LIMIT = 1200


def route_segments(events, settings):
    segments = []
    current = []
    incidents = Counter()
    for point in events:
        reason = visit_intelligence.invalid_reason(point, settings)
        if not reason and current:
            reason, _ = visit_intelligence.compare_points(current[-1], point, settings)
        if reason:
            incidents[reason] += 1
            if current:
                segments.append(current)
                current = []
            if reason != 'tracking_gap':
                continue
        current.append(point)
    if current:
        segments.append(current)
    return segments, incidents


def even_samples(items, count):
    if count == 1:
        return [items[0]]
    return [items[i * (len(items)-1) // (count-1)] for i in range(count)]


def limits(segments):
    if not segments:
        return []
    budget = POINT_LIMIT
    if len(segments) > budget // 2:
        segments = even_samples(segments, budget // 2)
    minimum = [min(2, len(segment)) for segment in segments]
    remaining = budget - sum(minimum)
    extra_total = sum(len(segment)-base for segment, base in zip(segments, minimum))
    if remaining >= extra_total:
        return segments
    result = []
    chosen = seen = 0
    for segment, base in zip(segments, minimum):
        seen += len(segment) - base
        allocated = seen * remaining // extra_total
        result.append(even_samples(segment, base + allocated - chosen))
        chosen = allocated
    return result


def read(db, company, user, role, session_id, *, postgres=False):
    core.require_role(role, 'owner')
    session = visit_intelligence.readable_session(db, company, user, role, session_id,postgres=postgres)
    settings = location.session_policy(db, company, session,postgres=postgres)
    now = location.now_ms()
    cutoff = session['expires_at'] if session['ended_at'] is None else session['ended_at']
    start, end = session['started_at'], min(cutoff, now)
    events = visit_intelligence.event_window(db, company, session_id, start, max(start, end),postgres=postgres)
    segments, incidents = route_segments(events, settings)
    sampled = limits(segments)
    displayed = [[{'latitude': round(point['latitude'], 5), 'longitude': round(point['longitude'], 5),
                   'captured_at': point['captured_at']} for point in segment] for segment in sampled]
    counts = sum(map(len, segments)), sum(map(len, displayed))
    return {'session':session_id, 'as_of':now, 'active':now < cutoff, 'segments':displayed,
            'source_points':counts[0], 'displayed_points':counts[1],
            'source_segments':len(segments), 'incidents':incidents}
