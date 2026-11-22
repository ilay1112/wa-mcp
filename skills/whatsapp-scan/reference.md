# Event detection & formatting rules

## What counts as an event
A concrete plan the user is part of, with a resolvable date (and usually a time):
meetings, appointments (doctor, haircut, garage), dinners, BBQs, parties, trips, classes, calls with a set time, deadlines someone explicitly commits the user to.

Create an event only when there is **agreement or a firm announcement**:
- DM: one side proposes, the other accepts ("Thursday 8pm at mine?" → "great, see you") — or a business confirms an appointment for the user.
- Group: an organizer announces a plan to the group ("BBQ at Ronni's Friday 13:00, everyone's invited") and it is not obviously irrelevant to the user. Prefer plans the user reacted to / replied to / was addressed in.

## Ignore
- Promotions, sales, newsletters, cold outreach, bulk "join our webinar", news groups, forwarded chain messages (`Forwarded`, links-only).
- Vague intent with no date ("let's meet sometime", "next week maybe").
- Proposals the user declined or that were never answered (DMs) — unless a later message confirms.
- Past events (start time already before `generated_at`), unless it is an update to a tracked event.
- Events in `context` only — context is for understanding; detection is driven by `new_messages` (a new message may *confirm* or *change* something from context).

## Resolving date & time
- Relative words resolve against the **message's own timestamp** (a "tomorrow" sent at 23:50 on Monday means Tuesday). Hebrew: היום, מחר, מחרתיים, ביום ראשון…שבת, בשבוע הבא, בערב (~19:00 if no hour), בצהריים (~13:00), בבוקר (~09:00).
- 24h / am-pm / "8" in an evening plan context = 20:00.
- Time without date → the next occurrence after the message.
- No time at all but a definite day → all-day event (`allDay: true`), and say so in the description.
- Duration: use what is said ("for 2 hours", "until 22:00"); otherwise `settings.default_duration_minutes` (default 60; use 3 hours for parties/BBQs/dinners out if nothing is said).
- If two messages conflict, the **latest agreed** one wins. If it is genuinely unclear, don't guess: in interactive runs ask; in scheduled runs queue it as a pending `create` with a note.

## Title (`summary`)
The occasion itself, short and natural, in the language of the chat:
- "BBQ at Ronni's", "Drinks with the group at the bar", "Dentist – Dr. Cohen", "ארוחת ערב אצל סבתא".
- Include the host/person/place when it is what identifies the occasion. No dates, no "WhatsApp", no emojis.

## Description
Exactly this layout (plain text):

```
<1–3 sentences: what the occasion is about, who is involved, anything to bring / know.>

Source: WhatsApp — <group name> (group)            ← for groups
Source: WhatsApp — <contact name> (+<phone>)        ← for DMs

"<verbatim quote of the message that sets the plan>"
— <sender name> (+<phone>), <message date & time>

[wa-cal:<key>]
```
- The quote is copied **verbatim** from `text`/`transcript` (trim to the relevant sentence(s) if very long; mark cuts with …). Never paraphrase inside quotes. For voice notes write `(voice note, transcribed)` after the quote.
- If an update changed the time, add a line above the source block: `Updated <now date>: moved from <old> to <new>` followed by the new quote.
- Keep the final `[wa-cal:<key>]` marker — it is how the event is found again.

## Event key & matching updates
- `key` = `<chat_jid>#<slug>` where slug is 2–4 lowercase ascii words for the occasion (transliterate Hebrew), e.g. `972501234567@s.whatsapp.net#dinner-at-dana`, `1203...@g.us#bbq-ronni`.
- A plan **matches** a tracked event when it is in the same chat and is clearly the same occasion (same host/place/purpose), even if date/time differ — that is an update, reuse its `key`.
- Same chat, different occasion → new key.

## Location
Set `location` only when an address/place is stated ("at Ronni's" → "Ronni's place"; a full address or venue name as given).
