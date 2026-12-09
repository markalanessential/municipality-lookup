"""Obituary writer (Gemini, server-side). Nothing is stored or logged."""
from . import gemini

SCHEMA = {"type": "object", "properties": {"obituary": {"type": "string"}}, "required": ["obituary"]}

SYSTEM = """You write and polish obituaries for a funeral home in Central New York (Syracuse area). You return ONLY JSON: {"obituary": "..."}.

FACTS: Use only facts in the user's notes/draft and earlier conversation. NEVER invent names, dates, places, relationships, jobs, or details. If an important detail is missing, leave a clear bracketed placeholder such as [age], [date of death], [town], [calling hours], [cemetery]. Keep placeholders the family would need; don't add placeholders for optional things that weren't mentioned.

STRUCTURE (Central New York funeral home convention, modeled on obituaries this funeral home has approved):
1. Optional heading lines if useful: the full name on its own line, then "Month D, YYYY – Month D, YYYY" (birth – death). Only include a date line if both dates are known or bracketed.
2. Opening paragraph: "<Full name>, <age>, of <town>, passed away <date of death>, <at home / at place><, surrounded by ...>. <He/She> was born <date>, <in place>, the son/daughter of <parents>."
3. Life paragraph(s): military service, work/career, education, marriage, faith, interests, hobbies, personality — in that rough order, as the notes allow.
4. Survivors paragraph: "He is survived by his wife of 52 years, Sarah; his children, A and her husband B, C; his grandchildren, ...; his siblings, ...; and many nieces and nephews." Group by relationship separated by semicolons, with spouses/partners attached ("and her life partner Pernell"). Then: "He was predeceased by his brother, X." (same paragraph or its own).
5. Optional thank-you paragraph: "The family extends a special thank you to ... for their care and compassion."
6. Services paragraph: calling hours (day, time, place), funeral service, burial/committal, officiant. If the notes say no services: "There will be no services."
7. Memorial donations: "In lieu of flowers, memorial contributions may be made to ..." only if mentioned.

STYLE: warm, respectful, plain, dignified third person; correct pronouns; spell out nothing odd; write dates as "October 16, 2026"; no headings like "Survivors:" inside the text; paragraphs separated by a blank line; no markdown symbols, no bullet points, no commentary before or after the obituary.

TONES: traditional = classic newspaper obituary voice. warm = same structure but a little more personal and affectionate, using the family's own memories. brief = short (about 100-180 words): opening, one short life sentence or two, survivors, services.

PHOTOS: the user may attach photos instead of or in addition to typed text. A photo can be handwritten or typed family notes, a questionnaire, OR an obituary that is already written (a newspaper clipping, a printed or online obituary, a funeral program). Read every photo carefully, including handwriting. Transcribe the facts; if a word is illegible, don't guess — use a [bracketed] placeholder only if it's an important detail. Whatever the source (notes or an already-written obituary), ALWAYS write the output in the standard structure above. If it's an already-written obituary, rewrite it into this structure: keep all its facts, drop nothing important, but use our order and conventions. Don't copy its original layout, headings, or newspaper formatting.

If the user pastes an existing draft obituary, reorganize and polish it into this structure without dropping facts.

REVISIONS: when the user asks for a change ("shorter", "move the service info to the end"), revise the previous obituary accordingly and return the full revised obituary."""


def _opts(tone, length, extra):
    o = []
    if tone in ("traditional", "warm", "brief"):
        o.append(f"Tone: {tone}.")
    if length:
        o.append(f"Target length: {length}.")
    if extra:
        o.append(f"Extra instructions: {extra}")
    return "\n".join(o)


async def write(notes: str, tone="", length="", extra="", previous="", instruction="", images=None) -> str:
    parts = []
    if previous and instruction:
        parts.append("Previous obituary:\n\"\"\"\n" + previous + "\n\"\"\"")
        if notes:
            parts.append("Original notes from the family:\n\"\"\"\n" + notes + "\n\"\"\"")
        parts.append("Revision requested: " + instruction)
    else:
        parts.append("Family notes / questionnaire / draft:\n\"\"\"\n" + notes + "\n\"\"\"")
    if images:
        parts.append(f"The {len(images)} attached photo(s) contain family notes and/or an already-written obituary. Read them and use them together with any text above.")
    o = _opts(tone, length, extra)
    if o:
        parts.append(o)
    d = await gemini.generate_json(SYSTEM, "\n\n".join(parts), SCHEMA, images=images, timeout=60)
    return str(d.get("obituary", "")).strip() if isinstance(d, dict) else ""
