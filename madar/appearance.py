from madar import core

DEFAULT = {'mode':'light','light_theme':'classic','dark_theme':'navy','font_size':'normal','revision':0}
OPTIONS = {
    'mode': ('light','dark'),
    'light_theme': ('classic','cloud'),
    'dark_theme': ('navy','graphite'),
    'font_size': ('normal','large'),
}


def settings(db, user):
    row = core.one(db, """SELECT mode,light_theme,dark_theme,font_size,revision FROM appearance_preferences
                           WHERE user_id=?""", user['id'])
    return dict(row) if row is not None else dict(DEFAULT)


def update(db, user, data):
    if set(data) != {*OPTIONS, 'revision'} or type(data['revision']) is not int:
        raise core.Problem(400, 'invalid_appearance')
    if any(data[key] not in choices for key, choices in OPTIONS.items()):
        raise core.Problem(400, 'invalid_appearance')
    current = settings(db, user)
    if all(data[key] == current[key] for key in OPTIONS):
        return current
    if data['revision'] != current['revision']:
        raise core.Problem(409, 'appearance_changed')
    db.execute("""INSERT INTO appearance_preferences VALUES (?,?,?,?,?,?) ON CONFLICT(user_id) DO UPDATE SET
                  mode=excluded.mode, light_theme=excluded.light_theme, dark_theme=excluded.dark_theme,
                  font_size=excluded.font_size, revision=excluded.revision""",
               (user['id'],data['mode'],data['light_theme'],data['dark_theme'],data['font_size'],current['revision']+1))
    return settings(db, user)
