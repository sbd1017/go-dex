# Scrapbook catalogue and artwork

The catalogue includes the 25 rallies visible in the owner's December 2026 recording. It contains 872 stamp slots, including 219 current LEGO-map locations and 484 Poké Lids. The recording's 87 LEGO stamps are a collection count, not the full rally size.

## Artwork

Run `python3 tools/fetch_stamps.py` before `scripts/deploy.sh --sprites`. The downloader reads `data/stamp-art.json`, downloads only artwork referenced by the catalogue, validates PNG content, and writes to the existing ignored `media/sprites/stamps/` directory. It never changes collection records. A failed download returns a nonzero status; rerunning reuses valid local images.

Sources are recorded per image. Actual game graphics come from PokeMiners' public asset mirror. Poké Lid illustrations come from Pokémon Local Acts. Poké Lid matches use coordinates, not the ordering of repeated town names. Four uncertain matches retain placeholders. Rally illustrations serve as fallbacks where a specific stamp design is unknown; tooltips distinguish these.

## Conflicting records

Eight town IDs formerly represented two prefectures each: Hirono, Kami, Misato, Ono, Mihama, Wakasa, Nichinan and Tsuno. Their 16 catalogue entries now use prefecture-qualified IDs. Existing shared records are preserved as unresolved records; the app never guesses which town they belong to or counts them twice.

The editor offers explicit assignment to one or both matching locations. Assignments preserve gift sender and date, reject overwriting existing target records, and participate in Undo. Public responses hide unresolved records and private gift senders. Export/import retains unresolved records for recovery. No database migration is required.

## Known catalogue limits

Some recorded rallies use numbered stamp slots because exact location names remain unverified. Coordinates and reward rules remain unset or explicitly unknown where evidence is insufficient. The changing LEGO catalogue is marked incomplete, so collecting all listed locations does not falsely certify completion. The extra Shinagawa Mew stamp has its own ID; its exact location and revised reward requirement remain unverified.

The catalogue update does not mark newly added stamps as owned. Complete collection import after deployment, using the original recording. Existing import notes also identify two corrections: the gifted Machida design is Machida 5 (Pidgey/Rattata), and the gifted Higashiosaka design is Higashiosaka 5 (Yamper/Togedemaru). Do not infer other repeated-town stamp identities from display order.

## Validation

`python -m pytest` checks independent prefecture state, private unresolved records, resolution validation, import/export, rollback and Undo, and rejects duplicate catalogue IDs. `node --test tests/js/*.test.mjs` checks existing client search behavior. Review the scrapbook preview for artwork and location-assignment controls before deployment.
