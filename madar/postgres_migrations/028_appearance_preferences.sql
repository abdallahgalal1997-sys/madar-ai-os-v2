CREATE TABLE appearance_preferences (
    user_id TEXT PRIMARY KEY REFERENCES users(id),
    mode TEXT NOT NULL CHECK (mode IN ('light','dark')),
    light_theme TEXT NOT NULL CHECK (light_theme IN ('classic','cloud')),
    dark_theme TEXT NOT NULL CHECK (dark_theme IN ('navy','graphite')),
    font_size TEXT NOT NULL CHECK (font_size IN ('normal','large')),
    revision BIGINT NOT NULL CHECK (revision>0)
);

-- Global account settings belong to the migration owner. Bound tenant roles have no policy.
ALTER TABLE appearance_preferences ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON appearance_preferences FROM PUBLIC;
