# Audio sources and attribution

All source tracks come from the **YouTube Audio Library**. The app trims them into short event clips
(`services/sound_design.py`, output in `assets/sounds/events/`) and processes them with EQ, compression, reverb,
and pitch-shifted layers. Credit lines are added to the word game video description via `music_credits()`.

| File | Title / artist | Used for | Attribution requirement |
| --- | --- | --- | --- |
| `Silent Partner - Game Show.mp3` | Game Show - Silent Partner | intro, outro, bonus sting | Verify in YouTube Studio > Audio Library |
| `Jimmy Fontanez_Media Right Productions - Tick Tock.mp3` | Tick Tock - Jimmy Fontanez / Media Right Productions | thinking-time bed, countdown ticks | Verify in YouTube Studio > Audio Library |
| `YouTube Audio Library - Magic Chime.mp3` | Magic Chime - YouTube Audio Library | reveal and celebrate chimes | Verify in YouTube Studio > Audio Library |

The attribution requirement for each track is shown in the Audio Library's "Attribution" column and can change;
it was not verified when this record was created. Update the last column once confirmed, and copy any required
credit text into `TRACK_CREDITS` in `services/sound_design.py`.

When adding a new track, add a row here with its source URL, license/attribution text, and the events it feeds.
