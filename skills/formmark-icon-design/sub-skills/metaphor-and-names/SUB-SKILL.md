---
name: metaphor-and-names
description: Choosing metaphors people already read, naming icons, and using FormMark's icon library as a reference without copying. Use when planning which icons a set needs and what each should show.
---

# Metaphor and names

## Metaphors

- Use the metaphor people already know, even if the object is dated: a floppy disk still means save, an envelope means mail, a gear means settings.
- One concept, one metaphor, across the set. Decide once whether delete is a bin or a cross.
- Pair actions share a base: upload and download are one arrow and tray drawn two ways; add and remove are one shape with plus or minus.
- Avoid text and letters inside icons; they do not translate and blur at small sizes.

## Names

- Lowercase words joined by hyphens: `arrow-left`, `cloud-rain`, `file-plus`. The name says what it shows, not what it does in one app.
- Group by the leading word so related icons sort together: `file`, `file-plus`, `file-minus`.
- Variants take a suffix the whole set uses: `-filled`, `-small`.
- Check names against `cmd_library_search` before drawing; matching the names people search for makes the set easier to use.

## The library as reference

`cmd_library_search` finds icons in FormMark's library with their licences. Look at them to see how others solved a metaphor, then draw your own on your grid and style. Bringing a library icon into the set (its SVG from `cmd_library_get_svg`, imported with `icon.import_svg`) is for when the person asks for it; tell them its licence and credit from the search result, because they travel with the icon.

## Planning a themed set

Before drawing, write the list: name, metaphor, and which shapes it shares with others. For a 12 icon weather set: `sun`, `moon`, `cloud`, `cloud-sun`, `cloud-moon`, `cloud-rain`, `cloud-snow`, `cloud-lightning`, `wind`, `fog`, `thermometer`, `umbrella`. The cloud is drawn once and reused, so six icons share one silhouette.
