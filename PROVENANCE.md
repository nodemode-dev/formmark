# Provenance

Where FormMark's functional specs come from, as the Form App Contract's clause 10.1 asks. FormMark is written from what icon management and type design are, from public sources only. No source code, binary, help text, artwork, icon, preset, sample or data of another product was opened, fetched, quoted, traced or copied. Product names appear here, in the README's line about what FormMark stands in for, and in `apps/products-row.json`'s `alt_of`, and nowhere in the code, identifiers, commands, MCP tools or interface text.

## Public sources read, and what each established

Read on 2026-12-13. Each established only that a feature exists and what a person does with it, never how it is built.

| Source | What it established |
| --- | --- |
| The public product page of an icon organizer for macOS (geticonjar.com) and its public change log | People expect an icon library with sets, groups, rule-based smart sets, tags, starred and recent icons, licence notes per set, duplicate and similar-icon finding, many import formats including icon fonts and sprite sheets, search with filters, recolouring, export to image files, icon fonts and code components, drag out to other apps, backups, and a local MCP server |
| The public product page and release announcement of a Mac font editor (glyphsapp.com, "Glyphs 4: Create. Love the process.", 27 July 2026) and its public build list | People expect components and smart components, corner components, G2 smooth nodes, stroke caps, interpolation sliders, masters from axis positions, visual kerning groups, automated OpenType features, colour fonts, CFF2 export, an icon-set document type with image export, and a text preview with feature toggles |
| The public release announcement and product page of a cross-platform font editor (blog.fontlab.com, "Introducing FontLab 9", 5 November 2026; fontlab.com) | People expect stem-aware editing, control of the path between masters, bracket layers, a kerning panel that shows real words, a visual lookups editor, automatic hinting, opening of other editors' files, scripting, and an MCP server |
| Typography.Guru Weekly 144 and People of Print, "How to Make Your Own Font" | Independent confirmation of the two font editors' current versions and headline features |
| The UFO 3 specification (unifiedfontobject.org) and the designspace format of fontTools | FormMark's project format, read as published specifications |
| The OpenType specification (Microsoft Typography, ISO/IEC 14496-22) | The tables and features FormMark builds, read as a published specification |

## Code and assets FormMark is built from

Only permissive sources, each with its row in `NOTICE.md`.

| Source | Licence | What |
| --- | --- | --- |
| The Form App Contract kit's template (FormAnything `kit/`) | Apache-2.0 | the app's skeleton, through `formapp.py new` |
| The Form family's apps (FormVis, FormTools, FormPath, FormDesign, FormTxt, FormWeb, FormDeck and others in `nodemode-dev`) | Apache-2.0, same owner | shared modules and patterns, named file by file in `NOTICE.md` as they are taken |
| IcoLab (the owner's own build) | the owner's, used with permission | the vector studio code and the open icon data pipeline, ported as later versions say |
| Open icon sets bundled through IcoLab's data (Lucide, Tabler, Phosphor, Bootstrap Icons, Heroicons, Iconoir, Remix Icon, Solar, Boxicons, Myna UI) | ISC, MIT, Apache-2.0, CC BY 4.0 | icon geometry under each set's own licence, as published by its authors for reuse; the LobeHub brand logos are not bundled |
