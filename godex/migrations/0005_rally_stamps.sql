-- The Scrapbook: GO Stamp Rally stamps you have and the reward encounters you claimed. The rallies themselves
-- (stamps, coordinates, rewards) live in data/rallies.json; these rows only name them by id.
CREATE TABLE rally_stamps (
    rally_id TEXT NOT NULL,
    stamp_id TEXT NOT NULL,
    how      TEXT NOT NULL CHECK (how IN ('self', 'gift')),   -- collected yourself, or a gift from a friend
    friend   TEXT NOT NULL DEFAULT '',                         -- who sent the gift (only you see it)
    got_on   TEXT,                                             -- YYYY-MM-DD
    PRIMARY KEY (rally_id, stamp_id)
);
-- reward_id: '' for a rally with one reward, the stamp id ("each"), or "<group>#<n>" ("pairs": the nth reward of a group).
CREATE TABLE rally_rewards (
    rally_id   TEXT NOT NULL,
    reward_id  TEXT NOT NULL,
    claimed_on TEXT,
    PRIMARY KEY (rally_id, reward_id)
);
